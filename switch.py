"""Scoped, journaled toggles for already-configured Codex capabilities. No service calls."""
from pathlib import Path
from contextlib import contextmanager
import argparse, copy, json, os, re, time, tomllib, uuid

BASE = Path(__file__).resolve().parent

def read_json(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default

def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists(): tmp.unlink()

def write_json(path, value):
    atomic_write(path, (json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))

@contextmanager
def locked(state_path):
    import msvcrt
    lock_path = state_path.with_suffix('.lock')
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open('a+b') as handle:
        if handle.tell() == 0:
            handle.write(b'0'); handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        try: yield
        finally:
            handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

def value(config, resource):
    group, ident = resource
    obj = config.get(group, {}).get(ident)
    if not isinstance(obj, dict) or not isinstance(obj.get('enabled'), bool):
        raise ValueError(f'Missing explicit enabled field: {group}/{ident}; inspect before changing')
    return obj['enabled']

def changed_text(text, changes):
    """Edit exact existing tables; parse comparison prevents unrelated mutations."""
    before = tomllib.loads(text)
    expected = copy.deepcopy(before)
    for resource, desired in changes:
        group, ident = resource
        value(before, resource)
        headers = list(re.finditer(r'(?m)^\[[^\n]+\][ \t]*\r?$', text))
        matches = []
        for i, h in enumerate(headers):
            try: obj = tomllib.loads(h.group(0)+'\n__probe__ = true\n')
            except tomllib.TOMLDecodeError: continue
            if obj.get(group, {}).get(ident, {}).get('__probe__') is True:
                matches.append((h.end(), headers[i+1].start() if i+1<len(headers) else len(text)))
        if len(matches) != 1: raise ValueError(f'Ambiguous table: {group}/{ident}')
        start, end = matches[0]
        body, n = re.subn(r'(?m)^(\s*enabled\s*=\s*)(true|false)\b', lambda m:m.group(1)+str(desired).lower(), text[start:end], count=1)
        if n != 1: raise ValueError(f'Missing enabled assignment: {group}/{ident}')
        text = text[:start]+body+text[end:]
        expected[group][ident]['enabled'] = desired
    if tomllib.loads(text) != expected: raise ValueError('Unrelated fields changed; refusing write')
    return text

def update_config(config_path, original, changes):
    text = original.decode('utf-8-sig')
    updated = changed_text(text, changes).encode('utf-8')
    if original.startswith(b'\xef\xbb\xbf'): updated=b'\xef\xbb\xbf'+updated
    if config_path.read_bytes() != original: raise ValueError('Concurrent config change; re-read before retry')
    if updated != original: atomic_write(config_path, updated)

def run(args):
    targets = read_json(args.targets)['targets']
    raw = args.config.read_bytes()
    config = tomllib.loads(raw.decode('utf-8-sig'))
    if args.action == 'list':
        return {'targets':[{'id':t['id'],'name':t['name'],'purpose':t['purpose'],'enabled':[value(config,r) for r in t['resources']]} for t in targets]}
    if args.action == 'preview':
        # No lock or journal creation. This is an advisory snapshot only.
        target = next((row for row in targets if row['id'] == args.target), None)
        if not target:
            raise ValueError('Unknown target')
        leases = [lease for lease in read_json(args.state, {'leases': {}})['leases'].values()
                  if lease['config'] == str(args.config.resolve())]
        rows = []
        for resource in target['resources']:
            current = value(config, resource)
            holder = next((lease for lease in leases if resource in lease['resources']), None)
            before = resource not in holder['changed'] if holder else current
            rows.append({'resource': resource, 'original': before, 'current': current,
                         'occupied': bool(holder), 'wouldEnable': not current and not holder,
                         'restoreOnRelease': not before and (current if holder else True)})
        blocked = any(row['occupied'] for row in rows)
        if blocked:
            for row in rows:
                row['wouldEnable'] = False
                if not row['occupied']:
                    row['restoreOnRelease'] = False
        return {'readOnly': True, 'blockedByLease': blocked, 'resources': rows}
    with locked(args.state):
        state = read_json(args.state, {'version':1,'leases':{}})
        if args.action == 'status': return state
        raw = args.config.read_bytes()
        config = tomllib.loads(raw.decode('utf-8-sig'))
        if args.action == 'acquire':
            target = next((t for t in targets if t['id']==args.target), None)
            if target is None: raise ValueError('Unknown target; use list first')
            resources = target['resources']
            for token, lease in state['leases'].items():
                if lease['config'] != str(args.config.resolve()): continue
                if lease['target']==args.target and lease['owner']==args.owner:
                    return {'leaseId':token,'idempotent':True,'status':lease['status']}
                if any(r in lease['resources'] for r in resources):
                    raise ValueError(f'Target held by another task: {lease["owner"]}; do not release it')
            changed = [r for r in resources if value(config,r) is False]
            token = uuid.uuid4().hex
            lease = {'target':args.target,'owner':args.owner,'resources':resources,'changed':changed,'config':str(args.config.resolve()),'created':time.time(),'status':'prepared'}
            state['leases'][token] = lease
            write_json(args.state,state)  # recoverable journal exists before modifying configuration
            update_config(args.config,raw,[(r,True) for r in changed])
            lease['status']='active'
            write_json(args.state,state)
            return {'leaseId':token,'target':args.target,'changedFields':len(changed),'status':'active','toolLoadingVerified':False}
        token = args.lease
        lease = state['leases'].get(token)
        if lease is None:
            previous = next((row for row in state.get('released', [])
                             if row['leaseId'] == token and row['owner'] == args.owner
                             and row['config'] == str(args.config.resolve())), None)
            return {'leaseId':token,'released':previous is not None,'idempotent':True,
                    'found':previous is not None,'changed':False,
                    'reason':'already_released' if previous else 'unknown_lease_check_status'}
        if lease['owner'] != args.owner: raise ValueError('Owner mismatch; do not release another task')
        if lease['config'] != str(args.config.resolve()): raise ValueError('Config mismatch')
        changes = [] if args.keep_enabled else [(r,False) for r in lease['changed'] if value(config,r)]
        update_config(args.config,raw,changes)
        state['released'] = (state.get('released', []) + [
            {'leaseId': token, 'owner': args.owner, 'config': lease['config']}
        ])[-32:]
        del state['leases'][token]
        write_json(args.state,state)
        return {'leaseId':token,'released':True,'found':True,'changed':bool(changes),'restoredFields':len(changes),'keptEnabled':args.keep_enabled,'runtimeDisconnectedVerified':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--state',type=Path,default=BASE/'.runtime/leases.json')
    parser.add_argument('--targets',type=Path,required=True)
    sub=parser.add_subparsers(dest='action',required=True)
    sub.add_parser('preview').add_argument('target')
    sub.add_parser('list'); sub.add_parser('status')
    acquire=sub.add_parser('acquire'); acquire.add_argument('target'); acquire.add_argument('--owner',required=True)
    release=sub.add_parser('release'); release.add_argument('lease'); release.add_argument('--owner',required=True)
    release.add_argument('--keep-enabled',action='store_true')
    try: print(json.dumps(run(parser.parse_args()),ensure_ascii=True))
    except (ValueError,OSError,KeyError) as error:
        print(json.dumps({'error':str(error)},ensure_ascii=True)); raise SystemExit(1)

if __name__=='__main__':main()

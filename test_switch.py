"""Offline acceptance checks: never enable real services."""
import copy, importlib.util, json, tempfile, tomllib
from argparse import Namespace
from pathlib import Path

base=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('switch',base/'switch.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
targets=json.loads((base/'examples/targets.json').read_text(encoding='utf-8'))
with tempfile.TemporaryDirectory(prefix='on-demand-test-') as td:
    root=Path(td); cfg=root/'config.toml'; state=root/'leases.json'; targetfile=root/'targets.json'
    targetfile.write_text(json.dumps(targets),encoding='utf-8')
    resources={tuple(r) for t in targets['targets'] for r in t['resources']}
    fixture='model = "unchanged"\n'
    fixture+=''.join(f'\n[{g}.{json.dumps(i)}]\nenabled = false\nmarker = "preserve"\n' for g,i in sorted(resources))
    cfg.write_text(fixture,encoding='utf-8')
    baseline=tomllib.loads(fixture)
    def call(action,**kwargs):
        return mod.run(Namespace(action=action,config=cfg,state=state,targets=targetfile,owner='test-a',keep_enabled=False,**kwargs))
    for target in targets['targets']:
        original = (cfg.read_bytes(), state.read_bytes() if state.exists() else None)
        preview = call('preview',target=target['id'])
        assert all(row['wouldEnable'] for row in preview['resources'])
        assert original == (cfg.read_bytes(), state.read_bytes() if state.exists() else None)
        result=call('acquire',target=target['id']); token=result['leaseId']
        held = call('preview',target=target['id'])
        assert held['blockedByLease']
        assert all(row['restoreOnRelease'] and not row['wouldEnable'] for row in held['resources'])
        after=tomllib.loads(cfg.read_text(encoding='utf-8'))
        assert all(mod.value(after,r) for r in target['resources'])
        expected=copy.deepcopy(baseline)
        for g,i in target['resources']:expected[g][i]['enabled']=True
        assert after==expected
        call('release',lease=token)
        assert cfg.read_text(encoding='utf-8')==fixture
    token=call('acquire',target='vercel')['leaseId']
    assert call('acquire',target='vercel')['leaseId']==token
    try:
        mod.run(Namespace(action='acquire',config=cfg,state=state,targets=targetfile,owner='test-b',target='vercel'))
    except ValueError:pass
    else:raise AssertionError('Overlapping task was not rejected')
    other=call('acquire',target='neon')['leaseId']
    call('release',lease=token)
    assert all(mod.value(tomllib.loads(cfg.read_text(encoding='utf-8')),r) for t in targets['targets'] if t['id']=='neon' for r in t['resources'])
    call('release',lease=other)
    assert cfg.read_text(encoding='utf-8')==fixture
    # A resource that was already enabled must stay enabled after release.
    resource=next(t for t in targets['targets'] if t['id']=='vercel')['resources'][0]
    cfg.write_text(mod.changed_text(fixture,[(resource,True)]),encoding='utf-8')
    previous=cfg.read_bytes()
    token=call('acquire',target='vercel')['leaseId']
    call('release',lease=token)
    assert cfg.read_bytes()==previous
    # Preserve unrelated edits made by another task while a lease is active.
    cfg.write_text(fixture,encoding='utf-8')
    token=call('acquire',target='adobe')['leaseId']
    cfg.write_text(cfg.read_text(encoding='utf-8').replace('model = "unchanged"','model = "new-user-value"'),encoding='utf-8')
    call('release',lease=token)
    assert tomllib.loads(cfg.read_text(encoding='utf-8'))['model']=='new-user-value'
    assert call('release',lease=token)['idempotent']
    assert not mod.read_json(state)['leases']
    print(json.dumps({'targetRoundTrips':len(targets['targets']),'fieldsCovered':len(resources),'overlapRejected':True,'idempotencyPassed':True,'originalEnabledPreserved':True,'unrelatedEditsPreserved':True,'allLeasesReleased':True}))

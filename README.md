# 按需能力开关 · On Demand Tools

为已经存在的 Codex 插件与连接器配置提供有记录、可恢复的开关。脚本仅修改指定配置中的现有 `enabled` 字段，使用独占记录避免两个任务同时改同一组开关；不会安装插件或调用云端业务。

![工作流示意，非宿主截图](docs/workflow.svg)

## 条件与最简演示

Windows、Python 3.11+；使用标准库，无需安装依赖。本机文件锁使用 Windows `msvcrt`，未提供Linux/macOS支持。

```powershell
python test_switch.py
python switch.py --config examples/config.toml --targets examples/targets.json --state .runtime/example-state.json list
```

示例资源ID均为占位符，`list`只读这些独立样例，不会开启服务。单个调用的通用形式：

```text
python switch.py --config <配置绝对路径> --targets <目标清单绝对路径> --state <私有状态绝对路径> acquire <目标ID> --owner <当前任务ID>
python switch.py --config <同一配置> --targets <同一清单> --state <同一状态> release <返回的leaseId> --owner <同一任务ID>
```

实际使用前自行核实配置字段与资源ID、用户授权及宿主的刷新方式。写入配置不证明工具已加载、账号已登录或内存已释放。它不是常驻守护进程；异常退出后需按记录核实和恢复，不能释放仍由其他任务持有的记录。

## 文件

- `switch.py`：精确表修改、原状态记录、并发保护与恢复。
- `test_switch.py`：临时配置回归，拒绝冲突、重复调用、保留原开启状态及无关修改。
- `examples/`：公开虚构配置和目标结构。
- `skill/SKILL.md`：可安装到支持Skill的宿主中的操作入口；需保留实际工具项目路径。

## 归档范围与验证

完整自有脚本、原有隔离测试和可移植Skill已归档。个人真实 `catalog.json`、`targets.json`、配置文件、租约状态和历史连接验证未公开；这不是当前用户插件清单的备份。公开版显式要求配置与清单参数，状态默认放入被忽略的 `.runtime/`。

[验证记录](docs/VERIFICATION.md)区分隔离配置行为与真实宿主能力；没有实施云端启用或认证验证。后续可增加跨平台锁和宿主版本兼容记录。自有内容使用 [MIT](LICENSE)，Codex平台及第三方服务各自遵循其条款。

## 使用与边界 · 只读对照

沿用 --config、--targets 和 --state 参数，使用 `preview TARGET_ID`。original 表示租约前的配置，current 为当前配置，restoreOnRelease 依据默认释放策略。租约占用会阻止新的独立申请。无锁快照可能过时，不代表服务连接状态。

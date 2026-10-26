---
name: on-demand-tools
description: 发现已安装但默认关闭的插件、MCP 和云端连接器，按任务需要临时开启并恢复原状态。适用于 Vercel 部署、Supabase/Neon 数据库、Remotion/Hyperframes/HeyGen 视频、Hugging Face 模型、Game Studio 游戏、CircleCI 持续集成、LaTeX 编译、BioRender 科研插图、Mixpanel 分析、Linear 项目管理、Superpowers 开发流程、Picsart/Adobe/OpenArt 图像编辑、Template Creator 模板、数据可视化、Exa/Parallel Search 检索、Outlook 邮件、Slack 通讯、Google Contacts 联系人、Pets 宠物、Plugin Creator 插件制作和 Shaders WebGPU 网页特效。关闭后找不到工具、按需启用、用完关闭时也使用。只发现和管理本机清单中的能力，不因命中就开启，不代替业务技能。
---

# 按需工具入口

本技能独立于被关闭的插件，保持可检索；阅读本技能和查清单不启动服务。
使用前由用户提供已核实的目标清单和配置文件绝对路径。仓库的 `examples/targets.json` 只有占位资源，不能证明实际安装或连接。通过名称、用途匹配当前任务，只选择有具体收益的目标。禁用项可能被能力推荐过滤；不能据此认定未安装，也不能换用同名的另一产品。

## 当前任务需要时

1. 复用当前 routeId，核对用户目标、具体收益和所需业务技能。启用范围以当前用户已给出的授权为准；未获授权时先说明具体开关和范围；不得绕过管理员限制或扩大到登录、付费、发送、部署等业务动作。仅阅读资料时不必开启插件。
2. 用以下脚本 `list` 获取真实目标 ID 和当前配置状态；只读操作可随时执行。
   `python <project>/switch.py --config <config.toml> --targets <targets.json> --state <private-state.json> list`
3. 确认确有必要后执行 `acquire TARGET --owner CURRENT_TASK_ID`，保存返回的 `leaseId`。脚本只修改该目标已有的 enabled 字段，不调用任何云端业务 API。它记录原状态；遇另一任务使用同一开关会拒绝，不能强行释放他人记录。
4. 按宿主支持方式刷新工具，检查实际工具是否加载及认证状态。配置写入不等于当前聊天立即可调用。需要重新加载或登录时明确说明，不强制重启应用、不自动操作认证、不批量开启其他能力。读取对应业务技能后才调用其工具。
5. 在任务成功、失败或取消后的清理阶段执行 `release LEASE_ID --owner CURRENT_TASK_ID`，读回确认。原本关闭的恢复关闭，原本开启的保留。脚本不会撤销 OAuth 或杀进程；当前会话断开另按宿主支持方式核实。用户明确要求常开时用 `release ... --keep-enabled`，否则不传此项。

脚本位于本项目根目录 `switch.py`，需要 Windows 和 Python 3.11+。所有动作显式传入配置、目标与独立状态路径；将 `<project>` 替换为本机已核实的项目绝对目录。参数中的 TARGET 使用 targets.json 中的 `id`，不猜连接器 ID。

## 中断与并发

用 `status` 查看尚未释放的记录。异常退出后，后续接手任务先核实原任务已结束，再按记录清理；不按超时时间自动关闭仍在使用的服务。此入口由 Codex 执行，不是常驻自动开关守护进程，不能保证应用崩溃后立即关闭。仅释放自己持有或已明确接管的记录。

所有目标的发现、开关与业务调用分别验证。隔离配置测试不能冒充云端登录、业务操作或当前宿主热加载成功。

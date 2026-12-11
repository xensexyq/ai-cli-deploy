# 测试与验证边界

在 ai-cli-deploy 仓库根目录运行 `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p 'test_provider*.py' -v` 和 `git diff --check`。测试不依赖 Node/npm 或 xcodex-skills，使用 Python 3.11+；Linux 场景需要 Bash。Windows 入口通过隔离的 Windows 配置生成和脚本文本检查验证，不能据此声称真实 Windows 桌面已验收。

| 范围 | 现有验证 | 限制 |
| --- | --- | --- |
| Skill 安装 | 文件 roundtrip、重复安装、冲突/备份、dry-run、其他 Skill/规则保留 | 不自动激活已打开任务中的新 Skill |
| 一键配置 | Windows 平台模拟、写入前检查配置冲突，`--no-shell` 跳过启动文件 | 不运行真实 Windows 客户端 |
| Linux 配置切换 | 增量 TOML、状态文件保留、凭据缺失/冲突、文件权限、原标记块与原版桌面脚本迁移、ai-cli-deploy CLI 与桌面命令共存 | 使用临时目录与测试凭据，不测试服务端 API |
| Linux 桌面流程 | 合成桌面/app-server 进程和凭据传递、dry-run、Shell 语法 | 合成进程不等于官方桌面端端到端验证 |
| Windows 配置 | profile 合并、UTF-16 保留、新旧命令隔离、重名时保留原 profile、进程范围的脚本检查 | 实际 Windows 进程与 DPAPI 验收仍需对应环境 |
| 真实切换 / 服务端 | 不由默认测试执行 | 需要目标系统、明确的切换授权、凭据及客户端运行证据 |

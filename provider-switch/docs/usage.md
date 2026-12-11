# 使用与配置

适用于官方 Linux ChatGPT 桌面客户端（Bash）和 Windows 桌面客户端（PowerShell）。它让两个 provider 始终使用同一个
`$CODEX_HOME`，只增量更新 `config.toml` 中由 provider 模板和共享记忆模板声明的键；
项目、任务历史、worktree、MCP 与其他未知配置不会被整文件覆盖。

从 ai-cli-deploy 仓库根目录预览快捷命令安装：

```sh
python3 -B provider-switch/scripts/setup.py --dry-run
```

Windows PowerShell：

```powershell
py -3 -B provider-switch/scripts/setup.py --shell-rc "$PROFILE" --dry-run
```

确认预览后去掉 `--dry-run`，然后重新载入配置文件。Linux 运行 `source ~/.bashrc`，
Windows 运行 `. $PROFILE` 或打开新终端。

安装器会更新原 provider switcher 标记块中的桌面命令，保留标记块外的 `codexgpt` 和
`codexduck`，以及已经存在的 Windows 旧版 `.cmd` 文件。安装器会识别并备份原仓库随附的
Linux 桌面切换脚本再升级。如果预览报告定制运行文件或配置模板冲突，审核后可加 `--replace`。
备份位于 `$CODEX_HOME/provider-switch-backups/<唯一编号>/`。
如果报告标记块外的 alias 或函数重名，先在启动文件中手动改名，再重新运行安装。
如果其他安装器管理启动文件，可用 `--no-shell` 只安装切换器和合并共享记忆配置。

可选的 Skill 安装用 `python3 -B provider-switch/install.py`。仅运行此命令会安装
`codex-provider-switch` Skill。添加 `--with-provider-switch` 会同时配置快捷命令。
Windows 用 `py -3 -B` 替代 `python3 -B`，可用 `--provider-shell-rc "$PROFILE"` 指定配置文件。

默认命令分为桌面端与 CLI 两组：

```sh
codexdesktopduck  # 切换 DuckCoding，正常关闭并重启桌面客户端
codexdesktopgpt   # 切换 OpenAI 订阅版，正常关闭并重启桌面客户端
codexduckcli      # 切换 DuckCoding，启动新的 CLI，不重启桌面端
codexgptcli       # 切换 OpenAI 订阅版，启动新的 CLI，不重启桌面端
```

Windows 提供 `codexdesktopduck`、`codexdesktopgpt` 和 `codexduckkey`。桌面程序退到系统托盘而不退出时，
切换器会在短暂正常关闭等待后，仅终止从已核验 Codex 桌面根进程追踪出的进程树，
不会按 `codex.exe` 名称结束其他 CLI 会话。

DuckCoding 默认从 `DUCKCODING_API_KEY` 读取凭据。Linux 首次运行 `codexdesktopduck` 前先在当前终端
`export DUCKCODING_API_KEY='...'`；快捷指令会把它增量写入权限为 `0600` 的
`$CODEX_HOME/.env`，供不读取 `.bashrc` 的图形客户端使用，且不会显示密钥或写入 TOML/仓库。
若 `.env` 与当前环境变量不一致会停止并报错，不会静默覆盖。可用 `--model`、`--reasoning-effort`、
`--duck-base-url` 和 `--duck-env-key` 调整无密钥模板。该辅助安装器需要 Python 3.11+；
本项目的 Skill 文件安装器兼容 Python 3.9+。

Windows 使用 `codexduckkey` 将密钥保存为当前 Windows 用户可解密的 DPAPI 文件；密钥同样不会写入
TOML 或仓库。`codexdesktopduck` 启动的新桌面进程继承解密后的临时进程环境，脚本退出后会清理自身环境。

本功能共享的是本地 Codex 状态，不会导入或合并 ChatGPT 账号记忆、DuckCoding 服务端历史，
也不会复制或修改 Codex 的 SQLite 历史数据库。每个任务会保留创建时使用的 provider；重启后恢复的
旧任务仍会继续使用原 provider。执行桌面端切换后必须点击“新建任务”，新任务才使用刚选择的 provider。
桌面端命令应在当前任务结束后执行；
仅使用 CLI 时选择带 `cli` 的命令即可，无需重启桌面客户端。

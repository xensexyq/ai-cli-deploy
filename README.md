<a id="codexchatgpt-订阅--duckcoding与-claude-code-一键部署"></a>

<div align="center">

# ai-cli-deploy

**在 Linux、WSL 和 Windows 部署 Codex 与 Claude Code CLI，并可为 Codex 桌面端配置 provider 切换。**

简体中文 · [English](README-en.md)

[安装](#3-安装) · [快速开始](#4-快速开始) · [旧快捷命令迁移](#旧快捷命令迁移) · [备份与恢复](#备份与恢复)

</div>

<a id="特性"></a>

## 1. 特性

- 一键部署 Codex CLI 和 Claude Code，可按命令选择 ChatGPT 订阅或 DuckCoding。
- 可单独安装 Codex 桌面端切换工具。切换后，新任务使用选定的 provider，两种 provider 共用同一个本地 `CODEX_HOME`（默认 `~/.codex`），保留项目、本地任务历史、worktree 和记忆。
- Codex 用户可单独安装 [`codex-provider-switch` Skill](provider-switch/SKILL.md)，也可在安装 Skill 时一并配置桌面快捷命令。

<a id="工作原理"></a>

## 2. 命令与配置

| 命令 | 作用 | 安装来源 |
| --- | --- | --- |
| `codex` / `codexgpt` | 用 ChatGPT 订阅启动 Codex CLI | CLI 部署 |
| `codexduck` | 用 DuckCoding API 启动 Codex CLI | CLI 部署 |
| `claude` | 用 DuckCoding 的 Claude 接口启动 Claude Code | CLI 部署 |
| `ai-status` | 本地检查密钥是否已配置、Codex 模型与 Claude 接口地址，隐藏密钥值 | CLI 部署 |
| `codexdesktopgpt` / `codexdesktopduck` | 切换 Codex 桌面端默认 provider，重新启动应用 | 可选桌面切换 |
| `codexgptcli` / `codexduckcli` | 更新默认 provider，再启动原生 Codex CLI | 可选桌面切换（Linux） |
| `codexduckkey` | 保存桌面端 DuckCoding 密钥 | 可选桌面切换（Windows） |

CLI 的 `codexgpt` 和 `codexduck` 通过启动参数选择 provider，并在子进程清除 `OPENAI_API_KEY`、`OPENAI_BASE_URL` 和 `CODEX_API_KEY`。`codexgpt` 强制 ChatGPT 登录，`codexduck` 使用 Responses API 和 `DUCKCODING_API_KEY`。CLI 默认模型为 `gpt-6.1-sol`，推理强度为 `high`。部署会将这两个字段合并到当前 `CODEX_HOME` 下的配置，未设置时使用 `~/.codex`。

桌面切换工具将选定的 provider 和共享记忆设置合并到同一份 `config.toml`。`codexgptcli` 和 `codexduckcli` 使用相同的合并流程，直接启动原生 CLI，桌面应用继续运行。

<a id="安装"></a>

## 3. 安装

CLI 部署支持 Linux / WSL 的 Bash 和原生 Windows 的 PowerShell。准备自己的 ChatGPT 登录和 DuckCoding API 权限，安装前可查看配置文件与[备份位置](#备份与恢复)。如需先检查源码，克隆仓库后使用[本地安装入口](#已克隆仓库时)。

```bash
git clone https://github.com/xensexyq/ai-cli-deploy.git
cd ai-cli-deploy
```

### Linux / WSL CLI

用日常使用的普通用户执行。缺少 Node.js 22+ 时会通过 nvm 安装 Node.js LTS，缺少 Python 3 时会尝试用系统包管理器安装，部分系统会提示输入 sudo 密码。

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/xensexyq/ai-cli-deploy/main/install.sh)
source ~/.bashrc
ai-status
```

### Windows CLI

在 Windows PowerShell 5.1 或 PowerShell 7 中启动远程安装。安装器通过 winget 补齐缺少的 PowerShell 7、Node.js LTS、Python 3 和 Git。安装后打开 PowerShell 7（`pwsh`），在该终端使用快捷命令。

```powershell
irm https://raw.githubusercontent.com/xensexyq/ai-cli-deploy/main/install.ps1 | iex
```

### 部署时会做什么

1. 用 npm 全局安装或更新 `@openai/codex` 与 `@anthropic-ai/claude-code`。
2. 提示输入 DuckCoding 的 Codex 与 Claude 密钥，输入不回显。两枚密钥可以相同，留空保留旧值或以后再填。
3. 将密钥和快捷命令写入当前用户的 `~/.bashrc` 或 PowerShell 7 的 `$PROFILE`，由 `# >>> AI CLI >>>` 和 `# <<< AI CLI <<<` 标记。
4. 清理 `~/.claude/settings.json` 中的重复认证字段，保留主题、权限、插件等其他设置。Claude Code 从 shell 环境读取 `ANTHROPIC_AUTH_TOKEN` 与 `ANTHROPIC_BASE_URL`，部署的 profile 会清除冲突的 `ANTHROPIC_API_KEY`。

### 可选桌面切换工具

桌面切换支持 Linux 和原生 Windows，需要已安装 Codex 桌面应用和 Python 3.11+。Linux 运行时使用系统的 `/usr/bin/python3`。在克隆的仓库目录先预览，再安装。安装会准备快捷命令和配置模板，应用在运行桌面切换命令时才会重启。

在 Linux Bash 中执行下列命令。

```bash
python3 -B provider-switch/scripts/setup.py --dry-run
python3 -B provider-switch/scripts/setup.py
source ~/.bashrc
```

在 Windows PowerShell 7 中执行下列命令。

```powershell
py -3 -B provider-switch/scripts/setup.py --shell-rc "$PROFILE" --dry-run
py -3 -B provider-switch/scripts/setup.py --shell-rc "$PROFILE"
. $PROFILE
```

可通过 `--model`、`--reasoning-effort` 和 `--duck-base-url` 配置桌面切换后的默认模型、推理强度和 DuckCoding 接口。Linux 自动化程序可传 `--no-shell` 安装运行文件并保留现有 Bash 启动文件，由调用方接入命令。遇到不同版本的旧文件时，先检查安装器报告的路径，再按需用 `--replace` 备份并替换。

### 可选 Codex Skill

在仓库目录安装到 `$CODEX_HOME/skills/codex-provider-switch`。Windows 可将示例中的 `python3` 替换为 `py -3`。

```bash
python3 -B provider-switch/install.py --dry-run
python3 -B provider-switch/install.py
```

启动新的 Codex 任务后可以调用 `$codex-provider-switch`。安装 Skill 时可附加 `--with-provider-switch` 一并配置桌面切换工具。Windows 若需写入当前 PowerShell profile，可同时指定 `--provider-shell-rc "$PROFILE"`。

<a id="快速开始"></a>

## 4. 快速开始

### 终端 CLI

```text
codex login        # ChatGPT 订阅，按提示在浏览器登录
codex              # 也可运行 codexgpt
codexduck          # DuckCoding API
claude             # Claude Code
```

无浏览器时可使用 `codex login --device-auth`。启动参数会传给原程序，例如 `codexduck exec "检查当前修改"`、`claude -p "只回复 OK"`。

### Codex 桌面端

首次使用 DuckCoding 前，Linux 可从已配置 `DUCKCODING_API_KEY` 的 Bash 启动切换，工具会在需要时将密钥保存到 `$CODEX_HOME/.env`（权限 `0600`），供桌面进程读取。Windows 在 PowerShell 中运行一次 `codexduckkey`，密钥以当前用户的 DPAPI 加密保存。配置模板和仓库内只使用环境变量名。

```text
codexdesktopduck --dry-run
codexdesktopduck
codexdesktopgpt
```

最后两条分别切换到 DuckCoding 和 ChatGPT 订阅。完成正在运行的任务后再执行切换，应用重启后新建任务使用选定的 provider。恢复的旧任务仍使用创建时的 provider。

<a id="已克隆仓库时"></a>

## 5. 本地部署与维护

### 已克隆仓库时

```bash
bash setup-linux.sh
```

```powershell
.\setup-windows.ps1
```

在 PowerShell 7 中运行本地脚本。如果执行策略拦截脚本，可在当前窗口执行 `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` 后重试。

| Linux Bash | Windows PowerShell | 作用 |
| --- | --- | --- |
| `--skip-install` | `-SkipInstall` | 跳过 npm 安装，复用已安装的 CLI |
| `--non-interactive` | `-NonInteractive` | 沿用已有密钥或当前环境变量，跳过提示 |
| `--codex-base-url URL` | `-CodexBaseUrl URL` | DuckCoding Codex 接口，默认 `https://api.duckcoding.ai/v1` |
| `--claude-base-url URL` | `-ClaudeBaseUrl URL` | DuckCoding Claude 接口，默认 `https://api.duckcoding.ai` |
| `--codex-model NAME` | `-CodexModel NAME` | `codexduck` 模型，默认 `gpt-6.1-sol` |

远程安装入口也接受这些参数。

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/xensexyq/ai-cli-deploy/main/install.sh) --skip-install
```

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/xensexyq/ai-cli-deploy/main/install.ps1))) -SkipInstall
```

重复部署会保留先前保存的 key、模型和接口地址，显式参数优先。请通过交互提示或本地 profile 配置密钥，避免明文密钥进入命令历史。将自定义配置放在受管理区块之外，重新部署会重建该区块。

### 旧快捷命令迁移

如果以前安装过独立的 provider 切换工具，常规 CLI 部署会备份并将已识别的旧桌面快捷命令迁移为 `codexdesktopgpt` / `codexdesktopduck`。`codexgpt` / `codexduck` 用于启动终端 CLI。自定义函数需要自行检查。

如果只迁移现有 Bash profile 的旧桌面快捷命令，在仓库目录执行下列命令。

```bash
bash setup-linux.sh --migrate-desktop-shortcuts --dry-run
bash setup-linux.sh --migrate-desktop-shortcuts
source ~/.bashrc
```

<a id="修改-key-或模型"></a>

### 修改 key 或模型

编辑 `~/.bashrc` 或 `$PROFILE` 中的 AI CLI 区块，相关变量为 `DUCKCODING_API_KEY`（Codex）、`ANTHROPIC_AUTH_TOKEN`（Claude Code）、`ANTHROPIC_BASE_URL`（Claude 接口）和 `DUCKCODING_CODEX_MODEL`（`codexduck` 模型）。Linux 执行 `source ~/.bashrc`，Windows 执行 `. $PROFILE` 让修改生效。单次换模型可用 `codexduck --model 模型名`。

<a id="备份与恢复"></a>

### 备份与恢复

- CLI 部署在覆盖已有文件前生成同目录的 `文件名.bak.时间戳`（Linux 权限 `0600`），写入失败时回滚已写入的配置。当前 `CODEX_HOME` 中旧版 `duckcoding-env.sh` 的密钥会迁入 AI CLI 区块，原路径保留一份无密钥的说明。
- 桌面切换工具的安装备份位于 `$CODEX_HOME/provider-switch-backups/`。替换已有 Skill 的备份位于 `$CODEX_HOME/skill-backups/`。
- 恢复时，将相应备份复制回原路径，重新启动终端。若只需移除终端快捷命令，可删除 `# >>> AI CLI >>>` 到 `# <<< AI CLI <<<` 整个区块。备份可能含旧密钥，请保留在本机。

<a id="常见问题"></a>

### 常见问题

| 现象 | 处理 |
| --- | --- |
| 找不到快捷命令 | Bash 执行 `source ~/.bashrc`，Windows 在 PowerShell 7 执行 `. $PROFILE` |
| 找不到 `codex` 或 `claude` 程序 | 重开终端并确认 npm 全局目录在 `PATH` |
| 订阅提示登录 | 执行 `codex login` 并确认账号有 Codex 权限 |
| DuckCoding 返回 `401` / `403` | 检查密钥、余额、权限和接口地址 |
| 模型不可用 | 检查 `DUCKCODING_CODEX_MODEL`，或用 `codexduck --model 模型名` 临时指定 |
| Claude Code 仍使用旧路由 | 检查项目内的 `.claude/settings.json` 与 `.claude/settings.local.json` |
| PowerShell profile 没加载 | 确认启动时未使用 `-NoProfile`。VS Code 的 PowerShell 主机可能使用单独的 `$PROFILE`，可在其中再执行部署 |

<a id="项目结构"></a>
<a id="文档"></a>

## 6. 项目结构与验证

```text
install.sh / install.ps1              远程 CLI 安装入口
setup-linux.sh / setup-windows.ps1    本地 CLI 配置入口
configure.py / templates/             CLI 配置、认证迁移及命令模板
provider-switch/                      桌面切换工具与 Codex Skill
└── scripts/setup.py                   本地桌面切换工具安装入口
tests/                                 隔离测试
```

<a id="测试"></a>

```bash
python3 -B -m unittest discover -s tests -v
```

测试使用临时目录和假密钥。安装了真实 Codex CLI 时，使用 `features list` 检查生成的命令配置；系统有 `pwsh`（或已设置 `AI_CLI_TEST_PWSH`）时也会测试 PowerShell 函数。Windows 原生桌面、账号登录和真实 API 请求可在目标系统验证。

<a id="致谢与许可"></a>
<a id="参考"></a>

## 7. 致谢与许可

Codex 和 Claude Code 由各自的项目发布，本仓库提供部署脚本、启动配置和 Codex provider 切换工具。接口参考见 [Codex 认证](https://learn.chatgpt.com/docs/auth)、[Codex 配置](https://learn.chatgpt.com/docs/config-file/config-reference)、[Claude Code 安装](https://code.claude.com/docs/en/setup)和 [Claude Code 环境变量](https://code.claude.com/docs/en/env-vars)。

本仓库采用 [MIT License](LICENSE)。

## 组件检查

运行 `bash setup-linux.sh --doctor --json` 可只读检查组件。退出码 0 表示就绪，1 表示待部署，3 表示检测到冲突。用 `--dry-run` 预览，用 `--install` 执行安装。 桌面端安装器 `provider-switch/scripts/setup.py --platform linux --no-shell` 也支持同一检查接口。

<a id="codexchatgpt-订阅--duckcoding与-claude-code-一键部署"></a>

<div align="center">

# ai-cli-deploy

**在 Linux、WSL 和 Windows 部署 Codex 与 Claude Code，可单独加装或同时部署 [豆包 CLI](#豆包-cli)。**

简体中文 · [English](README-en.md)

[一键部署研发工作流](#一键部署研发工作流) · [安装](#3-安装) · [快速开始](#4-快速开始) · [旧快捷命令迁移](#旧快捷命令迁移) · [备份与恢复](#备份与恢复)

</div>

<a id="特性"></a>

## 1. 特性

可单独部署豆包、飞书 CLI 和本地连接器。参见[可选工具与任务分工](#可选工具与任务分工)。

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
| `doubao` | 使用豆包账号进行交互或执行单次任务 | 可选 CLI |
| `ai-status` | 本地检查密钥是否已配置、Codex 模型与 Claude 接口地址，隐藏密钥值 | CLI 部署 |
| `codexdesktopgpt` / `codexdesktopduck` | 切换 Codex 桌面端默认 provider，重新启动应用 | 可选桌面切换 |
| `codexgptcli` / `codexduckcli` | 更新默认 provider，再启动原生 Codex CLI | 可选桌面切换（Linux） |
| `codexduckkey` | 保存桌面端 DuckCoding 密钥 | 可选桌面切换（Windows） |

CLI 的 `codexgpt` 和 `codexduck` 通过启动参数选择 provider，并在子进程清除 `OPENAI_API_KEY`、`OPENAI_BASE_URL` 和 `CODEX_API_KEY`。`codexgpt` 强制 ChatGPT 登录，`codexduck` 使用 Responses API 和 `DUCKCODING_API_KEY`。CLI 默认模型为 `gpt-6.1-sol`，推理强度为 `high`。部署会将这两个字段合并到当前 `CODEX_HOME` 下的配置，未设置时使用 `~/.codex`。

桌面切换工具将选定的 provider 和共享记忆设置合并到同一份 `config.toml`。`codexgptcli` 和 `codexduckcli` 使用相同的合并流程，直接启动原生 CLI，桌面应用继续运行。

<a id="安装"></a>

## 3. 安装

CLI 部署支持 Linux / WSL 的 Bash 和原生 Windows 的 PowerShell。传统双 provider 安装需准备 ChatGPT 登录和 DuckCoding API 权限，安装前可查看配置文件与[备份位置](#备份与恢复)。如需先检查源码，克隆仓库后使用[本地安装入口](#已克隆仓库时)。

```bash
git clone https://github.com/xensexyq/ai-cli-deploy.git
cd ai-cli-deploy
```

### 一键部署研发工作流

只需本地校验、安全检查或技能辅助时，运行 `bash setup-linux.sh --tools ai-task --install`，可用 `--doctor --json` 替换 `--install` 核对版本。已有环境无需重装其他客户端。Windows 使用 `.\setup-windows.ps1 -Tools ai-task -Install`。受限的 `assist` 子命令仅支持 POSIX 标准安装。

在仓库根目录运行下方命令。这个入口保留现有登录、shell 配置和模型设置。它会补齐缺失的 Codex、Claude Code、豆包、lark-cli、ai-coworker，并安装独立的 `ai-task` 命令。无需 DuckCoding 密钥或 CC Switch。

```bash
bash setup-linux.sh --workflow --install
```

```powershell
.\setup-windows.ps1 -Workflow -Install
```

准备 Python 3.8+、Node.js 22+ 和 npm，Windows 使用 PowerShell 7.2+。Codex 和 Claude 缺失时沿用核心部署的 npm latest，其余工具版本见 [optional_tools.py](optional_tools.py)。安装过程不会代为登录、启动远程服务或向飞书发送消息。首次使用请按[各工具说明](#可选工具与任务分工)分别授权。

- 安装前将 `--install` 换成 `--dry-run --json` 查看差异，安装后用 `--doctor --json` 检查本地命令。PowerShell 对应 `-DryRun -Json` 和 `-Doctor -Json`。缺失或需更新时 doctor 返回 1，冲突时返回 3。检查不读取账号、额度或服务状态。
- Linux 默认将 `ai-task` 放在 `~/.local/bin`，Windows 默认放在 `%APPDATA%\npm`（`ai-task.cmd` 和 `ai-task.py`）。可用 `NPM_CONFIG_PREFIX` 指定前缀。确保命令目录和飞书连接器目录在 PATH 中。重复安装仅补缺并更新未手改的任务入口。发生冲突先检查同名文件，卸载时只移除本次创建的文件。
- 运行 `ai-task --list` 查看分工。豆包登录后，用 `ai-task --check-models` 单独查询账号清单，核对 ID、名称和推理档位。出现 `CHECK` 时查看 `doubao model list`，按需显式指定其他模型。该检查不测试推理效果，也不验证剩余额度。

**为什么按任务分配**

| 方案 | 适合场景 | 取舍 |
| --- | --- | --- |
| 所有请求经 Codex 协调 | 需要项目上下文、修改代码并验收 | 简单文本可能多一次模型调用 |
| 本地按任务直接选择一个客户端（本仓库） | 高频日志、测试设计、代码复核 | 命令和目的地可预览，无常驻调度器。用户或 Codex 负责串联步骤 |
| 常驻多智能体编排 | 需要多人队列、长任务恢复、自动交接 | 需要另外管理凭据、进程、重试和费用 |

实际开发时用 Codex 在项目内改代码，用脚本或 CI 执行测试。把批准的日志或变更片段交给下方任务，按需用 Claude 做独立复核。飞书工具和 Felix AI 负责协作，需另行授权。此入口不会自动读取聊天、修改项目或发布结果。

### 安全检查

```bash
# 读取默认飞书配置的本地登录状态和授权范围
ai-task security-check

# 查询飞书授权元数据和连接器状态，另查当前仓库 Git 索引
ai-task security-check --online --repo . --json

# 同一检查可在部署后或运行环境自检时执行
bash setup-linux.sh --workflow --install --security-check
bash setup-linux.sh --workflow --doctor --online --json
bash setup-linux.sh --doctor --security-check --json
```

```powershell
.\setup-windows.ps1 -Workflow -Install -SecurityCheck
.\setup-windows.ps1 -Workflow -Doctor -Online -Json
```

| 模式 | 范围 |
| --- | --- |
| 默认工作流安装、工作流及核心 doctor | 仅检查当前代码的默认模型路由和传入默认模型的环境变量名。授权和服务状态标为未知。dry-run 和单工具安装不运行安全检查 |
| `ai-task security-check` 或部署参数 `--security-check` | 额外在临时目录运行 `lark-cli auth status --json`，检查默认配置的用户令牌及权限。工作区绑定、其他配置和模型客户端自行保存的凭据不在范围内 |
| `--online` | 额外核实飞书登录、读取本应用权限元数据、运行 `ai-coworker status`。连接器可能查询版本。不会登录、扩权、启动服务、读取文档、发送消息或请求模型推理 |

用户允许 `docx:document:readonly`、`auth:user.id:read`、`offline_access`。Bot 仅允许 `docx:document:readonly`。额外权限、运行中的连接器或已注册服务会报 FAIL。未登录、缺少证据、查询超时、输出无法识别或清单接口拒绝访问均不能证明只读。出现 `99991672` 时查飞书开发者后台的应用身份权限，无需恢复管理权限。

可选 `--bot-scopes FILE` 读取本地核对文件，格式为 `{"app_id":"cli_替换为完整应用ID","scopes":{"tenant":["docx:document:readonly"]}}`。请按控制台实况填写全部应用身份权限并保存在仓库外。快照要与默认 App ID 匹配，单独列为 `bot_snapshot`，不能代替实时核验。

可选 `--repo DIR` 只扫描指定 Git 索引里常见私钥和令牌特征。该检查不显示匹配内容或路径，不覆盖未暂存、未跟踪文件、历史、二进制文件及所有凭据格式。环境检查也不验证第三方工具的运行时行为。

`--doctor --json` 中 `status` 表示部署就绪度，`security.status` 单独标记 `pass`、`incomplete` 或 `fail`。明确风险退出 1，证据不全默认退出 0，加 `--strict`（PowerShell 用 `-Strict`）也退出 1。参数错误退出 2，doctor 的文件冲突仍退出 3。安装后的检查失败不会回滚已装工具。新版 shell 模板支持 `ai-status --security-check --online`，工作流安装保留已有 shell 配置，旧终端直接用 `ai-task security-check`。

### 豆包 CLI

**已有 Codex 或 Claude 时，推荐只加装豆包。** 在本仓库根目录执行对应命令，不改写 shell 配置、Codex 或 Claude 设置。预览时将 `--install` 换为 `--dry-run`，PowerShell 使用 `-DryRun`。

```bash
bash setup-linux.sh --tools doubao --install
bash setup-linux.sh --tools doubao --doctor --json
```

```powershell
.\setup-windows.ps1 -Tools doubao -Install
.\setup-windows.ps1 -Tools doubao -Doctor -Json
```

**新机器一次部署三款 CLI** 可直接用 `bash setup-linux.sh --with-doubao` 或 `.\setup-windows.ps1 -WithDoubao`，会同时执行下文的 Codex、Claude 常规配置。远程安装入口发布后也可传入相同开关。未指定时仍只要求 Codex 和 Claude。本地检查和预览也可加该开关，将豆包纳入必检项。不能同时选择独立工具、跳过安装或单独迁移快捷命令。

单独加装需要 Node.js 18+ 和 npm，组合部署需要 Node.js 22+。已在 PATH 中的豆包会跳过安装，新装后自动检查 `doubao --version`。[固定版本的官方 npm 包](optional_tools.py) 通过安装脚本下载运行时。Linux 请将 `~/.local/bin` 加入 PATH，也可指定 `NPM_CONFIG_PREFIX`。Windows 沿用 npm 全局目录。卸载时使用相同前缀执行 `npm uninstall -g @bytedance/doubao-cli`，Linux 默认需加 `--prefix "$HOME/.local"`。

doctor 仅检查命令是否可见。安装不会自动登录或启用服务。有对应订阅时，手动执行 `doubao login` 扫码，再用 `doubao auth status` 检查。执行 `doubao` 进入交互模式。也可在 Bash 中通过标准输入提交单次任务，例如整理一条模拟测试结果。

```bash
printf '%s\n' '整理这条测试结果，区分通过与跳过。3 passed, 1 skipped.' | doubao --effort low --permission-mode ask_always -p -
```

参考[官方快速入门](https://www.doubao.com/work/docs/zh-cn/articles/218099810377-cli-quick-start)。仅提交获准使用的资料，退出账号用 `doubao logout`。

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

### 可选工具与任务分工

以下命令在本仓库根目录运行。已有 Codex、Claude、CC Switch 或自定义密钥的机器可以只走这条路径。它不重新部署核心 CLI，不写 shell 配置，不登录，不创建云端应用或启动服务。先选需要的工具，只有需要从飞书下发本机任务时再加连接器。

```bash
bash setup-linux.sh --tools doubao,lark-cli,ai-coworker --dry-run
bash setup-linux.sh --tools doubao,lark-cli --install
bash setup-linux.sh --tools doubao,lark-cli --doctor --json
# 可选，安装飞书本地连接器
bash setup-linux.sh --tools ai-coworker --install
```

```powershell
.\setup-windows.ps1 -Tools 'doubao,lark-cli,ai-coworker' -DryRun
.\setup-windows.ps1 -Tools 'doubao,lark-cli' -Install
.\setup-windows.ps1 -Tools 'doubao,lark-cli' -Doctor -Json
.\setup-windows.ps1 -Tools 'ai-coworker' -Install
```

- 对外部客户端只安装 PATH 缺少的命令，跳过已有版本。安装后调用新程序的 `--version`。默认 `ai-status` 检查 PATH，doctor 另核对 `ai-task` 的受管文件内容，未检查授权、服务和额度。指定工具的 doctor 缺失返回 1，文件冲突或平台不支持返回 3。核心 doctor 不因可选项缺失而失败。
- [豆包 CLI](https://www.doubao.com/work/docs/zh-cn/articles/218099810377-cli-quick-start) 和 [飞书 CLI](https://github.com/larksuite/cli) 使用固定版本的官方 npm 包，需 Node.js 18+ 和 npm。Linux 默认前缀为 `~/.local`，Windows 沿用 npm 前缀，支持显式设置 `NPM_CONFIG_PREFIX`。确认对应命令目录在 PATH 中。两包均有安装脚本，若策略阻止原生程序安装，请核实后按包放行。
- [ai-coworker](https://www.feishu.cn/hc/zh-CN/articles/978032982043) 使用固定版本的官方二进制，按平台校验 SHA-256。支持 Linux x64/arm64 和 Windows x64。手动将 `~/.local/bin` 或 `%LOCALAPPDATA%\Programs\ai-coworker-cli` 加入 PATH。版本及校验值见 [optional_tools.py](optional_tools.py)。已有文件不覆盖，某一步失败后已安装的程序会保留。
- 单独授权。豆包需要相应订阅，用 `doubao login` 扫码，运行 `doubao auth status`。飞书用 `lark-cli config init` 选择获批应用，再按需申请权限，例如 `lark-cli auth login --scope docx:document:readonly`，用 `lark-cli auth status` 检查。不要省略权限范围，当前版本默认申请全部已知业务域。
- 仅在允许远程调度时手动执行 `ai-coworker auth login`，可能打开浏览器并启动服务。Windows 按提示执行 `ai-coworker install`。用 `ai-coworker status` 核对，再在 Felix AI 私聊选择本地 Codex。仅连接本地智能体即可，无需同时授予通用设备访问权限。Linux 需要可用的 systemd 用户会话。暂停用 `ai-coworker stop`。
- 退出或移除时按需执行 `doubao logout`、`lark-cli auth logout`、`ai-coworker auth logout`。仅移除本次新装的工具，npm 使用相同前缀执行 `npm uninstall -g @bytedance/doubao-cli @larksuite/cli`，Linux 默认需加 `--prefix "$HOME/.local"`。连接器用 `ai-coworker uninstall`，服务卸载可能保留凭据和日志。

#### 按任务选择一个执行者

[ai_task.py](ai_task.py) 只处理文本。`vision` 分析视觉实验文字记录，`implement` 输出补丁草案。原图、二进制文件、直接改仓库和执行测试请交给对应原生工具。下表是可调整的初始分工，未做全模型性能或费用排名。

| 任务 | 推荐客户端和模型 | 推理强度 |
| --- | --- | --- |
| `quick` / `logs` / `script` | Doubao · DeepSeek V4.1 Flash | low / low / high |
| `notes` | Doubao · 豆包 2.2 Turbo | low |
| `docs` | Doubao · Kimi K3.1 Pro 高速 | low |
| `cases` / `review` / `compare` | Doubao · Kimi K3.1 Pro | high |
| `algorithm` / `transform` | Doubao · DeepSeek V4 Pro | high |
| `kinematics` | Doubao · Kimi K3.1 Pro | high |
| `filter` | 本地 Python，显式外部辅助用 Kimi K3.1 Pro | — / high |
| `vision` | Doubao · Qwen 4 Max | high |
| `spec` / `implement` | Codex | — |
| `audit` | Claude Code | — |

```bash
ai-task logs
ai-task logs --recommended --run < approved.txt
ai-task review --provider doubao --run < approved.txt
ai-task cases --provider doubao --run < approved.txt
```

PowerShell 7 可用 `Get-Content -Raw -Encoding utf8 approved.txt | ai-task logs --recommended --run`。也可在仓库内把 `ai-task` 换成 `python3 ai_task.py`。预览不读输入，不启动客户端。实际执行需要 `--run` 加 `--recommended`（接受推荐）或 `--provider`（指定客户端）。豆包的 `--model`、`--effort` 只对本次生效。指定 `--provider deepseek` 或 `--provider kimi` 将改走下方独立 API，可能单独计费。

`audit` 需要单独明确指定客户端，不能用 `--recommended` 启动 Claude。每次最多发送 64 KiB 经批准的 UTF-8 输入。临时目录无法隔离用户配置、技能与历史。禁止发送公司资料和凭据。

#### 技能共用的受限辅助

简单问题优先在当前会话解决。仅在已授权且有独立价值时使用 `assist quick`。边界用例选 `cases`，审查选 `review`，数学反例选 `algorithm`。`ai-task assist --list` 离线列出可用路由。预览会完整验证本地参数，发送前重新核对，跨路由重复问题直接复用尝试记录。

DevEnv 接管的命令由其 `bootstrap` 统一更新。直接安装会在写入前停止。并行开发请为每个写入任务使用独立 Git 工作区，在临时 HOME 内安装并运行测试，保留全局版本。

使用 `~/.local/bin/ai-task assist`，任务目录由首位使用者创建并在交接时沿用。下例只做本地计算与预览，第二条任务命令需要同目录下的 `doubao`。

```bash
SESSION=$(mktemp -d /tmp/ai-assist.XXXXXXXX)
ai-task assist filter --contract examples/validation/filter.json --session "$SESSION"
printf '%s' 'Which boundary cases distinguish eviction from rejection in a two-item queue?' |
  ai-task assist cases --data synthetic --session "$SESSION"
```

只有用户明确授权豆包和输入类别后，才可在相同预览命令上追加 `--send-doubao "$FINGERPRINT"`。摘要取自预览，绑定会话、题面、客户端、路由和校验参数。仅接受独立编写的公开或合成文本，最多 4096 字节。敏感特征检查无法判定商业机密。不得发送内部资料。默认不联网预览，禁用客户端切换。

同一私有目录按问题摘要跨路由去重，尝试前创建空标记。超时、无效回答和失败都不重发，受限模式失败返回 2。滤波默认本地计算，`already_computed` 时复用原结果。需要外部意见时先完成同参数本地计算，另获授权后再用 `--remote`。`already_attempted` 只表明已尝试。草稿一律本地复核。任务结束仅清理本次生成的空标记和空目录。

#### 机器人算法与本地校验

运动学默认选择 Kimi，坐标变换默认选择 DeepSeek。滤波先在本地计算。单次预算为 `quick`、`logs` 和 `notes` 60 秒，`kinematics` 240 秒，`algorithm` 和 `filter` 180 秒，其他 120 秒。可在首次尝试前用 `--timeout 1..300` 调整。超时返回 124，不自动重试或切换模型。

在仓库根目录运行以下命令可离线计算、查看统计和检查已有答案。

```bash
ai-task filter --contract examples/validation/filter.json
ai-task stats --json
ai-task validate --contract examples/validation/filter.json < examples/validation/filter-answer.json
```

`kinematics`、`transform`、`filter` 的计划与执行必须带匹配的 [本地校验文件](examples/validation/README.md)。其他豆包任务可选 `numeric`。启用校验时固定路由，仅发送独立编写且获准的题面，校验文件留在本机。结构、数值或逻辑检查失败时只输出错误摘要并返回 1。校验通过的草稿仍需复核。跨流程去重由 `ai-task assist` 的共享会话负责，独立运行两次 `--run` 会发起两次请求。

`filter --contract FILE` 直接进行本地一维滤波，无需登录。字段名 `fields` 与 `answer.v` 一一对应。外部辅助计划可用 `filter --plan --contract FILE` 查看。外部执行要求明确指定 `--provider doubao --run`，不能通过 `--recommended` 启动滤波请求。受限入口会检查同参数本地计算凭据。只有获准的独立合成题或公开题才可发送。

校验失败时，`errors` 和 `error_count` 表示错误类别及类别数，`failed_indices` 是从零开始的数值下标，`failed_fields` 使用本地生成的字段名。例如第 3 步 NIS 可对应下标 9、名称 `NIS3`。长度错误请先核对 `expected_count` 和 `received_count`。不输出模型原文、实测值或参考值。

#### 本地匿名统计

`ai-task stats` 默认输出 JSON。按任务和模型汇总到用户目录 `~/.local/state/ai-task/performance.sqlite3`，不联网，不保存题面、回答、数值、路径、账号、时间戳、会话标识、输入摘要或自定义模型名。设置 `AI_TASK_STATS=0` 停止新增记录，`ai-task stats --reset` 清空本机累计计数。统计不可用时计算和调用仍可继续，计数可能缺失。

- `calls` 统计实际客户端执行，含失败和超时。普通预览和 `validate` 不计入。平均耗时 `mean_ms` 含客户端等待及输出校验，`local_mean_ms` 单独表示本地计算。
- `timeout_rate` 为超时次数除以调用次数。`validation_pass_rate` 只看获得可校验输出的任务，分母为 `checked + invalid`。
- `dedup_rate` 为 `dedup / (calls + dedup)`。每次被阻止的模型交接按请求方任务计入 `handoff`。本地滤波计算 `local` 和复用 `local_reuse` 分开统计。空分母显示 `null`。

#### 订阅、模型和密钥

建议先用各客户端原生登录。无需让 DevEnv 自动安装 [CC Switch](https://github.com/farion1231/cc-switch)，保留 `cc` 作为编译器命令。如果已有 CC Switch，请为同一配置文件只选一个管理工具。可选安装路径不会触碰现有 provider 配置。普通核心安装会迁移 Claude 凭据及改写配置，已有第三方路由时应跳过，Linux 也可使用 `--preserve-settings`。

- 单次任务使用原生 `doubao` 登录、`codex` 的 ChatGPT 登录，或 `claude` 的本地用户登录与设置。原有 `codexduck` 等快捷命令仍在当前 shell 使用，任务脚本不读取 shell 函数或继承 DuckCoding 密钥。
- [DeepSeek](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code/) 和 [Kimi Code](https://www.kimi.com/code/docs/en/third-party-tools/claude-code.html) 通过 Claude Code 客户端走各自的兼容接口。由凭据管理器为单次调用注入 `DEEPSEEK_API_KEY` 或 `KIMI_CODE_API_KEY`，按需用 `DEEPSEEK_MODEL` 或 `KIMI_MODEL` 覆盖模型名。两者使用独立的临时 Claude 配置，缺少对应密钥直接退出。Kimi Code 需要对应权益。请勿将密钥写进仓库或命令参数。
- 不自动轮询所有模型。程序返回的日志、测试结果和代码差异才是验收依据。合并、发布、改共享文档和发送消息应单独授权。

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
ai_task.py                            手动任务、受限辅助、校验、统计和安全检查
workflow.py / optional_tools.py       受管命令和可选客户端安装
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

<a id="组件检查"></a>

### 组件检查

运行 `bash setup-linux.sh --doctor --json` 或 `python3 provider-switch/scripts/setup.py --platform linux --no-shell --doctor --json` 分别检查核心 CLI 和桌面组件。退出码 0 表示就绪，1 表示待部署，3 表示冲突。使用 `--dry-run` 预览。单独管理可选工具时使用 `--tools` 和 `--install`。

## 7. 致谢与许可

Codex 和 Claude Code 由各自的项目发布，本仓库提供部署脚本、启动配置和 Codex provider 切换工具。接口参考见 [Codex 认证](https://learn.chatgpt.com/docs/auth)、[Codex 配置](https://learn.chatgpt.com/docs/config-file/config-reference)、[Claude Code 安装](https://code.claude.com/docs/en/setup)和 [Claude Code 环境变量](https://code.claude.com/docs/en/env-vars)。

本仓库采用 [MIT License](LICENSE)。

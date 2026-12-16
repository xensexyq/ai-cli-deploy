<div align="center">

# ai-cli-deploy

**Deploy the Codex and Claude Code on Linux, WSL and Windows. Add [Doubao CLI](#doubao-cli) independently or during setup.**

[简体中文](README.md) · English

[One-step workflow](#one-step-workflow-deployment) · [Installation](#3-installation) · [Quick start](#4-quick-start) · [Migrate legacy shortcuts](#migrate-legacy-shortcuts) · [Backup and recovery](#backup-and-recovery)

</div>

## 1. Features

See [optional tools and task routing](#optional-tools-and-task-routing) to add Doubao CLI, Lark CLI or ai-coworker independently.

- Install the Codex and Claude Code CLIs in one step and select ChatGPT subscription or DuckCoding by command.
- Install the Codex Desktop switcher separately. New tasks use the selected provider, while both providers share one local `CODEX_HOME` (default `~/.codex`) for projects, local task history, worktrees, and memories.
- Install the [`codex-provider-switch` Skill](provider-switch/SKILL.md) on its own or set up the desktop shortcuts as part of Skill installation.

## 2. Commands and configuration

| Command | Purpose | Installed by |
| --- | --- | --- |
| `codex` / `codexgpt` | Start Codex CLI with a ChatGPT subscription | CLI deployment |
| `codexduck` | Start Codex CLI with the DuckCoding API | CLI deployment |
| `claude` | Start Claude Code with DuckCoding's Claude endpoint | CLI deployment |
| `doubao` | Use your own Doubao login for interactive or one-shot tasks | Optional CLI |
| `ai-status` | Check locally for credentials, the Codex model, and the Claude endpoint while keeping credential values hidden | CLI deployment |
| `codexdesktopgpt` / `codexdesktopduck` | Switch the default Codex Desktop provider and restart the app | Optional desktop switcher |
| `codexgptcli` / `codexduckcli` | Update the default provider, then start the native Codex CLI | Optional desktop switcher (Linux) |
| `codexduckkey` | Save the desktop DuckCoding credential | Optional desktop switcher (Windows) |

The `codexgpt` and `codexduck` CLI launchers select a provider through CLI arguments and clear `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `CODEX_API_KEY` for the child process. `codexgpt` requires ChatGPT login. `codexduck` uses the Responses API and `DUCKCODING_API_KEY`. The CLI defaults are `gpt-6.1-sol` and `high` reasoning effort. Deployment merges those two fields into the active `CODEX_HOME` configuration, which defaults to `~/.codex`.

The desktop switcher merges the selected provider and shared memory settings into the same `config.toml`. `codexgptcli` and `codexduckcli` use the same merge and start the native CLI while the desktop app keeps running.

## 3. Installation

CLI deployment supports Bash on Linux and WSL, and PowerShell on native Windows. The dual-provider setup requires ChatGPT login and DuckCoding API access. See [Backup and recovery](#backup-and-recovery) for configuration and backup locations. To inspect the source first, clone the repository and use the [local setup commands](#from-a-local-checkout).

```bash
git clone https://github.com/xensexyq/ai-cli-deploy.git
cd ai-cli-deploy
```

### One-step workflow deployment

For local validation, security checks or skill assistance alone, run `bash setup-linux.sh --tools ai-task --install`. Replace `--install` with `--doctor --json` to check the installed version. Existing clients are untouched. On Windows use `.\setup-windows.ps1 -Tools ai-task -Install`. Restricted `assist` requires the standard POSIX installation.

From a checkout, run one of the following commands. This installs missing Codex, Claude Code, Doubao, lark-cli and ai-coworker clients plus the standalone `ai-task` command. It preserves shell profiles, provider settings and existing logins. No DuckCoding key or CC Switch is required.

```bash
bash setup-linux.sh --workflow --install
```

```powershell
.\setup-windows.ps1 -Workflow -Install
```

Use Python 3.8+, Node.js 22+, npm and, on Windows, PowerShell 7.2+. Missing Codex and Claude clients follow the core npm latest policy. See [optional_tools.py](optional_tools.py) for other versions. No sign-in, remote service activation or messaging is automated. Follow the [account instructions](#optional-tools-and-task-routing) separately.

- Replace `--install` with `--dry-run --json` for a plan or `--doctor --json` for a local readiness check. Use `-DryRun -Json` or `-Doctor -Json` in PowerShell. Doctor returns 1 for missing or stale entries and 3 for conflicts. It does not check accounts, quotas or services.
- The launcher defaults to `~/.local/bin/ai-task` on Linux and `%APPDATA%\npm` on Windows (`ai-task.cmd` and `ai-task.py`). Override the prefix with `NPM_CONFIG_PREFIX`. Include the command and connector directories in PATH. Reruns refresh unmodified managed copies and skip installed clients. Resolve name conflicts manually. Only remove files created by this setup when uninstalling.
- Run `ai-task --list` offline. After Doubao login, `ai-task --check-models` queries model IDs, names and effort support for this account. For `CHECK` entries inspect `doubao model list` and override explicitly. This does not measure performance or remaining quota.

**Choosing a workflow**

| Design | Best fit | Trade-off |
| --- | --- | --- |
| Route everything through Codex | Repository context, edits and verification | Small tasks may require an additional model call |
| Dispatch directly by task (this repository) | Logs, test design and reviews | Preview one destination without a daemon. Users or Codex coordinate follow-up work |
| Persistent multi-agent orchestrator | Shared queues, resumption and handoffs | Requires credential, process, retry and cost management |

Use Codex in the project for edits and scripts or CI for real tests. Hand approved excerpts to a single client and request independent Claude review when needed. Feishu tools and Felix AI require separate authorization. Deployment does not read chat history, edit projects or publish results.

### Security check

```bash
ai-task security-check
ai-task security-check --online --repo . --json
bash setup-linux.sh --workflow --install --security-check
bash setup-linux.sh --workflow --doctor --online --json
bash setup-linux.sh --doctor --security-check --json
```

```powershell
.\setup-windows.ps1 -Workflow -Install -SecurityCheck
.\setup-windows.ps1 -Workflow -Doctor -Online -Json
```

| Mode | Evidence |
| --- | --- |
| Default workflow install, workflow and core doctor | Local default route policy and environment variable names passed to default models. Account and connector checks stay unknown. Dry runs and standalone tools skip the audit |
| `ai-task security-check` or setup with `--security-check` | Also runs `lark-cli auth status --json` from a temporary directory for the default profile. Excludes workspace bindings, other profiles and credentials stored by model clients |
| `--online` | Also verifies login, queries this Feishu app's scopes and runs `ai-coworker status`, which may check for updates. No login flow, permission changes, service activation, document reads, messaging or inference |

The user allowlist contains `docx:document:readonly`, `auth:user.id:read` and `offline_access`. The Bot allowlist contains only `docx:document:readonly`. Extra scopes and active or installed connector services fail. Missing evidence, timeouts, unknown formats and access denials stay unknown. On `99991672`, inspect tenant scopes in the developer console without granting management permissions.

Optionally pass `--bot-scopes FILE` with a local snapshot such as `{"app_id":"cli_replace","scopes":{"tenant":["docx:document:readonly"]}}`. Enter the full app ID and all actual tenant scopes outside the repository. The ID must match. Snapshot findings never replace live evidence. Use `--repo DIR` to check common credential patterns in the Git index only. No paths or matching text are printed. Unstaged, untracked, historical and binary contents are excluded. No check guarantees absence of secrets or verifies external client behavior.

Doctor separates installation `status` from `security.status` (`pass`, `incomplete`, `fail`). Findings exit 1. Incomplete evidence exits 0 by default or 1 with `--strict` (PowerShell `-Strict`). Invalid arguments exit 2. Doctor conflicts still exit 3. A failed post-install check does not roll back installation. New shell templates support `ai-status --security-check --online`. Workflow setup preserves existing profiles, so use `ai-task security-check` directly with older profiles.

### Doubao CLI

Already using Codex or Claude? Run these commands from this checkout to install **only Doubao**. This leaves your shell profile, Codex and Claude settings unchanged. Omit `--install` in favor of `--dry-run` to preview.

```bash
bash setup-linux.sh --tools doubao --install
bash setup-linux.sh --tools doubao --doctor --json
```

```powershell
.\setup-windows.ps1 -Tools doubao -Install
.\setup-windows.ps1 -Tools doubao -Doctor -Json
```

On a fresh workstation use **one combined setup** instead. Run `bash setup-linux.sh --with-doubao` or `.\setup-windows.ps1 -WithDoubao`. This also performs the normal Codex and Claude configuration below. The same switches work with the remote installers once published. Without this option, core setup and doctor still require only Codex and Claude. Add the switch to a local doctor or dry run to include Doubao. Do not combine it with standalone tools, skipped installs or shortcut migration.

The standalone installer needs Node.js 18+ and npm. Combined setup needs Node.js 22+. Installation skips commands already on PATH and verifies new installations with `doubao --version`. The [pinned package](optional_tools.py) uses an npm postinstall script to fetch its runtime. On Linux include `~/.local/bin` in PATH or specify `NPM_CONFIG_PREFIX`. Windows uses the npm global directory. To uninstall, use `npm uninstall -g @bytedance/doubao-cli` with the same prefix (add `--prefix "$HOME/.local"` on default Linux).

Doctor checks PATH only. No account or service is activated. With an eligible subscription, run `doubao login` to scan the QR code, then `doubao auth status`. Start a session with `doubao`, or send an approved sample from stdin in Bash:

```bash
printf '%s\n' 'Summarize these results: 3 passed, 1 skipped.' | doubao --effort low --permission-mode ask_always -p -
```

See the [official quick start](https://www.doubao.com/work/docs/zh-cn/articles/218099810377-cli-quick-start). Send only approved information. Use `doubao logout` to sign out.

### Linux / WSL CLI

Run as your regular user. If Node.js 22+ is missing, the installer uses nvm to install Node.js LTS. If Python 3 is missing, it tries the system package manager, which may ask for your sudo password.

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/xensexyq/ai-cli-deploy/main/install.sh)
source ~/.bashrc
ai-status
```

### Windows CLI

Start the remote installer in Windows PowerShell 5.1 or PowerShell 7. The installer uses winget to install any missing PowerShell 7, Node.js LTS, Python 3, and Git. After setup, open PowerShell 7 (`pwsh`) to use the shortcuts.

```powershell
irm https://raw.githubusercontent.com/xensexyq/ai-cli-deploy/main/install.ps1 | iex
```

### What deployment does

1. Installs or updates `@openai/codex` and `@anthropic-ai/claude-code` globally through npm.
2. Prompts for the DuckCoding Codex and Claude credentials with input hidden. They may be the same. Leave an entry blank to keep its current value or fill it in later.
3. Writes credentials and shortcuts to the current user's `~/.bashrc` or PowerShell 7 `$PROFILE` in the block marked `# >>> AI CLI >>>` and `# <<< AI CLI <<<`.
4. Removes duplicate authentication fields from `~/.claude/settings.json` and preserves settings such as themes, permissions, and plugins. Claude Code reads `ANTHROPIC_AUTH_TOKEN` and `ANTHROPIC_BASE_URL` from the shell environment. The generated profile clears the conflicting `ANTHROPIC_API_KEY`.

### Optional tools and task routing

Run these commands from the checkout. This path leaves the core CLIs, profiles, credentials and existing provider settings alone. It never initiates login or registers a service. Add the connector only for remote task dispatch from Feishu.

```bash
bash setup-linux.sh --tools doubao,lark-cli,ai-coworker --dry-run
bash setup-linux.sh --tools doubao,lark-cli --install
bash setup-linux.sh --tools doubao,lark-cli --doctor --json
bash setup-linux.sh --tools ai-coworker --install
```

```powershell
.\setup-windows.ps1 -Tools 'doubao,lark-cli,ai-coworker' -DryRun
.\setup-windows.ps1 -Tools 'doubao,lark-cli' -Install
.\setup-windows.ps1 -Tools 'doubao,lark-cli' -Doctor -Json
.\setup-windows.ps1 -Tools 'ai-coworker' -Install
```

- Client installation skips existing commands and runs `--version` on new ones. The refreshed `ai-status` checks PATH. Doctor also checks managed `ai-task` contents. They do not verify credentials, service health or quotas. The selected tool doctor exits 1 for missing commands and 3 for conflicts or unsupported targets. Missing optional tools do not fail the core doctor.
- [Doubao](https://www.doubao.com/work/docs/zh-cn/articles/218099810377-cli-quick-start) and [Lark CLI](https://github.com/larksuite/cli) use pinned npm packages with install scripts. Use Node.js 18+ and npm. Linux defaults to the `~/.local` prefix, Windows to the npm prefix. Set `NPM_CONFIG_PREFIX` to override. Include the command directory in PATH. If your policy blocks install scripts, review the packages individually before allowing them.
- [ai-coworker](https://www.feishu.cn/hc/zh-CN/articles/978032982043) installs a SHA-256 verified binary on Linux x64/arm64 and Windows x64. Add `~/.local/bin` or `%LOCALAPPDATA%\Programs\ai-coworker-cli` to PATH. See [optional_tools.py](optional_tools.py) for versions and checksums. Existing files are preserved. Earlier successful installs remain if a later step fails.
- For a subscribed Doubao account use `doubao login` and `doubao auth status`. For Feishu run `lark-cli config init` with an approved app, select minimal scopes such as `lark-cli auth login --scope docx:document:readonly`, then check `lark-cli auth status`. Omitting scopes requests all known domains in this release.
- Only for authorized remote dispatch, use `ai-coworker auth login`. It may open a browser and start a service. On Windows follow the prompts for `ai-coworker install`. Check `ai-coworker status` and select the local Codex agent in your private assistant chat. General device access is separate. Linux needs a working systemd user session. Pause with `ai-coworker stop`.
- To disconnect, use the applicable commands `doubao logout`, `lark-cli auth logout` and `ai-coworker auth logout`. Remove only newly installed tools. Use `npm uninstall -g @bytedance/doubao-cli @larksuite/cli` with the same prefix (add `--prefix "$HOME/.local"` on default Linux). Use `ai-coworker uninstall` for the connector. Credentials and logs may remain.

#### Select one client for a text task

[ai_task.py](ai_task.py) accepts text only. Use `vision` for written observations and `implement` for patch drafts. Use native tools for images, binaries, edits and test execution. These are starting choices without cross-model performance or cost rankings.

| Task | Recommended client and model | Effort |
| --- | --- | --- |
| `quick` / `logs` / `script` | Doubao · DeepSeek V4.1 Flash | low / low / high |
| `notes` | Doubao · 豆包 2.2 Turbo | low |
| `docs` | Doubao · Kimi K3.1 Pro 高速 | low |
| `cases` / `review` / `compare` | Doubao · Kimi K3.1 Pro | high |
| `algorithm` / `transform` | Doubao · DeepSeek V4 Pro | high |
| `kinematics` | Doubao · Kimi K3.1 Pro | high |
| `filter` | Local Python, explicit external assistance via Kimi K3.1 Pro | — / high |
| `vision` | Doubao · Qwen 4 Max | high |
| `spec` / `implement` | Codex | — |
| `audit` | Claude Code | — |

```bash
ai-task logs
ai-task logs --recommended --run < approved.txt
ai-task review --provider doubao --run < approved.txt
ai-task cases --provider doubao --run < approved.txt
```

In PowerShell 7 use `Get-Content -Raw -Encoding utf8 approved.txt | ai-task logs --recommended --run`. From a checkout, substitute `python3 ai_task.py` for `ai-task`. Preview reads no input and starts no client. Execution requires `--run` and either `--recommended` or `--provider`. Doubao overrides `--model` and `--effort` last one invocation. Explicit `--provider deepseek` and `--provider kimi` use the separate API routes below and may incur separate charges.

`audit` requires an explicit client selection. `--recommended` cannot start Claude. Send up to 64 KiB of approved UTF-8 stdin. Temporary directories do not isolate settings, skills or history. Exclude company material and credentials.

#### Restricted assistance for skills

Answer routine questions locally. Reserve `assist quick` for explicitly authorized questions where an independent answer helps. Use `cases`, `review` or `algorithm` for coverage, review or mathematical counterexamples. `ai-task assist --list` lists supported routes offline. Preview validates the full contract. Dispatch rechecks it. Duplicate questions reuse the same attempt across routes.

For commands managed by DevEnv use its `bootstrap`. Direct installation stops before writing. Use a separate Git worktree for each concurrent writer and a temporary HOME for installation tests.

Use `~/.local/bin/ai-task assist`. Share one private directory across owners of the same task. These commands compute locally and preview offline. The preview requires `doubao` alongside the command.

```bash
SESSION=$(mktemp -d /tmp/ai-assist.XXXXXXXX)
ai-task assist filter --contract examples/validation/filter.json --session "$SESSION"
printf '%s' 'Which boundary cases distinguish eviction from rejection in a two-item queue?' |
  ai-task assist cases --data synthetic --session "$SESSION"
```

Only after explicit approval for Doubao and the input class, append `--send-doubao "$FINGERPRINT"` to the identical preview command. The fingerprint binds the session, question, client, route and validation inputs. Submit only independently written public or synthetic text up to 4096 bytes. The heuristic cannot identify all confidential information. Never send private material. Client switching is disabled.

An empty marker reserves a question across routes before dispatch. Timeout, invalid output and failure consume the attempt. Restricted failures exit 2. Filters compute locally by default. Reuse the original result on `already_computed`. Use `--remote` only after the same local calculation and separate approval. `already_attempted` indicates an attempt only. Review all drafts locally. Remove only the generated empty markers and empty directory at task end.

#### Robotics and local checks

Kinematics defaults to Kimi and transforms to DeepSeek. Compute filters locally first. A single attempt gets 60 seconds for `quick`, `logs` and `notes`, 240 for `kinematics`, 180 for `algorithm` and `filter`, and 120 otherwise. Override with `--timeout 1..300` before dispatch. Timeout exits 124 without retry or fallback.

Compute locally, inspect statistics and validate an existing answer offline from the checkout.

```bash
ai-task filter --contract examples/validation/filter.json
ai-task stats --json
ai-task validate --contract examples/validation/filter.json < examples/validation/filter-answer.json
```

Plans and runs for `kinematics`, `transform` and `filter` require matching [local contracts](examples/validation/README.md). Other Doubao tasks optionally accept `numeric`. Checked routes are pinned. Compose approved standalone questions independently. Contracts stay local. Failed structure, value or decision checks return a diagnostic summary and exit 1. Review checked drafts independently. Deduplication uses the shared `ai-task assist` session. Two direct `--run` invocations issue two requests.

`filter --contract FILE` computes the scalar filter locally without login. Match `fields` to `answer.v`. Inspect the optional external plan with `filter --plan --contract FILE`. Remote filter runs require explicit `--provider doubao --run`. Restricted assistance checks the receipt for local computation on the same inputs. Only send independently composed, authorized public or synthetic questions.

Failures report error categories and their count, zero-based `failed_indices`, locally generated `failed_fields` such as `NIS3`, and `expected_count` and `received_count`. The rejected answer and reference values stay out of diagnostics.

#### Anonymous local performance counters

`ai-task stats` prints JSON. Local aggregates by task and model use `~/.local/state/ai-task/performance.sqlite3`. No upload, prompts, answers, numerical inputs, paths, timestamps, account or session IDs, input hashes or custom model names. Set `AI_TASK_STATS=0` to disable writes. Use `ai-task stats --reset` to clear counters. Storage failures may lose counts but do not cause retries.

- `calls` includes failed and timed-out client attempts. Normal previews and standalone validation do not count. `mean_ms` includes client and validation time. `local_mean_ms` measures local computation separately.
- `timeout_rate` divides timeouts by calls. `validation_pass_rate` uses checked divided by checked plus invalid.
- `dedup_rate` is dedup divided by calls plus dedup. Blocked remote handoffs count under the requesting task and handoff category. Local work and local reuse count separately. Empty denominators yield null.

#### Subscriptions and keys

Prefer native sign-in. DevEnv does not need [CC Switch](https://github.com/farion1231/cc-switch) by default. Keep `cc` available for the compiler. Choose one owner for each configuration file. With existing custom routes or CC Switch, use optional tools alone or Bash `--preserve-settings` to avoid the core installer's Claude credential migration.

The task runner uses Doubao login, ChatGPT login for Codex or local user settings and login for Claude. It bypasses shell functions and drops exported DuckCoding credentials. Existing interactive shortcuts remain available. [DeepSeek](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code/) and [Kimi Code](https://www.kimi.com/code/docs/en/third-party-tools/claude-code.html) use Claude Code with separate temporary configuration and their own compatible endpoints. Inject only the selected `DEEPSEEK_API_KEY` or `KIMI_CODE_API_KEY` from your secret manager for one invocation. Optionally set `DEEPSEEK_MODEL` or `KIMI_MODEL`. Missing keys stop the request. Kimi Code requires the corresponding entitlement. Keep keys out of source control and command arguments.

Verify drafts against the original logs, test output and diffs. Obtain separate authorization for merges, releases, shared writes and message delivery.

### Optional desktop switcher

The desktop switcher supports Linux and native Windows and needs the Codex Desktop app and Python 3.11+. On Linux, the runtime uses the system `/usr/bin/python3`. Preview and apply setup from the repository checkout. Setup writes the shortcuts and configuration templates. The app restarts when you run a desktop switching command.

Run the following commands in Linux Bash.

```bash
python3 -B provider-switch/scripts/setup.py --dry-run
python3 -B provider-switch/scripts/setup.py
source ~/.bashrc
```

Run the following commands in Windows PowerShell 7.

```powershell
py -3 -B provider-switch/scripts/setup.py --shell-rc "$PROFILE" --dry-run
py -3 -B provider-switch/scripts/setup.py --shell-rc "$PROFILE"
. $PROFILE
```

Use `--model`, `--reasoning-effort`, and `--duck-base-url` to set the default model, reasoning effort, and DuckCoding endpoint for desktop switches. On Linux, orchestration scripts can use `--no-shell` to install the runtime files, leave the Bash startup file intact, and wire up their own commands. If the installer reports existing files from another version, review the listed paths before using `--replace` to back them up and replace them.

### Optional Codex Skill

Install the Skill from the checkout into `$CODEX_HOME/skills/codex-provider-switch`. On Windows, use `py -3` in place of `python3`.

```bash
python3 -B provider-switch/install.py --dry-run
python3 -B provider-switch/install.py
```

Start a new Codex task to invoke `$codex-provider-switch`. Add `--with-provider-switch` to set up the desktop switcher during Skill installation. On Windows, add `--provider-shell-rc "$PROFILE"` to target the current PowerShell profile.

## 4. Quick start

### Terminal CLI

```text
codex login        # ChatGPT subscription, follow the sign-in prompt in your browser
codex              # or codexgpt
codexduck          # DuckCoding API
claude             # Claude Code
```

Use `codex login --device-auth` when a browser is unavailable. The launchers pass arguments through to the CLI, for example `codexduck exec "Review the current changes"` and `claude -p "Reply only with OK"`.

### Codex Desktop

For first-time DuckCoding use on Linux, switch from a Bash shell with `DUCKCODING_API_KEY` set. The switcher can save it to `$CODEX_HOME/.env` (mode `0600`) for the desktop process. On Windows, run `codexduckkey` once in PowerShell to store the credential encrypted with current-user DPAPI. The configuration templates and repository use only the environment variable name.

```text
codexdesktopduck --dry-run
codexdesktopduck
codexdesktopgpt
```

The last two commands switch to DuckCoding and ChatGPT subscription, respectively. Finish any running tasks before switching. After the app restarts, create a new task to use the selected provider. Reopened tasks keep the provider they were created with.

## 5. Local setup and maintenance

### From a local checkout

```bash
bash setup-linux.sh
```

```powershell
.\setup-windows.ps1
```

Run the local Windows script in PowerShell 7. If the execution policy blocks the script, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that window and try again.

| Linux Bash | Windows PowerShell | Purpose |
| --- | --- | --- |
| `--skip-install` | `-SkipInstall` | Skip npm installation and reuse installed CLIs |
| `--non-interactive` | `-NonInteractive` | Skip prompts and reuse saved credentials or environment variables |
| `--codex-base-url URL` | `-CodexBaseUrl URL` | DuckCoding Codex endpoint, default `https://api.duckcoding.ai/v1` |
| `--claude-base-url URL` | `-ClaudeBaseUrl URL` | DuckCoding Claude endpoint, default `https://api.duckcoding.ai` |
| `--codex-model NAME` | `-CodexModel NAME` | `codexduck` model, default `gpt-6.1-sol` |

The remote installers accept the same options.

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/xensexyq/ai-cli-deploy/main/install.sh) --skip-install
```

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/xensexyq/ai-cli-deploy/main/install.ps1))) -SkipInstall
```

Rerunning deployment preserves saved credentials, model, and endpoints. Explicit arguments take precedence. Use the interactive prompt or local profile for credentials to keep plaintext secrets out of command history. Keep custom settings outside the managed block, which is regenerated during deployment.

### Migrate legacy shortcuts

If you installed the previous standalone provider switcher, normal CLI deployment backs up and migrates recognized legacy desktop shortcuts to `codexdesktopgpt` and `codexdesktopduck`. Use `codexgpt` and `codexduck` for terminal CLI launches. Review custom functions separately.

To migrate only the legacy desktop shortcuts in an existing Bash startup file, run these commands from the checkout.

```bash
bash setup-linux.sh --migrate-desktop-shortcuts --dry-run
bash setup-linux.sh --migrate-desktop-shortcuts
source ~/.bashrc
```

### Change a credential or model

Edit the AI CLI block in `~/.bashrc` or `$PROFILE`. The relevant variables are `DUCKCODING_API_KEY` for Codex, `ANTHROPIC_AUTH_TOKEN` for Claude Code, `ANTHROPIC_BASE_URL` for the Claude endpoint, and `DUCKCODING_CODEX_MODEL` for the `codexduck` model. Reload with `source ~/.bashrc` on Linux or `. $PROFILE` on Windows. For a one-off model change, use `codexduck --model MODEL`.

### Backup and recovery

- CLI deployment backs up existing files as `filename.bak.timestamp` in the original directory (mode `0600` on Linux) and rolls back configuration writes if one fails. It migrates credentials from the old `duckcoding-env.sh` in the active `CODEX_HOME` into the AI CLI block and leaves a credential-free note at the old path.
- Desktop switcher setup keeps its backups under `$CODEX_HOME/provider-switch-backups/`. Existing Skills replaced by the installer are backed up under `$CODEX_HOME/skill-backups/`.
- To restore a backup, copy it to its original path and reopen the terminal. To remove the terminal shortcuts, delete the entire block from `# >>> AI CLI >>>` through `# <<< AI CLI <<<`. Keep backups local, since they can contain old credentials.

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| A shortcut is missing | Run `source ~/.bashrc` in Bash or `. $PROFILE` in PowerShell 7 on Windows |
| The `codex` or `claude` executable is missing | Reopen the terminal and confirm the global npm directory is in `PATH` |
| Subscription asks you to sign in | Run `codex login` and confirm your account has Codex access |
| DuckCoding returns `401` or `403` | Check credentials, balance, permissions, and endpoint |
| The model is unavailable | Check `DUCKCODING_CODEX_MODEL` or set a one-off override with `codexduck --model MODEL` |
| Claude Code still uses the old route | Check the project's `.claude/settings.json` and `.claude/settings.local.json` |
| PowerShell profile does not load | Check for `-NoProfile`. The VS Code PowerShell host can use a separate `$PROFILE`, so run setup in that host if needed |

## 6. Project layout and verification

```text
install.sh / install.ps1              Remote CLI installers
setup-linux.sh / setup-windows.ps1    Local CLI setup
configure.py / templates/             CLI setup, credential migration, and shortcut templates
ai_task.py                            Manual tasks, restricted assistance, validation, stats and security
workflow.py / optional_tools.py       Managed command and client installation
provider-switch/                      Desktop switcher and Codex Skill
└── scripts/setup.py                   Local desktop switcher setup
tests/                                 Isolated tests
```

```bash
python3 -B -m unittest discover -s tests -v
```

Tests use temporary directories and dummy credentials. With the real Codex CLI installed, the tests use `features list` to check generated CLI configuration. PowerShell functions are tested when `pwsh` is available or `AI_CLI_TEST_PWSH` is set. Native Windows Desktop behavior, account sign-in, and live API requests can be checked on the target system.

### Component checks

Use `bash setup-linux.sh --doctor --json` for the core CLI and `python3 provider-switch/scripts/setup.py --platform linux --no-shell --doctor --json` for the desktop component. Exit codes are 0 for ready, 1 for pending and 3 for conflicts. Use `--dry-run` to preview and `--tools` with `--install` for optional tools.

## 7. Acknowledgments and license

Codex and Claude Code are published by their respective projects. This repository provides deployment scripts, launcher configuration, and Codex provider switching. See the upstream references for [Codex authentication](https://learn.chatgpt.com/docs/auth), [Codex configuration](https://learn.chatgpt.com/docs/config-file/config-reference), [Claude Code setup](https://code.claude.com/docs/en/setup), and [Claude Code environment variables](https://code.claude.com/docs/en/env-vars).

This repository uses the [MIT License](LICENSE).

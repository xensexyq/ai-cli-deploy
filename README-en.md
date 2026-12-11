<div align="center">

# ai-cli-deploy

**Deploy the Codex and Claude Code CLIs on Linux, WSL, and Windows, with optional provider switching for Codex Desktop.**

[简体中文](README.md) · English

[Installation](#3-installation) · [Quick start](#4-quick-start) · [Migrate legacy shortcuts](#migrate-legacy-shortcuts) · [Backup and recovery](#backup-and-recovery)

</div>

## 1. Features

- Install the Codex and Claude Code CLIs in one step and select ChatGPT subscription or DuckCoding by command.
- Install the Codex Desktop switcher separately. New tasks use the selected provider, while both providers share one local `CODEX_HOME` (default `~/.codex`) for projects, local task history, worktrees, and memories.
- Install the [`codex-provider-switch` Skill](provider-switch/SKILL.md) on its own or set up the desktop shortcuts as part of Skill installation.

## 2. Commands and configuration

| Command | Purpose | Installed by |
| --- | --- | --- |
| `codex` / `codexgpt` | Start Codex CLI with a ChatGPT subscription | CLI deployment |
| `codexduck` | Start Codex CLI with the DuckCoding API | CLI deployment |
| `claude` | Start Claude Code with DuckCoding's Claude endpoint | CLI deployment |
| `ai-status` | Check locally for credentials, the Codex model, and the Claude endpoint while keeping credential values hidden | CLI deployment |
| `codexdesktopgpt` / `codexdesktopduck` | Switch the default Codex Desktop provider and restart the app | Optional desktop switcher |
| `codexgptcli` / `codexduckcli` | Update the default provider, then start the native Codex CLI | Optional desktop switcher (Linux) |
| `codexduckkey` | Save the desktop DuckCoding credential | Optional desktop switcher (Windows) |

The `codexgpt` and `codexduck` CLI launchers select a provider through CLI arguments and clear `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `CODEX_API_KEY` for the child process. `codexgpt` requires ChatGPT login. `codexduck` uses the Responses API and `DUCKCODING_API_KEY`. The CLI defaults are `gpt-6.1-sol` and `high` reasoning effort. Deployment merges those two fields into the active `CODEX_HOME` configuration, which defaults to `~/.codex`.

The desktop switcher merges the selected provider and shared memory settings into the same `config.toml`. `codexgptcli` and `codexduckcli` use the same merge and start the native CLI while the desktop app keeps running.

## 3. Installation

CLI deployment supports Bash on Linux and WSL, and PowerShell on native Windows. Have your ChatGPT login and DuckCoding API access ready. See [Backup and recovery](#backup-and-recovery) for configuration and backup locations. To inspect the source first, clone the repository and use the [local setup commands](#from-a-local-checkout).

```bash
git clone https://github.com/xensexyq/ai-cli-deploy.git
cd ai-cli-deploy
```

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
provider-switch/                      Desktop switcher and Codex Skill
└── scripts/setup.py                   Local desktop switcher setup
tests/                                 Isolated tests
```

```bash
python3 -B -m unittest discover -s tests -v
```

Tests use temporary directories and dummy credentials. With the real Codex CLI installed, the tests use `features list` to check generated CLI configuration. PowerShell functions are tested when `pwsh` is available or `AI_CLI_TEST_PWSH` is set. Native Windows Desktop behavior, account sign-in, and live API requests can be checked on the target system.

## 7. Acknowledgments and license

Codex and Claude Code are published by their respective projects. This repository provides deployment scripts, launcher configuration, and Codex provider switching. See the upstream references for [Codex authentication](https://learn.chatgpt.com/docs/auth), [Codex configuration](https://learn.chatgpt.com/docs/config-file/config-reference), [Claude Code setup](https://code.claude.com/docs/en/setup), and [Claude Code environment variables](https://code.claude.com/docs/en/env-vars).

This repository uses the [MIT License](LICENSE).

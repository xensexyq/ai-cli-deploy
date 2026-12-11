---
name: codex-provider-switch
description: Install, configure, repair, or verify Linux Bash and Windows PowerShell shortcuts that switch local Codex between an OpenAI subscription and DuckCoding while preserving one CODEX_HOME, local projects, task history, worktrees, and memories. Do not use for synchronizing provider-side account history.
---

# Codex Provider Switch

Use the bundled scripts instead of rewriting provider configuration or shell setup by hand. The workflow supports the official Linux ChatGPT desktop package with Bash and the official Windows package with PowerShell.

## Preserve the shared state boundary

- Keep both providers on the same `CODEX_HOME`; default to `~/.codex`.
- Store provider selection in user-level `config.toml`, never a project's `.codex/config.toml`.
- Do not copy, merge, or replace Codex SQLite databases, `sessions/`, `memories/`, or `worktrees/`. Sharing their existing parent directory is the synchronization mechanism.
- Never write an API key into TOML or the repository. The DuckCoding overlay records only an environment-variable name, defaulting to `DUCKCODING_API_KEY`. Linux stores the first shell-provided value in `$CODEX_HOME/.env` with mode `0600`; Windows stores it with current-user DPAPI via `codexduckkey`.
- Treat ChatGPT account memory, local Codex memory, and a third-party provider's server history as separate stores. This skill preserves local Codex state only.

## Install or update

Run `scripts/setup.py` from this skill. It detects Linux or Windows and installs deterministic helpers, provider overlays, the shared memory overlay, and a marked Bash or PowerShell profile block. It backs up replaced files under `$CODEX_HOME/provider-switch-backups/`.

Use `--dry-run` first when existing switcher files, aliases, or functions may be present. Setup updates existing marked provider-switch blocks to the current desktop command names and retains surrounding commands, including ai-cli-deploy's `codexgpt` and `codexduck`. If setup reports a conflicting alias or function outside the marked block, review its definition and rename it in the shell profile before rerunning setup. Use `--replace` to approve and back up existing runtime or overlay files that setup has identified for replacement. Optional arguments configure the model, reasoning effort, DuckCoding base URL, environment-variable name, Codex home, binary directory, shell profile, and an explicit test platform. Use `--no-shell` when another installer manages the shell profile. It installs the helpers and merges shared memory settings without accessing the shell profile.

The setup requires Python 3.11 or newer and does not restart the desktop app. After setup, source the Bash rc on Linux or reload the printed PowerShell profile/open a new terminal on Windows. On Windows, run `codexduckkey` once unless `DUCKCODING_API_KEY` is already present when that command runs.

## Choose the shortcut

- `codexdesktopduck` and `codexdesktopgpt` validate prerequisites, switch the default provider, close the ChatGPT desktop runtime, and relaunch it. Linux requests a normal exit and stops if it times out. Windows first requests a normal close, then handles tray persistence by terminating only the process tree descended from the one verified Codex desktop root. Do not invoke these while a task is still running.
- On Linux, `codexduckcli` and `codexgptcli` switch the provider and start a fresh Codex CLI process without restarting the desktop app.

A task keeps the provider recorded when that task was created. Restarting the app can restore an old task but cannot rebind it to another provider. After every desktop switch, create a new task; keep the old task as shared local history or copy a concise handoff into the new task. Never edit rollout/session metadata to fake a provider migration.

Provider overlays are applied first and `shared.config.toml` last. The merger locks `config.toml`, validates TOML, preserves unrelated root keys and tables, writes atomically, and saves the previous file as `config.toml.switch.bak` when content changes.

## Verify

1. Run both desktop commands with `--dry-run`; this must not close the app or change configuration.
2. Parse `config.toml` and confirm `features.memories`, `memories.generate_memories`, and `memories.use_memories` are true.
3. Confirm unrelated desktop, project trust, MCP, and other configuration remains present after switching DuckCoding then OpenAI.
4. Confirm the API key itself is absent from provider files and `config.toml`.
5. On Linux, confirm the restarted app-server loaded the configured DuckCoding credential. On Windows, confirm the new desktop root and its descendant app-server both started. Tell the user to create a new task; do not report the selected provider as active for an existing task.

If the official desktop executable or process layout differs, stop and inspect the installed desktop entry and processes before changing the launcher or process-pattern environment overrides. On Windows, never replace exact executable-path and descendant-tree matching with a broad process-name kill that could terminate unrelated Codex CLI sessions.

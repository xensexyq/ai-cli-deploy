# 支持在同一个 Bash 会话里重新加载快捷命令。
unalias codexgpt codexduck ai-status 2>/dev/null || true
unset -f codexgpt codexduck ai-status 2>/dev/null || true

_ai_cli_codex() {
    # 从单独的文件描述符读取 Python，保留 CLI 的标准输入。
    python3 /dev/fd/3 "$@" 3<<'PY'
import json
import os
from pathlib import Path
import sys
import tomllib

home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
provider, *args = sys.argv[1:]


def read_config(name):
    try:
        return tomllib.loads((home / name).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}


try:
    current = read_config("config.toml")
    active = current.get("model_provider", "openai")
    if provider == "status":
        print("Codex 当前 provider / 模型：", active, "/", current.get("model", "CLI 默认"))
        print("Claude 使用现有本地设置。")
        sys.exit(0)

    if provider == "openai" and active == "openai":
        selected = current
    else:
        selected = read_config(f"{provider}.provider.toml")
        if not selected:
            if active != provider:
                sys.exit(f"未找到 {provider}.provider.toml，无法确定该 provider 的模型和设置。")
            selected = current

    overrides = {"model_provider": provider}
    for name in ("model", "model_reasoning_effort"):
        if name in selected:
            overrides[name] = selected[name]
    env_key = None
    if provider == "openai":
        overrides["forced_login_method"] = "chatgpt"
    else:
        configured = current.get("model_providers", {}).get(provider, {})
        configured = {**configured, **selected.get("model_providers", {}).get(provider, {})}
        if not configured:
            sys.exit("DuckCoding 缺少 model_providers.duckcoding 配置。")
        env_key = configured.get("env_key")
        for name in ("name", "base_url", "wire_api", "env_key", "requires_openai_auth",
                     "supports_websockets", "request_max_retries", "stream_max_retries",
                     "stream_idle_timeout_ms", "websocket_connect_timeout_ms"):
            if name in configured:
                overrides[f"model_providers.duckcoding.{name}"] = configured[name]

    # 让 Codex 原生读取 CODEX_HOME/.env，保留显式 DuckCoding 环境变量。
    for name in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "CODEX_API_KEY"):
        if name != env_key:
            os.environ.pop(name, None)
    cli = ["codex"]
    for name, value in overrides.items():
        cli.extend(("-c", name + "=" + json.dumps(value, ensure_ascii=False)))
    os.close(3)
    os.execvp("codex", cli + args)
except (OSError, UnicodeError, tomllib.TOMLDecodeError):
    sys.exit("无法读取 Codex 配置或启动 codex。")
PY
}

codexgpt() { _ai_cli_codex openai "$@"; }
codexduck() { _ai_cli_codex duckcoding "$@"; }
ai-status() {
    if [[ "${1:-}" == --security-check ]]; then
        shift
        command ai-task security-check "$@"
        return $?
    fi
    _ai_cli_codex status || return 1
    local tool
    for tool in doubao lark-cli ai-coworker ai-task; do
        if type -P "$tool" >/dev/null; then
            printf '%s: on PATH\n' "$tool"
        else
            printf '%s: not on PATH (optional)\n' "$tool"
        fi
    done
}

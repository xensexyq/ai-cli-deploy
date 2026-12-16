#!/usr/bin/env python3
"""Shared deployment engine. No credentials are stored inside this package."""
import argparse
from datetime import datetime
import getpass
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

import ai_task
import optional_tools

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None

START, END = '# >>> AI CLI >>>', '# <<< AI CLI <<<'
BLOCK = re.compile(r'^# >>> AI CLI >>>\r?\n.*?^# <<< AI CLI <<<[^\n]*\n?', re.M | re.S)
PRESERVE_MARKER = '# AI CLI preserve-settings'
BASH_DEFINITION = r'(?m)^[ \t]*(?:{name}[ \t]*\(|(?:function|alias)[ \t]+{name}(?=[\s(=]|$))'
PACKAGE = Path(__file__).resolve().parent


def read_text(path):
    return path.read_text(encoding='utf-8-sig') if path.exists() else ''


def read_profile(path, shell):
    data = path.read_bytes() if path.exists() else b''
    if shell == 'powershell' and data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16'), 'utf-16'
    return data.decode('utf-8-sig'), 'utf-8-sig' if shell == 'powershell' else 'utf-8'


def migrate_desktop_shortcuts(old, shell):
    """Rename only desktop commands generated inside the former provider block."""
    marker = '# codex-provider-switch:' + ('windows:' if shell == 'powershell' else '')
    begin, end = marker + 'start', marker + 'end'
    lines = old.splitlines(keepends=True)
    markers = [i for i, line in enumerate(lines) if line.rstrip('\r\n') in (begin, end)]
    if not markers:
        return old
    if [lines[i].rstrip('\r\n') for i in markers] != [begin, end]:
        raise ValueError('旧 Codex 桌面切换区块的标记不完整，请先修复启动配置。')
    start, stop = markers
    body = ''.join(lines[start + 1:stop])
    for suffix, provider in (('gpt', 'openai'), ('duck', 'duck')):
        source, target = 'codex' + suffix, 'codexdesktop' + suffix
        if shell == 'bash':
            generated = (
                rf'(?m)^{source}(?=\(\) \{{ [^\n]+/codex-desktop-switch[\x27"]? '
                rf'{provider} "\$@"; \}}\r?$)'
            )
            definition = BASH_DEFINITION
            replacement = target
        else:
            generated = (
                rf"(?mi)^function {source}(?= \{{ & \(Join-Path \$codexProviderSwitchBin "
                rf"'{source}\.cmd'\) @args \}}\r?$)"
            )
            definition = r'(?mi)^[ \t]*(?:function|set-alias|new-alias)[ \t]+(?:-Name[ \t]+)?{name}(?=[\s{{=]|$)'
            replacement = 'function ' + target
        body, count = re.subn(generated, replacement, body)
        if count > 1 or re.search(definition.format(name=source), body):
            raise ValueError(f'请手动迁移旧 Codex 桌面区块中的自定义命令 {source}。')
        if count and re.search(definition.format(name=target), old):
            raise ValueError(f'启动配置已定义 {target}。请先解决命令冲突。')
    return ''.join(lines[:start + 1]) + body + ''.join(lines[stop:])


def validate_profile(content, shell):
    if shell == 'bash':
        subprocess.run(['bash', '-n'], input=content, text=True, check=True, capture_output=True)
    elif shutil.which('pwsh'):
        parse_command = ('$tokens=$null; $errors=$null; '
                         '[void][System.Management.Automation.Language.Parser]::ParseInput('
                         '[Console]::In.ReadToEnd(),[ref]$tokens,[ref]$errors); '
                         'if ($errors.Count) { exit 1 }')
        subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-Command', parse_command],
                       input=content, text=True, check=True, capture_output=True)


def literal(text, name, shell):
    """Read generated literal assignments, never evaluate a profile."""
    for line in reversed(text.splitlines()):
        if shell == 'powershell':
            match = re.fullmatch(r"\$env:" + re.escape(name) + r"\s*=\s*'((?:[^']|'')*)'", line)
            if match:
                return match[1].replace("''", "'")
        else:
            try:
                parts = shlex.split(line, comments=True)
            except ValueError:
                continue
            if len(parts) == 2 and parts[0] == 'export' and parts[1].startswith(name + '='):
                return parts[1].split('=', 1)[1]
    return ''


def safe_line(value):
    if not isinstance(value, str) or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError('配置值必须为不含换行或控制字符的字符串。')
    return value


def endpoint(value):
    value = safe_line(value).rstrip('/')
    parsed = urlparse(value)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('API 地址必须是无账号、查询参数或片段的 HTTPS URL。')
    # 地址会直接写进 shell 函数和 TOML 字符串，禁止引号、反斜杠和空白。
    if re.search(r'''['"\\\s`$]''', value):
        raise ValueError('API 地址不能包含引号、反斜杠、空白、` 或 $。')
    return value


def prepare(root, shell, profile, codex_key=None, claude_key=None,
            codex_url=None, claude_url=None, model=None, non_interactive=False,
            preserve_settings=False):
    root, profile = Path(root), Path(profile).resolve()
    old, encoding = read_profile(profile, shell)
    if not preserve_settings:
        old = old.replace('\r\n', '\n')
    if len(BLOCK.findall(old)) != old.count(START) or old.count(START) != old.count(END):
        raise ValueError('启动配置中的 AI CLI 标记不完整，请先修复；未修改配置。')
    old = migrate_desktop_shortcuts(old, shell)
    if preserve_settings:
        if shell != 'bash' or tomllib is None:
            raise ValueError('--preserve-settings 需要 Bash 和 Python 3.11 或更新版本。')
        updated = old
        # An existing installer block can be the only source of credentials.
        if all(block[0].splitlines()[1] == PRESERVE_MARKER for block in BLOCK.finditer(old)):
            unmanaged = BLOCK.sub('', old)
            for name in ('codexgpt', 'codexduck', 'ai-status'):
                if re.search(BASH_DEFINITION.format(name=name), unmanaged):
                    raise ValueError(f'启动配置已定义 {name}。请先解决命令冲突。')
            content = read_text(PACKAGE / 'templates' / 'bash-preserve.sh').rstrip('\n')
            if unmanaged and not unmanaged.endswith('\n'):
                unmanaged += '\n'
            updated = unmanaged + '\n'.join((START, PRESERVE_MARKER, content, END, ''))
        validate_profile(updated, shell)
        return [(profile, updated, encoding)]
    codex_home = Path(os.environ.get('CODEX_HOME') or root / '.codex').expanduser()
    claude_dir = Path(os.environ.get('CLAUDE_CONFIG_DIR') or root / '.claude')
    settings = (claude_dir / 'settings.json').resolve()
    raw_settings = read_text(settings)
    data = json.loads(raw_settings) if raw_settings else {}
    if not isinstance(data, dict) or not isinstance(data.get('env', {}), dict):
        raise ValueError('Claude settings.json 必须是 JSON 对象，env 也必须是对象。')
    legacy = codex_home / 'duckcoding-env.sh'
    saved_codex = (literal(old, 'DUCKCODING_API_KEY', shell)
                   or literal(read_text(legacy), 'DUCKCODING_API_KEY', 'bash')
                   or os.environ.get('DUCKCODING_API_KEY', ''))
    saved_claude = (literal(old, 'ANTHROPIC_AUTH_TOKEN', shell)
                    or data.get('env', {}).get('ANTHROPIC_AUTH_TOKEN')
                    or data.get('env', {}).get('ANTHROPIC_API_KEY')
                    or os.environ.get('ANTHROPIC_AUTH_TOKEN', ''))
    def key_value(given, saved, label):
        if given is not None:
            return safe_line(given)
        if non_interactive:
            return safe_line(saved)
        if not sys.stdin.isatty():
            raise ValueError('交互配置需要终端；自动化请使用 --non-interactive。')
        return safe_line(getpass.getpass(label + '（留空保留，未配置则稍后填写）: ') or saved)
    codex_key = key_value(codex_key, saved_codex, 'DuckCoding Codex API key')
    claude_key = key_value(claude_key, saved_claude, 'DuckCoding Claude API key')
    blocks = ''.join(m[0] for m in BLOCK.finditer(old))
    previous_url = re.search(r'model_providers\.duckcoding.*?base_url="?(https://[^"\'\s,}]+)', blocks)
    codex_url = endpoint(codex_url or (previous_url[1] if previous_url else 'https://api.duckcoding.ai/v1'))
    claude_url = endpoint(claude_url or literal(old, 'ANTHROPIC_BASE_URL', shell) or 'https://api.duckcoding.ai')
    model = safe_line(model or literal(old, 'DUCKCODING_CODEX_MODEL', shell) or 'gpt-6.1-sol')
    values = {'DUCKCODING_API_KEY': codex_key, 'ANTHROPIC_AUTH_TOKEN': claude_key,
              'ANTHROPIC_BASE_URL': claude_url, 'DUCKCODING_CODEX_MODEL': model}
    if shell == 'bash':
        # 与原 .bashrc 写法一致：key 用 shlex 引用，地址和模型始终加单引号。
        quote = lambda k, v: shlex.quote(v) if k.endswith(('_KEY', '_TOKEN')) else "'" + v.replace("'", "'\\''") + "'"
        assignments = '\n'.join('export ' + k + '=' + quote(k, v) for k, v in values.items())
    else:
        assignments = '\n'.join('$env:' + k + " = '" + v.replace("'", "''") + "'" for k, v in values.items())
    template = read_text(PACKAGE / 'templates' / ('bash.sh' if shell == 'bash' else 'powershell.ps1'))
    content = template.replace('@@EXPORTS@@', assignments).replace('@@CODEX_URL@@', codex_url)
    updated = BLOCK.sub('', old).rstrip('\n') + '\n\n' + START + '\n' + content.rstrip('\n') + '\n' + END + '\n'
    validate_profile(updated, shell)
    # Profile keys are the source of authentication, retaining all unrelated settings.
    cleaned = json.loads(json.dumps(data))
    for name in ('ANTHROPIC_AUTH_TOKEN', 'ANTHROPIC_API_KEY', 'ANTHROPIC_BASE_URL', 'CLAUDE_CODE_OAUTH_TOKEN'):
        cleaned.get('env', {}).pop(name, None)
    if 'env' in cleaned and not cleaned['env']:
        del cleaned['env']
    plan = [(profile, updated, encoding)]
    config = codex_home / 'config.toml'
    existing = read_text(config)
    table = re.search(r'(?m)^[ \t]*\[\[?[^\r\n]+\]\]?[ \t]*(?:#.*)?$', existing)
    table_start = table.start() if table else len(existing)
    head, tail = existing[:table_start], existing[table_start:]
    for name, value in (('model', 'gpt-6.1-sol'), ('model_reasoning_effort', 'high')):
        line = name + ' = "' + value + '"'
        pattern = rf"""^[ \t]*(?:{name}|"{name}"|'{name}')[ \t]*=.*$"""
        head = re.sub(pattern, line, head, flags=re.M) if re.search(pattern, head, re.M) else line + '\n' + head
    if tomllib is not None:
        try:
            tomllib.loads(existing)
            tomllib.loads(head + tail)
        except tomllib.TOMLDecodeError:
            raise ValueError('Codex TOML 配置无效或无法安全合并，请检查配置。') from None
    plan.append((config, head + tail, 'utf-8'))
    if cleaned != data:
        plan.append((settings, json.dumps(cleaned, ensure_ascii=False, indent=2) + '\n', 'utf-8'))
    # Preserve the legacy path for any old source statements, but retire its secret.
    if legacy.exists() and literal(read_text(legacy), 'DUCKCODING_API_KEY', 'bash'):
        plan.append((legacy, '# API key 已迁移到 shell 启动配置的 AI CLI 区块。\n', 'utf-8'))
    return plan


def commit(plan):
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    completed = []
    try:
        for path, content, encoding in plan:
            path = path.resolve()
            blob = content.encode(encoding)
            if path.exists() and path.read_bytes() == blob:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            backup = None
            if path.exists():
                backup = path.with_name(path.name + '.bak.' + stamp)
                shutil.copy2(path, backup)
                backup.chmod(0o600)
                print('备份：', backup)
            fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(blob)
                os.replace(temporary, path)
                completed.append((path, backup))
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
            print('已配置：', path)
    except Exception:
        for path, backup in reversed(completed):
            if backup:
                shutil.copy2(backup, path)
            else:
                path.unlink()
        raise


def install(with_doubao=False):
    node, npm = shutil.which('node'), shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
    if not node or not npm:
        raise ValueError('请先安装 Node.js 22+ 和 npm，或使用 --skip-install。')
    version = subprocess.check_output([node, '--version'], text=True).strip()
    if int(version.lstrip('v').split('.')[0]) < 22:
        raise ValueError('请先升级到 Node.js 22 或更新版本。')
    if with_doubao:
        optional_tools.install_selected(optional_tools.inventory(['doubao']))
    for package in optional_tools.CORE_NPM.values():
        subprocess.run([npm, 'install', '-g', package, '--include=optional'], check=True)


def inspect_cli(profile, args):
    import workflow
    tools = optional_tools.inventory()
    tools['ai-task'] = workflow.inspect(workflow.files())
    try:
        old, _ = read_profile(profile, args.shell)
        migrated = migrate_desktop_shortcuts(old, args.shell)
        validate_profile(migrated, args.shell)
        if old.count(START) != old.count(END) or old.count(START) != len(BLOCK.findall(old)) or old.count(START) > 1:
            raise ValueError('unbalanced blocks in shell profile')
        missing = [name for name in ('codex', 'claude') if not shutil.which(name)]
        if args.with_doubao and tools['doubao'] != 'available':
            if tools['doubao'] != 'missing':
                raise ValueError('Check the existing doubao executable and PATH before installing.')
            missing.append('doubao')
        if missing or START not in old:
            status, detail = 'missing', 'configure AI CLI'
        elif migrated != old:
            status, detail = 'migration', 'migrate desktop shortcuts'
        else:
            status, detail = 'ready', 'AI CLI ready'
        if args.with_doubao:
            detail += ' | doubao: ' + tools['doubao']
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        status, detail, missing = 'conflict', str(exc), []
    report = dict(component='ai-cli-deploy', status=status, detail=detail, missing=missing, tools=tools)
    code = 3 if status == 'conflict' else int(args.doctor and status != 'ready')
    return ai_task.report_setup(args, report, detail, code)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description='Codex 双 provider 和 DuckCoding Claude 一键配置')
    parser.add_argument('--shell', choices=['bash', 'powershell'], required=True)
    parser.add_argument('--profile', type=Path)
    parser.add_argument('--skip-install', action='store_true')
    parser.add_argument('--non-interactive', action='store_true')
    parser.add_argument('--preserve-settings', action='store_true',
                        help='configure Bash shortcuts using the existing Codex and Claude settings')
    parser.add_argument('--codex-base-url')
    parser.add_argument('--claude-base-url')
    parser.add_argument('--codex-model')
    parser.add_argument('--migrate-desktop-shortcuts', action='store_true')
    parser.add_argument('--dry-run', action='store_true', help='preview setup, tool selection or migration without writing files')
    parser.add_argument('--doctor', action='store_true')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--install', action='store_true')
    parser.add_argument('--with-doubao', action='store_true',
                        help='include Doubao CLI in the regular Codex and Claude setup or check')
    parser.add_argument('--security-check', action='store_true', help='include local Feishu authorization checks')
    parser.add_argument('--online', action='store_true', help='verify Feishu metadata and connector status')
    parser.add_argument('--strict', action='store_true', help='fail on incomplete security evidence')
    parser.add_argument('--workflow', action='store_true',
                        help='deploy five CLIs and ai-task without changing provider settings')
    parser.add_argument('--tools', metavar='LIST',
                        help='only manage ai-task,doubao,lark-cli,ai-coworker (comma separated). Requires --install to write')
    args = parser.parse_args()
    if args.security_check or args.online or args.strict:
        if (args.dry_run or args.tools is not None or args.migrate_desktop_shortcuts
                or not (args.doctor or (args.workflow and args.install))):
            parser.error('security options require --doctor or --workflow --install')
        args.security_check = True
    if args.json and not (args.doctor or args.dry_run):
        parser.error('--json requires --doctor or --dry-run')
    if args.with_doubao and (args.tools is not None or args.skip_install or args.migrate_desktop_shortcuts):
        parser.error('--with-doubao cannot be combined with --tools, --skip-install or --migrate-desktop-shortcuts')
    if args.workflow and (args.tools is not None or args.with_doubao):
        parser.error('--workflow cannot be combined with --tools or --with-doubao')
    if args.tools is not None or args.workflow:
        if args.skip_install or args.preserve_settings or args.migrate_desktop_shortcuts or any(
                value is not None for value in (args.codex_base_url, args.claude_base_url, args.codex_model)):
            parser.error('tool and workflow deployment is independent of core CLI configuration')
        if sum((args.doctor, args.dry_run, args.install)) != 1:
            parser.error('select exactly one of --doctor, --dry-run or --install with --tools or --workflow')
        import workflow
        sys.exit(workflow.manage(args))
    if args.install:
        parser.error('--install requires --tools or --workflow')
    if args.preserve_settings and (
        args.migrate_desktop_shortcuts or args.codex_base_url is not None
        or args.claude_base_url is not None or args.codex_model is not None
    ):
        parser.error('--preserve-settings already migrates desktop shortcuts and cannot take settings overrides')
    if args.shell == 'powershell' and not args.profile:
        parser.error('请通过 setup-windows.ps1 运行，以确定当前 PowerShell 的 $PROFILE。')
    root = Path.home()
    profile = args.profile or root / '.bashrc'
    if args.doctor or (args.dry_run and (args.json or not args.migrate_desktop_shortcuts)):
        sys.exit(inspect_cli(profile, args))
    if args.migrate_desktop_shortcuts:
        profile = profile.resolve()
        original, encoding = read_profile(profile, args.shell)
        changed = migrate_desktop_shortcuts(original, args.shell)
        if changed != original:
            validate_profile(changed, args.shell)
            if args.dry_run:
                print('Migrate:', profile)
            else:
                commit([(profile, changed, encoding)])
        return
    plan = prepare(root, args.shell, profile, codex_url=args.codex_base_url,
                   claude_url=args.claude_base_url, model=args.codex_model,
                   non_interactive=args.non_interactive, preserve_settings=args.preserve_settings)
    if not args.skip_install:
        install(args.with_doubao)
    commit(plan)
    if args.preserve_settings:
        print('配置完成。执行 source ~/.bashrc 加载命令。')
        if PRESERVE_MARKER in plan[0][1].splitlines():
            print('codexgpt 使用 OpenAI，codexduck 使用 DuckCoding。')
        else:
            print('沿用现有 AI CLI 启动区块。')
        return
    print('\n配置完成。Linux：source ~/.bashrc；PowerShell：. $PROFILE')
    print('先执行 ai-status 检查密钥是否已填写。订阅首次登录：codex login')
    print('codex / codexgpt：ChatGPT 订阅；codexduck：DuckCoding；claude：DuckCoding 的 Claude Code')
    print('备份包含历史配置，可能包含旧密钥，请保存在个人目录。')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        # Do not print JSON contents, command output or credential values.
        if isinstance(error, subprocess.SubprocessError):
            print('配置失败：命令执行失败，请检查依赖、配置语法或安装输出。', file=sys.stderr)
        elif isinstance(error, json.JSONDecodeError):
            print('配置失败：已有 JSON 配置无效，请先修复。', file=sys.stderr)
        else:
            print('配置失败：' + str(error), file=sys.stderr)
        sys.exit(1)

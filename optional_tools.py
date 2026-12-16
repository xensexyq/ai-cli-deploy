"""Opt-in installations only. No sign-in, shell edits or service registration."""
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
from urllib.request import urlopen

# Explicit versions. Review npm metadata and the platform-specific hashes from
# https://tag.feishu.cn/client/check_update?app=ai_coworker_cli&os=linux&arch=amd64
# before updating. Never execute the remote installer (it starts authorization).
NPM = {'doubao': '@bytedance/doubao-cli@2.40.2', 'lark-cli': '@larksuite/cli@1.0.101'}
CORE_NPM = {'codex': '@openai/codex@latest', 'claude': '@anthropic-ai/claude-code@latest'}
COWORKER = '0.2.91'
HASHES = {
    'linux-amd64': '4a18b10d7966406528a9f2d7e463d72976380e71805ce72307aacaf0018b6a5d',
    'linux-arm64': '6f4bf2f253cfe4a679447aa1ebf3c8481fe222c64c6757675465e19e14220536',
    'windows-amd64': '20a1d7b35d66d73134016fb81f64d896e5eadc7029aca54eca4d0e19b12ef1eb',
}
TOOLS = (*NPM, 'ai-coworker')


def selection(value):
    names = list(dict.fromkeys(part.strip() for part in value.split(',')))
    if any(name not in (*TOOLS, 'ai-task') for name in names):
        raise ValueError('--tools expects a comma-separated subset of ai-task,' + ','.join(TOOLS))
    return names


def coworker_path():
    if os.name == 'nt':
        return Path(os.environ['LOCALAPPDATA']) / 'Programs/ai-coworker-cli/ai-coworker.exe'
    return Path.home() / '.local/bin/ai-coworker'


def coworker_platform():
    machine = platform.machine().lower()
    arch = {'x86_64': 'amd64', 'aarch64': 'arm64'}.get(machine, machine)
    return platform.system().lower() + '-' + arch


def npm_prefix():
    custom = os.environ.get('NPM_CONFIG_PREFIX') or os.environ.get('npm_config_prefix')
    if custom:
        return Path(custom).expanduser().resolve()
    return None if os.name == 'nt' else Path.home() / '.local'


def expected_path(name):
    if name == 'ai-coworker':
        return coworker_path()
    prefix = npm_prefix()
    if prefix is None:
        return None
    return prefix / (name + '.cmd') if os.name == 'nt' else prefix / 'bin' / name


def inventory(names=TOOLS):
    """Only inspect the filesystem. Do not start any client or read credentials."""
    result = {}
    for name in names:
        path = expected_path(name)
        if shutil.which(name):
            state = 'available'
        elif path is not None and os.path.lexists(path):
            state = 'check-path'
        elif name == 'ai-coworker' and coworker_platform() not in HASHES:
            state = 'unsupported'
        else:
            state = 'missing'
        result[name] = state
    return result


def install_coworker():
    target = coworker_platform()
    if target not in HASHES:
        raise ValueError('Unsupported ai-coworker platform: ' + target)
    path = coworker_path()
    url = f'https://lf-doubao-work.feishucdn.com/obj/doubao-tag-cn/cli/{target}/{COWORKER}/ai-coworker'
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        binary = Path(staging) / path.name
        with urlopen(url, timeout=90) as source, binary.open('xb') as dest:
            for chunk in iter(lambda: source.read(1024 * 1024), b''):
                digest.update(chunk)
                dest.write(chunk)
        if digest.hexdigest() != HASHES[target]:
            raise ValueError('ai-coworker checksum mismatch. No binary installed.')
        binary.chmod(0o755)
        # Atomic create, including when another install finished during download.
        os.link(binary, path)
    print('Installed:', path)


def install_env():
    # Keep npm proxy/cache/registry settings. Exclude known model and Feishu credentials
    # from npm lifecycle scripts and version probes.
    return {k: v for k, v in os.environ.items() if not k.upper().startswith((
        'OPENAI_', 'CODEX_', 'DUCKCODING_', 'ANTHROPIC_', 'CLAUDE_', 'KIMI_', 'DEEPSEEK_',
        'DOUBAO_', 'FEISHU_', 'ANYGEN_', 'LARK_'))}


def install_selected(states):
    missing = [name for name, state in states.items() if state != 'available']
    if any(states[name] != 'missing' for name in missing):
        raise ValueError('Resolve existing file/PATH or unsupported platform first: ' + str(states))
    available = {**CORE_NPM, **NPM}
    packages = [available[name] for name in missing if name in available]
    if packages:
        npm = shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
        node = shutil.which('node')
        minimum = 22 if CORE_NPM.keys() & set(missing) else 18
        if not npm or not node or int(subprocess.check_output(
                [node, '--version'], text=True, env=install_env()).strip().lstrip('v').split('.')[0]) < minimum:
            raise ValueError(f'Node.js {minimum}+ and npm are required to install the selected npm packages.')
        # DevEnv exposes the Node executable by symlink. Its default npm prefix
        # can point inside a versioned runtime whose bin/ is not on PATH.
        directory = npm_prefix()
        prefix = ['--prefix', str(directory)] if directory else []
        subprocess.run([npm, 'install', '-g', *prefix, '--include=optional',
                        '--registry=https://registry.npmjs.org/', *packages], check=True, env=install_env())
    if 'ai-coworker' in missing:
        install_coworker()
    for name in states:
        path = shutil.which(name)
        if name in missing:
            if not path:
                local = expected_path(name)
                if local is None or not local.is_file():
                    raise ValueError(f'{name} unavailable. Check npm prefix -g and PATH.')
                path = str(local)
                print('Add to PATH:', local.parent)
            # npm may create a shim even when postinstall has been disabled.
            result = subprocess.run([path, '--version'], capture_output=True, timeout=30,
                                    env=install_env(), stdin=subprocess.DEVNULL)
            if result.returncode or not result.stdout.strip():
                raise ValueError(f'{name} --version failed. Check the binary and npm postinstall policy.')
            print(name, 'installed and verified')
        else:
            print(name, 'already on PATH, skipped')
    if 'doubao' in states:
        print('Doubao: sign in with doubao login, then check doubao auth status.')
    if any(name != 'doubao' for name in states):
        print('Account login and service setup are separate manual steps.')

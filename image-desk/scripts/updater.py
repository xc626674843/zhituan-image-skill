"""Opt-in per-user runtime updates. This module stays under CC Switch control."""
from contextlib import contextmanager
import http.client
import json
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from release_channel import BUILD, BUNDLE, FILES, digest, manifest, valid_build

ROOT = Path(os.environ['LOCALAPPDATA']) / 'ZhituanImageDesk' / 'updates-v1'
CHANNEL = '/xc626674843/zhituan-image-skill/'
INTERVAL = 24 * 3600
LIMIT = 512 * 1024
ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError,
          http.client.HTTPException, subprocess.SubprocessError)


def defaults():
    return dict(enabled=False, checked=0, active=BUILD, previous=BUILD, highest=BUILD)


def load():
    path = ROOT / 'state.json'
    state = defaults()
    if not path.exists():
        return state
    with path.open('rb') as f:
        saved = json.loads(f.read(4097))
    if (not isinstance(saved, dict) or set(saved) != set(state)
            or type(saved['enabled']) is not bool or type(saved['checked']) is not int
            or not all(valid_build(saved[k]) for k in ('active','previous','highest'))
            or not saved['previous'] <= saved['active'] <= saved['highest']):
        raise ValueError('Invalid state')
    # Never let stale cached modules shadow a newer CC Switch bundle.
    for k in ('active','previous','highest'):
        saved[k] = max(saved[k], BUILD)
    return saved


def save(state):
    with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as f:
        f.write(json.dumps(state).encode())
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(f.name, ROOT / 'state.json')
    finally:
        Path(f.name).unlink(missing_ok=True)


@contextmanager
def exclusive():
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / 'update.lock').open('a+b') as f:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def fetch(path, limit, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    conn = http.client.HTTPSConnection('raw.githubusercontent.com', timeout=min(5, remaining))
    try:
        conn.request('GET', CHANNEL + path, headers={'User-Agent':'ImageDesk/runtime-v1'})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('Unexpected response')
        data = response.read(limit + 1)
        if not data or len(data) > limit or time.monotonic() > deadline:
            raise ValueError('Invalid response')
        return data
    finally:
        conn.close()


def validate_dir(path, version):
    if path.is_symlink() or path.is_junction():
        raise ValueError('Indirect runtime directory')
    if set(p.name for p in path.iterdir()) != set(FILES) | {'release.json'}:
        raise ValueError('Unexpected runtime directory contents')
    for p in path.iterdir():
        if p.is_symlink() or not p.is_file() or p.stat().st_size > LIMIT:
            raise ValueError('Unexpected runtime file')
    release = manifest((path / 'release.json').read_bytes())
    if release['build'] != version:
        raise ValueError('Wrong build')
    for name in FILES:
        if digest((path / name).read_bytes()) != release['files'][name]:
            raise ValueError('Runtime file changed')
    return path


def current(version):
    if version == BUILD:
        return BUNDLE
    return validate_dir(ROOT / str(version), version)


def smoke(path):
    # No user prompt, account data, network task or service startup in this probe.
    with tempfile.TemporaryDirectory(dir=ROOT) as scratch:
        cmd = [sys.executable, '-I', '-B', '-X', 'utf8', str(path / 'desk_client.py')]
        env = dict(os.environ, LOCALAPPDATA=scratch)
        result = subprocess.run(cmd + ['--desktop','--cloud-status'], timeout=8,
                                env=env, cwd=scratch, capture_output=True,
                                stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode != 2 or json.loads(result.stdout) != {
                'event':'cloud_status', 'configured':False, 'separate':False}:
            raise ValueError('Failed runtime self-test')


def stage(raw, release, existing, deadline):
    version = release['build']
    dest = ROOT / str(version)
    if dest.exists():
        # Previous interruption between directory rename and state commit.
        validate_dir(dest, version)
        if (dest / 'release.json').read_bytes() != raw:
            raise ValueError('Build number already used')
        smoke(dest)
        return
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        path = Path(tmp) / 'runtime'
        path.mkdir()
        (path / 'release.json').write_bytes(raw)
        for name in FILES:
            expected = release['files'][name]
            data = (existing / name).read_bytes()
            if digest(data) != expected:
                data = fetch(release['commit'] + '/image-desk/scripts/' + name, LIMIT, deadline)
            if digest(data) != expected:
                raise ValueError('Hash mismatch')
            (path / name).write_bytes(data)
        validate_dir(path, version)
        smoke(path)
        validate_dir(path, version)
        path.rename(dest)


def fallback(state):
    try:
        path = current(state['previous'])
    except ERRORS:
        path = BUNDLE
    state.update(active=BUILD if path == BUNDLE else state['previous'], previous=BUILD)
    save(state)
    return path


def emit(state, result, **more):
    print(json.dumps(dict(event='update', result=result, build=state['active'],
                          enabled=state['enabled'], last_check=state['checked'], **more),
                     ensure_ascii=False), flush=True)


def refresh(state, existing, manual):
    deadline = time.monotonic() + 25
    if not manual:
        state['checked'] = int(time.time())
        save(state)
    try:
        raw = fetch('main/releases/channel-v1.json', 16384, deadline)
        release = manifest(raw)
        version = release['build']
        if manual:
            emit(state, 'checked', latest=version, available=version > state['highest'])
            return existing
        if version <= state['highest']:
            return existing
        stage(raw, release, existing, deadline)
        updated = dict(state, previous=state['active'], active=version, highest=version)
        save(updated)
        state.update(updated)
        emit(state, 'installed', previous=state['previous'])
        return ROOT / str(version)
    except ERRORS:
        emit(state, 'check_failed' if manual else 'kept_previous')
        if manual:
            raise SystemExit(1)
        return existing


def failed_runtime(path):
    # On an unexpected crash prepare the next invocation, never replay this one.
    if path == BUNDLE:
        return
    try:
        with exclusive():
            state = load()
            if path == ROOT / str(state['active']):
                fallback(state)
                emit(state, 'restored')
    except ERRORS:
        pass


def select(argv):
    args = argv[1:] if argv[:1] == ['--desktop'] else argv
    op = args[0] if args and args[0] in (
        '--auto-update','--update-status','--check-update','--rollback-update') else None
    if op == '--auto-update' and args not in (['--auto-update','on'],['--auto-update','off']):
        raise SystemExit('请单独使用 --auto-update on 或 --auto-update off。')
    if op and op != '--auto-update' and len(args) != 1:
        raise SystemExit('请单独使用更新命令，--auto-update 仅接受 on 或 off。')
    state = defaults()
    if args in (['--help'],['-h']):
        print('更新：--update-status | --auto-update on/off | --check-update | --rollback-update')
    try:
        if not op and not (ROOT / 'state.json').exists():
            return BUNDLE
        with exclusive():
            state = load()
            try:
                existing = current(state['active'])
            except ERRORS:
                existing = fallback(state)
                emit(state, 'restored')
            if op == '--rollback-update':
                state['enabled'] = False
                fallback(state)
                emit(state, 'rolled_back')
            elif op == '--check-update':
                refresh(state, existing, manual=True)
            elif op == '--update-status':
                emit(state, 'status', previous=state['previous'], bundled=BUILD)
            elif op == '--auto-update':
                state['enabled'] = args[1] == 'on'
                save(state)
                emit(state, 'preference_saved')
            else:
                age = time.time() - state['checked']
                if state['enabled'] and (age < 0 or age >= INTERVAL) and args not in (['--help'],['-h']):
                    existing = refresh(state, existing, manual=False)
                return existing
    except ERRORS:
        if op:
            raise SystemExit('更新状态忙或不可用，请稍后重试。') from None
        # A concurrent installer may be holding the lock; never start another download.
        try:
            return current(load()['active'])
        except ERRORS:
            emit(defaults(), 'using_bundle')
            return BUNDLE
    raise SystemExit(0)

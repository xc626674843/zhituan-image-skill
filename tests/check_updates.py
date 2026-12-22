"""Exercise the real signed channel as an older install. No publisher key or network needed."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

repo = Path(__file__).resolve().parents[1]
scripts = repo / 'image-desk/scripts'
sys.path.insert(0, str(scripts))
import updater as u
import release_channel as channel


def call(*args, code=0):
    with redirect_stdout(io.StringIO()) as out:
        path = None
        try:
            path = u.select(['--desktop', *args])
        except SystemExit as result:
            assert result.code == code, result.code
    return path, [json.loads(line) for line in out.getvalue().splitlines()]


def retry_now():
    state = u.load()
    state['checked'] = 0
    u.save(state)


raw = (repo / 'releases/channel-v1.json').read_bytes()
release = channel.manifest(raw)
build = release['build']
assert build == channel.BUILD
corrupt = json.loads(raw)
corrupt['release']['build'] += 1
bad = json.dumps(corrupt).encode()
for name in channel.FILES:
    assert channel.digest((scripts / name).read_bytes()) == release['files'][name], name
calls = []


def network(path, limit, deadline):
    calls.append(path)
    if path == 'main/releases/channel-v1.json':
        return raw
    assert path == release['commit'] + '/image-desk/scripts/style.css'
    return (scripts / 'style.css').read_bytes()


with tempfile.TemporaryDirectory() as temp, \
        patch.object(u, 'ROOT', Path(temp)/'updates-v1'), \
        patch.object(u, 'BUILD', build - 1), \
        patch.object(u, 'BUNDLE', Path(temp)/'old'), \
        patch.object(u, 'fetch', side_effect=network), \
        patch.object(u.http.client, 'HTTPSConnection', side_effect=AssertionError('network')):
    u.BUNDLE.mkdir()
    for name in channel.FILES:
        shutil.copyfile(scripts / name, u.BUNDLE/name)
    (u.BUNDLE / 'style.css').write_text('old',encoding='utf-8')
    keep = [Path(temp) / name for name in ('default.dpapi','cloud-jobs.sqlite3','movie.mp4')]
    for p in keep:
        p.write_bytes(b'unchanged')
    dest = u.ROOT / str(build)
    normal = ['--cloud-status']
    assert call(*normal) == (u.BUNDLE, [])
    assert not call('--update-status')[1][-1]['enabled'] and not calls
    assert call('--check-update')[1][-1]['available'] and not dest.exists()
    assert not u.load()['enabled']
    calls.clear()
    call('--auto-update','on')
    assert u.load()['enabled'] and not calls
    with u.exclusive():
        assert call(*normal)[0] == u.BUNDLE and not calls
    with patch.object(u,'fetch',side_effect=TimeoutError):
        assert call(*normal)[1][-1]['result']=='kept_previous'
    assert call(*normal)[0] == u.BUNDLE and not calls
    retry_now()
    with patch.object(u,'fetch',return_value=bad):
        assert call(*normal)[0] == u.BUNDLE and not dest.exists()
    retry_now()
    with patch.object(u,'fetch',side_effect=[raw,b'changed bytes']), patch.object(u,'smoke') as smoke:
        assert call(*normal)[0] == u.BUNDLE and not dest.exists()
        smoke.assert_not_called()
    retry_now()
    with patch.object(u,'smoke',side_effect=ValueError('test')):
        assert call(*normal)[0] == u.BUNDLE and not dest.exists()
    calls.clear()
    retry_now()
    path, events = call(*normal)
    assert path == dest and events[-1]['result']=='installed' and len(calls)==2
    assert (u.BUNDLE/'style.css').read_text()=='old'
    assert call(*normal)==(dest,[]) and len(calls)==2
    with patch.object(u.time,'time',return_value=u.load()['checked']+86400):
        assert call(*normal)==(dest,[]) and len(calls)==3
    call('--auto-update','off')
    retry_now()
    assert call(*normal)==(dest,[]) and len(calls)==3
    call('--auto-update','on')
    active = u.load()
    call('--rollback-update')
    assert not u.load()['enabled'] and u.load()['active']==build-1
    call('--auto-update','on')
    assert call(*normal)[0]==u.BUNDLE  # anti-replay: no reinstall of rolled back build
    u.save(active)
    with redirect_stdout(io.StringIO()):
        u.failed_runtime(dest)
    assert u.load()['active']==build-1
    u.save(active)
    (dest/'gateway.py').write_text('modified', encoding='utf-8')
    path, events = call(*normal)
    assert path==u.BUNDLE and events[0]['result']=='restored'
    assert all(p.read_bytes()==b'unchanged' for p in keep)

print('PASS OPT_IN DAILY LOCK OFFLINE SIGNATURE SHA256 STAGE SMOKE ROLLBACK CRASH TAMPER PRESERVE')

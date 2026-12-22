"""Desktop conversation handoff: isolated image -> explicit reuse -> local clip."""
from contextlib import chdir, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import base64
import io
import json
import struct
import sys
import tempfile
import threading
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'image-desk'/'scripts'))
import desk_client as client
import gateway as g
import motion


def test_image():
    def chunk(tag, data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    head = struct.pack('>IIBBBBB', 180, 320, 8, 2, 0, 0, 0)
    data = b''.join(b'\0'+bytes([y % 256, 99, 201])*180 for y in range(320))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',head)+chunk(b'IDAT',zlib.compress(data))
            +chunk(b'IEND',b''))


def call(code=0, **kwargs):
    fields = dict(desktop=True, setup=False, status=False, clip=False, motion='impact',
                  silent=False, size='1024x1536', prompt='示例仅供测试')
    with redirect_stdout(io.StringIO()) as log:
        assert client.run(SimpleNamespace(**(fields | kwargs))) == code
    output = log.getvalue()
    assert all(secret not in output for secret in ('demo-private', 'demo-token', '示例仅供测试'))
    return json.loads(output)


def reuse(path):
    vid = call(video=path)
    assert (vid['kind'],vid['event']) == ('video','media')
    dest = Path(vid['path'])
    assert dest.is_file() and dest.parent == Path.cwd()/'output'/'video'
    assert dest.read_bytes()[4:8] == b'ftyp'


with tempfile.TemporaryDirectory() as tmp, chdir(tmp), \
        patch.object(g, 'open_page') as browser, patch.object(client, 'create_shortcut') as icon, \
        patch.object(g, 'load') as config, patch.object(g, 'generate') as upstream, \
        patch.object(g.http.client, 'HTTPSConnection', side_effect=AssertionError('unexpected HTTPS')), \
        g.Server((g.HOST,0),g.Handler) as server:
    g.PORT = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        cfg = dict(base='https://zhituan.club/v1',model='gpt-image-2',key='',token='',revision='')
        config.return_value = cfg
        assert call(2,status=True) == dict(event='image_status',ready=False)
        with patch.object(g, 'open_page') as first, patch.object(motion, 'install') as install:
            with redirect_stdout(io.StringIO()) as pending:
                assert client.prepare(SimpleNamespace(prepare='image',desktop=True), timeout=0)==2
            assert json.loads(pending.getvalue().splitlines()[-1])['reason']=='missing_image_key'
            def finish_setup(*, first_use):
                assert first_use
                cfg.update(key='demo-private',token='demo-token')
            first.side_effect=finish_setup
            with redirect_stdout(io.StringIO()) as initial:
                assert client.run(SimpleNamespace(prepare='image',desktop=True))==0
            events=[json.loads(s) for s in initial.getvalue().splitlines()]
            assert [e['event'] for e in events]==['setup','prepare'] and events[-1]['ready']
            assert 'demo-' not in initial.getvalue()
            first.reset_mock()
            assert call(prepare='image')['ready']
            with patch.object(motion, 'ready', return_value=False):
                assert call(3,prepare='animation')['reason']=='missing_converter'
            with patch.object(motion, 'ready', return_value=True):
                assert call(prepare='animation')['ready']
            first.assert_not_called()
            install.assert_not_called()
            upstream.assert_not_called()
            cfg.update(key='',token='')
        cfg['video_key'] = 'demo-private'
        with patch.object(motion, 'ready', return_value=False):
            state = call(2, animation_status=True)
            assert not state['image_configured'] and not state['ready']
            assert state['gateway_ready'] and not state['converter_ready']
            cfg.update(key='demo-private',token='demo-token')
            assert call(3, animation_status=True)['image_configured']
        with patch.object(motion, 'ready', return_value=True):
            state = call(animation_status=True)
            assert state['event']=='animation_status' and state['ready']
            assert state['model']=='gpt-image-2.6' and not state['upstream_checked']
        with patch.object(g, 'service', return_value={'service':'image-desk','version':1}), \
                patch.object(client.subprocess,'Popen',side_effect=AssertionError('port occupied')):
            try:
                client.start()
                raise AssertionError('expected conflict')
            except g.Error as exc:
                assert '旧通用版' in str(exc)
        with patch.object(client, 'start'), patch.object(client.http.client, 'HTTPConnection') as http:
            http.return_value.getresponse.return_value.status = 404
            assert not call(1, animation_status=True)['gateway_ready']
        upstream.assert_not_called()
        browser.assert_not_called()
        assert call(status=True) == dict(event='image_status',ready=True)
        png = test_image()
        upstream.return_value = {'data':[{'b64_json': base64.b64encode(png).decode()}]}
        event = call()
        assert event['event']=='media' and event['kind']=='image'
        source = Path(event['path'])
        assert source.is_absolute() and source.read_bytes()==png
        # A newer unrelated file must not override the path from this conversation.
        (source.parent/'another.png').write_bytes(b'other')
        if '--encode' in sys.argv:
            assert call(video_status=True) == dict(event='video_status',ready=True)
            reuse(source)
        else:
            with patch.object(motion,'render',return_value=b'\0\0\0\x10ftypmock') as encode:
                reuse(source)
                encode.assert_called_once_with(png,'impact',False)
        upstream.assert_called_once()
        assert source.read_bytes()==png
        browser.assert_not_called()
        icon.assert_not_called()
        assert call(setup=True)['event']=='setup'
        browser.assert_called_once()
        icon.assert_not_called()
    finally:
        server.shutdown()
        thread.join()
print('PASS DESKTOP IMAGE REUSE MP4 ONE_MOCK_REQUEST NO_SHORTCUT ANIMATION_PREFLIGHT LEGACY_PORT FIRST_USE TIMEOUT NO_REOPEN')

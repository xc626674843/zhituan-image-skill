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
        browser.assert_not_called()
        cfg.update(key='demo-private',token='demo-token')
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
print('PASS DESKTOP IMAGE REUSE MP4 ONE_MOCK_REQUEST NO_BROWSER NO_SHORTCUT')

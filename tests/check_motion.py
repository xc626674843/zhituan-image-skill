"""Run without network or credentials. Pass --encode for actual local FFmpeg tests."""
import contextlib
import http.client
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'image-desk'/'scripts'))
import desk_client as client
import gateway as g
import motion as m


def png():
    def chunk(kind, payload):
        return (struct.pack('>I', len(payload)) + kind + payload +
                struct.pack('>I', zlib.crc32(kind + payload)))
    ihdr = struct.pack('>IIBBBBB', 180, 320, 8, 2, 0, 0, 0)
    raw = b''.join(b'\0' + bytes((y % 256, 64, 202)) * 180 for y in range(320))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) +
            chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def expect_error(fn):
    try:
        fn()
    except m.Error:
        return
    raise AssertionError('motion.Error expected')


def web_checks():
    with g.Server(('127.0.0.1', 0), g.Handler) as server:
        port = server.server_port
        origin = f'http://127.0.0.1:{port}'
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def req(path, body=None, status=200, **overrides):
            h = {'Origin': origin, 'Sec-Fetch-Site': 'same-origin', 'X-Image-Desk': '1',
                 'Content-Type': 'application/octet-stream'}
            h.update(overrides)
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            try:
                conn.request('GET' if body is None else 'POST', path, body, h)
                resp = conn.getresponse()
                data = resp.read()
                assert resp.status == status, (path, resp.status, status)
                return data
            finally:
                conn.close()
        try:
            assert b'id="renderVideo"' in req('/') and b'/video/render' in req('/app.js')
            assert json.loads(req('/video/status')) == {'ready': False}
            render = '/video/render'
            req(render, png(), 403, Origin='https://example.invalid')
            req(render, png(), 403, **{'X-Image-Desk': '0'})
            req(render, png(), 415, **{'Content-Type': 'application/json'})
            req(render, b'bad', 400)
            req(render, png(), 409)
            req(render, png(), 400, **{'X-Motion': 'other'})
            req('/video/install', b'{}', 400, **{'Content-Type': 'application/json'})
            with patch.object(m, 'render', return_value=b'mp4') as stub:
                assert req(render, png(), **{'X-Motion':'gentle','X-Silent':'1'}) == b'mp4'
                stub.assert_called_once_with(png(), 'gentle', True)
        finally:
            server.shutdown()
            thread.join()


def verify(clip, sound):
    file = Path('check.mp4')
    file.write_bytes(clip)
    assert 0 < clip.index(b'moov') < clip.index(b'mdat')
    p = subprocess.run([str(m.EXE), '-hide_banner', '-nostdin', '-xerror', '-i', str(file),
                        '-vf', 'scale=32:48', '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1'],
                       capture_output=True, check=True, timeout=30)
    info = p.stderr.decode('utf-8', 'replace')
    assert 'Duration: 00:00:03.00' in info
    assert re.search(r'Video: h264.*1080x1920.*30 fps', info)
    assert ('Audio: aac' in info) == sound
    if sound:
        assert '48000 Hz, stereo' in info
    size = 32*48*3
    assert len(p.stdout) == size*90 and p.stdout[:size] != p.stdout[-size:]


with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), \
        patch.object(g, 'load', side_effect=AssertionError('credentials accessed')), \
        patch.object(http.client, 'HTTPSConnection', side_effect=AssertionError('unexpected HTTPS')) as net:
    with patch.object(m, 'EXE', Path(tmp)/'test.exe'):
        assert not m.ready()
        expect_error(lambda: m.copy_verified(io.BytesIO(b'invalid'), Path('bad'), 7, 'invalid'))
        with m.job():
            expect_error(lambda: m.render(png()))
        web_checks()
    print('PASS LOCAL_ONLY ORIGIN VALIDATION INSTALL_GUARD BUSY WEB_CLIP')
    if '--encode' in sys.argv:
        assert m.ready(), '请先单独安装视频组件'
        source = Path('输入 图片.png')
        source.write_bytes(png())
        for style, silent in [('impact', False), ('gentle', True)]:
            args = SimpleNamespace(video=source, motion=style, silent=silent)
            with contextlib.redirect_stdout(io.StringIO()) as stdout:
                assert client.run(args) == 0
            dest = Path(stdout.getvalue().strip())
            assert dest.parent == Path.cwd()/'output'/'video'
            verify(dest.read_bytes(), not silent)
            assert source.read_bytes() == png()
        print('PASS MP4_3S 1080x1920 90_FRAMES IMPACT_AAC GENTLE_SILENT')
    net.assert_not_called()

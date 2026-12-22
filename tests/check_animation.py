"""Loopback integration with fake Zhituan and real FFmpeg. Never uses account secrets."""
import argparse
import base64
import contextlib
from email.parser import BytesParser
from email.policy import default
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'image-desk/scripts'))
import desk_client as client
import gateway as g
import motion as m

parser = argparse.ArgumentParser()
parser.add_argument('--ffmpeg',type=Path,default=m.EXE)
parser.add_argument('--gif',type=Path)
parser.add_argument('--image',type=Path)
args = parser.parse_args()
m.EXE = args.ffmpeg.resolve()
assert m.ready(), 'Use the verified Image Desk FFmpeg binary'


def fixture(source, codec, count):
    return subprocess.check_output([str(m.EXE),'-v','error','-f','lavfi','-i',source,
                                    '-frames:v',str(count),'-c:v',codec,'-f',
                                    'gif' if codec=='gif' else 'image2pipe','pipe:1'])


gif = args.gif.read_bytes() if args.gif else fixture('testsrc=s=96x64:r=5','gif',10)
image = args.image.read_bytes() if args.image else fixture('color=blue:s=96x64','png',1)
still = fixture('color=blue:s=96x64','gif',1)
same = fixture('color=red:s=96x64','gif',5)
info = m.inspect_gif(gif)
assert info['distinct'] > 1


def rejected(fn):
    try:
        fn()
    except (m.Error,g.Error):
        return
    raise AssertionError('expected rejection')


def invoke(**kw):
    opt = dict(desktop=True, animate_image=None, animate_text=None, animation_prompt=None,
               gif_to_mp4=None, gif_frames=20, gif_seconds=3, gif_size='auto')
    opt.update(kw)
    with contextlib.redirect_stdout(io.StringIO()) as logs:
        assert client.run(SimpleNamespace(**opt)) == 0
    assert 'private' not in logs.getvalue()
    return [json.loads(line) for line in logs.getvalue().splitlines()]


with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), \
        patch.object(g.http.client,'HTTPSConnection') as upstream, \
        patch.object(m,'render',side_effect=AssertionError('no local motion')):
    g.STORE = Path(tmp)/'test.dpapi'
    g.save(dict(key='image-private',video_key='video-private',separate_video=True,
                base='https://zhituan.club/v1',model='gpt-image-2',revision=''))
    before = g.STORE.read_bytes()
    prompt, png = Path('prompt.txt'), Path('input.png')
    prompt.write_text('private 云雾',encoding='utf-8')
    edit = dict(animate_image=png,animation_prompt=prompt)
    srv = g.Server((g.HOST,0),g.Handler)
    g.PORT = srv.server_port
    worker = threading.Thread(target=srv.serve_forever,daemon=True)
    worker.start()
    try:
        remote = upstream.return_value
        res = remote.getresponse.return_value
        res.status = 200
        res.read.return_value = json.dumps(dict(data=[dict(b64_json=base64.b64encode(gif).decode())])).encode()
        rejected(lambda:invoke(**edit))
        png.write_bytes(image[:8])
        rejected(lambda:invoke(**edit))
        rejected(lambda:g.animate(g.load(),dict(mode='edit',prompt='p',frames=5,seconds=3,size='auto')))
        rejected(lambda:m.inspect_gif(same))
        rejected(lambda:m.inspect_gif(gif[:-1]))
        assert not remote.request.called
        png.write_bytes(image)
        events = invoke(**edit)
        assert [e['kind'] for e in events]==['gif','video']
        assert events[0]['distinct']==info['distinct'] and events[0]['requested_frames']==20
        assert Path(events[0]['path']).read_bytes()==gif
        method,path,body,headers = remote.request.call_args.args
        assert (method,path)==('POST','/v1/images/edits')
        assert headers['Authorization']=='Bearer image-private'
        msg = BytesParser(policy=default).parsebytes(
            ('Content-Type: '+headers['Content-Type']+'\r\n\r\n').encode()+body)
        fields = {p.get_param('name',header='Content-Disposition'):p.get_payload(decode=True)
                  for p in msg.iter_parts()}
        assert fields['image']==image and fields['model']==b'gpt-image-2.6'
        assert fields['output_format']==b'gif' and fields['frame_count']==b'20'
        assert fields['frame_duration_ms']==b'150'
        frames = subprocess.check_output([str(m.EXE),'-v','error','-i',events[1]['path'],
                                          '-f','framehash','pipe:1'])
        assert len([x for x in frames.splitlines() if x.startswith(b'0,')])==90 and b'1/30' in frames
        assert invoke(gif_to_mp4=Path(events[0]['path']))[0]['source']=='local-gif'
        assert remote.request.call_count==1
        res.read.return_value = gif
        invoke(animate_text=prompt,gif_size='1024x1536')
        assert remote.request.call_args.args[1]=='/v1/images/generations'
        assert remote.request.call_args.args[3]['Authorization']=='Bearer image-private'
        fields = json.loads(remote.request.call_args.args[2])
        assert fields['model']=='gpt-image-2.6' and fields['output_format']=='gif'
        assert '3-second' in fields['prompt']
        assert fields['size']=='1024x1536' and fields['n']==1 and 'image' not in fields
        res.read.return_value = still
        rejected(lambda:invoke(**edit))
        res.status = 403
        rejected(lambda:invoke(**edit))
        assert remote.request.call_count==4 and g.STORE.read_bytes()==before
        assert len(list(Path('output/video').glob('*.mp4')))==3
        # New installation with just one image key, no video configuration.
        g.STORE = Path(tmp)/'image-only.dpapi'
        g.save(dict(key='only-private',base='https://zhituan.club/v1',model='gpt-image-2',revision=''))
        assert not g.load().get('video_key')
        res.status, res.read.return_value = 200, gif
        assert invoke(animation_status=True)[0]['ready']
        assert remote.request.call_count==4
        assert invoke(animate_text=prompt)[1]['source']=='zhituan-images'
        assert remote.request.call_count==5
        assert remote.request.call_args.args[1]=='/v1/images/generations'
        assert remote.request.call_args.args[3]['Authorization']=='Bearer only-private'
    finally:
        srv.shutdown()
        srv.server_close()
        worker.join()
print('PASS MOCK_IMAGES EDIT TEXT INPUT_MATCH STATIC_REJECT NO_RETRY KEY_ISOLATION IMAGE_ONLY REAL_MP4=90/30',info)

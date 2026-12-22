"""No provider calls. Exercise the desktop path with real DPAPI and scripted HTTPS."""
import argparse
from contextlib import chdir, redirect_stdout
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'image-desk'/'scripts'))
import desk_client as client
import cloud_jobs as jobs
import gateway as g
import zhituan_video as v

image_key = 'example-image-only'
video_key = 'example-video-only'
muse = 'muse-video'
seed = 'ch1-sd-test-1080p'
sora = 'sora-test'
grok = 'grok-imagine-video'
task = 'sf_mock_task'
catalog = {'data': [{'id': x} for x in [muse, seed, sora, grok, 'gpt-image-2', 'unknown']]}
parser = argparse.ArgumentParser()
jobs.arguments(parser.add_mutually_exclusive_group(required=True), parser)
history = []
queue = []


def enqueue(*items):
    queue.extend(items)


def reply(method, path, body, headers):
    assert headers['Authorization'] == 'Bearer ' + expected
    assert path.startswith('/v1/')
    history.append((method, path, body))
    item = queue.pop(0)
    if isinstance(item, Exception):
        raise item
    raw = item if isinstance(item, bytes) else json.dumps(item).encode()
    response = io.BytesIO(raw)
    response.status = item if type(item) is int else 200
    response.getheader = lambda _: str(len(raw))
    conn.getresponse.return_value = response


def call(*args, code=0, error=None):
    a = parser.parse_args(args)
    a.desktop = True
    jobs.validate(a, parser)
    with redirect_stdout(io.StringIO()) as log:
        try:
            rc = client.run(a)
            assert error is None and rc == code, (args,rc)
        except g.Error as exc:
            assert error and error in str(exc), str(exc)
            assert expected not in str(exc)
    out = log.getvalue()
    assert all(x not in out for x in [image_key, video_key, '私有描述', task])
    assert not queue, queue
    if out:
        return json.loads(out.splitlines()[-1])


def box(kind):
    return b'\x00\x00\x00\x0c' + kind + b'mock'


mp4 = b''.join(map(box, [b'ftyp', b'moov', b'mdat']))
with TemporaryDirectory() as tmp, chdir(tmp), \
        patch.object(client.motion, 'render', side_effect=AssertionError('local fallback')), \
        patch.object(client, 'start', side_effect=AssertionError('wrong gateway')), \
        patch.object(v.http.client, 'HTTPSConnection') as https:
    conn = https.return_value
    conn.request.side_effect = reply
    g.STORE = Path(tmp) / 'config.dpapi'
    expected = image_key
    assert not call('--cloud-status',code=2)['configured']
    old = g.load()
    old.update(key=image_key, token='old-local', revision='old')
    g.STORE.write_bytes(g.dpapi(json.dumps(old).encode(), True))
    enqueue({'data':[{'id':'gpt-image-2'}]})
    assert call('--cloud-models',code=5)['models']=={}
    cfg = dict(key='', model=old['model'], base=old['base'], separate_video=True, video_key=video_key)
    pub = g.save(dict(cfg, revision='old'))
    assert pub['separate_video'] and pub['ready'] and g.load()['token']=='old-local'
    assert video_key not in json.dumps(pub) and video_key.encode() not in g.STORE.read_bytes()
    expected = video_key
    enqueue(403)
    call('--cloud-models',error='分组权限')
    enqueue(catalog)
    choices = call('--cloud-models')['models']
    assert len(choices)==4 and choices[seed]['tier']=='flagship'
    assert not choices[seed]['local_image']
    assert v.route('12-seedance-test-480p')=='seedance'
    Path('p.txt').write_text('私有描述',encoding='utf-8')
    Path('pic.png').write_bytes(b'\x89PNG\r\n\x1a\nsample')
    create = ['--cloud-video-file','p.txt','--seconds','3','--ratio','9:16','--wait','0']
    ref = ['--reference','pic.png']
    enqueue(catalog)
    call(*create, error='多个')
    enqueue(catalog)
    call(*create,*ref,'--tier','flagship',error='分组')
    assert not any(h[0]=='POST' for h in history)
    submit = create+ref+['--video-model',muse]
    enqueue(catalog,{'code':0,'data':{'id':task}})
    job = call(*submit,code=4)['id']
    assert history[-1][:2]==('POST','/v1/media-studio/videos')
    body = json.loads(history[-1][2])
    assert body['client_task_id']==job and body['duration']==3 and body['size']=='9:16'
    assert body['images'][0].startswith('data:image/png;base64,')
    enqueue(catalog)
    call(*submit,error='未重复提交')
    resume = ['--resume',job,'--wait','0']
    enqueue(dict(id=task,status='processing'))
    assert call(*resume,code=4)['state']=='pending'
    enqueue(dict(id='sf_other',status='completed'))
    call(*resume,error='不匹配')
    done = dict(id=task,status='completed')
    enqueue(done)
    assert call(*resume,code=4)['state']=='pending'
    done.update(billing=dict(status='settled',amount=0.1,seconds=3))
    enqueue(done,mp4[:-1])
    call(*resume,error='不完整')
    assert not list(Path('output/video').iterdir())
    enqueue(done,302)
    call(*resume,error='重定向')
    enqueue(done,mp4)
    result = call(*resume)
    assert history[-1][1]=='/v1/media-studio/videos/'+task+'/content'
    assert result['source']=='zhituan' and Path(result['path']).read_bytes()==mp4
    assert call(*resume)==result
    assert sum(h[0]=='POST' for h in history)==1
    db = Path('cloud-jobs.sqlite3').read_bytes()
    assert all(x.encode() not in db for x in [image_key,video_key,'私有描述',task])
    other = g.save(dict(cfg, revision=pub['revision'], video_key='other-account'))
    assert not call('--jobs')['jobs']
    call(*resume,error='原分组')
    pub = g.save(dict(cfg,revision=other['revision']))
    assert call('--jobs')['jobs'][0]['state']=='saved'
    print('PASS VIDEO_KEY DPAPI GROUP MODEL_FILTER MUSE IMAGE POLL BILLING RESUME ONE_POST MP4 REDIRECT ISOLATION')

    enqueue(catalog,{'request_id':'grok_task'})
    grok_id = call(*create,*ref,'--video-model',grok,code=4)['id']
    assert history[-1][1]=='/v1/videos/generations'
    assert json.loads(history[-1][2])['image']['url'].startswith('data:image/')
    enqueue(dict(status='done',video={'url':'https://example.invalid/file.mp4'}),mp4)
    assert call('--resume',grok_id)['kind']=='video'
    assert history[-1][1]=='/v1/videos/grok_task/content'
    enqueue(catalog,{'id':'sf_seed'})
    seed_id = call(*create,'--tier','flagship',code=4)['id']
    assert json.loads(history[-1][2])['resolution']=='1080p'
    enqueue(dict(id='sf_seed',status='failed'))
    call('--resume',seed_id,error='失败')
    call('--resume',seed_id,error='失败')
    enqueue(catalog,{'id':'sora_mock'})
    sora_id=call(*create,*ref,'--video-model',sora,code=4)['id']
    assert b'name="first_frame"' in history[-1][2] and b'720x1280' in history[-1][2]
    enqueue(dict(id='sora_mock',status='completed'),mp4)
    assert call('--resume',sora_id)['kind']=='video'
    enqueue(catalog,403)
    call(*create,'--video-model',sora,error='被拒绝')
    enqueue(catalog,TimeoutError())
    call(*create,'--video-model',sora,error='未取得可靠回执')
    enqueue(catalog)
    call(*create,'--video-model',sora,error='未重复提交')
    assert all(c.args[0]=='zhituan.club' for c in https.call_args_list)
    shared = g.save(dict(cfg, revision=pub['revision'], video_key='', separate_video=False))
    assert not shared['separate_video'] and not g.load()['video_key']
    g.save(dict(clear=True,revision=shared['revision']))
    pub = g.save(dict(cfg,revision=''))
    assert not pub['ready'] and pub['separate_video'] and not g.load()['token']
    assert call('--cloud-status')['configured']
    print('PASS GROK SEEDANCE TEXT SORA MULTIPART FAILED TIMEOUT DUPLICATE_GUARD NO_LOCAL_FALLBACK VIDEO_ONLY')

import base64, contextlib, http.client, io, json, os, sys, tempfile, threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'image-desk' / 'scripts'))
import gateway as g
import desk_client as client

with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
    g.STORE = Path(tmp) / 'test.dpapi'
    srv = g.Server((g.HOST,0),g.Handler)
    g.PORT = srv.server_port
    t = threading.Thread(target=srv.serve_forever,daemon=True)
    t.start()
    origin = 'http://127.0.0.1:'+str(g.PORT)
    def req(path, d=None, status=200, **kw):
        con = http.client.HTTPConnection(g.HOST,g.PORT,timeout=5)
        headers = {'Sec-Fetch-Site':'same-origin','X-Image-Desk':'1','Origin':origin,'Content-Type':'application/json',**kw}
        con.request('GET' if d is None else 'POST',path,None if d is None else json.dumps(d),headers)
        r = con.getresponse(); data=r.read();con.close()
        assert r.status==status, (r.status,status)
        assert b'test-key-123456' not in data
        return json.loads(data) if r.getheader('Content-Type').startswith('application/json') else data
    try:
        assert g.running() and b'id="secret"' in req('/') and req('/app.js') and req('/style.css')
        assert req('/config')['saved'] is False
        assert req('/animation/status') == {'path':'/v1/images/animation','model':'gpt-image-2.6'}
        html = req('/').decode('utf8')
        assert 'GPT 图像全能组' in html and html.index('id="secret"') < html.index('<details>') < html.index('id="videoMode"')
        assert html.index('id="secret"') < html.index('id="save"') < html.index('id="msg"') < html.index('<details>')
        req('/config',{},403,Origin='https://example.invalid')
        req('/config',None,403,Host='attacker.invalid')
        info=req('/config')
        assert info['base']=='https://zhituan.club/v1' and info['model']=='gpt-image-2'
        with patch.object(g,'open_page') as browser, patch.object(client,'create_shortcut') as shortcut, contextlib.redirect_stdout(io.StringIO()):
            assert client.run(SimpleNamespace(setup=True))==0
            browser.assert_called_once()
            shortcut.assert_called_once()
            assert client.run(SimpleNamespace(setup=False,status=True))==2
        d=dict(key='test-key-123456',base=info['base'],model=info['model'],revision='')
        req('/config',dict(d,base='https://example.invalid/v1'),400)
        def fail_protect(*_):
            g.ct.set_last_error(5)
            return 0
        with patch.object(g.ct,'WinDLL') as dll:
            dll.return_value.CryptProtectData.side_effect = fail_protect
            failure=req('/config',d,500)['error']['message']
            assert '本机加密失败' in failure and '0x00000005' in failure
            assert not g.STORE.exists()
        with patch.object(g.os,'replace',side_effect=PermissionError()):
            assert '写入本机配置失败' in req('/config',d,500)['error']['message']
            assert not g.STORE.exists()
        with patch.object(g, 'load', side_effect=[g.load(), g.Error('模拟读取失败',500)]):
            assert '已写入但回读失败' in req('/config',d,500)['error']['message']
        assert req('/config')['ready']
        g.STORE.unlink()
        cfg=req('/config',d);assert cfg['ready']
        assert req('/config')==cfg
        original = g.STORE.read_bytes()
        with patch.object(g.ct,'WinDLL') as dll:
            dll.return_value.CryptUnprotectData.side_effect = fail_protect
            assert '已有配置解密失败' in req('/config',status=500)['error']['message']
        real = g.dpapi
        def mismatch(data, encrypt, *, verifying=False):
            return b'wrong' if verifying else real(data,encrypt)
        with patch.object(g,'dpapi',side_effect=mismatch):
            change=dict(d,revision=cfg['revision'],key='different-test-key')
            assert '未替换原配置' in req('/config',change,500)['error']['message']
        assert g.STORE.read_bytes()==original and list(Path(tmp).iterdir())==[g.STORE]
        assert d['key'].encode() not in g.STORE.read_bytes()
        assert b'id="videoSecret"' in req('/') and b'id="videoMode"' in req('/')
        video=dict(d,key='',revision=cfg['revision'],separate_video=True,video_key='mock-video-private')
        req('/config',dict(video,video_key=''),400)
        cfg=req('/config',video)
        assert cfg['separate_video'] and 'mock-video-private' not in str(cfg)
        assert 'mock-video-private' not in str(req('/config'))
        tok=req('/local-token',{})['token']; assert tok != d['key'] and tok.encode() not in g.STORE.read_bytes()
        auth={'Authorization':'Bearer '+tok}
        api='/v1/images/generations'
        req(api,{},401)
        req('/config',d,409)
        assert req('/v1/models',**auth)['data'][0]['id']=='gpt-image-2'
        req('/config',dict(d,base='https://other.invalid',revision=cfg['revision']),400)
        req(api,{'prompt':'x','model':'wrong'},400,**auth)
        png='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a26kAAAAASUVORK5CYII='
        with patch.object(http.client,'HTTPSConnection') as upstream:
            remote=upstream.return_value; response=remote.getresponse.return_value
            response.status=200;response.read.return_value=json.dumps({'data':[{'b64_json':png}]}).encode()
            with contextlib.redirect_stdout(io.StringIO()) as output:
                assert client.run(SimpleNamespace(setup=False,status=False,prompt='蓝色小岛',size='1024x1024'))==0
            assert Path(output.getvalue().strip()).read_bytes()==base64.b64decode(png)
            method,path,request,headers=remote.request.call_args.args
            assert (method,path)==('POST',api) and headers['Authorization']=='Bearer test-key-123456'
            assert json.loads(request)['model']=='gpt-image-2' and json.loads(request)['prompt']=='蓝色小岛'
            result=req('/draw',dict(revision=cfg['revision'],prompt='湖面',size='1024x1536'))
            assert result==dict(ext='png',data=png)
            assert upstream.call_args.args[0]=='zhituan.club'
            # A failed local video export must never retry a paid image.
            clip_args = SimpleNamespace(setup=False, status=False, clip=True,
                                        motion='impact', silent=False, size='1024x1536',
                                        prompt='晨光')
            count = remote.request.call_count
            with patch.object(client.motion, 'ready', return_value=False):
                try:
                    client.run(clip_args)
                    raise AssertionError('missing preflight')
                except client.motion.Error:
                    assert remote.request.call_count == count
            failure = client.motion.Error('模拟导出失败')
            with patch.object(client.motion, 'ready', return_value=True), \
                    patch.object(client.motion, 'render', side_effect=failure), \
                    contextlib.redirect_stdout(io.StringIO()) as clip_output:
                try:
                    client.run(clip_args)
                    raise AssertionError('video failure was ignored')
                except client.motion.Error as exc:
                    assert '--video' in str(exc)
            assert remote.request.call_count == count + 1
            assert Path(clip_output.getvalue().strip()).read_bytes()==base64.b64decode(png)
            response.status=302;req(api,{'prompt':'x'},502,**auth)
            response.status=401;req(api,{'prompt':'x'},401,**auth)
        cfg=req('/config',dict(d,key='other-test-key',revision=cfg['revision']))
        req(api,{},401,**auth)
        assert g.load()['video_key']=='mock-video-private'
        assert not req('/config',{'clear':True,'revision':cfg['revision']})['saved']
        assert not g.STORE.exists()
        req(api,{},401,**auth)
        print('PASS SETUP DPAPI AUTH GPT_IMAGE_2 CLI_PNG WEB_PNG ROTATE CLEAR WINERROR VERIFY_READBACK KEEP_OLD')
    finally:
        srv.shutdown(); srv.server_close(); t.join()

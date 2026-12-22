"""Local image configuration and OpenAI-compatible non-streaming generation gateway."""
import argparse
import base64
import ctypes as ct
import hmac
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HOST, PORT = '127.0.0.1', 17866
ROOT = f'http://{HOST}:{PORT}'
HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME))
import motion
STORE = Path(os.environ['LOCALAPPDATA']) / 'ZhituanImageDesk' / 'default.dpapi'
LOCK = threading.Lock()
VIDEO_UPLOAD = threading.BoundedSemaphore(1)
MAX_RESULT = 64 * 1024 * 1024


class Error(Exception):
    def __init__(self, message, status=400):
        self.status = status
        super().__init__(message)


class Blob(ct.Structure):
    _fields_ = [('size', ct.c_uint32), ('data', ct.c_void_p)]


def win_code(code):
    return f'（Windows 错误 0x{code & 0xffffffff:08X}）' if code else ''


def dpapi(data, encrypt, *, verifying=False):
    raw = ct.create_string_buffer(data)
    src, dst = Blob(len(data), ct.addressof(raw)), Blob()
    try:
        lib = ct.WinDLL('crypt32.dll', use_last_error=True, winmode=0x800)
        fn = lib.CryptProtectData if encrypt else lib.CryptUnprotectData
        ct.set_last_error(0)
        if not fn(ct.byref(src), None, None, None, None, 1, ct.byref(dst)):
            code = win_code(ct.get_last_error())
            if encrypt:
                raise Error(f'Windows 本机加密失败{code}，未写入密钥。请重新登录日常 Windows 账户，'
                            '从技能目录双击「启动生图工具.cmd」后重试。无需更换 API 密钥。', 500)
            if verifying:
                raise Error(f'新配置解密验证失败{code}，未替换原配置。请检查 Windows 用户配置文件。', 500)
            raise Error(f'已有配置解密失败{code}。请用原 Windows 账户登录；不要删除原配置。', 500)
        return ct.string_at(dst.data, dst.size)
    finally:
        ct.memset(raw, 0, ct.sizeof(raw))
        if dst.data:
            ct.memset(dst.data, 0, dst.size)
            ct.windll.kernel32.LocalFree(ct.c_void_p(dst.data))


def load():
    try:
        data = STORE.read_bytes()
    except FileNotFoundError:
        return dict(key='', base='https://zhituan.club/v1', model='gpt-image-2', token='', revision='')
    except OSError as exc:
        code = win_code(getattr(exc, 'winerror', None))
        raise Error(f'读取本机配置失败{code}。请检查当前账户的文件权限。', 500) from None
    return json.loads(dpapi(data, False))


def store_verified(c):
    # Verify the protected bytes from disk before replacing an existing key.
    data = json.dumps(c).encode()
    encrypted = dpapi(data, True)
    tmp = None
    try:
        STORE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=STORE.parent, delete=False) as f:
            tmp = Path(f.name)
            f.write(encrypted)
        if not hmac.compare_digest(dpapi(tmp.read_bytes(), False, verifying=True), data):
            raise Error('新配置回读不一致，未替换原配置。请检查磁盘。', 500)
        os.replace(tmp, STORE)
        tmp = None
    except OSError as exc:
        code = win_code(getattr(exc, 'winerror', None))
        raise Error(f'写入本机配置失败{code}。请检查当前账户的文件权限和磁盘空间。', 500) from None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    try:
        saved = load()
    except (Error, ValueError) as exc:
        reason = str(exc) if isinstance(exc, Error) else '配置格式异常。'
        raise Error('已写入但回读失败，请刷新页面核对。' + reason, 500) from None
    if saved != c:
        raise Error('写入后配置不一致，请刷新页面确认状态。', 409)
    return public(saved)


def public(c):
    return dict(base=c['base'], model=c['model'], saved=bool(c['key']),
                separate_video=bool(c.get('video_key')),
                ready=bool(c['key'] and c['base'] and c['model']), revision=c['revision'])


def normalize(s):
    if not s:
        return ''
    try:
        u = urlsplit(s)
        if (u.scheme != 'https' or not u.hostname or u.port == 0
                or u.username is not None or '?' in s or '#' in s or '\\' in s
                or not s.isascii() or any(ord(x) < 33 or ord(x) > 126 for x in s)):
            raise ValueError
    except ValueError:
        raise Error('请填写 HTTPS 接口地址，不含密钥、参数或空格。')
    path = u.path.rstrip('/').removesuffix('/images/generations').rstrip('/')
    return 'https://' + u.netloc.lower() + (path or '/v1')


def save(d):
    with LOCK:
        old = load()
        if d.get('revision') != old['revision']:
            raise Error('配置已更新，请刷新页面后重试。', 409)
        if d.get('clear') is True:
            STORE.unlink(missing_ok=True)
            return public(load())
        if not all(isinstance(d.get(k), str) for k in ('key', 'model', 'base')):
            raise Error('配置格式错误。')
        key, model, base = (d[k].strip() for k in ('key', 'model', 'base'))
        base = normalize(base)
        if base != 'https://zhituan.club/v1' or model != 'gpt-image-2':
            raise Error('智团版仅使用智团官方地址和 gpt-image-2。')
        if len(base) > 1024 or len(model) > 180 or not model.isprintable():
            raise Error('请检查接口地址和模型名称。')
        if not key and old['base'] and old['base'] != base:
            raise Error('更换接口地址时，请重新输入对应的密钥。')
        key = key or old['key']
        # Old clients can still rotate the image key without changing video settings.
        separate = d.get('separate_video', bool(old.get('video_key')))
        if type(separate) is not bool or not isinstance(d.get('video_key', ''), str):
            raise Error('请检查视频密钥设置。')
        video_key = d.get('video_key', '').strip()
        if not separate and video_key:
            raise Error('请先选择独立视频密钥。')
        if separate:
            video_key = video_key or old.get('video_key', '')
            if not video_key:
                raise Error('请填写视频分组的密钥。')
        elif not key:
            raise Error('请填写共用密钥。')
        for secret in filter(None, (key, video_key)):
            if not (8 <= len(secret) <= 4096 and secret.isascii() and secret.isprintable() and ' ' not in secret):
                raise Error('请输入完整的 API 密钥，不含 Bearer 前缀或空格。')
            if secret in base or secret in model or secret == old['token']:
                raise Error('请将服务商密钥只填入 API 密钥栏。')
        token = old['token'] if old['key'] == key else 'img-' + secrets.token_urlsafe(32)
        c = dict(base=base, model=model, key=key, token=token if key else '',
                 video_key=video_key, revision=secrets.token_hex(16))
        return store_verified(c)


def generate(c, body):
    if c['base'] != 'https://zhituan.club/v1' or c['model'] != 'gpt-image-2':
        raise Error('配置不匹配，请在控制台重新配置。', 409)
    if not public(c)['ready']:
        raise Error('请先在本地控制台补齐密钥、接口地址和模型。', 503)
    if not isinstance(body.get('prompt'), str) or not body['prompt'].strip():
        raise Error('请填写图片提示词。')
    if body.get('stream') or type(body.get('n', 1)) is not int or not 1 <= body.get('n', 1) <= 10:
        raise Error('仅支持非流式请求，每次 1 至 10 张。')
    if body.get('model') and body['model'] not in ('default', c['model']):
        raise Error('模型与本地配置不同，请使用 default 或控制台中的模型名。')
    body = dict(body, model=c['model'])
    u = urlsplit(c['base'])
    con = http.client.HTTPSConnection(u.hostname, u.port, timeout=240)
    try:
        con.request('POST', u.path + '/images/generations', json.dumps(body).encode(),
                    {'Authorization': 'Bearer '+c['key'], 'Content-Type': 'application/json'})
        resp = con.getresponse()
        if resp.status != 200:
            info = {400:'请检查模型和请求参数', 401:'请检查服务商密钥', 402:'请检查账户余额',
                    403:'请检查模型权限', 404:'请检查接口地址或模型', 429:'请检查额度或稍后重试'}
            raise Error(f'服务商 HTTP {resp.status}：'+info.get(resp.status, '请求未成功，未跟随跳转。'),
                        resp.status if 400 <= resp.status < 600 else 502)
        data = resp.read(MAX_RESULT + 1)
        if len(data) > MAX_RESULT or c['key'].encode() in data:
            raise Error('上游返回异常，已拦截。', 502)
        obj = json.loads(data)
        if (not isinstance(obj, dict) or not isinstance(obj.get('data'), list) or not obj['data']
                or not all(isinstance(i, dict) and (i.get('b64_json') or i.get('url')) for i in obj['data'])):
            raise Error('请确认服务商支持同步 Images API，返回 data 中的图片或链接。', 502)
        return obj
    except TimeoutError:
        raise Error('上游超时，请先检查服务商任务记录，避免重复扣费。', 504)
    except (OSError, http.client.HTTPException, ValueError):
        raise Error('未收到有效生图响应，请检查网络与服务商接口地址。', 502)
    finally:
        con.close()


HEALTH = {'service':'zhituan-desk','version':2}
ANIMATION_MODEL = 'gpt-image-2.6'
ANIMATION_PATH = '/v1/images/animation'
ANIMATION_SIZES = ('auto', '1024x1024', '1024x1536', '1536x1024')


def animate(c, request):
    """One synchronous Images call. Never use the video group or retry without input."""
    if c['base'] != 'https://zhituan.club/v1' or not c['key']:
        raise Error('请先配置智团图片密钥。', 409)
    prompt, mode = request.get('prompt'), request.get('mode')
    frames, seconds, size = (request.get(k) for k in ('frames', 'seconds', 'size'))
    if (not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 12000
            or type(seconds) is not int or not 1 <= seconds <= 6
            or type(frames) is not int or not 2 <= frames <= min(30, seconds * 20)
            or size not in ANIMATION_SIZES or mode not in ('text', 'edit')
            or ('image' in request) != (mode == 'edit')):
        raise Error('请检查动画模式、图片、提示词、尺寸、帧数和时长。')
    fields = dict(model=ANIMATION_MODEL, output_format='gif', n=1, size=size,
                  frame_count=frames, frame_duration_ms=round(seconds*1000/frames),
                  prompt=f'Create a single continuous {seconds}-second animated GIF, not a grid or storyboard. '
                         'Use small, evenly spaced changes in motion and keep the subject consistent. '
                         + ('Animate the supplied image, preserving its subject. ' if mode == 'edit' else '')
                         + prompt.strip())
    if not motion.ready():
        raise Error('请先安装视频组件，用于验证动图和转码。未提交。', 409)
    if mode == 'edit':
        if not isinstance(request['image'], str):
            raise Error('缺少动画原图。')
        image = base64.b64decode(request['image'], validate=True)
        ext = motion.validate_still(image)
        boundary = secrets.token_hex(24)
        body = b''.join((f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
                         ).encode() for k,v in fields.items())
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="input.{ext}"\r\n'
                 f'Content-Type: image/{ext}\r\n\r\n').encode() + image + f'\r\n--{boundary}--\r\n'.encode()
        mime = 'multipart/form-data; boundary=' + boundary
        path = '/v1/images/edits'
    else:
        body, mime, path = json.dumps(fields).encode(), 'application/json', '/v1/images/generations'
    conn = http.client.HTTPSConnection('zhituan.club', timeout=360)
    try:
        conn.request('POST', path, body, {'Authorization':'Bearer '+c['key'], 'Content-Type':mime})
        res = conn.getresponse()
        if res.status != 200:
            raise Error(f'智团动画 HTTP {res.status}，请核对图片分组及 GIF 参数。未重试。', 502)
        data = res.read(MAX_RESULT+1)
        if len(data) > MAX_RESULT or c['key'].encode() in data:
            raise Error('动画响应异常，已拦截。请核对用量。', 502)
        if not data.startswith((b'GIF87a',b'GIF89a')):
            items = json.loads(data)['data']
            if not isinstance(items,list) or len(items) != 1:
                raise ValueError
            data = base64.b64decode(items[0]['b64_json'].split(',')[-1], validate=True)
        if not data.startswith((b'GIF87a',b'GIF89a')) or c['key'].encode() in data:
            raise Error('智团未返回有效 GIF，未转为静图运镜。请先核对用量。', 502)
        return dict(gif=base64.b64encode(data).decode('ascii'))
    except (ValueError, KeyError, IndexError, AttributeError, TypeError, OSError,
            http.client.HTTPException, RecursionError):
        raise Error('智团动画超时或未返回内嵌 GIF。请核对用量，不要重复提交。', 502) from None
    finally:
        conn.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, obj, status=200, mime='application/json'):
        data = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime if mime == 'video/mp4' else mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; frame-ancestors 'none'; form-action 'none'; base-uri 'none'; object-src 'none'")
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def route(self):
        self.connection.settimeout(10)
        origin = f'http://{HOST}:{self.server.server_port}'
        if ('http://'+self.headers.get('Host','') != origin or self.headers.get('Origin',origin) != origin
                or self.headers.get('Sec-Fetch-Site', 'none') not in ('same-origin','none') and self.path != '/'):
            raise Error('仅限本机同源访问。', 403)
        if self.command == 'GET':
            assets = {'/': ('index.html','text/html'), '/app.js':('app.js','text/javascript'), '/style.css':('style.css','text/css')}
            if self.path in assets:
                name, mime = assets[self.path]
                return self.send((HOME / name).read_bytes(), mime=mime)
            if self.path == '/health':
                return self.send(HEALTH)
            if self.path == '/animation/status':
                # Advertise the route without changing /health for older clients.
                return self.send({'path': ANIMATION_PATH, 'model': ANIMATION_MODEL})
            if self.path == '/config':
                return self.send(public(load()))
            if self.path == '/video/status':
                return self.send({'ready': motion.ready()})
        if self.path.startswith('/v1/'):
            c = load()
            if not c['token'] or not hmac.compare_digest(self.headers.get('Authorization','').encode(), ('Bearer '+c['token']).encode()):
                raise Error('请在控制台复制本地令牌作为 API Key。', 401)
            if self.path == '/v1/models' and self.command == 'GET':
                models = [dict(id=c['model'],object='model',owned_by='local')] if c['model'] else []
                return self.send(dict(object='list', data=models))
        elif self.headers.get('Sec-Fetch-Site') != 'same-origin' or self.headers.get('Origin') != origin or self.headers.get('X-Image-Desk') != '1':
            raise Error('请从本机控制台操作。', 403)
        if self.path == '/video/render' and self.command == 'POST':
            if self.headers.get_content_type() != 'application/octet-stream':
                raise Error('请选择本机图片。', 415)
            size = int(self.headers.get('Content-Length','0'))
            if not 0 < size <= motion.MAX_INPUT:
                raise Error('请选择 24 MB 以内的图片。', 413)
            if not VIDEO_UPLOAD.acquire(blocking=False):
                raise Error('本机正在导出其他短片，请稍后再试。', 409)
            try:
                data = self.rfile.read(size)
                if len(data) != size:
                    raise Error('图片传输不完整。')
                style = self.headers.get('X-Motion', 'impact')
                silent = self.headers.get('X-Silent', '0') == '1'
                return self.send(motion.render(data, style, silent), mime='video/mp4')
            finally:
                VIDEO_UPLOAD.release()
        if self.command != 'POST' or self.headers.get_content_type() != 'application/json':
            raise Error('请提交 JSON。', 415)
        length = int(self.headers.get('Content-Length','0'))
        limit = 33*1024*1024 if self.path == ANIMATION_PATH else 512*1024
        if not 0 < length <= limit:
            raise Error('请求大小不正确。', 413)
        d = json.loads(self.rfile.read(length))
        if not isinstance(d,dict):
            raise Error('请提交 JSON 对象。')
        if self.path == '/video/install':
            if d != {'confirm': 'download-ffmpeg'}:
                raise Error('请先确认下载视频组件。')
            motion.install()
            return self.send({'ready': motion.ready()})
        if self.path == '/config':
            return self.send(save(d))
        if self.path == '/draw':
            import base64
            from desk_client import fetch_image
            c = load()
            if d.get('revision') != c['revision']:
                raise Error('配置已更新，请刷新页面。', 409)
            if d.get('size') not in ('1024x1024','1024x1536','1536x1024'):
                raise Error('请选择图片尺寸。')
            result = generate(c,dict(prompt=d.get('prompt'),n=1,size=d['size']))
            try:
                image, ext = fetch_image(result['data'][0])
            except Exception:
                raise Error('上游已响应，但图片下载失败，请先查智团用量，不要重复提交。',502)
            return self.send(dict(ext=ext, data=base64.b64encode(image).decode('ascii')))
        if self.path == '/local-token':
            return self.send({'token':load()['token']})
        if self.path == '/v1/images/generations':
            return self.send(generate(c,d))
        if self.path == ANIMATION_PATH:
            if not VIDEO_UPLOAD.acquire(blocking=False):
                raise Error('已有动画任务，未重复提交。', 409)
            try:
                return self.send(animate(c,d))
            finally:
                VIDEO_UPLOAD.release()
        raise Error('路径不存在。', 404)

    def handle_request(self):
        try:
            self.route()
        except (Error, motion.Error) as e:
            self.send({'error':{'message':str(e)}},e.status)
        except (ValueError, RecursionError):
            self.send({'error':{'message':'数据格式无效。'}},400)
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception:
            self.send({'error':{'message':'本地服务异常，请检查加密存储和文件权限。'}},500)

    do_GET = do_POST = handle_request


class Server(ThreadingHTTPServer):
    allow_reuse_address = False
    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def service():
    conn = http.client.HTTPConnection(HOST, PORT, timeout=2)
    try:
        conn.request('GET', '/health')
        response = conn.getresponse()
        if response.status == 200:
            return json.loads(response.read(300))
    except (ValueError, OSError, http.client.HTTPException, RecursionError):
        return None
    finally:
        conn.close()


def running():
    return service() == HEALTH


def open_page(*, first_use=False):
    import subprocess
    url = ROOT + ('/#first-use' if first_use else '/')
    chrome = Path(os.environ['ProgramFiles'])/'Google/Chrome/Application/chrome.exe'
    if chrome.is_file():
        subprocess.Popen([str(chrome), url])
    else:
        os.startfile(url)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--open',action='store_true')
    args = parser.parse_args()
    try:
        srv = Server((HOST,PORT), Handler)
    except OSError:
        if not running():
            if args.open:
                ct.windll.user32.MessageBoxW(None,'17866 端口被其他程序占用，请检查后重试。','生图控制台',16)
            raise SystemExit(1)
        if args.open:
            open_page()
    else:
        if args.open:
            threading.Timer(0.25,open_page).start()
        with srv:
            srv.serve_forever()

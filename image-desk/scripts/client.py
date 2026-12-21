"""Command line client: start the gateway on demand and generate one picture."""
import argparse
import base64
import http.client
import ipaddress
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit
# Embedded Python ignores PYTHONPATH and the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gateway as g
from desktop import create_shortcut


def start():
    if not g.running():
        subprocess.Popen([str(Path(sys.executable).with_name('pythonw.exe')), '-I', '-B', str(g.HOME / 'gateway.py')],
                         creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            time.sleep(.1)
            if g.running():
                return
        raise g.Error('启动失败，请检查 17866 是否已被其他版本占用。如有冲突，请重启 Windows 后再试。')


def fetch_image(item):
    if item.get('b64_json'):
        data = base64.b64decode(item['b64_json'],validate=True)
    else:
        u = urlsplit(item['url'])
        if (u.scheme != 'https' or not u.hostname or u.username or u.port not in (None,443)
                or not all(ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(u.hostname,443))):
            raise g.Error('图片链接不是公共 HTTPS 地址。')
        con = http.client.HTTPSConnection(u.hostname,timeout=60)
        try:
            con.request('GET', (u.path or '/') + ('?'+u.query if u.query else ''))
            r = con.getresponse()
            if r.status != 200:
                raise g.Error('图片链接下载失败。')
            data = r.read(g.MAX_RESULT+1)
        finally:
            con.close()
    if len(data) > g.MAX_RESULT:
        raise g.Error('图片超过 64 MB。')
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return data, 'png'
    if data.startswith(b'\xff\xd8\xff'):
        return data, 'jpg'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return data, 'webp'
    raise g.Error('未收到 PNG、JPEG 或 WebP 图片。')


def run(args):
    start()
    if args.setup:
        g.open_page()
        if not create_shortcut():
            print('桌面快捷方式未创建，下次仍可双击技能目录中的“启动生图工具.cmd”。')
        print('已请求打开智团生图控制台：'+g.ROOT+'/')
        return 0
    cfg = g.load()
    if not g.public(cfg)['ready']:
        print('配置待补全，请打开 '+g.ROOT+'/')
        return 2
    if args.status:
        print('配置已保存，本地端口 17866 在线。未调用上游。')
        return 0
    body = {'model':'default','prompt':args.prompt,'n':1}
    if args.size:
        body['size'] = args.size
    con = http.client.HTTPConnection(g.HOST,g.PORT,timeout=265)
    try:
        con.request('POST','/v1/images/generations',json.dumps(body).encode(),
                    {'Authorization':'Bearer '+cfg['token'],'Content-Type':'application/json'})
        r = con.getresponse()
        result = json.loads(r.read())
        if r.status != 200:
            raise g.Error(result['error']['message'])
    finally:
        con.close()
    data, ext = fetch_image(result['data'][0])
    out = Path.cwd() / 'output' / 'imagegen'
    out.mkdir(parents=True, exist_ok=True)
    file = out / (time.strftime('%Y%m%d-%H%M%S-') + secrets.token_hex(4)+'.'+ext)
    with file.open('xb') as fp:
        fp.write(data)
    print(file)
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--setup', action='store_true')
    group.add_argument('--status', action='store_true')
    group.add_argument('--prompt')
    group.add_argument('--prompt-file', type=Path)
    parser.add_argument('--size')
    try:
        args = parser.parse_args()
        if args.prompt_file:
            args.prompt = args.prompt_file.read_text(encoding='utf-8-sig').strip()
            if not args.prompt:
                raise g.Error('提示词文件为空。')
        sys.exit(run(args))
    except g.Error as exc:
        sys.exit(str(exc))
    except (ValueError, OSError, http.client.HTTPException, KeyError, TypeError):
        sys.exit('请求或下载失败，请检查本机连接、图片响应及服务商记录。')

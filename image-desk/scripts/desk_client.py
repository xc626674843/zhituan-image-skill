"""Image gateway, Zhituan cloud video jobs and explicit local clip commands."""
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
import motion
import cloud_jobs
import sqlite3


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


def report(args, message, **fields):
    """One UTF-8 JSON line per event in desktop mode, no prompt or credentials."""
    if getattr(args, 'desktop', False):
        print(json.dumps(fields, ensure_ascii=False), flush=True)
    else:
        print(message)


def media(args, file, kind):
    if not file.is_file() or not file.stat().st_size:
        raise g.Error('没有生成有效文件，请检查项目目录。')
    report(args, file, event='media', kind=kind, path=file.absolute().as_posix())


def export_clip(data, args):
    clip = motion.render(data, args.motion, args.silent)
    out = Path.cwd() / 'output' / 'video'
    out.mkdir(parents=True, exist_ok=True)
    file = out / (time.strftime('%Y%m%d-%H%M%S-') + secrets.token_hex(4) + '.mp4')
    with file.open('xb') as fp:
        fp.write(clip)
    media(args, file, 'video')


def run(args):
    if any(getattr(args, k, None) for k in ('cloud_status','cloud_models','cloud_video_file','jobs','resume')):
        return cloud_jobs.run(args, report)
    # Local clips must work before configuration, even without a running gateway.
    if getattr(args, 'video_status', False) or getattr(args, 'install_video', False):
        if getattr(args, 'install_video', False):
            motion.install()
        if not motion.ready():
            report(args, '视频组件未就绪。确认后运行 --install-video。',
                   event='video_status', ready=False)
            return 3
        report(args, '视频组件已就绪。支持离线导出 3 秒竖屏 MP4。',
               event='video_status', ready=True)
        return 0
    if getattr(args, 'video', None) is not None:
        try:
            if not args.video.is_file():
                raise motion.Error('请选择一张本地图片文件。')
            with args.video.open('rb') as f:
                data = f.read(motion.MAX_INPUT + 1)
            export_clip(data, args)
        except OSError:
            raise motion.Error('请检查源图、输出目录权限和可用空间。') from None
        return 0
    if getattr(args, 'clip', False) and not motion.ready():
        raise motion.Error('视频组件未就绪，请先运行 --install-video。未发起生图请求。')
    start()
    if args.setup:
        g.open_page()
        if not getattr(args, 'desktop', False) and not create_shortcut():
            print('桌面快捷方式未创建，下次仍可双击技能目录中的“启动生图工具.cmd”。')
        report(args, '已请求打开智团生图控制台：'+g.ROOT+'/', event='setup', url=g.ROOT+'/')
        return 0
    cfg = g.load()
    if not g.public(cfg)['ready']:
        report(args, '配置待补全，请打开 '+g.ROOT+'/', event='image_status', ready=False)
        return 2
    if args.status:
        report(args, '配置已保存，本地端口 17866 在线。未调用上游。',
               event='image_status', ready=True)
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
    media(args, file, 'image')
    if getattr(args, 'clip', False):
        try:
            export_clip(data, args)
        except (motion.Error, OSError) as exc:
            reason = str(exc) if isinstance(exc, motion.Error) else '请检查输出目录权限与空间。'
            raise motion.Error('原图已保存。'+reason+' 只需用 --video 处理原图，不要重复生图。') from None
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--desktop', action='store_true', help='供 Codex 对话调用，逐行返回状态和绝对路径，不创建桌面快捷方式')
    group = parser.add_mutually_exclusive_group(required=True)
    cloud_jobs.arguments(group, parser)
    group.add_argument('--setup', action='store_true')
    group.add_argument('--status', action='store_true')
    group.add_argument('--prompt')
    group.add_argument('--prompt-file', type=Path)
    group.add_argument('--video-status', action='store_true', help='只检查本地视频组件')
    group.add_argument('--install-video', action='store_true', help='从 PyPI 下载并校验视频组件')
    group.add_argument('--video', type=Path, help='将一张本地图片导出为 3 秒竖屏 MP4')
    parser.add_argument('--clip', action='store_true', help='生成一张付费图片并在本地制作短片')
    parser.add_argument('--motion', choices=('impact', 'gentle'))
    parser.add_argument('--silent', action='store_true')
    parser.add_argument('--size')
    try:
        args = parser.parse_args()
        cloud_jobs.validate(args, parser)
        if args.clip and not (args.prompt or args.prompt_file):
            parser.error('--clip 必须与 --prompt 或 --prompt-file 搭配')
        if args.clip and not args.size:
            args.size = '1024x1536'
        if not (args.video or args.clip) and (args.motion or args.silent):
            parser.error('--motion 和 --silent 仅限 --video 或 --clip 使用')
        if args.size and not (args.prompt or args.prompt_file):
            parser.error('--size 仅限生图使用')
        args.motion = args.motion or 'impact'
        if args.prompt_file:
            args.prompt = args.prompt_file.read_text(encoding='utf-8-sig').strip()
            if not args.prompt:
                raise g.Error('提示词文件为空。')
        sys.exit(run(args))
    except (g.Error, motion.Error) as exc:
        sys.exit(str(exc))
    except sqlite3.Error:
        sys.exit('本地视频记录不可用，请核对任务，不要重复提交。')
    except (ValueError, OSError, http.client.HTTPException, KeyError, TypeError):
        sys.exit('请求或下载失败，请检查本机连接、图片响应及服务商记录。')

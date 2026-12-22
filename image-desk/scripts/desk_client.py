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
    service = g.service()
    if service != g.HEALTH:
        if service == {'service':'image-desk','version':1}:
            raise g.Error('17866 正在运行旧通用版 Image Desk。请正常重启电脑后先启动智团版，'
                          '在新版设置页保存自己的图片密钥。两版配置彼此独立。')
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


def has_animation_route():
    conn = http.client.HTTPConnection(g.HOST, g.PORT, timeout=3)
    try:
        conn.request('GET', '/animation/status')
        res = conn.getresponse()
        supported = res.status == 200 and json.loads(res.read(512)) == {
            'path': g.ANIMATION_PATH, 'model': g.ANIMATION_MODEL}
    except (ValueError, OSError, http.client.HTTPException, RecursionError):
        supported = False
    finally:
        conn.close()
    return supported


def image_ready(cfg):
    return bool(g.public(cfg)['ready'] and cfg['token'] and cfg['base'] == 'https://zhituan.club/v1')


def prepare(args, timeout=180):
    """First-use handoff for an explicit creation request. Never generates or installs."""
    start()
    animation = args.prepare == 'animation'
    if animation and not has_animation_route():
        raise g.Error('17866 未加载动画接口，请正常重启后先启动新版智团技能。')
    if not image_ready(g.load()):
        g.open_page(first_use=True)
        report(args, '请在本机页面保存图片密钥，最多等待 3 分钟。', event='setup',
               url=g.ROOT+'/#first-use', wait_seconds=timeout)
        deadline = time.monotonic() + timeout
        while not image_ready(g.load()):
            if time.monotonic() >= deadline:
                report(args, '等待超时，未提交生成。', event='prepare', ready=False, reason='missing_image_key')
                return 2
            time.sleep(1)
        if not g.running():
            raise g.Error('本机服务已断开，未提交生成。')
    if animation and not motion.ready():
        report(args, '请先确认安装约 39 MB 转码组件。', event='prepare', ready=False, reason='missing_converter')
        return 3
    report(args, '本机配置就绪，未提交生成。', event='prepare', ready=True, mode=args.prepare)
    return 0


def animation_status(args):
    start()
    supported = has_animation_route()
    cfg = g.load()
    configured = image_ready(cfg)
    component = motion.ready()
    if not supported:
        code, msg = 1, '17866 未确认新版动画接口，请正常重启后先启动新版智团技能。'
    elif not configured:
        code, msg = 2, '请在本机设置页保存 GPT 图像全能组图片密钥。'
    elif not component:
        code, msg = 3, '图片密钥已保存，首次使用需安装本机转码组件。'
    else:
        code, msg = 0, '图片动画本机配置就绪，尚未验证智团权限。'
    report(args, msg, event='animation_status', ready=code == 0, image_configured=configured,
           gateway_ready=supported, converter_ready=component, model=g.ANIMATION_MODEL,
           upstream_checked=False, detail=msg)
    return code


def animation_request(args, seconds):
    edit = args.animate_image is not None
    prompt_path = args.animation_prompt if edit else args.animate_text
    prompt = prompt_path.read_text(encoding='utf-8-sig').strip()
    if not 1 <= len(prompt) <= 12000:
        raise g.Error('请使用 1 到 12000 字的动画描述。')
    body = dict(mode='edit' if edit else 'text', prompt=prompt,
                frames=args.gif_frames or 5*seconds, size=args.gif_size or 'auto', seconds=seconds)
    if edit:
        if not args.animate_image.is_file():
            raise g.Error('找不到要做动画的图片，未提交。')
        with args.animate_image.open('rb') as f:
            data = f.read(motion.MAX_INPUT+1)
        motion.image_type(data)
        body['image'] = base64.b64encode(data).decode('ascii')
    start()
    cfg = g.load()
    if not g.public(cfg)['ready']:
        raise g.Error('需要配置智团图片密钥；不会使用视频密钥。')
    con = http.client.HTTPConnection(g.HOST, g.PORT, timeout=470)
    try:
        con.request('POST',g.ANIMATION_PATH,json.dumps(body).encode(),
                    {'Authorization':'Bearer '+cfg['token'],'Content-Type':'application/json'})
        res = con.getresponse()
        if res.status == 404:
            raise g.Error('当前 17866 服务未加载动画接口，请正常重启新版 Image Desk 后再试。')
        result = json.loads(res.read(90*1024*1024))
        if res.status != 200:
            raise g.Error(result['error']['message'])
        return base64.b64decode(result['gif'],validate=True)
    except (ValueError, OSError, KeyError, TypeError, http.client.HTTPException):
        raise g.Error('动画响应异常，未重试。请先核对智团用量。') from None
    finally:
        con.close()


def animation(args):
    if not motion.ready():
        report(args, '请先安装动画验证和转码组件。未提交。',event='video_status',ready=False)
        return 3
    seconds = args.gif_seconds or 3
    local = args.gif_to_mp4 is not None
    if local:
        with args.gif_to_mp4.open('rb') as f:
            data = f.read(g.MAX_RESULT+1)
    else:
        data = animation_request(args, seconds)
    try:
        info = motion.inspect_gif(data)
    except motion.Error as exc:
        if local:
            raise
        raise g.Error(f'{exc} 智团已响应，请核对用量，未重试。') from None
    out = Path.cwd()/'output'/'video'
    out.mkdir(parents=True, exist_ok=True)
    stem = 'animation-' + secrets.token_hex(8)
    meta = dict(source='local-gif' if local else 'zhituan-images', **info)
    if not local:
        meta.update(requested_model=g.ANIMATION_MODEL, mode='edit' if args.animate_image else 'text',
                    requested_frames=args.gif_frames or 5*seconds, requested_size=args.gif_size or 'auto')
        gif = out/(stem+'.gif')
        with gif.open('xb') as f:
            f.write(data)
        report(args,gif,event='media',kind='gif',path=gif.as_posix(),**meta)
    try:
        mp4 = out/(stem+'.mp4')
        clip = motion.convert_gif(data, info, seconds)
        with mp4.open('xb') as f:
            f.write(clip)
    except (motion.Error, OSError) as exc:
        raise g.Error('请保留原 GIF，仅用 --gif-to-mp4 重新转码，不要重复提交。') from exc
    report(args,mp4,event='media',kind='video',path=mp4.as_posix(),seconds=seconds,**meta)
    return 0


def run(args):
    if getattr(args, 'prepare', None):
        return prepare(args)
    if getattr(args, 'animation_status', False):
        return animation_status(args)
    if any(getattr(args,k,None) for k in ('animate_image','animate_text','gif_to_mp4')):
        return animation(args)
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
    group.add_argument('--prepare', choices=('image','animation'), help='创作前检查；仅缺图片密钥时打开本机页并等待保存')
    group.add_argument('--animation-status', action='store_true', help='仅检查本机图片密钥、动画接口和转码组件')
    group.add_argument('--animate-image', type=Path, help='智团图片编辑：原图转 GIF 和 MP4')
    group.add_argument('--animate-text', type=Path, help='智团图片生成：从描述文件请求 GIF 和 MP4')
    group.add_argument('--gif-to-mp4', type=Path, help='只验证并转码已有 GIF，不调用智团')
    parser.add_argument('--animation-prompt', type=Path, help='图生动画描述文件')
    parser.add_argument('--gif-frames', type=int)
    parser.add_argument('--gif-size', choices=g.ANIMATION_SIZES)
    parser.add_argument('--gif-seconds', type=int, choices=range(1,7))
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
        if bool(args.animate_image) != bool(args.animation_prompt):
            parser.error('--animate-image 必须和 --animation-prompt 同时使用')
        if not (args.animate_image or args.animate_text):
            if args.gif_frames is not None or args.gif_size or (args.gif_seconds and not args.gif_to_mp4):
                parser.error('帧数和尺寸限动画请求，时长限动画或 GIF 转码')
        if args.gif_frames is not None and not 2 <= args.gif_frames <= min(30,20*(args.gif_seconds or 3)):
            parser.error('请求 2–30 帧，且每秒不超过 20 帧')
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

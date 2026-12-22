"""Local 3-second portrait clips. Never imports credentials or a network gateway."""
from contextlib import contextmanager
import hashlib
import http.client
import math
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile
import threading
import wave
import zipfile

# Fixed imageio-ffmpeg Windows x64 wheel. Only the verified executable is extracted.
WHEEL = ('/packages/d9/07/73b19acba7237928a8199c5526d9370b842bf51db457c4cbe835d7d2b9cd/'
         'imageio_ffmpeg-0.8.2-py3-none-win_amd64.whl')
WHEEL_BYTES = 38893844
WHEEL_HASH = 'c5d528e1daa9c17c71d7a600c31e1a0983ca739a20dd014159b2b7431b0b1ea7'
MEMBER = 'imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe'
EXE_BYTES = 105423872
EXE_HASH = '3256173f3f8bffd7df12227c68adf68025edb1832273a9530688a7bb1ed8edec'
EXE = Path(os.environ['LOCALAPPDATA']) / 'ZhituanImageDesk' / 'video' / Path(MEMBER).name
MAX_INPUT = 24 * 1024 * 1024
MAX_OUTPUT = 32 * 1024 * 1024
LOCK = threading.Lock()


class Error(Exception):
    def __init__(self, message, status=400):
        self.status = status
        super().__init__(message)


@contextmanager
def job():
    if not LOCK.acquire(blocking=False):
        raise Error('本机正在处理其他视频任务，请稍后再试。', 409)
    try:
        yield
    finally:
        LOCK.release()


def ready():
    try:
        if EXE.is_symlink() or EXE.stat().st_size != EXE_BYTES:
            return False
        with EXE.open('rb') as f:
            return hashlib.file_digest(f, 'sha256').hexdigest() == EXE_HASH
    except OSError:
        return False


def copy_verified(source, target, size, sha):
    digest = hashlib.sha256()
    with target.open('xb') as out:
        while size:
            chunk = source.read(min(1024*256, size))
            if not chunk:
                break
            digest.update(chunk)
            out.write(chunk)
            size -= len(chunk)
    if size or source.read(1) or digest.hexdigest() != sha:
        raise Error('视频组件校验失败，未启用。请更新技能后重试。', 502)


def install():
    """Explicit opt-in only. No pip, redirects, PATH changes or archive extraction."""
    with job():
        if ready():
            return
        try:
            EXE.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=EXE.parent) as tmp:
                package = Path(tmp) / 'download.whl'
                binary = Path(tmp) / 'ffmpeg.exe'
                conn = http.client.HTTPSConnection('files.pythonhosted.org', timeout=45)
                try:
                    conn.request('GET', WHEEL)
                    response = conn.getresponse()
                    if response.status != 200:
                        raise Error('视频组件下载失败，请检查 PyPI 连接或更新技能。', 502)
                    copy_verified(response, package, WHEEL_BYTES, WHEEL_HASH)
                finally:
                    conn.close()
                with zipfile.ZipFile(package) as archive, archive.open(MEMBER) as exe:
                    copy_verified(exe, binary, EXE_BYTES, EXE_HASH)
                os.replace(binary, EXE)
        except (OSError, KeyError, zipfile.BadZipFile, http.client.HTTPException):
            raise Error('视频组件未安装。请检查网络、磁盘空间和目录权限。', 502) from None


def image_type(data):
    if not 0 < len(data) <= MAX_INPUT:
        raise Error('请选择 24 MB 以内的图片。', 413)
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if data.startswith(b'\xff\xd8\xff'):
        return 'mjpeg'
    if data.startswith(b'RIFF') and data[8:12] == b'WEBP':
        return 'webp'
    raise Error('请选择 PNG、JPEG 或静态 WebP 图片。')


def soundtrack(path, impact):
    """Stereo wind, an airy swell and (for the punch-in) a decaying low drum."""
    rng = random.Random(8848)
    rate = 48000
    pcm = bytearray(3 * rate * 4)
    left = right = 0.
    for i in range(3 * rate):
        t = i / rate
        u = max(0., t - .63)
        fade = min(1., t/.055, (3.-t)/.42)
        swell = math.exp(-((t-.49)/.26)**2)
        air = (.19 + .36*swell) if impact else .14
        left = .936*left + .064*rng.uniform(-1, 1)
        right = .936*right + .064*rng.uniform(-1, 1)
        drum = 0.
        if impact:
            drum = (.48*math.sin(math.tau*(49*u + 4.1*(1-math.exp(-21*u))))
                    + .19*math.sin(math.tau*98*u)) * min(1., u/.012) * math.exp(-2.42*u)
        tone = .066*math.sin(math.tau*146.832*t) + .038*math.sin(math.tau*220*t)
        body = drum + tone*min(1.,t/.85)
        a = 23800*fade
        struct.pack_into('<hh', pcm, i*4, round(a*(body+air*left)), round(a*(body+air*right)))
    with wave.open(str(path), 'wb') as wav:
        wav.setparams((2, 2, rate, 0, 'NONE', ''))
        wav.writeframes(pcm)


def filters(style):
    if style == 'impact':
        zoom = '1+0.25*(1-pow(1-on/89,3))+0.07*on/89'
        lift = ",eq=brightness='-0.052*max(0,1-n/22)+0.05*exp(-pow((n-19)/5,2))':eval=frame"
    else:
        zoom = '1+0.12*on/89'
        lift = ''
    return ("crop=w='min(iw,ih*9/16)':h='min(ih,iw*16/9)',"
            "scale=2160:3840:flags=lanczos,setsar=1,format=yuv444p,"
            f"zoompan=z='{zoom}':x='(iw-iw/zoom)*0.5':y='(ih-ih/zoom)*0.33':"
            "d=90:s=1080x1920:fps=30" + lift + ",setsar=1,format=yuv420p")


def render(data, style='impact', silent=False):
    if style not in ('impact', 'gentle') or type(silent) is not bool:
        raise Error('请选择有效的运镜和声音选项。')
    codec = image_type(data)
    with job():
        if not ready():
            raise Error('请先安装或修复视频组件。', 409)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'clip.mp4'
            sound = Path(tmp) / 'sound.wav'
            cmd = [str(EXE), '-nostdin', '-v', 'error', '-xerror', '-max_alloc', '268435456',
                   '-protocol_whitelist', 'pipe', '-f', 'image2pipe', '-c:v', codec,
                   '-max_pixels', '25000000', '-i', 'pipe:0']
            if not silent:
                soundtrack(sound, style == 'impact')
                cmd += ['-i', str(sound), '-map', '0:v:0', '-map', '1:a:0',
                        '-c:a', 'aac', '-b:a', '192k']
            else:
                cmd += ['-map', '0:v:0', '-an']
            cmd += ['-t', '3.000', '-vf', filters(style), '-c:v', 'libx264', '-threads', '4',
                    '-preset', 'veryfast', '-crf', '16', '-maxrate', '24M', '-bufsize', '24M',
                    '-movflags', '+faststart', '-map_metadata', '-1', '-n', str(out)]
            try:
                proc = subprocess.run(cmd, input=data, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, cwd=tmp, timeout=120,
                                      creationflags=subprocess.CREATE_NO_WINDOW)
            except subprocess.TimeoutExpired:
                raise Error('导出超过 120 秒，请缩小图片后再试。', 504) from None
            except OSError:
                raise Error('视频组件启动失败，请检查系统权限。', 500) from None
            if proc.returncode or not out.is_file() or not 0 < out.stat().st_size <= MAX_OUTPUT:
                raise Error('导出失败。请使用完整的静态图片，像素不超过 2500 万。', 422)
            return out.read_bytes()

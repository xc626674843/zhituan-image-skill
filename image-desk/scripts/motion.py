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


def _decode(data, codec, options):
    if not ready():
        raise Error('请先确认安装视频组件，以便检查图片和导出 MP4。', 409)
    cmd = [str(EXE), '-nostdin', '-v', 'error', '-xerror', '-max_alloc', '268435456',
           '-protocol_whitelist', 'pipe', '-max_pixels', '25000000']
    if codec == 'gif':
        cmd += ['-f', 'gif', '-ignore_loop', '1']
    else:
        cmd += ['-f', 'image2pipe', '-c:v', codec]
    try:
        result = subprocess.run(cmd + ['-i','pipe:0','-an'] + options, input=data,
                                capture_output=True, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        raise Error('图片解码或转码超时，或组件不可用。') from None
    if result.returncode or result.stderr:
        raise Error('图片不完整、尺寸超限或转码失败。')
    return result.stdout


def validate_still(data):
    codec = image_type(data)
    if ((codec == 'png' and (not data.endswith(b'IEND\xaeB\x60\x82') or b'acTL' in data[:1024]))
            or (codec == 'mjpeg' and not data.endswith(b'\xff\xd9'))
            or (codec == 'webp' and (len(data) != int.from_bytes(data[4:8],'little') + 8
                                     or b'ANIM' in data[:64]))):
        raise Error('请使用完整的静态图片。')
    result = _decode(data, codec, ['-frames:v','1','-f','framehash','pipe:1'])
    if not any(x.startswith(b'0,') for x in result.splitlines()):
        raise Error('未解码出完整的参考图，未提交。')
    return 'jpeg' if codec == 'mjpeg' else codec


def inspect_gif(data):
    if (not 14 <= len(data) <= 64*1024*1024 or data[:6] not in (b'GIF87a',b'GIF89a')
            or not data.endswith(b';')):
        raise Error('需要完整的 GIF 动图。')
    width, height = struct.unpack_from('<HH', data, 6)
    if not (1 <= width <= 4096 and 1 <= height <= 4096 and width*height <= 6000000):
        raise Error('GIF 尺寸无效或超限。')
    result = _decode(data, 'gif', ['-frames:v','65','-fps_mode','passthrough',
                                  '-enc_time_base','1:100','-f','framehash','pipe:1'])
    rows = [x.split(b',') for x in result.splitlines() if x.startswith(b'0,')]
    distinct = len({r[-1].strip() for r in rows})
    if len(rows) > 64 or distinct < 2:
        raise Error('GIF 超过 64 帧或没有至少两帧不同画面，不使用静图代替。')
    ms = 10 * (int(rows[-1][2]) + int(rows[-1][3]))
    if not 0 < ms <= 60000:
        raise Error('GIF 时间轴异常。')
    return dict(frames=len(rows), distinct=distinct, gif_ms=ms, width=width, height=height)


def convert_gif(data, info, seconds):
    # Preserve relative delays, normalizing playback time only. No generated motion.
    with job(), tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)/'animated.mp4'
        vf = (f'settb=1/10000,setpts=(PTS-STARTPTS)*{seconds*1000}/{info["gif_ms"]},'
              'pad=ceil(iw/2)*2:ceil(ih/2)*2,setsar=1,'
              f'tpad=stop_mode=clone:stop_duration={seconds},fps=30')
        _decode(data, 'gif', ['-vf',vf,'-frames:v',str(seconds*30),'-c:v','libx264',
                '-threads','4','-preset','veryfast','-pix_fmt','yuv420p','-crf','16',
                '-movflags','+faststart','-map_metadata','-1','-n',str(out)])
        if not out.is_file() or not 0 < out.stat().st_size <= MAX_OUTPUT:
            raise Error('MP4 导出失败或文件过大。')
        return out.read_bytes()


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

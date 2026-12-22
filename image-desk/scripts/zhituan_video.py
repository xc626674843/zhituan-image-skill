"""Zhituan creative workbench protocols. Only talk to the fixed API origin."""
import base64
from contextlib import contextmanager
import http.client
import json
import math
import os
from pathlib import Path
import re
import secrets
import tempfile

from gateway import Error
from motion import image_type, MAX_INPUT

HOST = 'zhituan.club'
LIMIT = 512 * 1024 * 1024
TIERS = {'economy': '480p', 'standard': '720p', 'flagship': '1080p'}
MODEL_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:\u4e00-\u9fff-]{0,191}')
SAFE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,191}')


class Rejected(Error):
    """Provider explicitly rejected the submitted parameters or credentials."""


@contextmanager
def request(key, path, body=None, mime='application/json'):
    con = http.client.HTTPSConnection(HOST, timeout=90)
    try:
        headers = {'Authorization': 'Bearer ' + key}
        if body is not None:
            headers['Content-Type'] = mime
        con.request('GET' if body is None else 'POST', '/v1' + path, body, headers)
        response = con.getresponse()
        if not 200 <= response.status < 300 or response.status == 206:
            reason = {400: '参数不受支持', 401: '请检查密钥', 402: '请核对余额',
                      403: '请检查分组权限', 404: '接口或任务不存在',
                      422: '请检查时长、尺寸和输入', 429: '请检查额度或频率'}
            problem = Rejected if body is not None and response.status in (400,401,402,403,404,422) else Error
            raise problem(f'智团 HTTP {response.status}：' + reason.get(response.status, '响应异常，未跟随重定向。'))
        yield response
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        raise Error('智团连接、响应或文件写入异常。请检查任务记录。') from None
    finally:
        con.close()


def api(key, path, body=None, mime='application/json'):
    with request(key, path, body, mime) as response:
        raw = response.read(2**20 + 1)
        if len(raw) > 2**20 or key.encode() in raw:
            raise Error('智团响应异常，已拦截。')
        obj = json.loads(raw)
        if isinstance(obj, dict) and 'code' in obj:
            obj = obj.get('data') if obj['code'] in (0, '0') else None
        if not isinstance(obj, dict):
            raise Error('智团返回的任务或模型数据格式无效。')
        return obj


def route(model):
    name = model.lower()
    if name == 'muse-video':
        return 'muse'
    if re.match(r'^grok-imagine-video(?:-|$)', name):
        return 'grok'
    if name.startswith('sora-'):
        return 'sora'
    if re.match(r'^(ch\d+-sd-|\d+-seedance-)', name) and resolution(name):
        return 'seedance'


def resolution(name):
    match = re.search(r'-(480p|720p|1080p)(?:-|$)', name.lower())
    return match[1] if match else None


def catalog(key):
    data = api(key, '/models').get('data')
    if not isinstance(data, list):
        raise Error('智团模型列表格式异常，未提交任务。')
    models = {}
    for item in data:
        name = item.get('id') if isinstance(item, dict) else None
        if not isinstance(name, str) or not MODEL_ID.fullmatch(name) or key in name:
            continue
        kind = route(name)
        if kind:
            quality = resolution(name) if kind == 'seedance' else '720p'
            models[name] = dict(provider=kind, tier=next(k for k,v in TIERS.items() if v == quality),
                                resolution=quality, local_image=kind != 'seedance')
    return len(data), models


def choose(models, name, tier, reference):
    choices = [m for m, info in models.items() if (name is None or m == name)
               and (tier is None or info['tier'] == tier)
               and (not reference or info['local_image'])]
    if not choices:
        raise Error('当前分组没有符合模型、档位或参考图要求的适配项。请检查视频分组；未提交。')
    if len(choices) != 1:
        raise Error('有多个可选模型，请指定 --video-model：' + '、'.join(choices))
    return choices[0]


def multipart(fields, picture):
    boundary = secrets.token_hex(24)
    parts = []
    for name, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    if picture:
        ext, raw = picture
        for field in ('first_frame', 'images'):
            parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; '
                          f'filename="first.{ext}"\r\nContent-Type: image/{ext}\r\n\r\n').encode())
            parts.extend((raw, b'\r\n'))
    parts.append(f'--{boundary}--\r\n'.encode())
    return b''.join(parts), 'multipart/form-data; boundary=' + boundary


def read_image(path):
    if not path:
        return None
    if not path.is_file():
        raise Error('请指定本次任务的参考图文件。')
    with path.open('rb') as f:
        raw = f.read(MAX_INPUT+1)
    ext = image_type(raw)
    return ('jpeg' if ext == 'mjpeg' else ext), raw


def root(kind):
    return '/media-studio/videos' if kind == 'muse' else '/videos'


def submit(key, model, prompt, seconds, ratio, picture, receipt):
    kind = route(model)
    if not kind:
        raise Error('未适配的视频协议。')
    path = root(kind)
    fields = dict(model=model, prompt=prompt)
    if kind == 'sora':
        fields.update(seconds=seconds, size='1280x720' if ratio == '16:9' else '720x1280',
                      ratio=ratio, resolution_name='720p', mode='frames',
                      generate_audio='true', watermark='false')
        data = api(key, path, *multipart(fields, picture))
    else:
        fields.update(duration=seconds)
        if kind != 'grok':
            fields['client_task_id'] = receipt
        if kind == 'muse':
            fields.update(resolution='720p', size=ratio)
        elif kind == 'seedance':
            if picture:
                raise Error('该模型需要公开参考链接，不会自动上传图片到图床。')
            fields.update(resolution=resolution(model), aspect_ratio=ratio, mode='references')
        else:
            path += '/generations'
            fields.update(resolution='720p', aspect_ratio=ratio)
        if picture:
            ext, raw = picture
            url = f'data:image/{ext};base64,' + base64.b64encode(raw).decode('ascii')
            if kind == 'muse':
                fields['images'] = [url]
            else:
                fields['image'] = {'url': url}
        data = api(key, path, json.dumps(fields, ensure_ascii=False).encode())
    task = data.get('request_id' if kind == 'grok' else 'id')
    if (not isinstance(task, str) or not SAFE_ID.fullmatch(task) or key in task
            or kind in ('muse', 'seedance') and not re.fullmatch('sf_[a-zA-Z0-9_-]+', task)):
        raise Error('缺少有效任务回执。')
    return task


def task_path(model, task):
    if not route(model) or not SAFE_ID.fullmatch(task):
        raise Error('本地任务回执无效。')
    return root(route(model)) + '/' + task


def poll(key, model, task):
    kind = route(model)
    data = api(key, task_path(model, task))
    receipt = data.get('request_id' if kind == 'grok' else 'id')
    if receipt != task and (receipt is not None or kind in ('muse','seedance')):
        raise Error('云端回执与本地任务不匹配。')
    status = data.get('status')
    if status in ('failed','expired','canceled','cancelled'):
        return 'failed'
    if kind == 'grok':
        result = data.get('video')
        return 'ready' if status == 'done' and isinstance(result, dict) and result.get('url') else 'pending'
    if status != 'completed':
        return 'pending'
    if kind == 'muse':
        bill = data.get('billing') or {}
        if not isinstance(bill, dict):
            raise Error('云端结算回执无效。')
        amount, duration = bill.get('amount'), bill.get('seconds')
        if not (bill.get('status') == 'settled' and (type(amount) is int or type(amount) is float and math.isfinite(amount))
                and amount >= 0 and type(duration) is int and 1 <= duration <= 10):
            return 'pending'
    return 'ready'


def check_mp4(file, length):
    # Check complete ISO BMFF top-level boxes, not just an extension or MIME type.
    file.seek(0)
    boxes = set()
    for _ in range(100000):
        if file.tell() == length:
            break
        pos = file.tell()
        head = file.read(8)
        size = int.from_bytes(head[:4], 'big')
        if size == 1:
            size = int.from_bytes(file.read(8), 'big')
        if (len(head) != 8 or size < file.tell()-pos or pos+size > length
                or pos == 0 and head[4:] != b'ftyp'):
            raise Error('视频容器无效或下载不完整。')
        if size > file.tell()-pos:
            boxes.add(head[4:])
        file.seek(pos+size)
    if file.tell() != length or not {b'ftyp', b'moov', b'mdat'} <= boxes:
        raise Error('未收到完整的 MP4 视频。')


def download(key, model, task, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        partial = Path(tmp) / 'video.part'
        with request(key, task_path(model, task) + '/content') as response, partial.open('w+b') as f:
            expected = response.getheader('Content-Length')
            if expected is not None and not 0 < int(expected) <= LIMIT:
                raise Error('视频大小异常或超过 512 MB。')
            while chunk := response.read(256*1024):
                if f.tell()+len(chunk) > LIMIT:
                    raise Error('视频超过 512 MB。')
                f.write(chunk)
            if expected is not None and int(expected) != f.tell():
                raise Error('下载中断，请恢复原任务。')
            check_mp4(f, f.tell())
        # Windows rename fails rather than replacing a file created by another process.
        os.rename(partial, dest)

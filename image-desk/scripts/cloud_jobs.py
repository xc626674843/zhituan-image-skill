"""Per-user, project-scoped video receipts. Resume never calls submit."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
import uuid

import gateway as g
import zhituan_video as video


def arguments(group, parser):
    group.add_argument('--cloud-status', action='store_true')
    group.add_argument('--cloud-models', action='store_true')
    group.add_argument('--cloud-video-file', type=Path, help='提交一次可能计费的云端视频任务')
    group.add_argument('--jobs', action='store_true')
    group.add_argument('--resume', metavar='LOCAL_ID')
    parser.add_argument('--reference', type=Path)
    parser.add_argument('--video-model')
    parser.add_argument('--tier', choices=video.TIERS)
    parser.add_argument('--seconds', type=int)
    parser.add_argument('--ratio', choices=('16:9','9:16'))
    parser.add_argument('--wait', type=int, help='最多轮询秒数；0 只提交或查询一次')


def validate(a, parser):
    if not a.cloud_video_file and any(x is not None for x in
            (a.reference, a.video_model, a.tier, a.seconds, a.ratio)):
        parser.error('视频参数仅适用于 --cloud-video-file')
    if a.wait is not None and (not (a.cloud_video_file or a.resume) or not 0 <= a.wait <= 1800):
        parser.error('--wait 限云端视频提交或恢复，范围 0 到 1800 秒')
    if a.resume is not None and not re.fullmatch('[a-f0-9]{32}', a.resume):
        parser.error('请使用 --jobs 所列的本地任务编号')
    if a.cloud_video_file and (not a.seconds or not 1 <= a.seconds <= 30):
        parser.error('请明确指定 --seconds 1 至 30，实际范围以分组模型为准')


def database():
    path = g.STORE.parent / 'cloud-jobs.sqlite3'
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute('''CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, scope TEXT NOT NULL, signature TEXT NOT NULL,
        model TEXT NOT NULL, seconds INTEGER NOT NULL, state TEXT NOT NULL,
        remote BLOB, created INTEGER NOT NULL, digest TEXT)''')
    return db


def reserve(db, scope, signature, model, seconds):
    with db:
        db.execute('BEGIN IMMEDIATE')
        old = db.execute("""SELECT id FROM jobs WHERE scope=? AND signature=?
                          AND state NOT IN ('failed','saved')""", (scope, signature)).fetchone()
        if old:
            raise g.Error('存在相同的未结束任务：' + old['id'] + '。请核对记录，未重复提交。')
        job = uuid.uuid4().hex
        db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,NULL,?,NULL)',
                   (job, scope, signature, model, seconds, 'submitting', int(time.time())))
    return job


def update(db, job, state, remote=None, digest=None):
    with db:
        db.execute('''UPDATE jobs SET state=?, remote=coalesce(?,remote), digest=coalesce(?,digest)
                      WHERE id=? AND state NOT IN ('failed','saved')''', (state, remote, digest, job))


def new_job(db, scope, key, args, emit):
    prompt = args.cloud_video_file.read_text(encoding='utf-8-sig').strip()
    if not 1 <= len(prompt) <= 12000:
        raise g.Error('请使用 1 到 12000 字的提示词。')
    picture = video.read_image(args.reference)
    models = video.catalog(key)[1]
    model = video.choose(models, args.video_model, args.tier, picture)
    if video.route(model) == 'muse' and args.seconds > 10:
        raise g.Error('Muse 仅支持 1–10 秒。未提交。')
    ratio = args.ratio or '16:9'
    signature = hashlib.sha256(json.dumps([scope, model, prompt, args.seconds, ratio]).encode())
    if picture:
        signature.update(picture[1])
    job = reserve(db, scope, signature.hexdigest(), model, args.seconds)
    emit(event='job', id=job, model=model, state='submitting')
    try:
        task = video.submit(key, model, prompt, args.seconds, ratio, picture, job)
        update(db, job, 'pending', remote=g.dpapi(task.encode(), True))
    except video.Rejected as exc:
        update(db, job, 'failed')
        raise g.Error(f'{exc} 任务 {job} 被拒绝，没有重试。') from None
    except (g.Error, OSError, sqlite3.Error) as exc:
        update(db, job, 'unknown')
        reason = str(exc) if isinstance(exc, g.Error) else '保存回执异常。'
        raise g.Error(f'{reason} 任务 {job} 未取得可靠回执，请先查智团记录，不要重复提交。') from None
    emit(event='job', id=job, model=model, state='pending')
    return job


def file_digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def resume(db, scope, key, job, wait, emit):
    row = db.execute('SELECT * FROM jobs WHERE scope=? AND id=?', (scope, job)).fetchone()
    if not row:
        raise g.Error('当前项目与视频密钥下没有该任务，请使用原项目和原分组。')
    model = row['model']
    if row['state'] == 'failed':
        raise g.Error('原视频任务已失败或过期，没有重新提交。')
    if not row['remote']:
        raise g.Error('原任务暂无有效回执，请先核对智团记录，没有重新提交。')
    task = g.dpapi(row['remote'], False).decode('ascii')
    dest = Path.cwd() / 'output' / 'video' / ('zhituan-' + job + '.mp4')
    if dest.exists():
        if row['state'] != 'saved' or row['digest'] != file_digest(dest):
            raise g.Error('目标路径已有其他文件，请先移开该文件再恢复。')
    else:
        deadline = time.monotonic() + wait
        while True:
            state = video.poll(key, model, task)
            if state == 'failed':
                update(db, job, state)
                raise g.Error('智团视频任务失败、取消或过期。没有自动重试。')
            if state == 'ready':
                update(db, job, state)
                video.download(key, model, task, dest)
                digest = file_digest(dest)
                if row['digest'] and digest != row['digest']:
                    raise g.Error('新下载与原文件不一致，请核对任务。')
                update(db, job, 'saved', digest=digest)
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                emit(event='job', id=job, model=model, state='pending')
                return 4
            time.sleep(min(remaining, 3 if video.route(model) == 'sora' else 20))
    emit(event='media', kind='video', source='zhituan', model=model, id=job, path=dest.as_posix())
    return 0


def run(args, report):
    def emit(**fields):
        report(args, json.dumps(fields, ensure_ascii=False), **fields)

    cfg = g.load()
    key = cfg.get('video_key') or cfg['key']
    if args.cloud_status or not key:
        emit(event='cloud_status', configured=bool(key), separate=bool(cfg.get('video_key')))
        return 0 if key else 2
    if cfg['base'] != 'https://zhituan.club/v1':
        raise g.Error('请使用智团版配置。')
    if args.cloud_models:
        total, models = video.catalog(key)
        emit(event='cloud_models', total=total, models=models)
        return 0 if models else 5
    scope = hashlib.sha256(json.dumps([key, str(Path.cwd().resolve()).casefold()]).encode()).hexdigest()
    with closing(database()) as db:
        if args.jobs:
            rows = db.execute('''SELECT id,model,state,seconds,created FROM jobs
                                 WHERE scope=? ORDER BY created DESC LIMIT 50''', (scope,))
            emit(event='jobs', jobs=[dict(row) for row in rows])
            return 0
        job = args.resume or new_job(db, scope, key, args, emit)
        if not args.resume and args.wait == 0:
            return 4
        try:
            return resume(db, scope, key, job, args.wait if args.wait is not None else 300, emit)
        except (g.Error, OSError, sqlite3.Error) as exc:
            reason = str(exc) if isinstance(exc, g.Error) else '恢复或下载异常。'
            raise g.Error(f'{reason} 任务 {job}；用 --jobs 核对，不要重新提交。') from None

"""Stable CC Switch entry point; only runtime modules can be updated."""
import os
from pathlib import Path
import runpy
import sys

if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    import updater
    runtime = updater.select(sys.argv[1:])
    os.environ['IMAGE_DESK_ROOT'] = str(here.parent)
    sys.path.insert(0, str(runtime))
    # Never replay a user operation, even if it fails after a charge.
    try:
        runpy.run_path(str(runtime / 'desk_client.py'), run_name='__main__')
    except Exception:
        updater.failed_runtime(runtime)
        raise SystemExit('运行模块异常，操作未重试，请先核对智团任务记录。') from None

"""Optional desktop integration. No installation, PATH changes or credentials."""
import os
from pathlib import Path
import subprocess

# Paths are passed as data, not interpolated into the command. Only write a new
# link; a user's existing shortcut must never be overwritten.
CREATE_LINK = r"""
$ErrorActionPreference='Stop'
$dir = $env:IMAGE_DESK_LINK_DIR
if (!$dir) { $dir = [Environment]::GetFolderPath('DesktopDirectory') }
if (!$dir -or !(Test-Path -LiteralPath $dir -PathType Container)) { exit 2 }
$link = Join-Path $dir '智团生图工具.lnk'
if (Test-Path -LiteralPath $link) { exit 3 }
$w = New-Object -ComObject WScript.Shell
$s = $w.CreateShortcut($link)
$s.TargetPath = $env:IMAGE_DESK_ENTRY
$s.WorkingDirectory = Split-Path -LiteralPath $env:IMAGE_DESK_ENTRY
$s.Description = '智团生图工具 - Image Desk'
$s.IconLocation = "$env:SystemRoot\System32\imageres.dll,67"
$s.Save()
if ($w.CreateShortcut($link).TargetPath -ne $env:IMAGE_DESK_ENTRY) { exit 4 }
"""


def create_shortcut(directory=None):
    entry = Path(os.environ.get('IMAGE_DESK_ROOT', Path(__file__).resolve().parents[1])) / '启动生图工具.cmd'
    if not entry.is_file():
        return False
    env = dict(os.environ, IMAGE_DESK_ENTRY=str(entry),
               IMAGE_DESK_LINK_DIR=str(directory) if directory else '')
    shell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        proc = subprocess.run([str(shell), '-NoLogo', '-NonInteractive', '-NoProfile',
                               '-Command', CREATE_LINK], env=env, timeout=8,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        return proc.returncode in (0, 3)
    except (OSError, subprocess.TimeoutExpired):
        return False

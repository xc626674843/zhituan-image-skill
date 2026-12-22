"""Publisher only. Sign the reviewed HEAD, never uncommitted working files."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'image-desk/scripts'))
import release_channel as channel

SIGN = r"""
$ErrorActionPreference = 'Stop'
$key = [System.Security.Cryptography.CngKey]::Open('ImageDesk.Release.v1.xc626674843')
try {
    $signer = [System.Security.Cryptography.ECDsaCng]::new($key)
    try {
        $inputBytes = [Text.Encoding]::ASCII.GetBytes([Console]::In.ReadToEnd())
        $signature = $signer.SignData($inputBytes,[System.Security.Cryptography.HashAlgorithmName]::SHA256)
        [Console]::Write([BitConverter]::ToString($signature).Replace('-',''))
    } finally { $signer.Dispose() }
} finally { $key.Dispose() }
"""


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reviewed-commit', required=True)
    args = parser.parse_args()
    sha = git('rev-parse', 'HEAD').decode().strip()
    if args.reviewed_commit != sha or git('status','--porcelain').strip():
        sys.exit('Review and commit the exact source tree first.')
    out = ROOT / 'releases/channel-v1.json'
    if out.exists() and channel.manifest(out.read_bytes())['build'] >= channel.BUILD:
        sys.exit('Increase BUILD before signing another release.')
    hashes = {name:channel.digest(git('show', sha + ':image-desk/scripts/' + name))
              for name in channel.FILES}
    release = dict(product=channel.PRODUCT, build=channel.BUILD, commit=sha, files=hashes)
    powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    signature = subprocess.check_output([str(powershell), '-NoProfile','-NonInteractive','-Command', SIGN],
                                        input=channel.canonical(release), timeout=15).decode('ascii')
    raw = (json.dumps(dict(release=release,signature=signature), indent=2, sort_keys=True)+'\n').encode()
    if channel.manifest(raw) != release:
        sys.exit('Signature verification failed.')
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(raw)
    print('SIGNED AND VERIFIED',channel.BUILD,sha)


if __name__ == '__main__':
    main()

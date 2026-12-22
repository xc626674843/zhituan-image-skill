"""Offline release format and Windows CNG verification. No custom cryptography."""
import ctypes as ct
import hashlib
import json
from pathlib import Path
import re

BUNDLE = Path(__file__).resolve().parent
BUILD = 102
PRODUCT = 'xc626674843/zhituan-image-skill/runtime-v1'
FILES = ('desk_client.py', 'gateway.py', 'cloud_jobs.py', 'zhituan_video.py',
         'motion.py', 'desktop.py', 'app.js', 'index.html', 'style.css')


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_signature(data, signature):
    # CNG ECDSA P-256 public blob and fixed-width r||s; signature over SHA-256.
    key = bytes.fromhex((BUNDLE / 'release.pub').read_text(encoding='ascii'))
    if len(key) != 72 or len(signature) != 64:
        raise ValueError('Invalid signing material')
    lib = ct.WinDLL('bcrypt.dll', winmode=0x800)
    alg, handle = ct.c_void_p(), ct.c_void_p()
    if lib.BCryptOpenAlgorithmProvider(ct.byref(alg), 'ECDSA_P256', None, 0):
        raise ValueError('CNG unavailable')
    try:
        if lib.BCryptImportKeyPair(alg, None, 'ECCPUBLICBLOB', ct.byref(handle), key, len(key), 0):
            raise ValueError('Invalid public key')
        try:
            hashed = hashlib.sha256(data).digest()
            if lib.BCryptVerifySignature(handle, None, hashed, len(hashed), signature, len(signature), 0):
                raise ValueError('Invalid signature')
        finally:
            lib.BCryptDestroyKey(handle)
    finally:
        lib.BCryptCloseAlgorithmProvider(alg, 0)


def valid_build(version):
    return type(version) is int and 0 < version < 2**31


def manifest(raw):
    if len(raw) > 16384:
        raise ValueError('Oversized manifest')
    envelope = json.loads(raw)
    m = envelope['release']
    if not isinstance(m, dict) or set(m) != {'product','build','commit','files'}:
        raise ValueError('Unexpected release format')
    verify_signature(canonical(m), bytes.fromhex(envelope['signature']))
    if (m['product'] != PRODUCT or not valid_build(m['build'])
            or not re.fullmatch('[0-9a-f]{40}', m['commit'])
            or not isinstance(m['files'], dict) or set(m['files']) != set(FILES)
            or not all(re.fullmatch('[0-9a-f]{64}', h) for h in m['files'].values())):
        raise ValueError('Invalid channel or file list')
    return m

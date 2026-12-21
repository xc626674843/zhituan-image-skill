$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$action = if ($args.Count) { $args[0] } else { '--setup' }
if ($action -notin '--setup','--status','--install-runtime','--check-runtime','--prompt-file') {
    Write-Host '请使用 --setup、--status、--install-runtime、--check-runtime 或 --prompt-file。'
    exit 1
}
$version = '3.14.11'
$sha = '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964'
$url = "https://www.python.org/ftp/python/$version/python-$version-embed-amd64.zip"
$parent = Join-Path $env:LOCALAPPDATA 'ZhituanImageDesk'
$runtime = Join-Path $parent "python-$version-amd64"
$portable = Join-Path $runtime 'python.exe'
$probe = 'import sys, pathlib, ssl, http.client, ctypes; sys.exit(int(sys.version_info < (3,11) or not pathlib.Path(sys.executable).with_name(''pythonw.exe'').is_file()))'
function Usable($file) {
    if (!$file -or !(Test-Path -LiteralPath $file -PathType Leaf) -or $file -match '\\WindowsApps\\') {return $false}
    try {
        & $file -I -B -c $probe 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}
function Install-Portable {
    if (![Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
        throw '独立运行环境仅适用于 Windows x64。其他平台请安装本机 Python 3.11+。'
    }
    [IO.Directory]::CreateDirectory($parent) | Out-Null
    $stage = Join-Path $parent ('download-'+[guid]::NewGuid().ToString('N'))
    $archive = Join-Path $stage 'python.zip'
    $unpack = Join-Path $stage 'runtime'
    [IO.Directory]::CreateDirectory($stage) | Out-Null
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Write-Host "下载官方 Python $version Windows x64 独立环境，约 12 MB。"
        Invoke-WebRequest -UseBasicParsing -Uri $url -MaximumRedirection 0 -TimeoutSec 120 -OutFile $archive
        $hasher = [Security.Cryptography.SHA256]::Create()
        try { $actual = [BitConverter]::ToString($hasher.ComputeHash([IO.File]::ReadAllBytes($archive))).Replace('-','') }
        finally { $hasher.Dispose() }
        if ($actual -ne $sha) {
            throw 'SHA-256 校验失败，下载包未执行。'
        }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory($archive,$unpack)
        if (!(Usable (Join-Path $unpack 'python.exe'))) { throw '独立环境自检失败。' }
        if (![IO.Directory]::Exists($runtime)) { [IO.Directory]::Move($unpack,$runtime) }
        if (!(Usable $portable)) { throw '缓存目录已有损坏的环境，请检查后重试。' }
        Write-Host 'SHA-256 校验通过，独立运行环境已就绪。'
    } finally {
        if ([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($stage)) -eq $parent -and
            [IO.Path]::GetFileName($stage) -match '^download-[a-f0-9]{32}$') {
            Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}
try {
    $exe = $null
    if (Usable $portable) { $exe = $portable }
    elseif ($action -eq '--install-runtime') { Install-Portable; $exe = $portable }
    else {
        foreach ($cmd in @(Get-Command python.exe -CommandType Application -All -ErrorAction SilentlyContinue)) {
            if (Usable $cmd.Source) { $exe = $cmd.Source; break }
        }
    }
    if (!$exe) {
        Write-Host '没有可用的 Python。请确认是否从 www.python.org 下载约 12 MB 的独立运行环境。确认后运行 launch.cmd --install-runtime，然后重新执行原操作。'
        exit 3
    }
    if ($action -in '--check-runtime','--install-runtime') {
        & $exe -I -B --version
        exit $LASTEXITCODE
    }
    $client = Join-Path $PSScriptRoot 'client.py'
    $options = @($action)
    if ($action -eq '--prompt-file') {
        if ($args.Count -notin 2,4) { throw '请指定 UTF-8 提示词文件及可选尺寸。' }
        $options = $args
    }
    & $exe -I -B -X utf8 $client @options
    exit $LASTEXITCODE
} catch {
    Write-Host ('启动失败：'+$_.Exception.Message)
    exit 1
}

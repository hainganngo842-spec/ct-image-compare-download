$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PSNativeCommandUseErrorActionPreference = $false
if (!$args.Count) { throw '请传入原片文件夹或 ZIP 的完整路径。' }
$patientArgs = $args
$entry = 'https://raw.githubusercontent.com/hainganngo842-spec/ct-image-compare-download/main/start_ct.py'
$uvRelease = 'https://github.com/astral-sh/uv/releases/download/0.13.13'
$proxy = 'https://gh-proxy.org/'
$pythonMirror = $proxy + 'https://github.com/astral-sh/python-build-standalone/releases/download'
$check = 'import sys,struct; sys.exit(not (sys.implementation.name==''cpython'' and sys.version_info[:2]==(3,13) and struct.calcsize(''P'')==8))'

function Test-PatientPython($Path, $Options = @()) {
    if (!$Path -or $Path -like '*\Microsoft\WindowsApps\*') { return $false }
    try {
        & $Path @Options -I -c $check 2>$null | Out-Null
        return $LASTEXITCODE -eq 0
    } catch { return $false }
}

function Get-ArchiveSha256($Path) {
    $stream = [IO.File]::OpenRead($Path)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
    finally { $sha.Dispose(); $stream.Dispose() }
}

function Find-ManagedPython {
    $ErrorActionPreference = 'Continue'
    $path = & $uv --no-config python find --managed-python 3.13 2>$null
    if ($LASTEXITCODE -eq 0) { return $path }
}

function Install-ManagedPython {
    $ErrorActionPreference = 'Continue'
    & $uv --no-config python install --managed-python --no-bin --no-registry @args 3.13 |
        ForEach-Object { [Console]::Error.WriteLine($_) }
    return $LASTEXITCODE
}

$runner = @()
$launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
$python = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (Test-PatientPython $launcher.Source @('-3.13')) { $runner = @($launcher.Source, '-3.13') }
elseif (Test-PatientPython $python.Source) { $runner = @($python.Source) }

$temp = Join-Path ([IO.Path]::GetTempPath()) ('ct-bootstrap-' + [guid]::NewGuid())
$null = New-Item -ItemType Directory -Path $temp
$previousEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    if (!$runner.Count) {
        $root = Join-Path $env:LOCALAPPDATA 'ct-image-compare'
        $uvDir = Join-Path $root 'uv'
        $uv = Join-Path $uvDir 'uv.exe'
        $installed = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (!(Test-Path -LiteralPath $uv -PathType Leaf) -and $installed) {
            $versionText = & $installed.Source --version
            if ($versionText -match '^uv (\d+\.\d+\.\d+)' -and [version]$Matches[1] -ge [version]'0.12.5') {
                $uv = $installed.Source
            }
        }
        if (!(Test-Path -LiteralPath $uv -PathType Leaf)) {
            [Console]::Error.WriteLine('正在下载便携运行工具。')
            $null = New-Item -ItemType Directory -Force -Path $uvDir
            $name = 'uv-x86_64-pc-windows-msvc.zip'
            $zip = Join-Path $temp $name
            $digest = 'B656D0FEE47BFAC6D2656743C74131B248AAADCFA7359FA0B0C05B07D8ED576A'
            $verified = $false
            foreach ($address in @("$uvRelease/$name", "$proxy$uvRelease/$name")) {
                & curl.exe --connect-timeout 8 --max-time 90 -fLsS -o $zip $address
                if ($LASTEXITCODE -eq 0 -and (Get-ArchiveSha256 $zip) -eq $digest) {
                    $verified = $true
                    break
                }
            }
            if (!$verified) { throw '便携运行工具下载或校验失败。请检查网络后重新打开影像。' }
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            [IO.Compression.ZipFile]::ExtractToDirectory($zip, $temp)
            $binary = Get-ChildItem -LiteralPath $temp -Filter uv.exe -Recurse -File | Select-Object -First 1
            if (!$binary) { throw '便携运行工具缺少启动文件。' }
            $staged = Join-Path $uvDir ('.uv-' + [guid]::NewGuid() + '.exe')
            try {
                [IO.File]::Copy($binary.FullName, $staged)
                try { [IO.File]::Move($staged, $uv) }
                catch [IO.IOException] { if (!(Test-Path -LiteralPath $uv -PathType Leaf)) { throw } }
            } finally {
                if (Test-Path -LiteralPath $staged) { Remove-Item -LiteralPath $staged -ErrorAction SilentlyContinue }
            }
        }
        $env:UV_PYTHON_INSTALL_DIR = Join-Path $root 'python'
        $env:UV_CACHE_DIR = Join-Path $root 'uv-cache'
        $env:UV_HTTP_TIMEOUT = '20'
        $env:UV_HTTP_RETRIES = '1'
        $managed = Find-ManagedPython
        if (!(Test-PatientPython $managed)) {
            if ((Install-ManagedPython) -ne 0 -and (Install-ManagedPython --mirror $pythonMirror) -ne 0) {
                throw 'Python 3.13 准备失败。请检查网络后重新打开影像。'
            }
            $managed = Find-ManagedPython
        }
        if (!(Test-PatientPython $managed)) { throw '找不到可用的 64 位 Python 3.13。' }
        $runner = @((Resolve-Path -LiteralPath $managed).ProviderPath)
    }

    $start = Join-Path $temp 'start_ct.py'
    Invoke-WebRequest -UseBasicParsing $entry -TimeoutSec 30 -OutFile $start
    $executable, $options = $runner
    & $executable @options -X utf8 $start @patientArgs
    $result = $LASTEXITCODE
} finally {
    [Console]::OutputEncoding = $previousEncoding
    Remove-Item -LiteralPath $temp -Recurse -ErrorAction SilentlyContinue
}
exit $result

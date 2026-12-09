$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PSNativeCommandUseErrorActionPreference = $false
$patientArgs = $args
$manifestSources = @(
    'https://raw.githubusercontent.com/hainganngo842-spec/ct-image-compare-download/main/manifest.json?source=patient',
    'https://api.github.com/repos/hainganngo842-spec/ct-image-compare-download/contents/manifest.json?ref=main'
)
function Physical-Path([string]$path) {
    $full = [IO.Path]::GetFullPath($path).TrimEnd('\')
    if ($full -eq [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($path)).TrimEnd('\')) { return "$full\" }
    $parent = Physical-Path ([IO.Path]::GetDirectoryName($full))
    $candidate = Join-Path $parent ([IO.Path]::GetFileName($full))
    $item = Get-Item -LiteralPath $candidate -Force -ErrorAction SilentlyContinue
    if ($item -and $item.Target) {
        $target = [string](@($item.Target)[0])
        if (![IO.Path]::IsPathRooted($target)) { $target = Join-Path $parent $target }
        return [IO.Path]::GetFullPath($target)
    }
    return $candidate
}
function Get-Sha256($path) {
    $stream = [IO.File]::OpenRead($path)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '').ToLowerInvariant() }
    finally { $sha.Dispose(); $stream.Dispose() }
}
function Release-Number([string]$value) {
    if ($value -cnotmatch '^v(\d+)\.(\d+)-beta\.(\d+)$') { throw '患者版清单中的版本无效。' }
    [version]::new([int]$Matches[1], [int]$Matches[2], [int]$Matches[3])
}
function Read-Manifest($temp) {
    $file = Join-Path $temp 'manifest.json'
    $nonce = [guid]::NewGuid().ToString('N')
    foreach ($address in $manifestSources) {
        & curl.exe -q -fLs --proto '=https' --proto-redir '=https' --connect-timeout 4 --max-time 7 --max-filesize 65536 -H 'Cache-Control: no-cache' -H 'Accept: application/vnd.github.raw+json' -o $file "$address&fresh=$nonce"
        if ($LASTEXITCODE -eq 0) {
            try {
                $data = [IO.File]::ReadAllText($file, [Text.Encoding]::UTF8) | ConvertFrom-Json
                if ((Release-Number $data.version) -ge (Release-Number $data.minVersion) -and $data.platforms.'windows-x64') { return $data }
            } catch {}
        }
    }
    throw '无法读取当前患者版清单，请检查网络后重试。'
}
function Install-Archive($asset, [string]$name, [string]$destination, [string]$probe) {
    if (!$asset -or $asset.file -cne $name -or $asset.sha256 -cnotmatch '^[a-f0-9]{64}$') { throw '患者版清单中的安装包校验信息无效。' }
    $marker = Join-Path $destination '.package-sha256'
    if ((Test-Path -LiteralPath (Join-Path $destination $probe) -PathType Leaf) -and
        (Test-Path -LiteralPath $marker -PathType Leaf) -and
        [IO.File]::ReadAllText($marker).Trim() -ceq $asset.sha256) { return }
    if (Test-Path -LiteralPath $destination) { throw '发现未完成的安装，请换一个安装目录后重试。' }
    $archive = Join-Path $temp $name
    $valid = $false
    foreach ($address in @($asset.urls) | Select-Object -First 3) {
        if ($address -cnotmatch '^https://[^/\s]+/') { continue }
        & curl.exe -q -fLs --proto '=https' --proto-redir '=https' --connect-timeout 4 --speed-time 6 --speed-limit 16384 --max-time 900 -o $archive $address
        if ($LASTEXITCODE -eq 0 -and (Get-Sha256 $archive) -ceq $asset.sha256) { $valid = $true; break }
    }
    if (!$valid) { throw '无法下载或校验患者安装包，请检查网络后重试。' }
    $stage = Join-Path $temp ([guid]::NewGuid().ToString('N'))
    [IO.Compression.ZipFile]::ExtractToDirectory($archive, $stage)
    if (!(Test-Path -LiteralPath (Join-Path $stage $probe) -PathType Leaf)) { throw '患者安装包缺少启动文件。' }
    [IO.File]::WriteAllText((Join-Path $stage '.package-sha256'), $asset.sha256, [Text.Encoding]::ASCII)
    [IO.Directory]::Move($stage, $destination)
}
$temp = $null
$lock = $null
$exitCode = 1
$encoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    if (!$patientArgs.Count) { throw '请提供原片文件夹或 ZIP 的完整路径。' }
    if ($env:PROCESSOR_ARCHITECTURE -notin 'AMD64','ARM64' -and $env:PROCESSOR_ARCHITEW6432 -ne 'AMD64') {
        throw 'Windows 患者版需要支持 x64 程序的电脑。'
    }
    $homeRoot = Join-Path $HOME 'CT影像对照患者版'
    $documents = Join-Path (Join-Path $HOME 'Documents') 'CT影像对照患者版'
    $root = if (!(Test-Path -LiteralPath (Join-Path $homeRoot 'CT影像对照资料')) -and (Test-Path -LiteralPath (Join-Path $documents 'CT影像对照资料'))) { $documents } else { $homeRoot }
    $index = [Array]::IndexOf($patientArgs, '--install-dir')
    if ($index -ge 0) {
        if ($index + 1 -ge $patientArgs.Count) { throw '请提供完整的安装目录。' }
        $root = $patientArgs[$index + 1]
    }
    $root = Physical-Path $root
    if ($patientArgs[0] -notlike '--*' -and (Test-Path -LiteralPath $patientArgs[0] -PathType Container)) {
        $source = Physical-Path $patientArgs[0]
        if ($root -eq $source -or $root.StartsWith($source.TrimEnd('\') + '\',[StringComparison]::OrdinalIgnoreCase)) { throw '请选择原片目录之外的安装位置。' }
    }
    [IO.Directory]::CreateDirectory($root) | Out-Null
    $temp = Join-Path $root ('.patient-stage-' + [guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($temp) | Out-Null
    $manifest = Read-Manifest $temp
    $assets = $manifest.platforms.'windows-x64'
    if ($assets.runtime.sha256 -cnotmatch '^[a-f0-9]{64}$') { throw '患者版运行时校验信息无效。' }
    $deadline = [DateTime]::UtcNow.AddSeconds(14)
    while (!$lock) {
        try { $lock = [IO.File]::Open((Join-Path $root '.patient-install.lock'), 'OpenOrCreate', 'ReadWrite', 'None') }
        catch [IO.IOException] {
            if ([DateTime]::UtcNow -ge $deadline) { throw '另一份患者版正在准备，请稍后重试。' }
            Start-Sleep -Milliseconds 250
        }
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $runtime = Join-Path $root "runtime-windows-x64-$($assets.runtime.sha256)"
    $app = Join-Path $root "$($manifest.version)-windows-x64"
    Install-Archive $assets.runtime 'ct-runtime-windows-x64.zip' $runtime 'python.exe'
    Install-Archive $assets.app 'ct-image-compare-windows-x64.zip' $app 'open_ct.py'
    $lock.Dispose()
    $lock = $null
    & (Join-Path $runtime 'python.exe') -B -X utf8 (Join-Path $app 'open_ct.py') --patient $manifest.version @patientArgs
    $exitCode = $LASTEXITCODE
} catch {
    [Console]::Error.WriteLine("打开失败。$($_.Exception.Message.Split([char]10)[0])")
} finally {
    if ($lock) { $lock.Dispose() }
    if ($temp) {
        try { [IO.Directory]::Delete($temp, $true) } catch [IO.IOException] {} catch [UnauthorizedAccessException] {}
    }
    [Console]::OutputEncoding = $encoding
}
exit $exitCode

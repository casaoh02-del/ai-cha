# auto-video-edit : install the items the user agreed to (Windows).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File install_windows.ps1 -Items ffmpeg,fonts [-DryRun]
# Items: node, ffmpeg, python, ytdlp, whisper, hyperframes, fonts
# ASCII only on purpose (Windows PowerShell 5.1 breaks non-ASCII in BOM-less scripts).
param(
    [Parameter(Mandatory = $true)][string[]]$Items,
    [switch]$DryRun
)
$ErrorActionPreference = 'Continue'
$env:DO_NOT_TRACK = '1'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Items = @($Items | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().ToLower() } | Where-Object { $_ })
$known = @('node', 'ffmpeg', 'python', 'ytdlp', 'whisper', 'hyperframes', 'fonts')
$bad = @($Items | Where-Object { $_ -notin $known })
if ($bad.Count) { Write-Host "Unknown item(s): $($bad -join ', '). Known: $($known -join ', ')"; exit 2 }

$dataDir = Join-Path $env:USERPROFILE '.auto-video-edit'
$logDir = Join-Path $dataDir 'logs'
$fontDir = Join-Path $dataDir 'fonts'
New-Item -ItemType Directory -Force $logDir, $fontDir | Out-Null
$log = Join-Path $logDir ("install-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
if (-not $DryRun) { Start-Transcript -Path $log | Out-Null }

$results = [ordered]@{}

function Update-SessionPath {
    $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $u = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$m;$u"
}

function Invoke-Step($name, [scriptblock]$action, [string]$shown) {
    Write-Host ""
    Write-Host "=== $name : $shown"
    if ($DryRun) { $results[$name] = 'dry-run'; return }
    try {
        & $action
        if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { $results[$name] = "failed (exit $LASTEXITCODE)" }
        else { $results[$name] = 'done' }
    } catch {
        $results[$name] = "failed: $($_.Exception.Message)"
    }
}

function Install-Winget($id) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'winget not found (install App Installer from Microsoft Store)' }
    winget install -e --id $id --accept-source-agreements --accept-package-agreements --silent --disable-interactivity
    # winget returns a non-zero code when the package is already installed; treat that as OK
    if ($LASTEXITCODE -eq -1978335189) { $global:LASTEXITCODE = 0 }
    Update-SessionPath
}

$fontList = @(
    @{ file = 'Pretendard-Regular.otf';  url = 'https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/public/static/Pretendard-Regular.otf' },
    @{ file = 'Pretendard-SemiBold.otf'; url = 'https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/public/static/Pretendard-SemiBold.otf' },
    @{ file = 'Pretendard-Bold.otf';     url = 'https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/public/static/Pretendard-Bold.otf' },
    @{ file = 'Pretendard-ExtraBold.otf'; url = 'https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/public/static/Pretendard-ExtraBold.otf' },
    # static weights on purpose: libass picks the Thin instance of the variable Noto Sans KR
    @{ file = 'NotoSansKR-Regular.otf';  url = 'https://github.com/notofonts/noto-cjk/raw/main/Sans/SubsetOTF/KR/NotoSansKR-Regular.otf' },
    @{ file = 'NotoSansKR-Bold.otf';     url = 'https://github.com/notofonts/noto-cjk/raw/main/Sans/SubsetOTF/KR/NotoSansKR-Bold.otf' },
    @{ file = 'BlackHanSans-Regular.ttf'; url = 'https://github.com/google/fonts/raw/main/ofl/blackhansans/BlackHanSans-Regular.ttf' },
    @{ file = 'DoHyeon-Regular.ttf';     url = 'https://github.com/google/fonts/raw/main/ofl/dohyeon/DoHyeon-Regular.ttf' },
    @{ file = 'NanumGothic-Regular.ttf'; url = 'https://github.com/google/fonts/raw/main/ofl/nanumgothic/NanumGothic-Regular.ttf' },
    @{ file = 'NanumGothic-Bold.ttf';    url = 'https://github.com/google/fonts/raw/main/ofl/nanumgothic/NanumGothic-Bold.ttf' }
)

foreach ($it in $Items) {
    switch ($it) {
        'node'   { Invoke-Step 'node'   { Install-Winget 'OpenJS.NodeJS.LTS' } 'winget install OpenJS.NodeJS.LTS' }
        'ffmpeg' { Invoke-Step 'ffmpeg' { Install-Winget 'Gyan.FFmpeg' } 'winget install Gyan.FFmpeg' }
        'python' { Invoke-Step 'python' { Install-Winget 'Python.Python.3.13' } 'winget install Python.Python.3.13' }
        'ytdlp'  { Invoke-Step 'ytdlp'  { Install-Winget 'yt-dlp.yt-dlp' } 'winget install yt-dlp.yt-dlp' }
        'whisper' {
            Invoke-Step 'whisper' {
                $py = 'python'
                if (-not (Get-Command python -ErrorAction SilentlyContinue)) { $py = 'py' }
                & $py -m pip install -U openai-whisper
            } 'python -m pip install -U openai-whisper'
        }
        'hyperframes' {
            Invoke-Step 'hyperframes' {
                if (-not (Get-Command npx -ErrorAction SilentlyContinue)) { throw 'npx not found (install node first)' }
                npx -y hyperframes@0.10.22 --version
            } 'npx -y hyperframes@0.10.22 --version (download into npx cache)'
        }
        'fonts' {
            Invoke-Step 'fonts' {
                $failed = @()
                foreach ($f in $fontList) {
                    $dest = Join-Path $fontDir $f.file
                    if ((Test-Path $dest) -and ((Get-Item $dest).Length -gt 10000)) { Write-Host "  skip (exists) $($f.file)"; continue }
                    try {
                        Invoke-WebRequest -Uri $f.url -OutFile $dest -UseBasicParsing -TimeoutSec 120
                        Write-Host ("  ok   {0} ({1:N0} KB)" -f $f.file, ((Get-Item $dest).Length / 1KB))
                    } catch { $failed += $f.file; Write-Host "  FAIL $($f.file): $($_.Exception.Message)" }
                }
                if ($failed.Count) { throw "font download failed: $($failed -join ', ')" }
                $lic = Join-Path $fontDir 'FONTS_LICENSE.txt'
                Set-Content -Path $lic -Encoding ASCII -Value @(
                    'All fonts in this folder are licensed under the SIL Open Font License 1.1 (OFL).',
                    'Pretendard: https://github.com/orioncactus/pretendard',
                    'Noto Sans KR: https://github.com/notofonts/noto-cjk',
                    'Black Han Sans, Do Hyeon, Nanum Gothic: https://github.com/google/fonts (ofl/)'
                )
            } "download $($fontList.Count) OFL fonts into $fontDir"
        }
    }
}

Write-Host ""
Write-Host "=== Summary"
$results.GetEnumerator() | ForEach-Object { Write-Host ("  {0,-12} {1}" -f $_.Key, $_.Value) }
if (-not $DryRun) {
    Write-Host "Log: $log"
    Stop-Transcript | Out-Null
}
$check = Join-Path $PSScriptRoot 'check_env.ps1'
if ((-not $DryRun) -and (Test-Path $check)) {
    Write-Host ""
    Write-Host "=== Re-check (open a NEW terminal window if a tool is still missing)"
    $j = & powershell -NoProfile -ExecutionPolicy Bypass -File $check | Out-String | ConvertFrom-Json
    $j.items.PSObject.Properties | ForEach-Object { Write-Host ("  {0,-13} ok={1,-5} {2}" -f $_.Name, $_.Value.ok, $_.Value.version) }
}
if ($results.Values | Where-Object { $_ -like 'failed*' }) { exit 1 } else { exit 0 }

# auto-video-edit : environment check (Windows). Prints one JSON object to stdout.
# ASCII only on purpose (Windows PowerShell 5.1 breaks non-ASCII in BOM-less scripts).
$ErrorActionPreference = 'SilentlyContinue'
$env:DO_NOT_TRACK = '1'

function Get-FirstLine($exe, [string[]]$argList) {
    try {
        $out = & $exe @argList 2>&1 | Select-Object -First 1
        if ($null -eq $out) { return $null }
        return ($out | Out-String).Trim()
    } catch { return $null }
}

function Test-MinVersion($text, [version]$min) {
    if (-not $text) { return $false }
    $m = [regex]::Match($text, '(\d+)\.(\d+)(\.(\d+))?')
    if (-not $m.Success) { return $false }
    $v = [version]("{0}.{1}.{2}" -f $m.Groups[1].Value, $m.Groups[2].Value, $(if ($m.Groups[4].Success) { $m.Groups[4].Value } else { '0' }))
    return ($v -ge $min)
}

function Find-Cmd($name) {
    $c = Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return $c.Source }
    return $null
}

$items = [ordered]@{}
$missing = New-Object System.Collections.ArrayList

# winget
$wg = Find-Cmd 'winget'
$items['winget'] = [ordered]@{ ok = [bool]$wg; path = $wg }

# node
$nodePath = Find-Cmd 'node'
$nodeVer = if ($nodePath) { Get-FirstLine 'node' @('-v') } else { $null }
$nodeOk = Test-MinVersion $nodeVer ([version]'22.19.0')
$items['node'] = [ordered]@{ ok = $nodeOk; version = $nodeVer; path = $nodePath; need = '>= 22.19' }
if (-not $nodeOk) { [void]$missing.Add('node') }

# ffmpeg / ffprobe
$ffPath = Find-Cmd 'ffmpeg'
$ffVer = if ($ffPath) { Get-FirstLine 'ffmpeg' @('-hide_banner', '-version') } else { $null }
$fpPath = Find-Cmd 'ffprobe'
$ffOk = [bool]($ffPath -and $fpPath)
$items['ffmpeg'] = [ordered]@{ ok = $ffOk; version = $ffVer; path = $ffPath; ffprobe = $fpPath }
if (-not $ffOk) { [void]$missing.Add('ffmpeg') }

# python (ignore the Microsoft Store stub in WindowsApps)
$pyExe = $null; $pyVer = $null
foreach ($cand in @('python', 'py')) {
    $p = Find-Cmd $cand
    if ($p -and ($p -notmatch '\\WindowsApps\\')) {
        $a = @('--version'); if ($cand -eq 'py') { $a = @('-3', '--version') }
        $v = Get-FirstLine $cand $a
        if (Test-MinVersion $v ([version]'3.10.0')) { $pyExe = $cand; $pyVer = $v; break }
    }
}
$items['python'] = [ordered]@{ ok = [bool]$pyExe; version = $pyVer; command = $pyExe; need = '>= 3.10' }
if (-not $pyExe) { [void]$missing.Add('python') }

# whisper (python package)
$whOk = $false; $whVer = $null
if ($pyExe) {
    # no double quotes inside: PowerShell 5.1 mangles them when calling native exes
    $a = @('-c', "import whisper; print(getattr(whisper, '__version__', 'ok'))")
    if ($pyExe -eq 'py') { $a = @('-3') + $a }
    $whVer = Get-FirstLine $pyExe $a
    $whOk = [bool]($whVer -and ($whVer -notmatch 'Error|Traceback|No module'))
    if (-not $whOk) { $whVer = $null }
}
$items['whisper'] = [ordered]@{ ok = $whOk; version = $whVer; optional = 'talking-head videos only' }
if (-not $whOk) { [void]$missing.Add('whisper') }

# yt-dlp
$ytPath = Find-Cmd 'yt-dlp'
$ytVer = if ($ytPath) { Get-FirstLine 'yt-dlp' @('--version') } else { $null }
$items['ytdlp'] = [ordered]@{ ok = [bool]$ytPath; version = $ytVer; path = $ytPath; optional = 'link references only' }
if (-not $ytPath) { [void]$missing.Add('ytdlp') }

# hyperframes: look for it in the npx cache (npx --no-install refuses to use the cache for @latest)
$hfVer = $null
$npxCache = Join-Path $env:LOCALAPPDATA 'npm-cache\_npx'
if ($nodePath -and (Test-Path $npxCache)) {
    $pkgs = Get-ChildItem $npxCache -Directory | ForEach-Object { Join-Path $_.FullName 'node_modules\hyperframes\package.json' } | Where-Object { Test-Path $_ }
    foreach ($pj in $pkgs) {
        try { $v = (Get-Content $pj -Raw | ConvertFrom-Json).version } catch { $v = $null }
        if ($v -and ((-not $hfVer) -or ([version]($v -replace '-.*$', '') -gt [version]($hfVer -replace '-.*$', '')))) { $hfVer = $v }
    }
}
$items['hyperframes'] = [ordered]@{ ok = [bool]$hfVer; version = $hfVer }
if (-not $hfVer) { [void]$missing.Add('hyperframes') }

# fonts
$dataDir = Join-Path $env:USERPROFILE '.auto-video-edit'
$fontDir = Join-Path $dataDir 'fonts'
$fontFiles = @()
if (Test-Path $fontDir) { $fontFiles = @(Get-ChildItem $fontDir -File | Where-Object { $_.Extension -match '\.(ttf|otf)$' } | ForEach-Object { $_.Name }) }
$fontsOk = ($fontFiles.Count -ge 5)
$malgun = Test-Path (Join-Path $env:WINDIR 'Fonts\malgun.ttf')
$items['fonts'] = [ordered]@{ ok = $fontsOk; dir = $fontDir; count = $fontFiles.Count; files = $fontFiles; malgun_gothic_fallback = $malgun }
if (-not $fontsOk) { [void]$missing.Add('fonts') }

# watch plugin (claude-video) for link references
$watchRoot = Join-Path $env:USERPROFILE '.claude\plugins\cache\claude-video'
$watchSkill = $null
if (Test-Path $watchRoot) { $watchSkill = Get-ChildItem $watchRoot -Recurse -Filter 'SKILL.md' | Where-Object { $_.FullName -match '\\watch\\' } | Select-Object -First 1 -ExpandProperty FullName }
$items['watch_plugin'] = [ordered]@{ ok = [bool]$watchSkill; skill = $watchSkill; optional = 'link references only; user installs the plugin' }

# Claude desktop (MSIX) detection: walk the parent process chain
$inMsix = $false; $chain = @()
try {
    $procId = $PID
    for ($i = 0; $i -lt 12 -and $procId; $i++) {
        $p = Get-CimInstance Win32_Process -Filter "ProcessId=$procId"
        if (-not $p) { break }
        $chain += $p.Name
        if ($p.ExecutablePath -and ($p.ExecutablePath -match '\\WindowsApps\\' ) -and ($p.ExecutablePath -match 'Claude')) { $inMsix = $true }
        $procId = $p.ParentProcessId
    }
} catch { }

$result = [ordered]@{
    tool = 'auto-video-edit check_env'
    os = [Environment]::OSVersion.VersionString
    data_dir = $dataDir
    ascii_install_dir = 'C:\Users\Public\auto-video-edit'
    in_claude_desktop_msix = $inMsix
    process_chain = $chain
    required_missing = @($missing | Where-Object { $_ -in @('node', 'ffmpeg', 'python', 'fonts') })
    missing = @($missing)
    items = $items
}
$result | ConvertTo-Json -Depth 5

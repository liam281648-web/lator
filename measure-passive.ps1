# Passive Lator measurement: reads the log and memory only.
# Sends NO keys, mouse, clicks, cursor moves or focus changes; the player plays.
# Run: powershell -ExecutionPolicy Bypass -File .\measure-passive.ps1 -Seconds 90
param([int]$Seconds = 90, [int]$MinDraws = 2000)
$ErrorActionPreference = 'SilentlyContinue'
$err = 'C:\Users\liam2\Downloads\victory-trial\logs\lator_console.err'

function FpsRows($since) {
    $rows = @()
    foreach ($l in (Get-Content $err)) {
        $c = $l -replace '\x1b\[[0-9;]*m', ''
        if ($c -match '(\d{4}-\d{2}-\d{2}T[0-9:.]+Z).*?([0-9.]+) fps, ([0-9.]+) ms/frame .*?([0-9]+) draws/frame') {
            $t = [DateTimeOffset]::Parse($matches[1]).UtcDateTime
            if ($t -ge $since) {
                $rows += [pscustomobject]@{ t = $t; fps = [double]$matches[2]; ms = [double]$matches[3]; draws = [int]$matches[4] }
            }
        }
    }
    $rows
}
function Median($vals) {
    $s = @($vals | Sort-Object)
    if ($s.Count -eq 0) { return 0 }
    $s[[int][math]::Floor($s.Count / 2)]
}
function Report($name, $rows) {
    if (-not $rows -or $rows.Count -eq 0) { "$name rows=0"; return }
    $mf = Median ($rows | ForEach-Object { $_.fps })
    $mm = Median ($rows | ForEach-Object { $_.ms })
    $worst = $rows | Sort-Object ms -Descending | Select-Object -First 1
    $best = $rows | Sort-Object fps -Descending | Select-Object -First 1
    $under15 = @($rows | Where-Object { $_.fps -lt 15 }).Count
    "$name rows=$($rows.Count) median_fps=$mf median_ms=$mm best_fps=$($best.fps) worst_ms=$($worst.ms) worst_fps=$($worst.fps) rows_under_15fps=$under15"
}

$v = Get-Process victory -ErrorAction SilentlyContinue
if (-not $v) { 'MEASURE: victory NOT running'; exit }
"MEASURE (passive, no input sent): pid=$($v.Id) for $Seconds s"
$t0 = [DateTime]::UtcNow
Start-Sleep -Seconds $Seconds
$all = @(FpsRows $t0)
Report 'IN_WORLD' @($all | Where-Object { $_.draws -gt $MinDraws })
Report 'ALL' $all
$all | ForEach-Object { "row $($_.t.ToString('HH:mm:ss')) fps=$($_.fps) ms=$($_.ms) draws=$($_.draws)" }
$v = Get-Process victory -ErrorAction SilentlyContinue
if ($v) { "after pid=$($v.Id) wsMB=$([math]::Round($v.WorkingSet64/1MB)) privateMB=$([math]::Round($v.PrivateMemorySize64/1MB))" } else { 'after: victory NOT running' }
$os = Get-CimInstance Win32_OperatingSystem
"freeRAM_GB=$([math]::Round($os.FreePhysicalMemory/1MB,2)) freeCommit_GB=$([math]::Round($os.FreeVirtualMemory/1MB,2))"
nvidia-smi --query-gpu=name,memory.used,memory.total,utilization.gpu --format=csv,noheader
'--- last texture/windows/memory lines ---'
$clean = Get-Content $err | ForEach-Object { $_ -replace '\x1b\[[0-9;]*m', '' }
$clean | Select-String -Pattern 'windows outside buffers|textures picked by index, the queue|shader writes looked for|title pages are mapped' | Select-Object -Last 8 | ForEach-Object { $_.Line }
'error lines (OOM / device lost / no shared buffer) since start:'
($clean | Select-String -Pattern '0x887A000|0x8007000E|device removed|no shared buffer' | Measure-Object).Count

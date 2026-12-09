# Automated still-vs-moving measurement for Lator.
# Keys go through VICTORY_INPUT_FILE (scripted input works in release now,
# no window focus needed); mouse look still uses the physical cursor.
$ErrorActionPreference = 'SilentlyContinue'
$err = 'C:\Users\liam2\Downloads\victory-trial\logs\lator_console.err'
$InputFile = 'C:\Users\liam2\Downloads\victory-trial\input.txt'

Add-Type @'
using System;
using System.Runtime.InteropServices;
public class LatorInput {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, int dx, int dy, uint dwData, UIntPtr dwExtraInfo);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);
    [DllImport("user32.dll")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);
    public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
}
'@

function Press($line) { Add-Content -Path $InputFile -Value $line }

function FpsRows {
    $rows = @()
    foreach ($l in (Get-Content $err)) {
        $c = $l -replace "$([char]27)\[[0-9;]*m", ''
        if ($c -match '(\d{4}-\d{2}-\d{2}T[0-9:.]+Z).*?([0-9.]+) fps, ([0-9.]+) ms/frame .*?([0-9]+) draws/frame') {
            $rows += [pscustomobject]@{ t = [DateTimeOffset]::Parse($matches[1]).UtcDateTime; fps = [double]$matches[2]; ms = [double]$matches[3]; draws = [int]$matches[4] }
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
    "$name rows=$($rows.Count) median_fps=$mf median_ms=$mm best_fps=$($best.fps) worst_ms=$($worst.ms) worst_fps=$($worst.fps)"
}

$v = Get-Process victory -ErrorAction SilentlyContinue
if (-not $v) { 'MEASURE: victory NOT running'; exit }
$h = $v.MainWindowHandle
[LatorInput]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Seconds 1
$r = [LatorInput+RECT]::new()
[LatorInput]::GetWindowRect($h, [ref]$r) | Out-Null
$cx = [int](($r.Left + $r.Right) / 2); $cy = [int](($r.Top + $r.Bottom) / 2)
[LatorInput]::SetCursorPos($cx, $cy) | Out-Null
[LatorInput]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
Start-Sleep -Milliseconds 120
[LatorInput]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
Start-Sleep -Milliseconds 500
Press 'Enter'

$inWorld = $false; $hits = 0; $elapsed = 0
while ($elapsed -lt 240) {
    Start-Sleep -Seconds 10; $elapsed += 10
    $rows = FpsRows
    $last = $rows | Select-Object -Last 1
    if ($last) { "poll ${elapsed}s fps=$($last.fps) ms=$($last.ms) draws=$($last.draws)" }
    if ($last -and $last.draws -gt 2000) { $hits++ } else { $hits = 0 }
    if ($hits -ge 2) { $inWorld = $true; break }
    if (($elapsed % 30) -eq 0) { Press 'Enter' }
}
if (-not $inWorld) {
    'MEASURE: IN_WORLD=NO (input-file Enter presses did not reach in-world draws)'
    FpsRows | Select-Object -Last 5 | ForEach-Object { "last fps=$($_.fps) ms=$($_.ms) draws=$($_.draws)" }
    exit
}
'MEASURE: IN_WORLD=YES'
$t0 = [DateTime]::UtcNow
Start-Sleep -Seconds 25
$still = @(FpsRows | Where-Object { $_.t -ge $t0 -and $_.draws -gt 2000 })
Report 'STILL' $still

$t1 = [DateTime]::UtcNow
$lastW = (Get-Date).AddSeconds(-10)
$moveEnd = (Get-Date).AddSeconds(25)
while ((Get-Date) -lt $moveEnd) {
    if (((Get-Date) - $lastW).TotalSeconds -ge 8) { Press 'W 9000'; $lastW = Get-Date }
    [LatorInput]::mouse_event(0x0001, 120, 4, 0, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds 200
}
$moving = @(FpsRows | Where-Object { $_.t -ge $t1 -and $_.draws -gt 2000 })
Report 'MOVING' $moving
[LatorInput]::keybd_event(0x70, 0, 0, [UIntPtr]::Zero)
Start-Sleep -Milliseconds 150
[LatorInput]::keybd_event(0x70, 0, 2, [UIntPtr]::Zero)
$v = Get-Process victory -ErrorAction SilentlyContinue
if ($v) { "after pid=$($v.Id) title='$($v.MainWindowTitle)' wsMB=$([math]::Round($v.WorkingSet64/1MB)) privateMB=$([math]::Round($v.PrivateMemorySize64/1MB))" }
$os = Get-CimInstance Win32_OperatingSystem
"freeRAM_GB=$([math]::Round($os.FreePhysicalMemory/1MB,2)) freeCommit_GB=$([math]::Round($os.FreeVirtualMemory/1MB,2))"
nvidia-smi --query-gpu=name,memory.used,memory.total,utilization.gpu --format=csv,noheader
'--- last texture/windows/memory lines ---'
$clean = Get-Content $err | ForEach-Object { $_ -replace "`e\[[0-9;]*m", '' }
$clean | Select-String -Pattern 'texture refreshes per frame|windows outside buffers|textures picked by index, the queue|shader writes looked for|title pages are mapped' | Select-Object -Last 12 | ForEach-Object { $_.Line }

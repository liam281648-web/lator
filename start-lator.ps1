# Lator trial launcher: starts the isolated victory-corgi build with the
# working Series S / half-scale settings and keyboard+mouse input.
# Run: powershell -ExecutionPolicy Bypass -File C:\Users\liam2\Downloads\victory-trial\start-lator.ps1

$ErrorActionPreference = 'Stop'

$TrialRoot = $PSScriptRoot
$Repo = Join-Path $TrialRoot 'victory-corgi'
$Exe = Join-Path $Repo 'target\release\victory.exe'
$GameDir = 'C:\Users\liam2\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK'
$GameExe = Join-Path $GameDir 'game_scarlett_master.exe'
$LogDir = Join-Path $TrialRoot 'logs'
$OutLog = Join-Path $LogDir 'lator_console.log'
$ErrLog = Join-Path $LogDir 'lator_console.err'
$InputFile = Join-Path $TrialRoot 'input.txt'

if (-not (Test-Path $Exe)) { throw "victory.exe not found: $Exe (build the diag profile first)" }
if (-not (Test-Path $GameExe)) { throw "game exe not found: $GameExe" }

New-Item -ItemType Directory -Force -Path $LogDir,(Join-Path $TrialRoot 'cache'),(Join-Path $TrialRoot 'data') | Out-Null
Remove-Item $OutLog,$ErrLog -Force -ErrorAction SilentlyContinue
Set-Content -Path $InputFile -Value '' -Force -ErrorAction SilentlyContinue

Get-Process victory -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500

$env:VICTORY_GAME_DIR = $GameDir
$env:VICTORY_CACHE_DIR = Join-Path $TrialRoot 'cache'
$env:VICTORY_DATA_DIR = Join-Path $TrialRoot 'data'
$env:VICTORY_ONE_PAD = '1'
# Pointer starts free. Left-click in the game locks it; F1 or Esc releases.
# Right-hold + drag also looks while free.
$env:VICTORY_MOUSE_CAPTURE = '0'
$env:VICTORY_MOUSE_SENS = '0.06'
$env:VICTORY_MOUSE_INVERT_Y = '0'
$env:VICTORY_INPUT_FILE = $InputFile
$env:VICTORY_TEXTURE_NO_WAIT = '1'
$env:VICTORY_RELAY = '2'
$env:VICTORY_WIDE_BACK = '1'
$env:VICTORY_CARD_REHASH_RUNS = '1'
$env:VICTORY_JOIN_COPIES = '1'
$env:VICTORY_INDIRECT_WINDOW = '1'
$env:VICTORY_RELAY_COPY = '1'
$env:VICTORY_CARD_STEPS = '2'
$env:VICTORY_INDIRECT_BATCH = '2'
# movement streaming: 1 mapped pages serially (bench 1.5k pages/s vs 30k
# side by side); auto maps wide while streaming is busy, which shortens
# the remap waits texture refreshes stall on (1707 ms in one frame).
$env:VICTORY_MAP_THREADS = 'auto'
$env:VICTORY_TITLE_PRIORITIES = '0'
$env:VICTORY_CARD_AWAKE = '1'
$env:VICTORY_SHOW_AFTER = '1'
$env:VICTORY_AMBIENT = '0.8'
$env:VICTORY_D3D12_DRED = 'light'
$env:VICTORY_SKIP_PIPELINES = 'none'
$env:VICTORY_JOIN_PARTS = '8'
$env:VICTORY_UPLOAD_AHEAD = '1'
# in-world stall fix: 500 ms still let frames wait 500-1000 ms on new scene
# pipelines (separate normal + screen budgets). 8 ms caps that at ~16 ms a
# frame; 0 would also disable screen-pass priority and its dedicated workers.
$env:VICTORY_PIPELINE_WAIT_MS = '8'
$env:VICTORY_SCREEN_WAIT_MS = '8'
# record pipelines so later runs warm them before draws ask.
$env:VICTORY_PIPELINE_BOOK = '1'
# keep the title's 30 s watchdog from deliberately killing us on a stall.
$env:VICTORY_NO_WATCHDOG = '1'
$env:VICTORY_DYNAMIC_SLOTS = '524288'
$env:VICTORY_OWN_UPSCALER = '1'
$env:VICTORY_BVH_MISS = '1'
$env:VICTORY_CARD_BUFFERS_MIN_MB = '1'
# movement: card more buffer copies (cpu compared 149 mb/frame, 114 mb
# of it in >=1 mib copies the 512 cap left on the cpu) and put up to
# 1 gb of window reads on the card instead of over the bus every draw.
$env:VICTORY_CARD_BUFFERS_MB = '1024'
$env:VICTORY_CARD_WINDOWS_MB = '512'
$env:VICTORY_COMPOSE = '1'
$env:VICTORY_F16_NEAREST = '1'
$env:VICTORY_PANEL = '1'
$env:VICTORY_THIN = '0'
# low-memory load profile: last run died on commit exhaustion, not vram
# (738 mb free ram, 876 mb commit left, 16.1 gb private, 5.75 gb shared).
# movement throttle: halve per-frame staging so new areas arrive over
# more frames instead of eating 120 ms of one; keep unmapped slots 2 s
# so streaming remaps do not drop and re-upload them at once.
$env:VICTORY_TEXTURE_STAGE_MB = '32'
$env:VICTORY_TEXTURE_STAGE_MS = '60'
$env:VICTORY_TEXTURE_CATCHUP = '0'
$env:VICTORY_TEXTURE_KEEP = '0'
$env:VICTORY_TEXTURE_AWAY_MS = '2000'
# bar is unsupported on this card (supported=false, 597 windows refused),
# so the 2048 cap bought nothing and all windows stayed in system ram.
$env:VICTORY_WINDOWS_BAR_MB = '0'
# finer window grid for sized asks: 1 mib instead of 4 mib, so a window
# ends nearer to what is actually read instead of copying the whole
# 4 mib into pc memory every time.
$env:VICTORY_WINDOW_KB = '1024'
$env:VICTORY_WINDOW_TAILS = '1'
$env:VICTORY_RIPE_BLOCKS = '4'
# in-world ram caps: last run died at 20.4 gb private, 521 mb free ram,
# 484 mb commit left (shared 5.7 gb, windows 9.4 gb, texture blocks 2.5 gb).
# low-memory trigger earlier, freed blocks given back at once, texture
# copies capped instead of filling to 95% of the card budget.
$env:VICTORY_LOW_MEMORY_MB = '5120'
$env:VICTORY_KEEP_FREED = '0'
$env:VICTORY_TEXTURE_BUDGET_MB = '2048'
$env:VICTORY_TEXTURE_ROOM_PERCENT = '85'
$env:VICTORY_KEEP_SNAPSHOTS_MB = '64'
$env:VICTORY_MEMORY_CARD_MB = '1024'
# movement gpu relief: 0.4 -> 0.3 (~0.56x pixels of 0.4). still frames
# had the card 97-99% busy with the submit thread waiting 60-90 ms on it.
$env:VICTORY_RENDER_SCALE = '0.3'
# frame cap 65, kept from the working basics.
$env:VICTORY_FRAME_CAP = '65'

$proc = Start-Process -FilePath $Exe -ArgumentList @('run', $GameExe, '--execute', '--console', 'series-s') -WorkingDirectory $Repo -RedirectStandardOutput $OutLog -RedirectStandardError $ErrLog -PassThru

Write-Host "Lator started (pid $($proc.Id))"
Write-Host "Logs: $OutLog"
Write-Host "Keys: Space/Enter/E=A  Esc/Backspace/C/Ctrl=B  R/X=X  Y/Tab/1/2=Y"
Write-Host "WASD=Left Stick  Arrows=D-Pad  Mouse=Right Stick  IJKL=Right Stick"
Write-Host "Left Click=RT Fire  Right Click=LT Aim (hold+drag to look)  Q/G=Bumpers  Shift=Sprint"
Write-Host "F1 = lock the mouse to the game window (F1 again frees it)  Esc frees it too"
Write-Host "Left Click in the game locks the mouse; V=View  M=Menu  F=RB  H=Right Stick Click"

Start-Sleep -Seconds 5
$p = Get-Process -Id $proc.Id -ErrorAction SilentlyContinue
if ($p) { Write-Host "Window: $($p.MainWindowTitle)" } else { Write-Host "Process exited; see $ErrLog" }

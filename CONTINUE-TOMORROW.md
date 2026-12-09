# victory-trial — last log and continuation notes
written: 2026-12-04, end of session, at the user's request. nothing was run after this file was written. continue tomorrow from step 1 below.

## where things stand

fixing the single-frame entry spike in `C:\Users\liam2\Downloads\victory-trial` (proxy untouched throughout). the spike moved three times, and each move was measured, not guessed:

1. pid 11932 — `0x887A0005` device suspended on the 80s entry frame: 4,522.7 ms, 5,358 dropped without a host pipeline, window filling 1,059.56 ms / 624.44 MB in one frame, copies 1,107 MB / 424.5 ms, texture queue 19,813 slots / 16,224 waiting. total windows ~2.8 GB thanks to `VICTORY_INPLACE=1` (was ~4.6 GB).
2. culprit isolated: `VICTORY_CARD_BUFFERS_MIN_KB=64` (added that round) overrode `VICTORY_CARD_BUFFERS_MIN_MB=1` — card copies jumped 28 (282 MB) -> 3,948 (2,001 MB), 814.7 MB sent up in the entry frame. removed from `start-lator.ps1`. the other three new switches were cleared: `INPLACE_DRIVER=1` made only 3 heaps / 2,697 MB at startup, `FETCH_PARTS=1` sent only 11.4-25.4 MB/frame, `QUICK_FIND_WINDOWS=1` makes no copies.
3. budget restored per user: `VICTORY_TEXTURE_BUDGET_MB=2048`, `VICTORY_TEXTURE_ROOM_PERCENT=85`, with `VICTORY_TEXTURE_KEEP=0` and `VICTORY_TEXTURE_CATCHUP=0` kept. staging stays `STAGE_MB=32`, `STAGE_MS=45`, `EARLY_TEXTURES_MS=6`, `BAKE_TEXTURES_MS=250`.
4. pid 19272 and pid 15636 — new failure after that: `a host command list did not close (0x8007000E)` on the first world frame. heap-buffer pass refreshed 4,381 copies / 1,859 MB in 3,985 ms (pid 19272); with the first refresh cap it still looked at all ~83k slots in 4,237 ms and served one 174 MB span whole (pid 15636).
5. pid 11216 — entry spike largely paced (see below), but died again at 21:22:35, unix 1796419355, same `0x8007000E` list-close error, preceded by 873 x `no shared buffer (0x8007000E) size=4194304` in ~1.4 s. 4194304 is exactly `WINDOW` (4 << 20) in `shadow.rs`: `loose()` made new PC windows uncapped — PC windows climbed 760 -> 1,584 MB in 8 s, then the allocs failed in a storm.

## last completed run: pid 11216 (before the window pacing fix)

- 80s entry frame: 6.0 fps, 166.9 ms/frame, 1,514 draws, dropped 299 (was 4,522.7 ms / 5,358 dropped in pid 11932)
- next frame line: 5.8 fps, 172.4 ms, 3,020 draws, dropped 1,729, heap buffers 1.0 passes 55.4 ms
- window filling per frame: 9.46 ms / 9.41 MB rising to 77.55 ms / 58.09 MB — no more 1,059 ms spike
- windows total ~2.5 GB at crash: 64 in place (292 MB) + 262-278 on card (1,048-1,116 MB) + 387 in PC (1,584 MB)
- heap pass after pacing: slots looked at 1,024/pass, copies 8 -> 426, mb served 127-128 of total_mb 362-510, ms 598 first pass then 40-56
- texture queue at end: 19,983 slots, 12,108 waiting, 7,220 due, 5 partly uploaded — still piled up, NOT back to the 1,782 slots seen in the old keep=1 run. budget 2048/85 alone did not reproduce that.
- card copies: 306 copies 1,635 MB, 46.4 MB sent up in 10,730 ranges/frame, fetch_parts fetching 25.4 MB/frame
- still/moving fps: none — measure rows were 0, process died during/right after the measure window

## changes made after pid 11216 (built, launched once, result incomplete)

- `victory-corgi/crates/victory-gpu/src/draw.rs`: `VICTORY_HEAP_BUFFER_MB=128` refresh cap with 16 MB span splitting and rotating cursor; new `VICTORY_HEAP_LOOK_SLOTS=4096` and `VICTORY_HEAP_LOOK_MS=12` — the slot look itself is now paced in 1,024-slot groups, unlooked slots stay in a per-heap pending queue (written slots first).
- `victory-corgi/crates/victory-gpu/src/shadow.rs`: new `VICTORY_WINDOW_NEW_PER_FRAME=8` gate in `loose()` — at most 8 new PC windows per frame, refused asks return none and retry next frame.
- `victory-corgi/crates/victory-gpu/src/host.rs`: `shared_buffer()` 250 ms backoff after an out-of-memory failure, so a failing alloc stops hammering the driver.
- `start-lator.ps1`: added `VICTORY_HEAP_BUFFER_MB=128`, `VICTORY_HEAP_LOOK_SLOTS=4096`, `VICTORY_HEAP_LOOK_MS=12`, `VICTORY_WINDOW_NEW_PER_FRAME=8` (with comments naming the pids above).
- rebuild: `cargo build --release -p victory` clean in 30.78s, warnings only.
- kept as required: `VICTORY_FRAME_CAP=65`, F11 fullscreen (`lifecycle.rs`), `compose.rs` UI fix (alpha-aware unsharp). do NOT re-enable: `CARD_BUFFERS_MIN_KB=64`, `TEXTURE_KEEP=1`, `TEXTURE_CATCHUP=1`.

## last log: pid 8732 (interrupted by the user — INCOMPLETE, do not trust as a result)

```
poll 20s fps=49.7 ms=20.1 draws=1
poll 30s fps=17.8 ms=56.2 draws=11
poll 40s fps=12.4 ms=80.5 draws=4
poll 50s fps=65.8 ms=15.2 draws=4
poll 60s fps=24.5 ms=40.7 draws=9
poll 70s fps=29.9 ms=33.4 draws=10
poll 80s fps=4.9  ms=205   draws=1825
poll 90s fps=4.7  ms=211.4 draws=4991
```

the measure shell was interrupted by the user at ~90s. no still/moving rows, no memory snapshot, and pid 8732's fate is UNKNOWN — nobody checked whether it crashed, hung, or was still running when the session stopped.

## continue tomorrow — in this order

1. first check pid 8732's outcome before launching anything: is a `victory` process still alive, tail of `data\7952987A\crashes.log`, tail of `logs\lator_console.err`, and counts of `no shared buffer`, `did not close`, `device removed` in that log. that tells us whether window pacing + the oom backoff fixed the 0x8007000E or not.
2. if it crashed the same way, read the lines right before the first `no shared buffer` — which alloc size, and whether PC windows were still climbing despite the 8/frame gate (the gate only covers `loose()` windows; title-buffer copies in `lookup()` and `exact()` also call `shared_buffer` ungated).
3. if it survived entry, run a full `measure-lator.ps1` and report: 80s entry frame ms/draws/dropped, window filling ms/MB per frame, PC window total, heap pass slots/ms/copies/mb vs total_mb, texture queue slots/waiting/due, and the moving median fps (rows were 0 in every recent run — a valid moving median is still owed).
4. open problem still on the list: texture queue ~19,983 slots at 2048/85 with keep=0/catchup=0. if it is still ~20k after step 3, investigate why the old 1,782-slot run differed instead of raising the budget again.

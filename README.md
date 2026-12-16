# SAINTGRAPH

SAINTGRAPH - read-only FGO account sweep and optimizer-export research tool for ZEROSAIL.

## Status

SCOPE PENDING, NO IMPLEMENTATION, NO LIVE TESTING. The design report is
being produced separately and will drive implementation.

## Hard rules

- Read-only game-UI observation: SAINTGRAPH sweeps screens, it never changes game state.
- Never print, cat, decode, hexdump or display credential file contents.
- FGO roster data is server-side, so there is no local roster file to read.
- Never enter credentials, transfer codes or payment information.
- No SQ spending and no purchases.
- One VM at a time, run only by the sole designated operator, direct adb only;
  every tap is logged and screenshot-verified; park on anything unknown.
- Never run inside a measured capture window.
- D-2 combined-instrument validation still gates any capture.

## Relationship to MEUNIERE

Separate repository, no code sharing yet. MEUNIERE owns battle driving and
detection; SAINTGRAPH will own UI enumeration and structured export.

## Gauge (restated, not moved)

Confidence 10% (6-25), score 45/100, canonical anim p90 [P1] 60.2 ms,
target <= 33.3 ms. No performance, FPS, stable-30, gauge, A-vs-B or
promotion claim is made by this repository.

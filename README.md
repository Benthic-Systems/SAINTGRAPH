# SAINTGRAPH

SAINTGRAPH - read-only FGO account sweep and optimizer-export research tool for ZEROSAIL.

## Status

EARLY SCAFFOLD. The Atlas Academy asset provider is implemented
(`saintgraph/assets/`, offline-tested against saved real responses); account
sweep, screen detection and identity join have no implementation yet. No live
testing of the scan pipeline has been done.

The identity gate (Phase 0) is **FAIL (A1) / STOP**: 3 of 6 identities were
accepted under the predeclared margin rule and 3 parked fail-closed. Recorded
open items: rarity unreadable (A3), no real grid fixture (A4/A6, G-F), Atlas
face to in-game portrait equivalence unproven (G-C), ID system unresolved
(G-H), and a separate deferred CE Phase 0. The
[HOLMES repository](https://github.com/Benthic-Systems/HOLMES) Phase 2
integration contract (section 3) records the A1-A6 detail.

## Getting started

Read the [hard rules](#hard-rules) and [asset provider status](#asset-provider-scaffold) before working with the scaffold.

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

## Asset provider (scaffold)

Atlas Academy is the primary asset source for the tested categories. The
provider resolves asset URLs from saved nice-export data (no guessed URL
patterns), downloads with bounded retries, validates PNG bytes (magic/IHDR,
size, SHA-256), stores blobs content-addressed under a local cache, and writes
a JSONL provenance manifest.

CLI:

- `assets resolve`: offline resolution only, using local Atlas Academy exports (no network/download).
- `assets fetch`: resolves from local exports, then performs network downloads, validates PNGs, stores blobs in the local cache, and writes a JSONL provenance manifest.
- `assets verify`: locally re-hashes cached assets (no network/download).

```bash
python -m saintgraph.cli assets resolve --export-dir <exports> --entities want.json
python -m saintgraph.cli assets fetch --export-dir <exports> --entities want.json \
    --cache .asset-cache --manifest manifest.jsonl --workers 8
python -m saintgraph.cli assets verify --cache .asset-cache
```

Exit policy: `fetch` exits nonzero on download/validation/size/hash failures
and on missing requested assets by default. Use `--allow-missing` only for
intentional incomplete acquisition (missing states are still recorded in the
manifest). `resolve` exits nonzero on missing/failure states unless
`--allow-missing` is given. `verify` exits nonzero if any cached blob is
missing or hash-mismatched.

Cache integrity limitation: cache lookup is existence+size based for speed;
same-size corruption can be served as a cache hit until re-hashed. Treat
acquisition as validated only after an explicit `assets verify` pass over the
cache (and review manifest failure/missing states). This does not promote
SAINTGRAPH Phase 0 (FAIL A1 / STOP).

## Relationship to MEUNIERE

Separate repository, no code sharing yet. MEUNIERE owns battle driving and
detection; SAINTGRAPH will own UI enumeration and structured export.

## Documentation

- [Research documentation](docs/)
- [Asset provider](#asset-provider-scaffold) · [Hard rules](#hard-rules)

## Gauge (restated, not moved)

Confidence 10% (6-25), score 45/100, canonical anim p90 [P1] 60.2 ms,
target <= 33.3 ms. No performance, FPS, stable-30, gauge, A-vs-B or
promotion claim is made by this repository.

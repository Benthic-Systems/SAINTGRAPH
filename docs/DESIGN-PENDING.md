Design pending: the scoping reports live under
<workspace>\reports\ and drive implementation:

- zerosail-account-sweep-scope-2026-12-16.md (account-sweep scope; CONDITIONAL
  verdict: architecture sound, not possible with the current stack).
- zerosail-saintgraph-servant-scan-redesign-2026-12-16.md (servant-only,
  grid-only, portrait-first join, predeclared Phase 0 gate).
- zerosail-saintgraph-phase0-ocr-feasibility-plan-2026-12-16.md (Phase 0 OCR
  feasibility plan; decision + test plan only, no install yet).
- zerosail-saintgraph-atlas-asset-integration-2026-12-17.md (Atlas Academy
  as primary asset source: verified direct downloads, coverage matrix,
  provider/cache design; drives `saintgraph/assets/`).

The OCR Phase 0 (feasibility on six captured servant-detail screens) is one
gate before any sweep. It is SEPARATE from the identity gate Phase 0, which is
FAIL (A1) / STOP in the README. It requires its own explicit, verbatim
authorization before any OCR engine, model or traineddata is installed into a
disposable venv. See the OCR Phase 0 plan section 4 for the exact approval
wording (pponnxcr ONNX vs Tesseract + Japanese traineddata fallback).

Hard rules: read-only UI observation; never print/cat/decode account-file
contents; roster is server-side; no SQ/purchases; one VM at a time; direct
adb; logged taps; park on unknown; never inside a measured capture window.
D-2 combined-instrument validation still gates any capture. No performance,
FPS, stable-30, gauge, A-vs-B or promotion claim.
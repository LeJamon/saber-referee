# MVP build — autonomous loop

Goal: finish the post-hoc replay MVP (saber, apparatus-optional).

Legend: [x] done+verified · [~] code done + wiring verified, accuracy needs real footage · [ ] todo

## Verifiable without video (the bulk of the logic) — DONE
- [x] M0 contracts + config
- [x] M1 right-of-way engine (t.96–t.106) + 13 fixtures
- [x] Geometry helpers + tests
- [x] Event extraction: FrameState stream → Timeline + synthetic tests
- [x] Box-signal ingestion: signal → TOUCH events + sample + tests
- [x] Pipeline orchestrator: frames(+box) → Call + synthetic end-to-end tests
- [x] CLI: `saberref judge|analyze` → verdict JSON + tests

## CV layer — implemented; wiring verified end-to-end
- [x] Video decode (OpenCV) — verified: uniform timestamps on a generated clip
- [x] Blade tracker (cone search + LSD + Kalman) — verified: tracks a synthetic line
- [~] Pose adapter (rtmlib RTMPose) — runs (weapon-arm mapping unit-tested); ACCURACY on real fencers needs footage
- [x] Clip assembly + wired into `analyze` — verified: clip→Call runs end-to-end
- [~] Annotated overlay (supervision/cv2) — writes an annotated mp4; visual quality needs footage

## 50 tests pass (44 base + 6 CV). `just test` = base; `just test-cv` = + CV.

## Beyond MVP (data-gated or follow-up)
- [ ] Rule hardening (§2.5): beat foible/forte (t.104), beat deflects line (t.102.1) — extractor can't emit beats yet
- [ ] M6 evaluation harness: labeled clip set + accuracy/abstention metrics — needs real labeled clips
- [ ] Calibrate perception thresholds (arm/lunge/contact/blade) on real footage
- [ ] Source numeric `lockout_window` from FIE Material Rules / apparatus

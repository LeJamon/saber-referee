# Saber Referee Assistant — Specification

> Working title. Provisional; rename freely.

**Status:** Draft v0.1 — pre-implementation
**Last updated:** 2026-06-13

A vision-based assistant that watches a saber phrase d'armes and produces the
referee's call: **who gets the touch (or none), plus a plain-language
justification grounded in the right-of-way convention.**

---

## 1. Scope & framing

### 1.1 In scope (this version)

- **Weapon:** Saber only.
- **Operating mode:** Post-hoc replay. Input is a recorded clip of a single
  phrase; output is the call + explanation. No real-time / latency budget.
- **Touch source:** Apparatus-optional. When an electronic scoring box signal is
  available it is the *trusted source* for valid-touch detection and timing; the
  camera then only has to determine right-of-way. When no box signal is present,
  the camera must also detect touches, target validity, and arrival timing
  (the much harder path).
- **The hard problem we are actually solving:** right-of-way (priority). A
  scoring box already knows *who hit and when*; it cannot say *who the touch
  belongs to* under the saber convention. That gap — box but no referee — is the
  product.

### 1.2 Out of scope (this version, see §13 Future work)

- Live / real-time refereeing during a bout.
- Foil and épée.
- Card/penalty adjudication (corps-à-corps, covering target, crossing feet,
  passé-avant, ground/border faults) beyond what is needed to rule a touch.
- Bout scoring, match management, multi-phrase aggregation.
- Any tournament-legal certification. This is a *practice-room assistant*, not
  an FIE-sanctioned apparatus.

### 1.3 Goals

1. Given a clean clip of a saber phrase, output a call that a competent referee
   would agree with on the **unambiguous** cases.
2. Always emit a **human-readable explanation** tied to the convention, so the
   call is auditable and teachable — never a black-box verdict.
3. **Know when it doesn't know.** On low-confidence perception or genuinely
   contentious phrases, abstain ("referee review") rather than guess.
4. The right-of-way engine is **fully testable without any video**, by feeding
   it hand-authored event timelines.

### 1.4 Non-goals

- Beating a human referee on contentious calls. Even expert referees disagree on
  the hard cases; matching the *unambiguous* majority is the bar.
- Replacing the referee in competition.

---

## 2. Domain model: saber right-of-way

The reasoning engine is a codification of the saber convention. This section is
the normative reference for what the engine implements, with the governing
articles cited. The authority is the **FIE Technical Rules**, sabre articles
**t.96–t.106** (the copy in `doc/fie_technical_rules.pdf`, Dec 2025). Treat any
conflict between this section and that text as a bug in this section.

### 2.1 Method of hit & valid target (t.96–t.98)

- **Hits (t.96).** Saber cuts *and* thrusts both score — cutting edge, flat, or
  back of the blade. A hit "through the blade" (touching blade and target at
  once) is valid if it arrives clearly. Hitting with the guard is forbidden and
  annulled.
- **Target (t.97).** Any part of the body **above the horizontal line at the top
  of the hip bones**, round the trunk: torso, both arms, head/mask. Covering or
  substituting target is a fault and annuls the offender's hit.
- **Off-target (t.98).** A non-valid hit is **not registered and does NOT stop
  the phrase** (unlike foil); it does not annul subsequent hits. (In replay we
  see the whole phrase regardless — this matters for live mode.) Exact target
  boundaries are a **configurable region** for the camera-only path, where
  validity is inferred from geometry.

### 2.2 Lockout & simultaneity — two different windows

These are routinely conflated; the engine must keep them separate.

- **`lockout_window`** — *electrical.* Max time between the two hits for the
  apparatus to register both lights; decides single-touch vs. double. **This
  numeric value is NOT in the Technical Rules** (they speak only of an "interval
  of fencing time"); it lives in the FIE **Material Rules** / apparatus spec.
  Source it there — do not hard-code a guess (order of ~170 ms; see §10).
- **`simul_window`** — *refereeing judgment.* Operationalises t.106.1
  "simultaneous conception and execution": two attacks beginning within it are
  ruled simultaneous (no touch). A tunable, not an electrical constant.

### 2.3 Actions & priority (t.101–t.105)

- **Proper attack (t.101.2–.4).** Correctly carried out when the **straightening
  of the arm — point/edge continuously threatening valid target — precedes the
  start of the lunge / step-forward**, and the hit lands by the time the front
  foot lands. Only a *proper* attack holds priority; the arm-before-lunge
  ordering is the test.
- **Point in line (t.102.1, t.106.4.a).** A fully extended arm threatening
  target, established before the opponent's attack, holds priority. The attacker
  must **deflect** the blade first — *mere contact is not enough* (t.102.1). A
  failed find (dérobement) passes the right of attack to the line holder
  (t.102.2).
- **Parry & riposte (t.105).** A proper parry closes the line and gives the right
  to riposte, but the riposte must be **immediate — no hesitation or pause** — to
  annul the attacker's continuation.
- **Beat attacks (t.104).** Beat on the **foible** (far ⅔) → attack keeps
  priority. Beat on the **forte** (near ⅓) → attack badly executed, opponent gets
  an immediate riposte.
- **Stop-hit / counter-attack (t.103.2, t.106.3.a, t.106.4.e).** Against a
  **simple** attack a stop-hit has **no** priority — the attacker scores even if
  the stop-hit lands first. Against a **compound** attack a stop-hit scores only
  if it arrives **"in time"** (≈ one fencing period before the final movement).
- **Attack dies (t.106.4.d).** If the attacker bends the arm / pauses / withdraws
  the threat, the attack is no longer proper and priority passes to the opponent.
- **Remise (t.106.3.c, t.106.4.f).** Renewing the attack after being parried
  scores **only** if the defender's riposte was delayed; against an immediate
  riposte the remise does not score.

### 2.4 The decision (normative — the t.106 judging table)

Given the phrase's event timeline:

1. **No touch / both off valid target** → no point (t.97/t.98).
2. **Exactly one valid touch within lockout** → that fencer scores; priority
   irrelevant.
3. **Both land valid within lockout** → the convention decides:
   1. **No proper attack from either** → simultaneous action → no point (t.106.1).
   2. **Both attacks begin within `simul_window`** → simultaneous → no point
      (t.106.1).
   3. Priority holder identified (earliest surviving proper attack, or point in
      line). Then:
      - Defender **parried + immediate riposte** (within `riposte_window`) →
        defender scores (t.105). Delayed riposte → attacker's remise scores
        (t.106.3.c).
      - Defender **stop-hit, attack is compound, in time** (`stophit_lead`) →
        defender scores (t.106.4.e). Otherwise the stop-hit yields — simple
        attack (t.106.3.a) or not in time (t.106.4.e).
      - Attacker attacked **into a point in line without deflecting** → line
        holder scores (t.106.4.a).
      - Otherwise the proper attack **keeps priority** → attacker scores
        (t.106.3.b).
4. **Double hit the referee cannot assign** → replace on guard (t.106.5); here
   the engine **abstains**.

This maps onto `judge()` in §7.

### 2.5 Modeled in §2 but not yet in the engine

These need richer perception events than M1 produces; tracked for later
milestones:

- **Beat that deflects a point in line** (t.102.1) — needs a beat/deflect event
  carrying foible vs. forte (t.104); currently a line is only ended by an
  explicit `attack_dies`.
- **Compound-attack feint structure** (t.103) and the precise "one period of
  fencing time" for stop-hit timing — approximated by `stophit_lead`.
- **Dérobement** (t.102.2) — a failed blade-find passing the right of attack.
- **Footwork faults** — flèche and crossing the feet (rear foot fully passing the
  front) are forbidden at saber (t.101.5); fault detection, out of MVP scope.

---

## 3. System architecture

Three layers with a single, serializable contract between them. The contract is
the **event timeline**; everything upstream of it is perception, everything
downstream is convention.

```
                 ┌─────────────────────────── PERCEPTION (ML + classical CV) ──┐
 video clip ───► │  pose estimation  ─┐                                         │
 (+ optional ───►│  blade tracking  ──┼─► per-frame FrameState ─► event         │
  box signal)    │  touch source    ─┘                            extraction    │
                 └──────────────────────────────────────────────────┬──────────┘
                                                                     ▼
                                                          ┌──────── Timeline ───────┐  ◄── the contract
                                                          └────────────┬────────────┘
                 ┌──────────────────── REASONING (deterministic) ──────▼──────────┐
                 │  right-of-way engine  ─►  Call { point, explanation, trace }    │
                 └───────────────────────────────────────────┬─────────────────────┘
                                                              ▼
                 ┌──────────────────────── PRESENTATION ──────▼────────────────────┐
                 │  rendered verdict + annotated clip + confidence / abstention     │
                 └──────────────────────────────────────────────────────────────────┘
```

**Why this split (decided earlier, recorded here):** right-of-way is a written
convention, so the reasoning layer is a **deterministic rules engine**, not a
trained model — it is interpretable, debuggable, tunable, and produces the
explanation as a byproduct. ML is confined to **perception**, where learning
from pixels is unavoidable. The `Timeline` contract lets the two halves be built
and tested independently.

---

## 4. Hardware & capture requirements

| Requirement | Spec | Rationale |
|---|---|---|
| Frame rate | **120–240 fps** | Saber tip moves several m/s; at 30–60 fps it is motion-blurred or skips frames. This is the single highest-leverage capture decision. |
| Shutter | Fast (short exposure) + strong, even lighting | Short exposure to freeze blade motion; needs the extra light. |
| Placement | **Side-on, perpendicular to the piste** (referee's view) | Right-of-way reads off lunge depth, arm extension, advance/retreat — all clearest side-on. |
| Cameras | **Two recommended (one each side)**; one acceptable for MVP | Fencers occlude each other badly at close distance — exactly when the decisive contact happens. Two opposing views let one cover the other's occlusion. |
| Resolution | ≥1080p | Blade is a few px wide; resolution buys tracking robustness. |
| Apparatus tap (optional) | Timestamped box signal: which light(s), valid/off, timing | Trusted touch + timing source; collapses the hardest perception sub-problem. |
| Sync | Frames and (if present) box signal share a common clock | Touch timing must align to frames within a few ms. |

MVP can use consumer hardware (a 120/240 fps phone or action cam). Commit to the
frame rate **before** collecting any footage; nothing recovers a blurred blade in
post.

---

## 5. Data model (the contracts)

Language-agnostic; reference implementation in Python. All coordinates are image
pixels unless noted; all times are seconds from clip start.

```python
Side = enum(LEFT, RIGHT)              # which end of the piste
Target = enum(VALID, INVALID, OFF)    # touch landed on / off valid target / no touch

FencerPose:
    side: Side
    joints: dict[str, (x, y, conf)]   # shoulder, elbow, wrist, hip, knee, foot, head
    arm_angle: float                  # derived: shoulder–elbow–wrist interior angle (~180 = straight)

BladeRay:
    origin: vec2                      # guard, anchored at the weapon wrist
    direction: vec2                   # unit vector
    length: float
    tip: vec2                         # origin + direction*length
    confidence: float                 # 0..1; drives abstention downstream

FrameState:
    t: float
    poses: dict[Side, FencerPose]
    blades: dict[Side, BladeRay]

Event:
    t: float
    kind: enum(ATTACK_START, ATTACK_DIES, LUNGE, ADVANCE, RETREAT,
               POINT_IN_LINE, BLADE_CONTACT, PARRY, TOUCH)
    side: Side                        # actor; for TOUCH, the fencer who landed it
    data: dict                        # e.g. {'target': VALID}, {'parry': LEFT}, {'source': 'box'|'camera'}
    confidence: float

Timeline = ordered list[Event]        # THE contract

Call:
    point: enum(LEFT, RIGHT, NONE, ABSTAIN)
    explanation: str                  # human-readable, convention-grounded
    trace: list[str]                  # each rule that fired, in order
    confidence: float                 # min over the perception evidence the call relied on
    timeline: Timeline                # for audit / replay overlay
```

**Serialization:** `Timeline` and `Call` must round-trip to JSON. This is what
makes the reasoning layer testable from hand-authored fixtures and makes every
call reproducible.

---

## 6. Perception layer

Transforms `video (+ optional box signal)` → `Timeline`.

### 6.1 Pose estimation (backbone, most reliable)

- Off-the-shelf multi-person 2D pose model (RTMPose / ViTPose / YOLO-pose).
- Assign each detection to `LEFT`/`RIGHT` by piste position, with identity
  tracking across frames (fencers cross sides on the piste only between phrases,
  not within one — assign once per phrase and hold).
- Emits `FencerPose` per fencer per frame. Drives arm-extension, lunge,
  advance/retreat, and the guard anchor for blade tracking.
- **De-risking note:** most of saber priority is derivable from pose alone (arm
  extension + body velocity). Pose is the solved, robust part; lean on it.

### 6.2 Blade tracking (hand-anchored — the hard part)

Markerless. The enabling idea: **the blade emanates from the weapon hand**, so we
never search the whole frame.

- Anchor `origin` at the weapon wrist; define a search cone around the forearm
  direction (`wrist − elbow`).
- Restrict an LSD/Hough line-segment search to a ROI around the hand; keep only
  segments that (a) start near the guard, (b) lie within `CONE_HALF` of the
  forearm direction, (c) overlap a motion mask (frame-diff/optical-flow, fast
  pixels only — kills static confounders: piste lines, mask mesh, floor).
- Pick the best candidate (longest × motion overlap); update a **Kalman** filter
  on `(angle, length)`. On no candidate (blur/occlusion), **predict-only** and
  coast on the motion model + hand anchor; drop `confidence`.
- Emits `BladeRay` per fencer per frame. The `confidence` field is the hook for
  downstream abstention.

### 6.3 Touch source (apparatus-optional)

- **Box present:** ingest the timestamped signal; emit `TOUCH` events with
  `data.source='box'`, trusted `target`, and exact `t`. Camera need not detect
  touches.
- **Box absent:** emit `TOUCH` when a blade tip enters the opponent's valid-target
  region (from pose silhouette + target boundary config), with
  `data.source='camera'` and **reduced confidence**. Timing is the frame
  timestamp (hence the frame-rate requirement).
- The two paths produce identical `Event` shapes so the reasoning layer is
  agnostic to provenance — only `confidence`/`source` differ.

### 6.4 Event extraction (FrameState stream → Timeline)

Per-fencer and cross-fencer state machines over the `FrameState` stream:

- **ATTACK_START** — arm crosses `ARM_STRAIGHT` *and* tip is approaching the
  opponent's target. **ATTACK_DIES** — arm bends back below `ARM_BENT` while
  attacking (threat withdrawn → priority lost).
- **POINT_IN_LINE** — arm fully extended, point threatening target, *before* the
  opponent's `ATTACK_START`.
- **LUNGE / ADVANCE / RETREAT** — from foot/hip forward velocity thresholds.
- **BLADE_CONTACT** — the two `BladeRay`s intersect with relative angular
  velocity above `CONTACT_V`; a `classify_parry()` step labels which side's blade
  drove onto the other → optional `PARRY`.
- **TOUCH** — from §6.3.

Every emitted `Event` carries a `confidence` (min of the perception evidence it
rests on). The phrase ends when both fencers halt or `lockout_window` elapses
after the first `TOUCH`.

---

## 7. Reasoning layer — right-of-way engine

Pure function `Timeline → Call`. Deterministic, no I/O, no ML. **Every branch
appends to `trace`**, concatenated into `explanation` — the verdict justifies
itself. **Implemented and tested** in `src/saberref/reasoning/engine.py`; treat
that as the source of truth. The flow below is the readable summary — the direct
encoding of the t.106 judging table (§2.4).

```
judge(timeline, cfg):
  touches = TOUCH events
  if none                      -> NONE  "no touch"
  landed = touches within lockout_window of the first
  valid  = landed on valid target
  if no valid                  -> NONE  "off target"            (t.97/t.98)
  if exactly one valid         -> that side                     (priority irrelevant)

  # both valid within lockout — t.106 decides
  survivors = per-side priority action (ATTACK_START / POINT_IN_LINE) still
              live at the last touch (a side's action is ended by ATTACK_DIES)
  if none                      -> NONE  "simultaneous"          (t.106.1)
  a = earliest survivor;  attacker = a.side;  defender = other(a.side)

  if defender also survives, a is an attack, and (d.t - a.t) <= simul_window
                               -> NONE  "simultaneous"          (t.106.1)

  parry = defender PARRY after a.t
  if parry:
     if (defender_touch - parry) <= riposte_window
                               -> defender  "immediate riposte"        (t.105)
     else                      -> attacker  "delayed riposte → remise"  (t.106.3.c)

  counter = defender ATTACK_START after a.t
  if counter:
     if a is POINT_IN_LINE     -> attacker  "attacked line w/o deflecting" (t.106.4.a)
     compound = a.data.compound
     in_time  = defender_touch + stophit_lead < attacker_touch
     if compound and in_time   -> defender  "stop-hit in time"          (t.106.4.e)
     else                      -> attacker  "simple / late stop-hit yields" (t.106.3.a)

  -> attacker  "attack keeps priority"  (t.106.3.b — tried to avoid and failed)
```

### 7.1 Confidence & abstention

`Call.confidence` = min confidence over the `Event`s the deciding branch relied
on. If it falls below `abstain_threshold`, `point` is overridden to `ABSTAIN`
with the weak evidence named ("referee review"). Calls resting on a trusted box
signal stay high-confidence; the camera-only path is where abstention bites. This
is also where the t.106.5 "referee cannot assign the double" case lands.

### 7.2 Helper contracts (`reasoning/queries.py`, implemented)

`surviving_attacks(events, until_t)`, `parry_by(events, side, after)`,
`attack_by(events, side, after)`, `touch_of(touches, side)`,
`touch_events(events)`, `min_confidence(events)`, `other(side)`. Each is a pure
query over the timeline, unit-tested via the §11.1 fixtures.

---

## 8. Output / presentation

- **Verdict:** `point` (LEFT / RIGHT / NONE / ABSTAIN) + `explanation` string.
- **Trace:** ordered list of rules that fired (the "why", step by step).
- **Annotated replay (nice-to-have for MVP):** the clip overlaid with pose
  skeletons, blade rays, and event markers on a timeline scrubber, so a coach can
  see *what the system saw*. This doubles as the primary debugging tool.
- **Confidence badge:** high / review. Abstentions are a feature, surfaced, not
  hidden.

---

## 9. Tech stack (decided)

All permissive-licensed (Apache-2.0 / BSD / MIT) — the project stays
product-safe.

| Concern | Choice | Notes |
|---|---|---|
| **Language** | Python **3.12** | CV/ML ecosystem. 3.13 avoided — some ML deps still lag. |
| **Env / packaging** | **uv** + pip, lockfile committed | Fast, reproducible, single tool. |
| **Task runner** | `justfile` | Consistent with other projects. |
| **Reasoning engine** | Python, in-process | Pure logic over the JSON `Timeline`. The contract keeps a later port to Go/.NET (embeddable engine) trivial. |
| **Pose** | **RTMPose**, served via **`rtmlib`** | `rtmlib` = ONNX Runtime inference wrapper (CoreML/CPU on Apple Silicon), Apache-2.0, **avoids the `mmcv` build**. Bundles a person detector (RTMDet/YOLOX) — RTMPose is top-down and needs person boxes; for exactly two fencers this is cheap. |
| **Pose (training)** | Full **MMPose** — *optional, deferred* | Only if fencing-specific fine-tuning is needed later (M6+). Not an MVP dependency. |
| **Classical CV** | **OpenCV** (`opencv-contrib-python`) | `ximgproc.FastLineDetector` (plain LSD was patent-pulled from core), optical flow, `cv2.KalmanFilter`, drawing. |
| **Video I/O** | **OpenCV** `VideoCapture`, timestamp = `frame_index / fps` | Replay clips are constant-FPS, so `i/fps` is exact and avoids PyAV. (PyAV was dropped: it and OpenCV both bundle ffmpeg → a duplicate-`libavdevice` crash risk, and PTS isn't needed for constant-FPS replay.) |
| **Numerics** | NumPy | — |
| **Acceleration** | ONNX Runtime **CoreML EP** for pose; PyTorch **MPS** if/when a learned blade model lands | No CUDA assumption (Apple Silicon). Replay mode tolerates CPU; acceleration is iteration speed only. |
| **Overlay / viz** | `supervision` | Draws poses, blade rays, tracks for the annotated-replay debug view (§8). |
| **Config** | `pydantic` + PyYAML loader | Every §10 tunable typed and validated in one file. (`pydantic-settings` can layer env overrides on later if tuning calls for it.) |
| **Tests** | `pytest` + JSON timeline fixtures | The §11.1 reasoning suite. |
| **Labeling** | CVAT or Label Studio | Labeled clip set + blade-label correction (M4/M6). |

**Apple-Silicon install order that avoids build pain:** `uv` env on Python 3.12
→ `opencv-contrib-python`, `numpy`, `onnxruntime`, `rtmlib`,
`supervision`, `pydantic`, `pyyaml`, `pytest` (all ship prebuilt wheels). The
`mmcv`/MMPose toolchain — the one thing that fights `uv`/pip on Mac — is **not**
installed unless and until §M6 fine-tuning is undertaken.

---

## 10. Configuration — the tunables ARE the rulebook

Every judgment knob lives in one config file. When two referees would disagree,
it is almost always one of these — turn a knob, never retrain.

| Param | Layer | Meaning | Source |
|---|---|---|---|
| `lockout_window` | reasoning | Max gap for both lights (electrical) | FIE **Material** Rules / apparatus — **do not guess** |
| `simul_window` | reasoning | Two attacks starting within it → simultaneous (t.106.1) | Refereeing judgment; tune on labeled clips |
| `stophit_lead` | reasoning | "In time" margin a stop-hit needs vs. a compound attack (t.106.4.e) | Refereeing judgment |
| `riposte_window` | reasoning | Max parry→riposte gap to count as immediate (t.105) | Refereeing judgment |
| `abstain_threshold` | reasoning | Min confidence to emit a call vs. review | Product decision |
| `ARM_STRAIGHT` / `ARM_BENT` | perception | Arm angles for attack start / dies | Calibrate on footage |
| `LUNGE_V` | perception | Forward velocity = lunge | Calibrate |
| `CONTACT_V` | perception | Relative blade speed for genuine contact | Calibrate |
| `CONE_HALF`, `GUARD_TOL`, `MOTION_MIN`, `MAX_BLADE_LEN` | perception | Blade-tracker search params | Calibrate |
| target-region boundaries | perception | Valid-target geometry (camera-only path) | FIE t.r. |

---

## 11. Testing & validation

### 11.1 Reasoning layer — no video required (do this first)

- Hand-author `Timeline` JSON fixtures covering every §2.4 branch — the current
  suite (`tests/fixtures/`, 13 cases): no-touch, off-target, single touch,
  attack-no-riposte, immediate parry-riposte, stop-hit in time vs. compound,
  stop-hit late vs. compound, stop-hit on a *simple* attack (attacker scores,
  t.106.3.a), simultaneous, attack-dies, point in line, delayed-riposte→remise
  (t.106.3.c), and low-confidence→abstain.
- Assert `point` **and** that `explanation` names the right reason (with its
  article). 100% deterministic — validates the whole convention before any CV.

### 11.2 Perception layer — sub-metrics

- **Pose:** standard keypoint error on a labeled subset.
- **Blade:** tracked-frame coverage, angular error vs. hand-labeled blade,
  lock-loss rate through occlusion/blur.
- **Events:** precision/recall of `ATTACK_START`, `BLADE_CONTACT`, `PARRY`,
  `TOUCH` vs. hand-annotated phrases.

### 11.3 End-to-end

- A labeled clip set: each clip tagged with the correct call by ≥2 referees, and
  flagged as *unambiguous* vs. *contentious*.
- **Primary metric:** call accuracy on **unambiguous** clips.
- **Secondary:** abstention rate, and abstention *correctness* (does it abstain
  on the contentious set rather than the clean one?).
- Explicitly **do not** chase accuracy on the contentious set; track it
  separately.

### 11.4 Bootstrapping labels

Run the hand-anchored classical tracker on clean footage to auto-label blades,
hand-correct, then (only if needed) train a small blade detector on those labels
for blur/occlusion frames. Use the box signal as free weak labels for touch
timing.

---

## 12. Build order (milestones)

1. **M0 — Contracts & config.** Lock the data model (§5) and `config.yaml`
   skeleton. JSON round-trip tests.
2. **M1 — Reasoning engine + fixtures.** Implement `judge()` and helpers; pass
   the full §11.1 fixture suite. *The convention is done and proven with zero
   CV.*
3. **M2 — Pose backbone.** Pose → `FencerPose`; derive arm-extension and
   body-velocity events. Validate on a few real clips.
4. **M3 — Box ingestion path.** Apparatus signal → `TOUCH` events. End-to-end
   call on clips *with* a box, using pose-only priority. First real verdicts.
5. **M4 — Blade tracker.** Hand-anchored ray tracker → `BladeRay` →
   `BLADE_CONTACT`/`PARRY`. Enables parry-riposte vs. counter-attack
   discrimination and the camera-only touch path.
6. **M5 — Abstention & presentation.** Confidence plumbing, annotated-replay
   overlay, review flagging.
7. **M6 — Evaluation harness.** Labeled clip set + metrics dashboard (§11.3).

Each milestone is independently demoable. The riskiest piece (M4 blade tracking)
comes after the system already produces calls, so it degrades gracefully rather
than blocking everything.

---

## 13. Risks & open questions

- **Perception, not logic, is the bottleneck.** If blade/contact detection is
  noisy, no engine saves it — hence abstention as a first-class output and the
  pose-heavy strategy.
- **Occlusion at close distance** — the decisive moment is the worst-occluded.
  Mitigation: two opposing cameras (M-future fusion).
- **Frame rate** — non-negotiable; verify the capture chain actually delivers the
  configured fps with short exposure before any data collection.
- **Pin the rulebook.** §2 is reconciled against `doc/fie_technical_rules.pdf`
  (Dec 2025), articles t.96–t.106. The numeric `lockout_window` is **not** in
  that document — it is in the FIE **Material** Rules / apparatus spec and still
  needs to be sourced there (the Technical Rules only say "interval of fencing
  time").
- **Contentious calls are out of reach by design** — set expectations: the tool
  abstains, it doesn't arbitrate disputes.
- **Two-camera fusion** is specced as recommended but its geometry/calibration is
  deferred; MVP can run single-camera with higher abstention.

---

## 14. Future work

- Live / real-time mode over the same engine (streaming capture, fast inference,
  on-the-fly phrase segmentation).
- Foil (shared right-of-way engine, foil target/timing) and épée (no-convention
  mode: first-within-window scores, else both).
- Two-camera fusion; 3D lift for depth-aware contact.
- Penalty/card detection (crossing feet, corps-à-corps, covering target).
- Coaching analytics across many phrases (tendencies, tempo, distance).
```

---

## 15. Glossary

- **Phrase d'armes** — a continuous exchange of fencing actions from start to
  the touch (or halt).
- **Right-of-way / priority / convention** — the rules deciding which of two
  simultaneous hits scores, in saber and foil.
- **Riposte** — the attack that follows a successful parry.
- **Remise** — a renewal of the original attack after being parried (no priority
  vs. an immediate riposte).
- **Attack au marche** — an attack initiated with a step forward.
- **Lockout** — the electrical window after the first hit within which a second
  hit still registers.

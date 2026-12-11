# Pose track — API, limits and checks

Owner: Computer vision / pose tracking (MediaPipe Pose, keypoint stability,
posture-anomaly logic).

Files: `vision/pose.py`, `vision/posture.py`, `vision/tools/pose_check.py`,
`tests/test_pose.py`.

## What it does

| Step | Code | Output |
|---|---|---|
| Detect 19 body keypoints (MediaPipe PoseLandmarker, Tasks API, VIDEO mode) | `PoseTracker.update` | `landmarks`, `detected` |
| Reject bad frames (degenerate torso, impossible jump, low visibility) | `PoseTracker._accept` | `rejected_frames` |
| Stabilise keypoints (One-Euro filter per landmark/axis) | `PoseTracker._smooth` | `jitter`, `stability` |
| Classify posture (supine / prone / lateral / unknown) | `classify_posture` | `posture`, `posture_score` |
| Score posture anomalies over time (durations + hysteresis + cooldown) | `PostureAnomalyDetector.update` | `component`, `flags`, `onset` |

## Integration (pipeline)

```python
from vision.pose import PoseConfig, PoseTracker
from vision.posture import PostureAnomalyDetector

pose = PoseTracker(cfg.pose if hasattr(cfg, "pose") else None)   # optional model_path
posture = PostureAnomalyDetector()

for frame_rgb, t, n in frames:                    # RGB uint8 HxWx3
    r = pose.update(frame_rgb, t, n)               # or update_bgr / update_landmarks
    a = posture.update(t, posture=r.posture, score=r.posture_score,
                       stability=r.stability, face_visibility=r.face_visibility,
                       detected=r.detected, jitter=r.jitter, stale=r.stale)
    rec["pose"] = r.to_telemetry()                 # pose block for telemetry
    rec["contract"] = r.to_contract(a)             # pose/vitals/meta for the UIs
```

* `r.to_telemetry()` returns exactly the pose block already used by
  `synthetic_test.jsonl` / `mock_pose.jsonl`, plus two additive keys:
  `stability` (0..1) and `stale` (held last pose). Existing readers ignore them.
* `r.to_contract()` returns exactly the keys in `contract_sample.json`
  (`pose.shoulder_position/hip_position/orientation`, `vitals.posture/
  movement_status`, `meta.*`). No extra keys.
* `posture_irregular` for the stress module is `a.irregular`; its weight is
  `a.component` (0..1). Use `a.onset` to emit at most one alert per event.
* `PoseResult` exposes `posture` (the label already carries the side, e.g.
  `left_lateral`), `posture_score`, `stability`, `jitter`, `face_visibility`,
  `shoulder_position`/`hip_position` and `detected`. Nothing else is needed.
* `a.quality_component` covers tracking problems (pose lost, unstable
  keypoints). It is **not** clinical and must not raise the stress score.
* Throttling is internal (`frame_stride`, default every 3rd frame). Call
  `update` every frame; held poses are flagged `stale`.
* One tracker per video/thread. Call `reset()` between subjects. Not thread-safe.

## Posture rules

| Flag | Condition | Enter / exit | Severity | Clinical |
|---|---|---|---|---|
| `prone_face_occluded` | `prone` and face visibility < 0.35 | 8 s / 3 s, 30 s cooldown | critical | yes (1.00) |
| `posture_restless` | ≥ 4 confident posture changes in 60 s | immediate / 20 s, 60 s cooldown | warning | yes (0.45) |
| `tracking_unstable` | stability < 0.35 | 5 s / 2 s | info | no (0.25) |
| `pose_lost` | no detection | 10 s / 1 s | info | no (0.30) |

Thresholds: `vision.posture.PostureConfig`. They are tuned on synthetic
landmarks, not on infants. Re-tune with the AIR data when it is available.

## Failure behaviour

| Situation | Behaviour |
|---|---|
| MediaPipe / model missing | `backend == "unavailable"`, `error` set, result `detected: False`; no exception |
| Explicit `model_path` is wrong | reported as-is (no silent fallback to the default model) |
| RGBA / float / non-contiguous frame | alpha dropped, clipped to uint8, made contiguous; 4-channel input is safe |
| Detector raises (bad frame, native lib) | caught, `error` set, last pose held up to `max_hold_s` (1 s), then not detected |
| NaN / short / missing landmarks | that landmark is skipped; frame still usable if shoulders + hips exist |
| Single glitch frame (> 0.35 torso lengths/frame) | whole frame rejected, previous pose kept |
| No GPU | CPU path only; ~75 fps with pose disabled, pose every 3rd frame costs ~33 fps on the synthetic fixture (see README) |

## Limits (for the report)

* MediaPipe Pose is trained on **adults**. Infant accuracy is not established.
  The adult model on infant video is a known limitation, not a solved problem.
* Posture labels are heuristics on 2-D geometry with a confidence score.
  `prone` means "face landmarks are hidden", not "airway obstructed".
* The posture anomaly is rule-based with fixed thresholds. It is not validated
  against clinical events and must not be presented as one.

## Checks run

```bash
python -m unittest discover -s tests -v        # 33 tests, no MediaPipe needed
python -m vision.tools.pose_check --jsonl mock_pose.jsonl
python -m vision.tools.pose_check --video air400_demo.mp4 --out pose_run.jsonl
```

Covered: schema/contract keys, NaN safety, classifier thresholds, One-Euro
jitter reduction and step lag, glitch rejection, dropout/hold, anomaly
durations, hysteresis, cooldown, window bookkeeping, out-of-order timestamps,
stubbed MediaPipe adapter (throttle + increasing timestamps), unavailable
backend, and a 900-frame replay of `mock_pose.jsonl`.

Not covered here: real MediaPipe inference. MediaPipe/OpenCV need system
libraries (`libxcb`, `libGL`) and the `.task` model, which were not available in
the build environment. Run the `--video` command on a machine that has them.

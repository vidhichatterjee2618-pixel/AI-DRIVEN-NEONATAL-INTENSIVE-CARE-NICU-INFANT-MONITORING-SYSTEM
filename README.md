# NICU Infant Monitoring — integrated workspace

Academic replay/evaluation prototype. **Not a medical device; nothing here is a clinical diagnosis.**

| Folder | Role |
|---|---|
| `nicu_cv/` | CV pipeline, telemetry bridge, launcher, web dashboard. **Start here: [`nicu_cv/README.md`](nicu_cv/README.md) has the clean-start walkthrough.** |
| `3d-visualization/` | 3D avatar module, served live at `/viz/index.html?live=1` |
| `nicu_mobile/` | Flutter Android app (`--dart-define=NICU_WS_URL=ws://10.0.2.2:8765`) |
| `vitals-respiration-module/` | Stand-alone batch respiration module (manual ROI, offline JSON); not on the live path |
| `attic/` | Files moved aside during integration, with reasons |
| `INTEGRATION_REPORT.md` | What was changed, how it was verified, what is still open |

```bash
cd nicu_cv && pip install -r requirements.txt && python run.py
```

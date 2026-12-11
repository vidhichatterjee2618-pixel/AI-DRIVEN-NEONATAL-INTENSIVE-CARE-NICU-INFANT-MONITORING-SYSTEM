# attic/

Files moved out of the active tree during integration (2026-12-11). Nothing here is imported or
referenced by code, tests or launchers (checked with `grep` before moving). Kept rather than deleted
because they are supplied data or their purpose was not certain.

| Moved file(s) | From | Why |
|---|---|---|
| `nicu_cv_flutter_stub/main.dart`, `theme.dart`, `pubspec.yaml` | `nicu_cv/` | Earlier Flutter stub. It imports `screens/…` and `services/telemetry_service.dart`, which never existed in `nicu_cv`, so it could not compile. Superseded by `nicu_mobile/`. |
| `nicu_cv_root_duplicates/synthetic_test.mp4`, `synthetic_test.truth.json` | `nicu_cv/` | Byte-identical copies of `nicu_cv/data/…` (SHA-256 `9ecea39d…`, `818bde87…`). Code and docs use the `data/` copies. |
| `nicu_cv_root_duplicates/synthetic_test.jsonl` | `nicu_cv/` | Older telemetry export (different from `data/synthetic_test.jsonl`); not referenced. |
| `nicu_cv_scripts/ws_client.py` | `nicu_cv/` | One-off smoke client with a hard-coded URL; replaced by `python -m bridge.acceptance`. |
| `3d-visualization/NICU_3D_Visualization.zip` | `3d-visualization/` | Archive of the same module (differs only in CRLF line endings). Its `.env.example` and `.gitignore`, missing from the extracted copy, were restored to `3d-visualization/`. |

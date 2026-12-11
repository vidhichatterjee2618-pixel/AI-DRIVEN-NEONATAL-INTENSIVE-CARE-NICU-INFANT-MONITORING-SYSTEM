# NICU Vision - Evaluation Report

> Academic proof of concept. Not a medical device. Not clinically validated.

## Synthetic Fixture (known ground truth)

- clip: `synthetic_test`
- duration: 104.0s
- respiration: **n=2104 MAE=5.75 RMSE=10.78 medianAE=0.58 p90AE=20.02 bias=+0.12 within5=64.3% within10=80.6% harmonic=5.0%**

### Per-segment breakdown

| segment | window (s) | true bpm | est bpm | MAE |
|---|---|---:|---:|---:|
| normal | 0-22 | 45.0 | 44.6 | 0.56 |
| tachypnea | 22-34 | 78.0 | 69.6 | 8.43 |
| apnea | 34-64 | - | 54.8 | - |
| normal | 64-76 | 45.0 | 40.1 | 4.91 |
| irregular | 76-88 | 44.4 | 53.0 | 11.19 |
| normal | 88-104 | 45.0 | 49.3 | 4.87 |

### Apnea event detection (synthetic fault injection)

```
events true=1 detected=1 TP=1 FN=0 FP=0 recall=1.00 precision=1.00 latency mean=21.5s max=21.5s
```

### Stress score distribution

- mean: 0.0842
- max: 0.3992
- p95: 0.3903
- frac_critical: 0.0904
- frac_elevated: 0.0000
- frac_normal: 0.9096


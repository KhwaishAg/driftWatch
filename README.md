# Driftwatch: Behavioral Anomaly Detection

A system that spots cyber threats by learning what normal behaviour looks like for each user, service account and edge device, then flagging access that doesn't fit. It runs on synthetic access logs, explains every alert, and ships with a Streamlit dashboard for analysts.

Built for the Honeywell hackathon. The full write-up is in [`Driftwatch_Report.pdf`](Driftwatch_Report.pdf) and the slides are in [`Driftwatch_Deck.pdf`](Driftwatch_Deck.pdf).

## What it does

- **Learns a baseline per entity.** Each user, service account and edge device gets its own profile of usual login hours, locations, resources, auth methods and device fingerprint.
- **Scores every event with several detectors** and combines them into one anomaly score.
- **Names the likely attack** (brute force, credential stuffing, impossible travel, lateral movement, device spoofing, low-and-slow exfiltration) so an analyst knows where to start.
- **Explains each alert** in plain language, so an analyst can see why it fired.
- **Copes with drift and cold starts**: legitimate changes in behaviour shouldn't be flagged forever, and brand-new entities with no history can still be scored.

## How it works

```
access logs ──► features ──► detectors ──────────────────► fused score ──► alerts
                              ├─ per-entity baseline profile        │
                              ├─ Isolation Forest                   ▼
                              ├─ channel scorer              attack-type classifier
                              └─ GRU sequence autoencoder           │
                                                                    ▼
                                                        SHAP + reconstruction-error
                                                        explanation for each alert
```

| Stage | What it is | Why |
|---|---|---|
| Baseline profiler | Per-entity statistics with an EWMA update | Compares an event to that entity's own habits |
| Isolation Forest | Unsupervised outlier detector | Catches odd feature combinations |
| Channel scorer | Scores individual signals such as auth, geo and resource | Catches single-signal oddities |
| GRU autoencoder | One small model per entity type, trained on normal sessions only | Learns normal sequence rhythm, so it needs no labelled attacks and handles the extreme class imbalance |
| Fusion | Weighted blend of the detectors, tuned on validation data | Combines their strengths |
| Classifier | XGBoost on flagged events | Says which attack an alert most resembles |
| Explainability | TreeSHAP on the classifier plus per-feature reconstruction error from the GRU | Answers both "why this attack type" and "why was this flagged at all" |

## Synthetic data

There is no real log data. `data_gen/generator.py` produces about 1,500 entities (60% users, 15% service accounts, 25% edge devices) with habitual behaviour, then injects six attack types plus an ambiguous "insider drift" case. The details, rates and assumptions are in [`data_gen/schema.md`](data_gen/schema.md).

The generator was deliberately made harder after a first version turned out to be solvable by a couple of if-statements (for example, a single failed-auth rule caught all brute force with no false positives). It now has:

- **Noisy normals**: ordinary sessions sometimes look suspicious (typo'd passwords, off-hours work, new locations)
- **Partial attacks**: 20% of each attack is generated in a weakened, ambiguous form
- **Temporal splits**, with cold-start entities and a drift window in the test set

## Results

Honest numbers on the held-out test split, with the data deliberately made hard:

| Measure | Result |
|---|---|
| PR-AUC on hard anomalies | 0.44 |
| Recall at the alert budget | 17% |
| False positive rate at the alert budget | 32% |
| Attack types surfaced | 5 of 6 |
| Detection latency per event | about 26 ms (about 32 ms including the explanation) |

Per-type recall at the alert budget is strongest for brute force and credential stuffing, and weakest for low-and-slow exfiltration and device spoofing, which are meant to be subtle. Everything is in `eval/metrics.json`, `eval/fusion_tuning.json` and `eval/latency_benchmark_results.json`.

Known limitation: the profiler's drift-absorbing `update()` works and has a demo (`eval/drift_decay_demo.py`), but the main scoring pipeline currently fits the profile once on training data and does not call it. Wiring it into the scoring loop is a small follow-up.

## Dashboard

A Streamlit app with six pages:

- **Dashboard**: overview of recent activity and alerts
- **Alerts**: ranked alert queue
- **Investigation**: dig into one entity or alert
- **Analytics**: model and detection performance
- **Generator**: create new synthetic sessions and run the trained models on them live, with no retraining, so the demo stays fast
- **Explain**: per-alert explanations

## Run it

You need Python and a Postgres database (the project uses [Neon](https://neon.tech/)).

```bash
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt

echo "DATABASE_URL=your_postgres_connection_string" > .env
python db/connect.py          # creates the tables
streamlit run dashboard/app.py
```

The trained models are included in `models/saved/`, so you don't need to retrain to try the dashboard. To rebuild the pipeline end to end, use `eval/run_pipeline.py` after generating data with `data_gen/generator.py`.

## Tech stack

Python, PyTorch (GRU autoencoders), XGBoost, scikit-learn, SHAP, pandas and NumPy, Faker (synthetic data), Streamlit and Plotly (dashboard), PostgreSQL with SQLAlchemy.

## Project layout

```
data_gen/    synthetic access-log generator and schema notes
db/          Postgres schema and connection helper
models/      baseline profiler, GRU sequence model, classifier, features, saved models
explain/     SHAP layer and plain-language reason strings
eval/        metrics, fusion tuning, latency benchmark, drift demo, full pipeline
dashboard/   Streamlit app and pages
report/      report build scripts and figures
```

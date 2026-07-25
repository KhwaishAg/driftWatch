# Synthetic Data Schema, Attack Taxonomy, and Assumptions

## Schema fields (maps to `raw_events` table)

| Field | Type | Description |
|---|---|---|
| entity_id | text | user_id or device_id |
| entity_type | enum | user / service_account / edge_device |
| timestamp | datetime | access or connection time |
| source_ip / geo_location | text | origin of access |
| resource_accessed | text | file, endpoint, port, or device function |
| auth_method | text | password / token / certificate / biometric |
| session_duration | int (sec) | length of connection |
| command_sequence | JSON list | ordered actions taken (privileged sessions only) |
| device_fingerprint | JSON | OS/firmware version, MAC, protocol |
| label | text | normal / anomaly_type — ground truth only, hidden at inference |

## Entity population assumptions

- ~1,500 entities: 60% user, 15% service_account, 25% edge_device.
- Each entity gets a fixed habitual profile at generation time: home geo, 1-3 typical resources,
  a login-hour distribution (Gaussian, entity-specific mean/std), a default auth_method, and a
  stable device_fingerprint.
- Normal sessions are sampled from this profile with noise (geo jitter within home region,
  +/- hour variance, occasional new-but-plausible resource access).

## Attack taxonomy and injection logic

| Pattern | Injection rate | Simulation logic | Label |
|---|---|---|---|
| Normal baseline | ~97% of sessions | Per-entity habitual pattern + noise | normal |
| Brute force | 0.5% of sessions | 5-20 rapid failed auth_method attempts from one source_ip in <2 min window | brute_force |
| Impossible travel | 0.5% | Same entity_id, two geo_locations >1000km apart, time gap too short for travel | impossible_travel |
| Credential stuffing | 0.5% | Many entity_ids (10-50), few source_ips (1-3), high failure rate (>70%) in a short window | credential_stuffing |
| Lateral movement | 0.5% | Entity accesses 5+ resources never seen in its history within one session/short window | lateral_movement |
| Device spoofing | 0.5% | device_id reappears with mismatched OS/MAC vs its historical fingerprint | device_spoofing |
| Low-and-slow exfiltration | 0.5% | Small, off-hours resource_accessed volume, gradually increasing over 1-3 weeks | exfiltration |
| Insider drift (edge case) | 1% | Legitimate entity slowly expands resource footprint over weeks — ambiguous, used for FP tuning, NOT counted as a hard anomaly in headline metrics | insider_drift (soft label) |

Total injected anomaly rate: ~3% of sessions (within the assignment's suggested 0.5-3% range),
split roughly evenly across the 6 hard attack types plus a separate insider_drift edge-case slice.

## Splits

- Temporal split: train (70%, mostly normal + light anomalies), val (15%), test (15%, heavier
  anomaly concentration).
- Test set specifically includes:
  - Cold-start entities: ~5% of test entities have zero history in train/val.
  - Drift window: a late-time-slice subset where a portion of "normal" entities have shifted
    login hours / resource sets on purpose, to test that the model doesn't permanently flag
    legitimate evolution.

## Known assumptions / limitations (goes into final report verbatim)

- Attack behavior is simulated, not adversarially adaptive — real attackers respond to defenses,
  synthetic ones don't.
- Noise distributions (Gaussian) are a simplification of real human/device behavior variance.
- Injection rates are fixed at generation time, not learned from real incident data (none available).

"""
Driftwatch synthetic access-log generator.

Builds a population of entities (users / service_accounts / edge_devices), each with a
habitual behavioral profile, then generates normal sessions plus 8 injected behavior
patterns (see data_gen/schema.md for the full taxonomy and rate assumptions).

Usage:
    python data_gen/generator.py                # generates + writes to Postgres + local CSV backup
    python data_gen/generator.py --no-db         # local CSV only, skip DB write (useful if DB is unreachable)
    python data_gen/generator.py --total 50000   # override total session count (default 120,000)
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from faker import Faker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

RNG_SEED = 42
np.random.seed(RNG_SEED)
fake = Faker()
Faker.seed(RNG_SEED)

# ---------------------------------------------------------------------------
# Configuration (mirrors data_gen/schema.md — keep these two files in sync)
# ---------------------------------------------------------------------------

N_ENTITIES = 1500
ENTITY_TYPE_MIX = {"user": 0.60, "service_account": 0.15, "edge_device": 0.25}

SIM_DAYS = 90
SIM_END = datetime(2026, 7, 25)
SIM_START = SIM_END - timedelta(days=SIM_DAYS)

TRAIN_FRAC, VAL_FRAC = 0.70, 0.15  # remaining 0.15 = test

COLD_START_ENTITY_FRAC = 0.05   # fraction of entities held out entirely until the test window
DRIFT_ENTITY_FRAC = 0.10        # fraction of entities that legitimately shift behavior late

ANOMALY_RATES = {
    "brute_force": 0.005,
    "impossible_travel": 0.005,
    "credential_stuffing": 0.005,
    "lateral_movement": 0.005,
    "device_spoofing": 0.005,
    "exfiltration": 0.005,
    "insider_drift": 0.010,
}

RESOURCE_POOL = [
    "hr_portal", "finance_db", "customer_crm", "code_repo", "cloud_console",
    "vpn_gateway", "email_server", "file_share", "admin_panel", "billing_system",
    "plc_controller", "scada_hmi", "sensor_gateway", "firmware_update_svc",
    "backup_vault", "log_aggregator", "identity_provider", "ticketing_system",
]
AUTH_METHODS = ["password", "token", "certificate", "biometric"]
GEO_CITIES = [(fake.city(), fake.country()) for _ in range(40)]  # fixed pool of plausible locations
OS_LIST = ["Windows 11", "Windows Server 2022", "Ubuntu 22.04", "macOS 14", "RTOS-Edge 3.2", "iOS 17"]


def random_geo():
    return GEO_CITIES[np.random.randint(len(GEO_CITIES))]


def random_mac():
    return ":".join(f"{np.random.randint(0, 256):02x}" for _ in range(6))


# ---------------------------------------------------------------------------
# Entity population
# ---------------------------------------------------------------------------

class Entity:
    __slots__ = (
        "entity_id", "entity_type", "home_city", "home_country", "typical_resources",
        "login_hour_mean", "login_hour_std", "auth_method", "os", "mac", "protocol",
        "session_duration_mean", "cold_start", "drift",
    )

    def __init__(self, idx, entity_type, cold_start, drift):
        prefix = {"user": "usr", "service_account": "svc", "edge_device": "dev"}[entity_type]
        self.entity_id = f"{prefix}_{idx:05d}"
        self.entity_type = entity_type
        self.home_city, self.home_country = random_geo()
        n_resources = np.random.randint(2, 4)
        self.typical_resources = list(np.random.choice(RESOURCE_POOL, n_resources, replace=False))
        self.login_hour_mean = np.random.normal(13, 4) % 24 if entity_type != "edge_device" else np.random.uniform(0, 24)
        self.login_hour_std = np.random.uniform(1.0, 2.5)
        self.auth_method = np.random.choice(AUTH_METHODS, p=[0.45, 0.30, 0.15, 0.10])
        self.os = np.random.choice(OS_LIST)
        self.mac = random_mac()
        self.protocol = np.random.choice(["HTTPS", "SSH", "RDP", "MQTT", "OPC-UA"])
        self.session_duration_mean = np.random.uniform(120, 1800)
        self.cold_start = cold_start
        self.drift = drift

    def fingerprint(self, spoofed=False):
        if spoofed:
            return json.dumps({
                "os": np.random.choice([o for o in OS_LIST if o != self.os]),
                "mac": random_mac(),
                "protocol": self.protocol,
            })
        return json.dumps({"os": self.os, "mac": self.mac, "protocol": self.protocol})


def build_entities():
    entities = []
    types = np.random.choice(
        list(ENTITY_TYPE_MIX.keys()), N_ENTITIES, p=list(ENTITY_TYPE_MIX.values())
    )
    cold_start_flags = np.random.rand(N_ENTITIES) < COLD_START_ENTITY_FRAC
    drift_flags = np.random.rand(N_ENTITIES) < DRIFT_ENTITY_FRAC
    for i, t in enumerate(types):
        entities.append(Entity(i, t, cold_start_flags[i], drift_flags[i] and not cold_start_flags[i]))
    return entities


# ---------------------------------------------------------------------------
# Session generation
# ---------------------------------------------------------------------------

_event_id_counter = 0


def next_event_id():
    global _event_id_counter
    _event_id_counter += 1
    return _event_id_counter


def make_row(entity, ts, source_ip=None, geo=None, resource=None, auth_method=None,
             auth_success=True, duration=None, command_sequence=None, fingerprint=None):
    city, country = geo if geo else (entity.home_city, entity.home_country)
    return {
        "event_id": next_event_id(),
        "entity_id": entity.entity_id,
        "entity_type": entity.entity_type,
        "timestamp": ts,
        "source_ip": source_ip or fake.ipv4_public(),
        "geo_location": f"{city}, {country}",
        "resource_accessed": resource or np.random.choice(entity.typical_resources),
        "auth_method": auth_method or entity.auth_method,
        "auth_success": auth_success,
        "session_duration_sec": int(duration if duration is not None else max(5, np.random.normal(entity.session_duration_mean, entity.session_duration_mean * 0.3))),
        "command_sequence": json.dumps(command_sequence or []),
        "device_fingerprint": fingerprint or entity.fingerprint(),
    }


def random_timestamp(entity, day_offset_range, drift_shift=False):
    day_offset = np.random.uniform(*day_offset_range)
    ts_date = SIM_START + timedelta(days=day_offset)
    hour_mean = entity.login_hour_mean
    if drift_shift:
        hour_mean = (hour_mean + 8) % 24  # legitimate shift to a different working pattern
    hour = np.clip(np.random.normal(hour_mean, entity.login_hour_std), 0, 23.99)
    return ts_date.replace(hour=0, minute=0, second=0) + timedelta(hours=hour)


def gen_normal_sessions(entities, n_target):
    rows, labels = [], []
    active_entities = [e for e in entities if not e.cold_start]
    per_entity = max(1, n_target // len(active_entities))
    for e in active_entities:
        n_sessions = np.random.poisson(per_entity)
        for _ in range(n_sessions):
            in_drift_window = e.drift and np.random.rand() < 0.5  # drift only shows up in later sessions
            day_range = (63, 90) if in_drift_window else (0, 90)
            ts = random_timestamp(e, day_range, drift_shift=in_drift_window)
            geo = random_geo() if np.random.rand() < 0.03 else None  # small legit travel noise
            row = make_row(e, ts, geo=geo)
            rows.append(row)
            labels.append("normal")
    # cold-start entities: sessions only in the final test window (last 15% of days), sparse history
    for e in entities:
        if e.cold_start:
            n_sessions = np.random.randint(1, 4)
            for _ in range(n_sessions):
                ts = random_timestamp(e, (77, 90))
                rows.append(make_row(e, ts))
                labels.append("normal")
    return rows, labels


def gen_brute_force(entities, n_target):
    rows, labels = [], []
    n_incidents = max(1, n_target // 10)
    candidates = [e for e in entities if not e.cold_start]
    for _ in range(n_incidents):
        e = np.random.choice(candidates)
        attacker_ip = fake.ipv4_public()
        start = random_timestamp(e, (0, 90))
        burst = np.random.randint(5, 20)
        for i in range(burst):
            ts = start + timedelta(seconds=int(np.random.uniform(1, 90) * i))
            row = make_row(e, ts, source_ip=attacker_ip, auth_success=False,
                            auth_method=np.random.choice(AUTH_METHODS), duration=5)
            rows.append(row)
            labels.append("brute_force")
    return rows, labels


def gen_impossible_travel(entities, n_target):
    rows, labels = [], []
    candidates = [e for e in entities if not e.cold_start]
    for _ in range(n_target):
        e = np.random.choice(candidates)
        ts1 = random_timestamp(e, (0, 90))
        far_geo = random_geo()
        ts2 = ts1 + timedelta(minutes=np.random.randint(5, 45))  # implausible for real distance
        rows.append(make_row(e, ts1))
        labels.append("normal")
        rows.append(make_row(e, ts2, geo=far_geo))
        labels.append("impossible_travel")
    return rows, labels


def gen_credential_stuffing(entities, n_target):
    rows, labels = [], []
    n_incidents = max(1, n_target // 15)
    for _ in range(n_incidents):
        n_ips = np.random.randint(1, 3)
        ips = [fake.ipv4_public() for _ in range(n_ips)]
        targets = np.random.choice(entities, np.random.randint(10, 50), replace=False)
        start = random_timestamp(np.random.choice(entities), (0, 90))
        for i, e in enumerate(targets):
            ts = start + timedelta(seconds=int(np.random.uniform(1, 20) * i))
            success = np.random.rand() < 0.15
            row = make_row(e, ts, source_ip=np.random.choice(ips), auth_success=success, duration=5)
            rows.append(row)
            labels.append("credential_stuffing")
    return rows, labels


def gen_lateral_movement(entities, n_target):
    rows, labels = [], []
    candidates = [e for e in entities if not e.cold_start]
    for _ in range(n_target):
        e = np.random.choice(candidates)
        ts = random_timestamp(e, (0, 90))
        unseen_resources = [r for r in RESOURCE_POOL if r not in e.typical_resources]
        n_touched = min(len(unseen_resources), np.random.randint(5, 8))
        touched = list(np.random.choice(unseen_resources, n_touched, replace=False))
        row = make_row(e, ts, resource=", ".join(touched), command_sequence=[
            f"access:{r}" for r in touched
        ], duration=np.random.uniform(300, 900))
        rows.append(row)
        labels.append("lateral_movement")
    return rows, labels


def gen_device_spoofing(entities, n_target):
    rows, labels = [], []
    candidates = [e for e in entities if e.entity_type == "edge_device" and not e.cold_start]
    if not candidates:
        candidates = [e for e in entities if not e.cold_start]
    for _ in range(n_target):
        e = np.random.choice(candidates)
        ts = random_timestamp(e, (0, 90))
        row = make_row(e, ts, fingerprint=e.fingerprint(spoofed=True))
        rows.append(row)
        labels.append("device_spoofing")
    return rows, labels


def gen_exfiltration(entities, n_target):
    rows, labels = [], []
    n_incidents = max(1, n_target // 8)
    candidates = [e for e in entities if not e.cold_start]
    for _ in range(n_incidents):
        e = np.random.choice(candidates)
        start_day = np.random.uniform(0, 75)
        n_events = np.random.randint(6, 10)
        for i in range(n_events):
            ts = (SIM_START + timedelta(days=start_day + i * np.random.uniform(1, 3))).replace(
                hour=np.random.randint(0, 5)  # off-hours
            )
            row = make_row(e, ts, resource=np.random.choice(e.typical_resources + ["backup_vault", "file_share"]),
                            duration=np.random.uniform(60, 300))
            rows.append(row)
            labels.append("exfiltration")
    return rows, labels


def gen_insider_drift(entities, n_target):
    """Ambiguous edge case: legitimate entity slowly expands privilege/resource footprint.
    Soft-labeled — excluded from headline hard-anomaly metrics, used for FP-rate tuning."""
    rows, labels = [], []
    candidates = [e for e in entities if not e.cold_start]
    for _ in range(n_target // 5):
        e = np.random.choice(candidates)
        new_resources = list(np.random.choice(
            [r for r in RESOURCE_POOL if r not in e.typical_resources], 2, replace=False
        ))
        for i, r in enumerate(new_resources):
            ts = random_timestamp(e, (60 + i * 10, 90))
            row = make_row(e, ts, resource=r)
            rows.append(row)
            labels.append("insider_drift")
    return rows, labels


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def assign_split(df):
    df = df.sort_values("timestamp").reset_index(drop=True)
    n = len(df)
    train_end = int(n * TRAIN_FRAC)
    val_end = int(n * (TRAIN_FRAC + VAL_FRAC))
    split = np.array(["train"] * n)
    split[train_end:val_end] = "val"
    split[val_end:] = "test"
    df["split"] = split
    return df


def generate(total_sessions: int):
    entities = build_entities()
    anomaly_total = int(total_sessions * sum(ANOMALY_RATES.values()))
    normal_total = total_sessions - anomaly_total

    all_rows, all_labels = [], []

    print(f"Generating ~{normal_total} normal sessions across {len(entities)} entities...")
    r, l = gen_normal_sessions(entities, normal_total)
    all_rows += r; all_labels += l

    for name, gen_fn in [
        ("brute_force", gen_brute_force),
        ("impossible_travel", gen_impossible_travel),
        ("credential_stuffing", gen_credential_stuffing),
        ("lateral_movement", gen_lateral_movement),
        ("device_spoofing", gen_device_spoofing),
        ("exfiltration", gen_exfiltration),
        ("insider_drift", gen_insider_drift),
    ]:
        n = int(total_sessions * ANOMALY_RATES[name])
        print(f"Injecting {name} (~{n} rows)...")
        r, l = gen_fn(entities, n)
        all_rows += r; all_labels += l

    df = pd.DataFrame(all_rows)
    df["label"] = all_labels
    df = assign_split(df)

    print(f"\nTotal rows generated: {len(df)}")
    print(df["label"].value_counts())
    print("\nSplit sizes:")
    print(df["split"].value_counts())

    entity_meta = pd.DataFrame([{
        "entity_id": e.entity_id, "entity_type": e.entity_type, "cold_start": e.cold_start, "drift": e.drift
    } for e in entities])

    return df, entity_meta


def write_local_csv(df, entity_meta, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    events_cols = [c for c in df.columns if c != "label"]
    df[events_cols].to_csv(os.path.join(out_dir, "raw_events.csv"), index=False)
    df[["event_id", "label"]].to_csv(os.path.join(out_dir, "ground_truth_labels.csv"), index=False)
    entity_meta.to_csv(os.path.join(out_dir, "entity_meta.csv"), index=False)
    print(f"\nWrote local CSV backups to {out_dir}/")


def write_db(df):
    from db.connect import get_engine
    from sqlalchemy import text

    engine = get_engine()
    events_cols = [c for c in df.columns if c != "label"]
    events_df = df[events_cols]
    labels_df = df[["event_id", "label"]]

    print("\nWriting to Postgres (this may take a minute for large batches)...")
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE alerts, ground_truth_labels, raw_events RESTART IDENTITY CASCADE"))

    events_df.to_sql("raw_events", engine, if_exists="append", index=False, method="multi", chunksize=2000)
    labels_df.to_sql("ground_truth_labels", engine, if_exists="append", index=False, method="multi", chunksize=2000)

    with engine.begin() as conn:
        conn.execute(text(
            "SELECT setval(pg_get_serial_sequence('raw_events', 'event_id'), (SELECT MAX(event_id) FROM raw_events))"
        ))
    print("Postgres write complete.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--total", type=int, default=120_000, help="Total session count target")
    parser.add_argument("--no-db", action="store_true", help="Skip writing to Postgres, CSV only")
    parser.add_argument("--out", type=str, default=os.path.join(os.path.dirname(__file__), "..", "data"))
    args = parser.parse_args()

    df, entity_meta = generate(args.total)
    write_local_csv(df, entity_meta, args.out)

    if not args.no_db:
        try:
            write_db(df)
        except Exception as e:
            print(f"\nDB write failed ({e}). Data is still available in local CSVs — "
                  f"you can retry with `python data_gen/generator.py --no-db` skipped, "
                  f"or fix the DB connection and rerun.")
            raise


if __name__ == "__main__":
    main()

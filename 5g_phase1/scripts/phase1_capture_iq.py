#!/usr/bin/env python3
"""Trigger a short Phase 1 IQ capture through the broker control file."""

import argparse
import csv
import datetime as dt
import re
import sys
import time
from pathlib import Path


PHASE1_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS_DIR = PHASE1_DIR / "results"


def read_control_file(path):
    values = {}
    path = Path(path)
    if not path.exists():
        return values
    for line in path.read_text(errors="replace").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def write_control_file(path, values):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{key}={values[key]}" for key in sorted(values)]
    path.write_text("\n".join(lines) + "\n")


def sanitize_label(label):
    label = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(label).strip())
    return label.strip("._-") or "capture"


def append_manifest(path, rows):
    if not rows:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    fieldnames = ["timestamp_utc", "label", "duration_seconds", "streams", "file", "bytes"]
    with path.open("a", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        if not exists:
            writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description="Trigger a short broker IQ capture and record a manifest.")
    parser.add_argument("--label", default="manual")
    parser.add_argument("--duration-seconds", type=float, default=0.05)
    parser.add_argument("--streams", default="ue1_dl_impair,ue1_ul_impair")
    parser.add_argument("--capture-dir", default=str(DEFAULT_RESULTS_DIR / "iq_capture"))
    parser.add_argument("--control-file", default=str(DEFAULT_RESULTS_DIR / "broker_control.txt"))
    parser.add_argument("--manifest", default=str(DEFAULT_RESULTS_DIR / "iq_capture_manifest.csv"))
    parser.add_argument("--wait-seconds", type=float, default=None)
    args = parser.parse_args()

    capture_dir = Path(args.capture_dir)
    capture_dir.mkdir(parents=True, exist_ok=True)
    label = sanitize_label(args.label)
    before_files = {path.resolve() for path in capture_dir.glob("*.cfile")}

    values = read_control_file(args.control_file)
    values.update(
        {
            "iq_capture": "1",
            "iq_capture_dir": str(capture_dir),
            "iq_capture_duration_seconds": f"{args.duration_seconds:g}",
            "iq_capture_prefix": label,
            "iq_capture_streams": args.streams,
        }
    )
    write_control_file(args.control_file, values)

    wait_seconds = args.wait_seconds if args.wait_seconds is not None else args.duration_seconds + 1.0
    time.sleep(max(0.0, wait_seconds))

    values = read_control_file(args.control_file)
    values["iq_capture"] = "0"
    write_control_file(args.control_file, values)

    after_files = sorted(path for path in capture_dir.glob("*.cfile") if path.resolve() not in before_files)
    timestamp_utc = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    rows = []
    for path in after_files:
        rows.append(
            {
                "timestamp_utc": timestamp_utc,
                "label": label,
                "duration_seconds": args.duration_seconds,
                "streams": args.streams,
                "file": str(path),
                "bytes": path.stat().st_size,
            }
        )
    append_manifest(args.manifest, rows)

    if not rows:
        print("no new IQ capture files found")
        return 1
    for row in rows:
        print(f"{row['file']} {row['bytes']} bytes")
    print(f"wrote {args.manifest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
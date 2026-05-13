#!/usr/bin/env python3
"""Run a Phase 1 CFO sweep through the broker control file."""

import argparse
import subprocess
import sys
import time
from pathlib import Path


PHASE1_DIR = Path(__file__).resolve().parents[1]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_RESULTS_DIR = PHASE1_DIR / "results"


def parse_values(values):
    parsed = []
    for value in values:
        for part in value.split(","):
            part = part.strip()
            if part:
                parsed.append(float(part))
    return parsed


def format_value(value):
    return f"{value:g}"


def file_size(path):
    try:
        return Path(path).stat().st_size
    except FileNotFoundError:
        return 0


def write_control_file(path, path_loss_db, cfo_hz, direction):
    lines = [
        f"ue1_path_loss_db={format_value(path_loss_db)}",
        "ue1_dl_noise_voltage=0",
        "ue1_ul_noise_voltage=0",
        "ue1_dl_delay_samples=0",
        "ue1_ul_delay_samples=0",
    ]
    if direction == "both":
        lines.append(f"ue1_cfo_hz={format_value(cfo_hz)}")
    elif direction == "dl":
        lines.append(f"ue1_dl_cfo_hz={format_value(cfo_hz)}")
        lines.append("ue1_ul_cfo_hz=0")
    elif direction == "ul":
        lines.append("ue1_dl_cfo_hz=0")
        lines.append(f"ue1_ul_cfo_hz={format_value(cfo_hz)}")
    path.write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description="Run CFO sweep and collect Phase 1 metrics.")
    parser.add_argument("--cfo-hz", nargs="+", default=["0", "100", "250", "500", "1000"])
    parser.add_argument("--path-loss-db", type=float, default=0.0)
    parser.add_argument("--direction", choices=("both", "dl", "ul"), default="dl")
    parser.add_argument("--control-file", default=str(DEFAULT_RESULTS_DIR / "broker_control.txt"))
    parser.add_argument("--output", default=str(DEFAULT_RESULTS_DIR / "cfo_sweep_clean.csv"))
    parser.add_argument("--settle-seconds", type=float, default=2.0)
    parser.add_argument("--label-prefix", default="cfo")
    parser.add_argument("--collector", default=str(SCRIPT_DIR / "phase1_collect_metrics.py"))
    parser.add_argument("--ue-log", default="/tmp/ue1.log")
    parser.add_argument("--gnb-log", default="/tmp/gnb.log")
    args = parser.parse_args()

    cfo_values = parse_values(args.cfo_hz)
    control_file = Path(args.control_file)
    control_file.parent.mkdir(parents=True, exist_ok=True)

    for cfo_hz in cfo_values:
        write_control_file(control_file, args.path_loss_db, cfo_hz, args.direction)
        print(f"set UE1 {args.direction} CFO to {format_value(cfo_hz)} Hz", flush=True)
        time.sleep(args.settle_seconds)
        ue_log_start_byte = file_size(args.ue_log)
        gnb_log_start_byte = file_size(args.gnb_log)

        dl_cfo_hz = cfo_hz if args.direction in ("both", "dl") else 0.0
        ul_cfo_hz = cfo_hz if args.direction in ("both", "ul") else 0.0

        cmd = [
            args.collector,
            "--label",
            f"{args.label_prefix}-{args.direction}-{format_value(cfo_hz)}hz",
            "--path-loss-db",
            format_value(args.path_loss_db),
            "--output",
            args.output,
            "--ue-log-start-byte",
            str(ue_log_start_byte),
            "--gnb-log-start-byte",
            str(gnb_log_start_byte),
            "--dl-noise-voltage",
            "0",
            "--ul-noise-voltage",
            "0",
            "--dl-delay-samples",
            "0",
            "--ul-delay-samples",
            "0",
            "--dl-cfo-hz",
            format_value(dl_cfo_hz),
            "--ul-cfo-hz",
            format_value(ul_cfo_hz),
        ]
        subprocess.run(cmd, check=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
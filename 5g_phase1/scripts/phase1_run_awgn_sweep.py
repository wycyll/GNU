#!/usr/bin/env python3
"""Run a Phase 1 AWGN sweep through the broker control file."""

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


def write_control_file(path, path_loss_db, noise_voltage, direction):
    lines = [f"ue1_path_loss_db={format_value(path_loss_db)}"]
    if direction == "both":
        lines.append(f"ue1_noise_voltage={format_value(noise_voltage)}")
    elif direction == "dl":
        lines.append(f"ue1_dl_noise_voltage={format_value(noise_voltage)}")
        lines.append("ue1_ul_noise_voltage=0")
    elif direction == "ul":
        lines.append("ue1_dl_noise_voltage=0")
        lines.append(f"ue1_ul_noise_voltage={format_value(noise_voltage)}")
    lines.extend(
        [
            "ue1_dl_delay_samples=0",
            "ue1_ul_delay_samples=0",
            "ue1_dl_cfo_hz=0",
            "ue1_ul_cfo_hz=0",
        ]
    )
    path.write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description="Run AWGN sweep and collect Phase 1 metrics.")
    parser.add_argument("--noise-voltages", nargs="+", default=["0", "0.001", "0.003", "0.01", "0.03", "0.1"])
    parser.add_argument("--path-loss-db", type=float, default=0.0)
    parser.add_argument("--direction", choices=("both", "dl", "ul"), default="both")
    parser.add_argument("--control-file", default=str(DEFAULT_RESULTS_DIR / "broker_control.txt"))
    parser.add_argument("--output", default=str(DEFAULT_RESULTS_DIR / "awgn_sweep_clean.csv"))
    parser.add_argument("--settle-seconds", type=float, default=2.0)
    parser.add_argument("--label-prefix", default="awgn")
    parser.add_argument("--collector", default=str(SCRIPT_DIR / "phase1_collect_metrics.py"))
    parser.add_argument("--ue-log", default="/tmp/ue1.log")
    parser.add_argument("--gnb-log", default="/tmp/gnb.log")
    args = parser.parse_args()

    noise_voltages = parse_values(args.noise_voltages)
    control_file = Path(args.control_file)
    control_file.parent.mkdir(parents=True, exist_ok=True)

    for noise_voltage in noise_voltages:
        write_control_file(control_file, args.path_loss_db, noise_voltage, args.direction)
        print(
            f"set UE1 path loss to {format_value(args.path_loss_db)} dB, "
            f"{args.direction} noise voltage to {format_value(noise_voltage)}",
            flush=True,
        )
        time.sleep(args.settle_seconds)
        ue_log_start_byte = file_size(args.ue_log)
        gnb_log_start_byte = file_size(args.gnb_log)

        dl_noise_voltage = noise_voltage if args.direction in ("both", "dl") else 0.0
        ul_noise_voltage = noise_voltage if args.direction in ("both", "ul") else 0.0

        cmd = [
            args.collector,
            "--label",
            f"{args.label_prefix}-{args.direction}-{format_value(noise_voltage)}",
            "--path-loss-db",
            format_value(args.path_loss_db),
            "--output",
            args.output,
            "--ue-log-start-byte",
            str(ue_log_start_byte),
            "--gnb-log-start-byte",
            str(gnb_log_start_byte),
            "--dl-noise-voltage",
            format_value(dl_noise_voltage),
            "--ul-noise-voltage",
            format_value(ul_noise_voltage),
            "--dl-delay-samples",
            "0",
            "--ul-delay-samples",
            "0",
            "--dl-cfo-hz",
            "0",
            "--ul-cfo-hz",
            "0",
        ]
        subprocess.run(cmd, check=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
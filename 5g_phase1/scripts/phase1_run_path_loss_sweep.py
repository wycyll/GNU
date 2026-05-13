#!/usr/bin/env python3
"""Run a Phase 1 path-loss sweep through the broker control file."""

import argparse
import subprocess
import sys
import time
from pathlib import Path


PHASE1_DIR = Path(__file__).resolve().parents[1]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_RESULTS_DIR = PHASE1_DIR / "results"


def parse_losses(values):
    losses = []
    for value in values:
        for part in value.split(","):
            part = part.strip()
            if part:
                losses.append(float(part))
    return losses


def format_loss(loss):
    return f"{loss:g}"


def file_size(path):
    try:
        return Path(path).stat().st_size
    except FileNotFoundError:
        return 0


def main():
    parser = argparse.ArgumentParser(description="Run path-loss sweep and collect Phase 1 metrics.")
    parser.add_argument("--losses", nargs="+", default=["0", "10", "20", "30"])
    parser.add_argument("--control-file", default=str(DEFAULT_RESULTS_DIR / "broker_control.txt"))
    parser.add_argument("--output", default=str(DEFAULT_RESULTS_DIR / "path_loss_sweep_clean.csv"))
    parser.add_argument("--settle-seconds", type=float, default=2.0)
    parser.add_argument("--label-prefix", default="clean-sweep")
    parser.add_argument("--collector", default=str(SCRIPT_DIR / "phase1_collect_metrics.py"))
    parser.add_argument("--ue-log", default="/tmp/ue1.log")
    parser.add_argument("--gnb-log", default="/tmp/gnb.log")
    args = parser.parse_args()

    losses = parse_losses(args.losses)
    control_file = Path(args.control_file)
    control_file.parent.mkdir(parents=True, exist_ok=True)

    for loss in losses:
        control_file.write_text(
            "\n".join(
                [
                    f"ue1_path_loss_db={format_loss(loss)}",
                    "ue1_dl_noise_voltage=0",
                    "ue1_ul_noise_voltage=0",
                    "ue1_dl_delay_samples=0",
                    "ue1_ul_delay_samples=0",
                    "ue1_dl_cfo_hz=0",
                    "ue1_ul_cfo_hz=0",
                ]
            )
            + "\n"
        )
        print(f"set UE1 path loss to {format_loss(loss)} dB", flush=True)
        time.sleep(args.settle_seconds)
        ue_log_start_byte = file_size(args.ue_log)
        gnb_log_start_byte = file_size(args.gnb_log)

        cmd = [
            args.collector,
            "--label",
            f"{args.label_prefix}-{format_loss(loss)}db",
            "--path-loss-db",
            format_loss(loss),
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
            "0",
            "--ul-cfo-hz",
            "0",
        ]
        subprocess.run(cmd, check=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
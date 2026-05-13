#!/usr/bin/env python3
"""Collect Phase 1 ZMQ baseline metrics from srsUE, gNB and UE netns."""

import argparse
import csv
import datetime as dt
import re
import subprocess
from pathlib import Path


PDU_RE = re.compile(r"PDU Session Establishment successful\. IP: (?P<ip>\S+)")
SNR_RE = re.compile(r"snr=(?P<snr>[+-]?\d+(?:\.\d+)?)")
SINR_RE = re.compile(r"sinr=(?P<sinr>[+-]?\d+(?:\.\d+)?)dB", re.IGNORECASE)
CRC_RE = re.compile(r"CRC=(?P<crc>OK|KO|NOK)")
PING_LOSS_RE = re.compile(r"(?P<loss>\d+(?:\.\d+)?)% packet loss")
PING_RTT_RE = re.compile(r"rtt min/avg/max/(?:mdev|stddev) = [\d.]+/(?P<avg>[\d.]+)/")

PHASE1_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS_DIR = PHASE1_DIR / "results"


def tail_lines(path, limit):
    try:
        return Path(path).read_text(errors="replace").splitlines()[-limit:]
    except FileNotFoundError:
        return []


def lines_from_byte(path, start_byte):
    try:
        log_path = Path(path)
        size = log_path.stat().st_size
        if start_byte is None or start_byte < 0 or start_byte > size:
            return log_path.read_text(errors="replace").splitlines()
        with log_path.open("rb") as handle:
            handle.seek(start_byte)
            return handle.read().decode(errors="replace").splitlines()
    except FileNotFoundError:
        return []


def parse_ue_log(event_lines, metric_lines):
    event_text = "\n".join(event_lines)
    metric_text = "\n".join(metric_lines)
    snrs = [float(match.group("snr")) for match in SNR_RE.finditer(metric_text)]
    crcs = [match.group("crc") for match in CRC_RE.finditer(metric_text)]
    pdu_matches = list(PDU_RE.finditer(event_text))
    return {
        "random_access_complete": "Random Access Complete" in event_text,
        "rrc_connected": any(marker in event_text for marker in ("RRC Connected", "RRC NR reconfiguration successful", "rrcReconfigurationComplete")),
        "pdu_success": bool(pdu_matches),
        "ue_ip": pdu_matches[-1].group("ip") if pdu_matches else "",
        "snr_count": len(snrs),
        "snr_avg": sum(snrs) / len(snrs) if snrs else "",
        "snr_min": min(snrs) if snrs else "",
        "snr_max": max(snrs) if snrs else "",
        "crc_total": len(crcs),
        "crc_bad": sum(1 for crc in crcs if crc != "OK"),
    }


def parse_gnb_log(lines):
    text = "\n".join(lines)
    sinrs = [float(match.group("sinr")) for match in SINR_RE.finditer(text)]
    return {
        "gnb_has_rnti": "rnti=" in text.lower() or "rnti" in text.lower(),
        "gnb_sinr_count": len(sinrs),
        "gnb_sinr_avg": sum(sinrs) / len(sinrs) if sinrs else "",
        "gnb_sinr_min": min(sinrs) if sinrs else "",
        "gnb_sinr_max": max(sinrs) if sinrs else "",
        "gnb_error_count": len(re.findall(r"\b(error|fail|fatal)\b", text, re.IGNORECASE)),
        "gnb_warn_count": len(re.findall(r"\bwarn(?:ing)?\b", text, re.IGNORECASE)),
    }


def ping_ue_gateway(netns, target, count, timeout_s):
    cmd = ["sudo", "-n", "ip", "netns", "exec", netns, "ping", "-c", str(count), "-W", str(timeout_s), target]
    try:
        result = subprocess.run(cmd, text=True, capture_output=True, timeout=count * timeout_s + 4, check=False)
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        return {"ping_ok": False, "ping_loss_pct": "", "ping_rtt_avg_ms": "", "ping_note": str(exc)}

    output = result.stdout + result.stderr
    loss_match = PING_LOSS_RE.search(output)
    rtt_match = PING_RTT_RE.search(output)
    loss = float(loss_match.group("loss")) if loss_match else ""
    return {
        "ping_ok": result.returncode == 0,
        "ping_loss_pct": loss,
        "ping_rtt_avg_ms": float(rtt_match.group("avg")) if rtt_match else "",
        "ping_note": "" if result.returncode == 0 else output.strip().splitlines()[-1] if output.strip() else "ping failed",
    }


def append_csv(path, row):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(row.keys())
    existing_rows = []
    if path.exists():
        with path.open(newline="") as handle:
            reader = csv.DictReader(handle)
            existing_rows = list(reader)
            for name in reader.fieldnames or []:
                if name not in fieldnames:
                    fieldnames.append(name)
            for existing_row in existing_rows:
                for name in existing_row:
                    if name not in fieldnames:
                        fieldnames.append(name)

    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(existing_rows)
        writer.writerow(row)


def format_value(value):
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def main():
    parser = argparse.ArgumentParser(description="Collect Phase 1 ZMQ experiment metrics.")
    parser.add_argument("--label", default="baseline")
    parser.add_argument("--path-loss-db", type=float, default=0.0)
    parser.add_argument("--ue-log", default="/tmp/ue1.log")
    parser.add_argument("--gnb-log", default="/tmp/gnb.log")
    parser.add_argument("--event-tail-lines", type=int, default=200000)
    parser.add_argument("--metric-tail-lines", type=int, default=20000)
    parser.add_argument("--ue-log-start-byte", type=int, default=None)
    parser.add_argument("--gnb-log-start-byte", type=int, default=None)
    parser.add_argument("--dl-noise-voltage", type=float, default=None)
    parser.add_argument("--ul-noise-voltage", type=float, default=None)
    parser.add_argument("--dl-delay-samples", type=int, default=None)
    parser.add_argument("--ul-delay-samples", type=int, default=None)
    parser.add_argument("--dl-cfo-hz", type=float, default=None)
    parser.add_argument("--ul-cfo-hz", type=float, default=None)
    parser.add_argument("--netns", default="ue1")
    parser.add_argument("--ping-target", default="10.45.1.1")
    parser.add_argument("--ping-count", type=int, default=3)
    parser.add_argument("--ping-timeout", type=int, default=2)
    parser.add_argument("--output", default=str(DEFAULT_RESULTS_DIR / "path_loss_sweep.csv"))
    args = parser.parse_args()

    row = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "label": args.label,
        "path_loss_db": args.path_loss_db,
        "dl_noise_voltage": "" if args.dl_noise_voltage is None else args.dl_noise_voltage,
        "ul_noise_voltage": "" if args.ul_noise_voltage is None else args.ul_noise_voltage,
        "dl_delay_samples": "" if args.dl_delay_samples is None else args.dl_delay_samples,
        "ul_delay_samples": "" if args.ul_delay_samples is None else args.ul_delay_samples,
        "dl_cfo_hz": "" if args.dl_cfo_hz is None else args.dl_cfo_hz,
        "ul_cfo_hz": "" if args.ul_cfo_hz is None else args.ul_cfo_hz,
    }
    row.update(ping_ue_gateway(args.netns, args.ping_target, args.ping_count, args.ping_timeout))
    ue_metric_lines = (
        lines_from_byte(args.ue_log, args.ue_log_start_byte)
        if args.ue_log_start_byte is not None
        else tail_lines(args.ue_log, args.metric_tail_lines)
    )
    gnb_metric_lines = (
        lines_from_byte(args.gnb_log, args.gnb_log_start_byte)
        if args.gnb_log_start_byte is not None
        else tail_lines(args.gnb_log, args.metric_tail_lines)
    )
    row.update(parse_ue_log(tail_lines(args.ue_log, args.event_tail_lines), ue_metric_lines))
    row.update(parse_gnb_log(gnb_metric_lines))

    append_csv(args.output, row)

    print(
        "label={label} path_loss_db={path_loss} dl_noise={dl_noise} ul_noise={ul_noise} "
        "dl_delay={dl_delay} ul_delay={ul_delay} dl_cfo={dl_cfo} ul_cfo={ul_cfo}".format(
            label=row["label"],
            path_loss=format_value(row["path_loss_db"]),
            dl_noise=format_value(row["dl_noise_voltage"]) if row["dl_noise_voltage"] != "" else "n/a",
            ul_noise=format_value(row["ul_noise_voltage"]) if row["ul_noise_voltage"] != "" else "n/a",
            dl_delay=row["dl_delay_samples"] if row["dl_delay_samples"] != "" else "n/a",
            ul_delay=row["ul_delay_samples"] if row["ul_delay_samples"] != "" else "n/a",
            dl_cfo=format_value(row["dl_cfo_hz"]) if row["dl_cfo_hz"] != "" else "n/a",
            ul_cfo=format_value(row["ul_cfo_hz"]) if row["ul_cfo_hz"] != "" else "n/a",
        )
    )
    print(
        "attach={attach} rrc={rrc} pdu={pdu} ip={ip}".format(
            attach=row["random_access_complete"], rrc=row["rrc_connected"], pdu=row["pdu_success"], ip=row["ue_ip"] or "n/a"
        )
    )
    print(
        "snr_count={count} snr_avg={avg} snr_min={minv} snr_max={maxv} crc_bad={bad}/{total}".format(
            count=row["snr_count"],
            avg=format_value(row["snr_avg"]) if row["snr_avg"] != "" else "n/a",
            minv=format_value(row["snr_min"]) if row["snr_min"] != "" else "n/a",
            maxv=format_value(row["snr_max"]) if row["snr_max"] != "" else "n/a",
            bad=row["crc_bad"],
            total=row["crc_total"],
        )
    )
    print(
        "gnb_sinr_count={count} gnb_sinr_avg={avg} gnb_sinr_min={minv} gnb_sinr_max={maxv}".format(
            count=row["gnb_sinr_count"],
            avg=format_value(row["gnb_sinr_avg"]) if row["gnb_sinr_avg"] != "" else "n/a",
            minv=format_value(row["gnb_sinr_min"]) if row["gnb_sinr_min"] != "" else "n/a",
            maxv=format_value(row["gnb_sinr_max"]) if row["gnb_sinr_max"] != "" else "n/a",
        )
    )
    print(
        "ping_ok={ok} loss={loss}% rtt_avg_ms={rtt} note={note}".format(
            ok=row["ping_ok"],
            loss=format_value(row["ping_loss_pct"]) if row["ping_loss_pct"] != "" else "n/a",
            rtt=format_value(row["ping_rtt_avg_ms"]) if row["ping_rtt_avg_ms"] != "" else "n/a",
            note=row["ping_note"] or "n/a",
        )
    )
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
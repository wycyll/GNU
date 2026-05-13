#!/usr/bin/env python3
"""Headless GNU Radio ZMQ IQ broker for the Phase 1 srsRAN experiment."""

import argparse
import datetime as dt
import math
from pathlib import Path
import re
import signal
import sys
import time

from gnuradio import analog
from gnuradio import blocks
from gnuradio import gr
from gnuradio import zeromq


PHASE1_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS_DIR = PHASE1_DIR / "results"

DEFAULT_UE_PORTS = {
    1: {"rx": "tcp://127.0.0.1:2100", "tx": "tcp://127.0.0.1:2101"},
    2: {"rx": "tcp://127.0.0.1:2200", "tx": "tcp://127.0.0.1:2201"},
    3: {"rx": "tcp://127.0.0.1:2300", "tx": "tcp://127.0.0.1:2301"},
}

TRUE_VALUES = {"1", "true", "yes", "on", "enable", "enabled", "start"}
FALSE_VALUES = {"0", "false", "no", "off", "disable", "disabled", "stop"}


def db_to_linear_amplitude(path_loss_db):
    return math.pow(10.0, -float(path_loss_db) / 20.0)


def cfo_hz_to_phase_inc(cfo_hz, samp_rate):
    return 2.0 * math.pi * float(cfo_hz) / float(samp_rate)


def parse_bool(value):
    value = str(value).strip().lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    raise ValueError(f"invalid boolean value: {value}")


def sanitize_capture_prefix(prefix):
    prefix = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(prefix).strip())
    return prefix.strip("._-") or "capture"


class SrsranZmqBroker(gr.top_block):
    def __init__(self, args):
        gr.top_block.__init__(self, "srsRAN Phase 1 ZMQ IQ Broker", catch_exceptions=True)

        item_size = gr.sizeof_gr_complex
        throttle_rate = float(args.samp_rate) / float(args.slow_down_ratio)

        self.gnb_dl_source = zeromq.req_source(item_size, 1, args.gnb_tx_port, args.zmq_timeout, False, args.zmq_hwm, False)
        self.gnb_ul_sink = zeromq.rep_sink(item_size, 1, args.gnb_rx_port, args.zmq_timeout, False, args.zmq_hwm, True)

        if args.disable_throttle:
            dl_fanout_source = self.gnb_dl_source
        else:
            self.dl_throttle = blocks.throttle(item_size, throttle_rate, True)
            self.connect((self.gnb_dl_source, 0), (self.dl_throttle, 0))
            dl_fanout_source = self.dl_throttle

        ul_gain_blocks = []
        self.ue_gain_blocks = {}
        self.ue_noise_sources = {}
        self.ue_delay_blocks = {}
        self.ue_cfo_blocks = {}
        self.iq_capture_blocks = {}
        self.iq_capture_sinks = {}
        self.iq_capture_active = False
        self.iq_capture_deadline = None
        self.iq_capture_active_files = []
        for ue_index in range(1, args.ue_count + 1):
            path_loss_db = getattr(args, f"ue{ue_index}_path_loss_db")
            gain = db_to_linear_amplitude(path_loss_db)
            dl_noise_voltage = getattr(args, f"ue{ue_index}_dl_noise_voltage")
            ul_noise_voltage = getattr(args, f"ue{ue_index}_ul_noise_voltage")
            dl_delay_samples = getattr(args, f"ue{ue_index}_dl_delay_samples")
            ul_delay_samples = getattr(args, f"ue{ue_index}_ul_delay_samples")
            dl_cfo_hz = getattr(args, f"ue{ue_index}_dl_cfo_hz")
            ul_cfo_hz = getattr(args, f"ue{ue_index}_ul_cfo_hz")
            ue_rx_port = getattr(args, f"ue{ue_index}_rx_port")
            ue_tx_port = getattr(args, f"ue{ue_index}_tx_port")

            dl_gain = blocks.multiply_const_cc(gain)
            dl_delay = blocks.delay(item_size, dl_delay_samples)
            dl_cfo = blocks.rotator_cc(cfo_hz_to_phase_inc(dl_cfo_hz, args.samp_rate))
            dl_noise = analog.noise_source_c(analog.GR_GAUSSIAN, dl_noise_voltage, args.noise_seed + ue_index * 2)
            dl_noise_adder = blocks.add_cc()
            ue_dl_sink = zeromq.rep_sink(item_size, 1, ue_rx_port, args.zmq_timeout, False, args.zmq_hwm, True)
            self.add_iq_capture(f"ue{ue_index}_dl_raw", dl_fanout_source, item_size)
            self.connect((dl_fanout_source, 0), (dl_gain, 0))
            self.connect((dl_gain, 0), (dl_delay, 0))
            self.connect((dl_delay, 0), (dl_cfo, 0))
            self.connect((dl_cfo, 0), (dl_noise_adder, 0))
            self.connect((dl_noise, 0), (dl_noise_adder, 1))
            self.add_iq_capture(f"ue{ue_index}_dl_impair", dl_noise_adder, item_size)
            self.connect((dl_noise_adder, 0), (ue_dl_sink, 0))

            ue_ul_source = zeromq.req_source(item_size, 1, ue_tx_port, args.zmq_timeout, False, args.zmq_hwm, False)
            ul_gain = blocks.multiply_const_cc(gain)
            ul_delay = blocks.delay(item_size, ul_delay_samples)
            ul_cfo = blocks.rotator_cc(cfo_hz_to_phase_inc(ul_cfo_hz, args.samp_rate))
            ul_noise = analog.noise_source_c(analog.GR_GAUSSIAN, ul_noise_voltage, args.noise_seed + ue_index * 2 + 1)
            ul_noise_adder = blocks.add_cc()
            self.add_iq_capture(f"ue{ue_index}_ul_raw", ue_ul_source, item_size)
            self.connect((ue_ul_source, 0), (ul_gain, 0))
            self.connect((ul_gain, 0), (ul_delay, 0))
            self.connect((ul_delay, 0), (ul_cfo, 0))
            self.connect((ul_cfo, 0), (ul_noise_adder, 0))
            self.connect((ul_noise, 0), (ul_noise_adder, 1))
            self.add_iq_capture(f"ue{ue_index}_ul_impair", ul_noise_adder, item_size)
            ul_gain_blocks.append(ul_noise_adder)
            self.ue_gain_blocks[ue_index] = (dl_gain, ul_gain)
            self.ue_noise_sources[ue_index] = (dl_noise, ul_noise)
            self.ue_delay_blocks[ue_index] = (dl_delay, ul_delay)
            self.ue_cfo_blocks[ue_index] = (dl_cfo, ul_cfo)

        if len(ul_gain_blocks) == 1:
            self.connect((ul_gain_blocks[0], 0), (self.gnb_ul_sink, 0))
        else:
            self.ul_adder = blocks.add_vcc(len(ul_gain_blocks))
            for input_index, ul_gain in enumerate(ul_gain_blocks):
                self.connect((ul_gain, 0), (self.ul_adder, input_index))
            self.connect((self.ul_adder, 0), (self.gnb_ul_sink, 0))

    def add_iq_capture(self, stream_name, source_block, item_size):
        capture_copy = blocks.copy(item_size)
        capture_copy.set_enabled(False)
        capture_sink = blocks.file_sink(item_size, "/dev/null", False)
        capture_sink.set_unbuffered(False)
        self.connect((source_block, 0), (capture_copy, 0))
        self.connect((capture_copy, 0), (capture_sink, 0))
        self.iq_capture_blocks[stream_name] = capture_copy
        self.iq_capture_sinks[stream_name] = capture_sink

    def set_ue_path_loss_db(self, ue_index, path_loss_db):
        gain = db_to_linear_amplitude(path_loss_db)
        dl_gain, ul_gain = self.ue_gain_blocks[ue_index]
        dl_gain.set_k(gain)
        ul_gain.set_k(gain)
        return gain

    def set_ue_noise_voltage(self, ue_index, dl_noise_voltage=None, ul_noise_voltage=None):
        dl_noise, ul_noise = self.ue_noise_sources[ue_index]
        if dl_noise_voltage is not None:
            dl_noise.set_amplitude(dl_noise_voltage)
        if ul_noise_voltage is not None:
            ul_noise.set_amplitude(ul_noise_voltage)

    def set_ue_delay_samples(self, ue_index, dl_delay_samples=None, ul_delay_samples=None):
        dl_delay, ul_delay = self.ue_delay_blocks[ue_index]
        if dl_delay_samples is not None:
            dl_delay.set_dly(int(dl_delay_samples))
        if ul_delay_samples is not None:
            ul_delay.set_dly(int(ul_delay_samples))

    def set_ue_cfo_hz(self, ue_index, samp_rate, dl_cfo_hz=None, ul_cfo_hz=None):
        dl_cfo, ul_cfo = self.ue_cfo_blocks[ue_index]
        if dl_cfo_hz is not None:
            dl_cfo.set_phase_inc(cfo_hz_to_phase_inc(dl_cfo_hz, samp_rate))
        if ul_cfo_hz is not None:
            ul_cfo.set_phase_inc(cfo_hz_to_phase_inc(ul_cfo_hz, samp_rate))

    def resolve_iq_capture_streams(self, streams_text):
        available = sorted(self.iq_capture_sinks)
        if not streams_text or str(streams_text).strip().lower() == "all":
            return available, []

        selected = []
        unknown = []
        aliases = ("dl_raw", "dl_impair", "ul_raw", "ul_impair")
        for token in str(streams_text).split(","):
            token = token.strip()
            if not token:
                continue
            if token in self.iq_capture_sinks:
                selected.append(token)
            elif token in aliases:
                selected.extend(stream for stream in available if stream.endswith(f"_{token}"))
            else:
                unknown.append(token)
        return sorted(set(selected)), unknown

    def start_iq_capture(self, capture_dir, prefix, streams_text, duration_seconds, max_duration_seconds):
        if self.iq_capture_active:
            self.stop_iq_capture()

        duration_seconds = max(0.0, float(duration_seconds))
        max_duration_seconds = max(0.0, float(max_duration_seconds))
        if max_duration_seconds:
            duration_seconds = min(duration_seconds, max_duration_seconds)
        if duration_seconds <= 0.0:
            return [], 0.0, []

        selected_streams, unknown_streams = self.resolve_iq_capture_streams(streams_text)
        if not selected_streams:
            return [], duration_seconds, unknown_streams

        capture_dir = Path(capture_dir).expanduser()
        capture_dir.mkdir(parents=True, exist_ok=True)
        timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        file_prefix = f"{timestamp}_{sanitize_capture_prefix(prefix)}"

        files = []
        for stream_name in sorted(self.iq_capture_sinks):
            capture_copy = self.iq_capture_blocks[stream_name]
            capture_sink = self.iq_capture_sinks[stream_name]
            capture_copy.set_enabled(False)
            capture_sink.close()
            if stream_name not in selected_streams:
                capture_sink.open("/dev/null")
                continue
            capture_path = capture_dir / f"{file_prefix}_{stream_name}.cfile"
            capture_sink.open(str(capture_path))
            capture_copy.set_enabled(True)
            files.append(str(capture_path))

        self.iq_capture_active = True
        self.iq_capture_deadline = time.monotonic() + duration_seconds
        self.iq_capture_active_files = files
        return files, duration_seconds, unknown_streams

    def stop_iq_capture(self):
        if not self.iq_capture_active:
            return []
        for capture_copy in self.iq_capture_blocks.values():
            capture_copy.set_enabled(False)
        for capture_sink in self.iq_capture_sinks.values():
            capture_sink.close()
            capture_sink.open("/dev/null")
        files = self.iq_capture_active_files
        self.iq_capture_active = False
        self.iq_capture_deadline = None
        self.iq_capture_active_files = []
        return files

    def poll_iq_capture(self):
        if self.iq_capture_active and time.monotonic() >= self.iq_capture_deadline:
            return self.stop_iq_capture()
        return []

    def iq_capture_sleep_interval(self, default_interval):
        if not self.iq_capture_active:
            return default_interval
        remaining = max(0.01, self.iq_capture_deadline - time.monotonic())
        return min(default_interval, remaining)


def build_parser():
    parser = argparse.ArgumentParser(description="Headless ZMQ IQ broker for srsRAN gNB and srsUE.")
    parser.add_argument("--ue-count", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--ue1-path-loss-db", type=float, default=0.0)
    parser.add_argument("--ue2-path-loss-db", type=float, default=10.0)
    parser.add_argument("--ue3-path-loss-db", type=float, default=20.0)
    parser.add_argument("--ue1-dl-noise-voltage", type=float, default=0.0)
    parser.add_argument("--ue1-ul-noise-voltage", type=float, default=0.0)
    parser.add_argument("--ue2-dl-noise-voltage", type=float, default=0.0)
    parser.add_argument("--ue2-ul-noise-voltage", type=float, default=0.0)
    parser.add_argument("--ue3-dl-noise-voltage", type=float, default=0.0)
    parser.add_argument("--ue3-ul-noise-voltage", type=float, default=0.0)
    parser.add_argument("--ue1-dl-delay-samples", type=int, default=0)
    parser.add_argument("--ue1-ul-delay-samples", type=int, default=0)
    parser.add_argument("--ue2-dl-delay-samples", type=int, default=0)
    parser.add_argument("--ue2-ul-delay-samples", type=int, default=0)
    parser.add_argument("--ue3-dl-delay-samples", type=int, default=0)
    parser.add_argument("--ue3-ul-delay-samples", type=int, default=0)
    parser.add_argument("--ue1-dl-cfo-hz", type=float, default=0.0)
    parser.add_argument("--ue1-ul-cfo-hz", type=float, default=0.0)
    parser.add_argument("--ue2-dl-cfo-hz", type=float, default=0.0)
    parser.add_argument("--ue2-ul-cfo-hz", type=float, default=0.0)
    parser.add_argument("--ue3-dl-cfo-hz", type=float, default=0.0)
    parser.add_argument("--ue3-ul-cfo-hz", type=float, default=0.0)
    parser.add_argument("--noise-seed", type=int, default=4660)
    parser.add_argument("--samp-rate", type=float, default=23.04e6)
    parser.add_argument("--slow-down-ratio", type=float, default=1.0)
    parser.add_argument("--disable-throttle", action="store_true")
    parser.add_argument("--zmq-timeout", type=int, default=100)
    parser.add_argument("--zmq-hwm", type=int, default=-1)
    parser.add_argument("--runtime", type=float, default=0.0, help="Seconds to run. 0 means run until Ctrl-C.")
    parser.add_argument("--control-file", default="", help="Optional key=value file for runtime path-loss updates.")
    parser.add_argument("--control-poll-interval", type=float, default=0.5)
    parser.add_argument("--iq-capture-dir", default=str(DEFAULT_RESULTS_DIR / "iq_capture"))
    parser.add_argument("--iq-capture-duration-seconds", type=float, default=0.05)
    parser.add_argument("--iq-capture-max-seconds", type=float, default=0.25)
    parser.add_argument("--iq-capture-streams", default="all")
    parser.add_argument("--gnb-tx-port", default="tcp://127.0.0.1:2000")
    parser.add_argument("--gnb-rx-port", default="tcp://127.0.0.1:2001")
    for ue_index, ports in DEFAULT_UE_PORTS.items():
        parser.add_argument(f"--ue{ue_index}-rx-port", default=ports["rx"])
        parser.add_argument(f"--ue{ue_index}-tx-port", default=ports["tx"])
    return parser


def read_control_file(path):
    values = {}
    for line in Path(path).read_text(errors="replace").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def apply_control_file(broker, args, control_state):
    if not args.control_file:
        return

    path = Path(args.control_file)
    try:
        stat = path.stat()
    except FileNotFoundError:
        return

    if control_state.get("mtime_ns") == stat.st_mtime_ns:
        return

    control_state["mtime_ns"] = stat.st_mtime_ns
    values = read_control_file(path)
    for ue_index in range(1, args.ue_count + 1):
        key = f"ue{ue_index}_path_loss_db"
        if key not in values:
            continue
        path_loss_db = float(values[key])
        if control_state.get(key) == path_loss_db:
            continue
        gain = broker.set_ue_path_loss_db(ue_index, path_loss_db)
        control_state[key] = path_loss_db
        print(f"Runtime update: UE{ue_index} path_loss={path_loss_db:.1f} dB gain={gain:.6g}", flush=True)

    for ue_index in range(1, args.ue_count + 1):
        both_key = f"ue{ue_index}_noise_voltage"
        dl_key = f"ue{ue_index}_dl_noise_voltage"
        ul_key = f"ue{ue_index}_ul_noise_voltage"

        dl_noise_voltage = None
        ul_noise_voltage = None
        if both_key in values:
            dl_noise_voltage = float(values[both_key])
            ul_noise_voltage = float(values[both_key])
        if dl_key in values:
            dl_noise_voltage = float(values[dl_key])
        if ul_key in values:
            ul_noise_voltage = float(values[ul_key])

        if dl_noise_voltage is not None and control_state.get(dl_key) == dl_noise_voltage:
            dl_noise_voltage = None
        if ul_noise_voltage is not None and control_state.get(ul_key) == ul_noise_voltage:
            ul_noise_voltage = None
        if dl_noise_voltage is None and ul_noise_voltage is None:
            continue

        broker.set_ue_noise_voltage(ue_index, dl_noise_voltage, ul_noise_voltage)
        if dl_noise_voltage is not None:
            control_state[dl_key] = dl_noise_voltage
        if ul_noise_voltage is not None:
            control_state[ul_key] = ul_noise_voltage
        print(
            f"Runtime update: UE{ue_index} "
            f"dl_noise={control_state.get(dl_key, 0):.6g} "
            f"ul_noise={control_state.get(ul_key, 0):.6g}",
            flush=True,
        )

    for ue_index in range(1, args.ue_count + 1):
        both_key = f"ue{ue_index}_delay_samples"
        dl_key = f"ue{ue_index}_dl_delay_samples"
        ul_key = f"ue{ue_index}_ul_delay_samples"

        dl_delay_samples = None
        ul_delay_samples = None
        if both_key in values:
            dl_delay_samples = int(values[both_key])
            ul_delay_samples = int(values[both_key])
        if dl_key in values:
            dl_delay_samples = int(values[dl_key])
        if ul_key in values:
            ul_delay_samples = int(values[ul_key])

        if dl_delay_samples is not None and control_state.get(dl_key) == dl_delay_samples:
            dl_delay_samples = None
        if ul_delay_samples is not None and control_state.get(ul_key) == ul_delay_samples:
            ul_delay_samples = None
        if dl_delay_samples is None and ul_delay_samples is None:
            continue

        broker.set_ue_delay_samples(ue_index, dl_delay_samples, ul_delay_samples)
        if dl_delay_samples is not None:
            control_state[dl_key] = dl_delay_samples
        if ul_delay_samples is not None:
            control_state[ul_key] = ul_delay_samples
        print(
            f"Runtime update: UE{ue_index} "
            f"dl_delay={control_state.get(dl_key, 0)} samples "
            f"ul_delay={control_state.get(ul_key, 0)} samples",
            flush=True,
        )

    for ue_index in range(1, args.ue_count + 1):
        both_key = f"ue{ue_index}_cfo_hz"
        dl_key = f"ue{ue_index}_dl_cfo_hz"
        ul_key = f"ue{ue_index}_ul_cfo_hz"

        dl_cfo_hz = None
        ul_cfo_hz = None
        if both_key in values:
            dl_cfo_hz = float(values[both_key])
            ul_cfo_hz = float(values[both_key])
        if dl_key in values:
            dl_cfo_hz = float(values[dl_key])
        if ul_key in values:
            ul_cfo_hz = float(values[ul_key])

        if dl_cfo_hz is not None and control_state.get(dl_key) == dl_cfo_hz:
            dl_cfo_hz = None
        if ul_cfo_hz is not None and control_state.get(ul_key) == ul_cfo_hz:
            ul_cfo_hz = None
        if dl_cfo_hz is None and ul_cfo_hz is None:
            continue

        broker.set_ue_cfo_hz(ue_index, args.samp_rate, dl_cfo_hz, ul_cfo_hz)
        if dl_cfo_hz is not None:
            control_state[dl_key] = dl_cfo_hz
        if ul_cfo_hz is not None:
            control_state[ul_key] = ul_cfo_hz
        print(
            f"Runtime update: UE{ue_index} "
            f"dl_cfo={control_state.get(dl_key, 0):.6g} Hz "
            f"ul_cfo={control_state.get(ul_key, 0):.6g} Hz",
            flush=True,
        )

    capture_key = "iq_capture"
    if capture_key in values:
        capture_enabled = parse_bool(values[capture_key])
        if capture_enabled:
            capture_dir = values.get("iq_capture_dir", args.iq_capture_dir)
            capture_prefix = values.get("iq_capture_prefix", "manual")
            capture_streams = values.get("iq_capture_streams", args.iq_capture_streams)
            capture_duration = float(values.get("iq_capture_duration_seconds", args.iq_capture_duration_seconds))
            files, effective_duration, unknown_streams = broker.start_iq_capture(
                capture_dir,
                capture_prefix,
                capture_streams,
                capture_duration,
                args.iq_capture_max_seconds,
            )
            if unknown_streams:
                print(f"IQ capture ignored unknown streams: {','.join(unknown_streams)}", flush=True)
            if files:
                print(
                    f"IQ capture started: duration={effective_duration:.3f}s streams={len(files)} "
                    f"dir={capture_dir}",
                    flush=True,
                )
                for capture_file in files:
                    print(f"  {capture_file}", flush=True)
            else:
                print("IQ capture request did not match any streams", flush=True)
        else:
            files = broker.stop_iq_capture()
            if files:
                print(f"IQ capture stopped: files={len(files)}", flush=True)


def print_topology(args):
    throttle_text = "disabled" if args.disable_throttle else f"{args.samp_rate / args.slow_down_ratio:.0f} samples/s"
    print("Phase 1 ZMQ IQ broker")
    print(f"  gNB DL source: {args.gnb_tx_port}")
    print(f"  gNB UL sink:   {args.gnb_rx_port}")
    print(f"  UE count:      {args.ue_count}")
    print(f"  throttle:      {throttle_text}")
    print(f"  IQ capture:    runtime control, max {args.iq_capture_max_seconds:.3f}s")
    for ue_index in range(1, args.ue_count + 1):
        path_loss_db = getattr(args, f"ue{ue_index}_path_loss_db")
        gain = db_to_linear_amplitude(path_loss_db)
        print(
            f"  UE{ue_index}: DL->{getattr(args, f'ue{ue_index}_rx_port')} "
            f"UL<-{getattr(args, f'ue{ue_index}_tx_port')} "
            f"path_loss={path_loss_db:.1f} dB gain={gain:.6g} "
            f"dl_noise={getattr(args, f'ue{ue_index}_dl_noise_voltage'):.6g} "
            f"ul_noise={getattr(args, f'ue{ue_index}_ul_noise_voltage'):.6g} "
            f"dl_delay={getattr(args, f'ue{ue_index}_dl_delay_samples')} "
            f"ul_delay={getattr(args, f'ue{ue_index}_ul_delay_samples')} "
            f"dl_cfo={getattr(args, f'ue{ue_index}_dl_cfo_hz'):.6g} Hz "
            f"ul_cfo={getattr(args, f'ue{ue_index}_ul_cfo_hz'):.6g} Hz"
        )


def main():
    args = build_parser().parse_args()
    print_topology(args)

    broker = SrsranZmqBroker(args)
    stop_requested = False
    control_state = {}

    def request_stop(_signum=None, _frame=None):
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)

    broker.start()
    print("Broker running. Press Ctrl-C to stop.", flush=True)
    try:
        if args.runtime > 0:
            deadline = time.monotonic() + args.runtime
            while not stop_requested and time.monotonic() < deadline:
                apply_control_file(broker, args, control_state)
                stopped_files = broker.poll_iq_capture()
                if stopped_files:
                    print(f"IQ capture completed: files={len(stopped_files)}", flush=True)
                time.sleep(broker.iq_capture_sleep_interval(args.control_poll_interval))
        else:
            while not stop_requested:
                apply_control_file(broker, args, control_state)
                stopped_files = broker.poll_iq_capture()
                if stopped_files:
                    print(f"IQ capture completed: files={len(stopped_files)}", flush=True)
                time.sleep(broker.iq_capture_sleep_interval(args.control_poll_interval))
    finally:
        broker.stop_iq_capture()
        broker.stop()
        broker.wait()
        print("Broker stopped.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
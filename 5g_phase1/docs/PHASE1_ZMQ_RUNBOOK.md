# Phase 1 ZMQ IQ Broker Runbook

This runbook is for the pure software baseline:

```text
Open5GS 5GC -> srsRAN Project gNB -> ZMQ IQ -> GNU Radio broker -> ZMQ IQ -> srsUE
```

No USRP is used in this phase.

## Current Ports

| Link | Endpoint | Port |
| --- | --- | --- |
| gNB downlink IQ | broker reads from gNB TX | `tcp://127.0.0.1:2000` |
| gNB uplink IQ | broker writes to gNB RX | `tcp://127.0.0.1:2001` |
| UE1 downlink IQ | broker writes to UE1 RX | `tcp://127.0.0.1:2100` |
| UE1 uplink IQ | broker reads from UE1 TX | `tcp://127.0.0.1:2101` |
| UE2 downlink IQ | broker writes to UE2 RX | `tcp://127.0.0.1:2200` |
| UE2 uplink IQ | broker reads from UE2 TX | `tcp://127.0.0.1:2201` |
| UE3 downlink IQ | broker writes to UE3 RX | `tcp://127.0.0.1:2300` |
| UE3 uplink IQ | broker reads from UE3 TX | `tcp://127.0.0.1:2301` |

## Verified Baseline Parameters

Use the official srsUE-compatible 20 MHz profile first, then add channel impairments after attach is stable.

- gNB: band 3, `dl_arfcn: 368500`, SSB ARFCN `368410`, `channel_bandwidth_MHz: 20`, `coreset0_index: 12`.
- UE: band 3, `max_nof_prb = 106`, `nof_prb = 106`.
- ZMQ RF sample rate: `23.04e6` on gNB, UE, and broker.
- Broker throttle: real-time pacing, `--slow-down-ratio 1`.

## Terminal 1: Open5GS

```bash
cd ~/USRP/srsRAN_Project/docker
sg docker -c 'docker compose up -d 5gc'
sg docker -c 'docker inspect --format "name={{.Name}} status={{.State.Status}} health={{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}" open5gs_5gc'
```

Expected: `status=running health=healthy`.

## Terminal 2: GNU Radio Broker

Start the UE1-only baseline:

```bash
cd ~/USRP
printf 'ue1_path_loss_db=0\nue1_noise_voltage=0\n' > 5g_phase1/results/broker_control.txt
./5g_phase1/scripts/phase1_zmq_broker_headless.py --ue-count 1 --ue1-path-loss-db 0 --samp-rate 23.04e6 --slow-down-ratio 1 --control-file 5g_phase1/results/broker_control.txt
```

The broker defaults now match the verified 20 MHz baseline: `--samp-rate 23.04e6 --slow-down-ratio 1`.

The optional control file supports runtime updates without restarting the broker:

```text
ue1_path_loss_db=0
ue1_noise_voltage=0
# or separately:
# ue1_dl_noise_voltage=0.01
# ue1_ul_noise_voltage=0
# sample delay and CFO are also supported:
# ue1_dl_delay_samples=64
# ue1_ul_delay_samples=0
# ue1_dl_cfo_hz=250
# ue1_ul_cfo_hz=0
# short IQ capture:
# iq_capture=1
# iq_capture_duration_seconds=0.05
# iq_capture_streams=ue1_dl_impair,ue1_ul_impair
# iq_capture_prefix=baseline-0db
```

Use clean startup order after disruptive experiments: gNB first, broker second, UE third.

## Terminal 3: gNB

```bash
cd ~/USRP/srsRAN_Project/build/apps/gnb
sudo ./gnb -c gnb_zmq.yaml
```

The gNB config binds to `10.53.1.1` and connects to the Open5GS AMF at `10.53.1.2`.

## Terminal 4: srsUE

```bash
sudo ip netns add ue1 2>/dev/null || true
cd ~/USRP/srsRAN_4G/build/srsue/src
sudo ./srsue ue1_zmq.conf
```

## Baseline Checks

```bash
sudo ip netns exec ue1 ip addr show tun_srsue
sudo ip netns exec ue1 ip route
sudo ip netns exec ue1 ping -c 3 -W 2 10.45.1.1
grep -Ei "rsrp|snr|connected|pdu|attach|registered|error" /tmp/ue1.log | tail -80
grep -Ei "ng setup|ue|pdu|rnti|error|warning" /tmp/gnb.log | tail -100
cd ~/USRP/srsRAN_Project/docker
sg docker -c 'docker compose logs --tail=100 5gc | egrep -i "amf|smf|upf|ngap|pdu|registered|error|fatal"'
```

Expected signs of success:

- UE terminal: `Random Access Complete`, `RRC Connected`, `PDU Session Establishment successful. IP: 10.45.1.2`.
- Open5GS logs: `Registration complete` for `imsi-001010123456780` and SMF/UPF session with IPv4 `10.45.1.2`.
- UE namespace: `tun_srsue` has `10.45.1.2/24`, route `10.45.1.0/24`, and ping to `10.45.1.1` has 0% packet loss.

## First Experiment Matrix

Keep everything else fixed and sweep UE1 path loss:

```text
0 dB, 10 dB, 20 dB, 30 dB, 40 dB, 50 dB, 60 dB
```

Record attach success, PDU session success, RSRP, SNR, BLER, and whether the UE drops.

Path-loss sweep helper:

```bash
cd ~/USRP
sudo -v
./5g_phase1/scripts/phase1_run_path_loss_sweep.py --losses 0 5 10 15 20 25 30 --output 5g_phase1/results/path_loss_sweep_clean.csv --label-prefix clean-sweep
```

Observed on the pure-gain broker path: `0..30 dB` stayed attached and pingable with 0% packet loss. UE-reported SNR did not fall meaningfully because the experiment only scales signal amplitude without adding noise.

DL AWGN sweep helper:

```bash
cd ~/USRP
sudo -v
./5g_phase1/scripts/phase1_run_awgn_sweep.py --direction dl --noise-voltages 0 0.01 0.03 0.1 0.2 0.3 --output 5g_phase1/results/awgn_sweep_isolated.csv --label-prefix awgn-isolated
printf 'ue1_path_loss_db=0\nue1_noise_voltage=0\n' > 5g_phase1/results/broker_control.txt
```

Observed isolated DL AWGN behavior:

| DL noise voltage | UE SNR avg | CRC bad | Ping |
| --- | --- | --- | --- |
| `0` | `69.70 dB` | `0/4` | 0% loss |
| `0.01` | `31.50 dB` | `0/5` | 0% loss |
| `0.03` | `22.57 dB` | `6/12` | 0% loss |
| `0.1` | `12.33 dB` | `12/16` | 0% loss, higher RTT |
| `0.2` | `5.82 dB` | `48/48` | 100% loss |
| `0.3` | no decodable samples | no samples | 100% loss |

DL sample-delay sweep helper:

```bash
cd ~/USRP
sudo -v
./5g_phase1/scripts/phase1_run_delay_sweep.py --direction dl --delay-samples 0 16 64 256 1024 --output 5g_phase1/results/delay_sweep_clean.csv --label-prefix delay
```

DL CFO sweep helper:

```bash
cd ~/USRP
sudo -v
./5g_phase1/scripts/phase1_run_cfo_sweep.py --direction dl --cfo-hz 0 50 100 250 --output 5g_phase1/results/cfo_sweep_clean.csv --label-prefix cfo-dl
```

Observed DL sample-delay behavior:

| DL delay samples | UE SNR avg | gNB SINR avg | Ping |
| --- | --- | --- | --- |
| `0` | `69.70 dB` | `10.16 dB` | 0% loss |
| `16` | `69.70 dB` | `10.15 dB` | 0% loss |
| `64` | `69.70 dB` | `10.20 dB` | 0% loss |
| `256` | no UE SNR samples | `-24.44 dB` | 100% loss |
| `1024` | sparse `69.70 dB` samples | `-17.58 dB` | 100% loss, then RRC release |

Observed DL CFO behavior:

| DL CFO | UE SNR avg | CRC bad | Ping |
| --- | --- | --- | --- |
| `0 Hz` | `69.70 dB` | `0/5` | 0% loss |
| `50 Hz` | `69.70 dB` | `0/4` | 0% loss |
| `100 Hz` | `69.70 dB` | `0/6` | 0% loss |
| `250 Hz` | `69.70 dB` | `0/5` | 0% loss |

The sweep helpers write all unrelated knobs back to zero so path-loss, noise, delay, and CFO experiments do not silently inherit stale channel state.

Short IQ capture helper:

```bash
cd ~/USRP
./5g_phase1/scripts/phase1_capture_iq.py --label baseline-0db --duration-seconds 0.05 --streams ue1_dl_impair,ue1_ul_impair --capture-dir 5g_phase1/results/iq_capture --manifest 5g_phase1/results/iq_capture_manifest.csv
```

Supported stream names are `ue1_dl_raw`, `ue1_dl_impair`, `ue1_ul_raw`, and `ue1_ul_impair` for UE1. The aliases `dl_raw`, `dl_impair`, `ul_raw`, and `ul_impair` select matching streams across active UEs. IQ files are complex64 GNU Radio `.cfile` streams. Keep captures short: at 23.04 Msps, one complex64 stream is about 184 MB/s.

Verified baseline IQ capture:

| Stream | File | Size |
| --- | --- | --- |
| `ue1_dl_impair` | `5g_phase1/results/iq_capture/20260513T075743Z_baseline-0db_ue1_dl_impair.cfile` | `3702272` bytes |
| `ue1_ul_impair` | `5g_phase1/results/iq_capture/20260513T075743Z_baseline-0db_ue1_ul_impair.cfile` | `3588096` bytes |

After high-noise RLF or large-delay RRC release, restore a clean baseline by setting all control-file impairments to zero, stopping UE/gNB/broker, deleting `ue1`, then starting gNB -> broker -> UE:

```bash
sudo ip netns delete ue1 2>/dev/null || true
```

Restored baseline check from `5g_phase1/results/restored_baseline.csv`: PDU success, `10.45.1.2`, ping to `10.45.1.1` at 0% loss, UE SNR avg around `69 dB`.

## Next Extensions

- Add UE2 and UE3 config files using ports `2200/2201` and `2300/2301`.
- Add matching subscribers in Open5GS.
- Run the broker with `--ue-count 2` or `--ue-count 3` for multi-UE path-loss asymmetry.
- Add per-experiment automatic IQ capture around selected AWGN/delay/CFO points.
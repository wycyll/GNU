# Phase 1 Experiment Summary

## Current Verified Baseline

- Architecture: Open5GS 5GC -> srsRAN Project gNB -> GNU Radio ZMQ broker -> srsUE.
- Working profile: 20 MHz, 23.04 Msps, band 3, DL ARFCN 368500, SSB ARFCN 368410, CORESET0 index 12, UE 106 PRB.
- Current control file: `5g_phase1/results/broker_control.txt` with path loss, DL/UL AWGN, DL/UL delay, and DL/UL CFO all set to zero.
- Restored baseline result: UE reattached, PDU session IP `10.45.1.2`, ping to `10.45.1.1` had 0% loss.

## Path-Loss Sweep

Result file: `5g_phase1/results/path_loss_sweep_clean.csv`.

Clean sweep points: `0, 5, 10, 15, 20, 25, 30 dB`.

Observation: all points stayed attached, PDU-successful, and pingable with 0% packet loss. UE SNR stayed around `69.6..69.7 dB`, which is expected for a pure gain-only software channel with no added noise.

## DL AWGN Sweep

Result file: `5g_phase1/results/awgn_sweep_isolated.csv`.

| DL noise voltage | UE SNR avg | CRC bad | Ping result |
| --- | --- | --- | --- |
| `0` | `69.70 dB` | `0/4` | 0% loss |
| `0.01` | `31.50 dB` | `0/5` | 0% loss |
| `0.03` | `22.57 dB` | `6/12` | 0% loss |
| `0.1` | `12.33 dB` | `12/16` | 0% loss, RTT around `104 ms` |
| `0.2` | `5.82 dB` | `48/48` | 100% loss |
| `0.3` | no decodable samples | no samples | 100% loss |

Takeaway: DL AWGN produces the expected degradation curve. The first clear CRC degradation appears around noise voltage `0.03`, while user-plane ping breaks by `0.2`.

## Recovery Note

High DL noise can trigger RLF and RRC release. For a reliable recovery, set broker noise to zero, stop UE/gNB/broker, delete `ue1`, then restart in this order: gNB, broker, UE.

Large DL sample delay can also trigger an RRC release. In the current profile, `256` samples was enough to break user-plane ping and `1024` samples led to release; use the same clean restart sequence.

## DL Sample-Delay Sweep

Result file: `5g_phase1/results/delay_sweep_clean.csv`.

| DL delay samples | UE SNR avg | gNB SINR avg | Ping result |
| --- | --- | --- | --- |
| `0` | `69.70 dB` | `10.16 dB` | 0% loss |
| `16` | `69.70 dB` | `10.15 dB` | 0% loss |
| `64` | `69.70 dB` | `10.20 dB` | 0% loss |
| `256` | no UE SNR samples | `-24.44 dB` | 100% loss |
| `1024` | `69.70 dB` sparse samples | `-17.58 dB` | 100% loss, then RRC release |

Takeaway: user-plane tolerance is somewhere between `64` and `256` DL delay samples for this 20 MHz / 23.04 Msps baseline.

## DL CFO Sweep

Result file: `5g_phase1/results/cfo_sweep_clean.csv`.

| DL CFO | UE SNR avg | CRC bad | Ping result |
| --- | --- | --- | --- |
| `0 Hz` | `69.70 dB` | `0/5` | 0% loss |
| `50 Hz` | `69.70 dB` | `0/4` | 0% loss |
| `100 Hz` | `69.70 dB` | `0/6` | 0% loss |
| `250 Hz` | `69.70 dB` | `0/5` | 0% loss |

Takeaway: DL CFO up to `250 Hz` did not affect attach, PDU, CRC, or ping in this short sweep. Higher CFO points remain untested.

## IQ Capture

Result manifest: `5g_phase1/results/iq_capture_manifest.csv`.

Baseline capture `baseline-0db` recorded 50 ms of impaired-side DL and UL IQ while the UE stayed attached and pingable:

| Stream | File | Size |
| --- | --- | --- |
| `ue1_dl_impair` | `5g_phase1/results/iq_capture/20260513T075743Z_baseline-0db_ue1_dl_impair.cfile` | `3702272` bytes |
| `ue1_ul_impair` | `5g_phase1/results/iq_capture/20260513T075743Z_baseline-0db_ue1_ul_impair.cfile` | `3588096` bytes |

IQ files are GNU Radio complex64 `.cfile` streams.

## Implemented Controls

- Runtime control file supports per-UE path loss, DL/UL AWGN, DL/UL sample delay, DL/UL CFO, and short IQ capture.
- Sweep helpers exist for path loss, AWGN, sample delay, and CFO. `phase1_capture_iq.py` triggers short IQ captures and records a manifest.
- Existing sweep helpers reset unrelated knobs to zero to avoid stale channel state across experiments.

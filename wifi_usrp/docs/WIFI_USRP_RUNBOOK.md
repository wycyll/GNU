# Wi-Fi over USRP Runbook

Date: 2026-05-14

Workspace: `/home/jenny/USRP`

## Goal

Set up a GNU Radio 3.10 Wi-Fi PHY workflow using `gr-foo`, `gr-ieee802-11`, and USRP/UHD. The recommended order is software loopback first, then USRP RX-only, then controlled TX/RX experiments.

## Directory Layout

```text
/home/jenny/USRP/wifi_usrp/
  env.sh
  docs/WIFI_USRP_RUNBOOK.md
  install/                 # local install prefix for gr-foo and gr-ieee802-11
  src/gr-foo/              # maint-3.10
  src/gr-ieee802-11/       # maint-3.10
  results/
```

The 5G Phase 1 work has been moved to:

```text
/home/jenny/USRP/5g_phase1/
  docs/
  grc/
  scripts/
  results/
```

## Current Install Status

Installed locally under `/home/jenny/USRP/wifi_usrp/install`:

- `gr-foo` branch `maint-3.10`
- `gr-ieee802-11` branch `maint-3.10`
- `wifi_phy_hier` generated into `~/.grc_gnuradio/`

Verified Python imports with the Wi-Fi environment loaded:

```text
foo OK
ieee802_11 OK
wifi_phy_hier OK
```

System packages already present:

```text
git cmake make build-essential pkg-config
gnuradio-companion gnuradio-config-info
uhd-host libuhd-dev
swig wireshark tshark
python3-numpy python3-scipy python3-click python3-pyqt5 python3-opengl
pybind11-dev libspdlog-dev libfmt-dev
volk_profile
```

Versions verified:

```text
GNU Radio 3.10.9.2
UHD 4.6.0.0+ds1-5.1ubuntu0.24.04.1
SWIG 4.2.0
TShark/Wireshark 4.2.2
```

UHD command-line tools are available:

```text
uhd_find_devices
uhd_usrp_probe
```

After `libuhd-dev` was installed, `gr-foo` was reconfigured and rebuilt. CMake now reports:

```text
UHD library found.
```

## Load Environment

Before opening GRC or running examples:

```bash
cd /home/jenny/USRP
source wifi_usrp/env.sh
```

## Open GNU Radio Companion

```bash
source /home/jenny/USRP/wifi_usrp/env.sh
gnuradio-companion
```

In GRC, search blocks:

```text
foo
ieee802
wifi_phy_hier
```

## Generate Wi-Fi PHY Hierarchical Block

Already done once, but this is the repeatable command:

```bash
cd /home/jenny/USRP
source wifi_usrp/env.sh
cd wifi_usrp/src/gr-ieee802-11
grcc -u examples/wifi_phy_hier.grc
```

Generated files:

```text
~/.grc_gnuradio/wifi_phy_hier.block.yml
~/.grc_gnuradio/wifi_phy_hier.py
```

## Phase WiFi-1: Software Loopback

Do this before using hardware:

```bash
cd /home/jenny/USRP
source wifi_usrp/env.sh
cd wifi_usrp/src/gr-ieee802-11
gnuradio-companion examples/wifi_loopback.grc
```

Run the flowgraph from GRC and watch the terminal for decoded packet output.

## Phase WiFi-2: USRP RX-Only

Open:

```bash
cd /home/jenny/USRP
source wifi_usrp/env.sh
cd wifi_usrp/src/gr-ieee802-11
gnuradio-companion examples/wifi_rx.grc
```

Suggested first settings:

```text
center_freq = 2.437e9
samp_rate   = 20e6
rx_gain     = 30
antenna     = RX2 or TX/RX
```

Try common 2.4 GHz Wi-Fi channels:

```text
Channel 1:  2.412e9
Channel 6:  2.437e9
Channel 11: 2.462e9
```

## Phase WiFi-3: USRP TX

Be careful with RF transmit. Prefer cable plus attenuation or a shielded setup.

Open:

```bash
cd /home/jenny/USRP
source wifi_usrp/env.sh
cd wifi_usrp/src/gr-ieee802-11
gnuradio-companion examples/wifi_tx.grc
```

Suggested first settings for cabled testing:

```text
center_freq = 2.437e9
samp_rate   = 20e6
tx_gain     = 0..10
antenna     = TX/RX
attenuation = 30..60 dB between TX and RX
```

Do not directly connect USRP TX to RX without sufficient attenuation.

## Notes

- Do not add a normal Throttle block when a flowgraph already uses UHD Source or UHD Sink.
- Run `volk_profile` once for CPU-optimized VOLK kernels.
- For real USRP hardware discovery, install `uhd-host` and run `uhd_find_devices` / `uhd_usrp_probe`.
- For packet/pcap inspection, install `wireshark` and `tshark`.

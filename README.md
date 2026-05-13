# USRP Research Workspace

This workspace contains two organized experiment areas:

```text
5g_phase1/   # Open5GS + srsRAN gNB + GNU Radio IQ broker + srsUE work
wifi_usrp/   # GNU Radio Wi-Fi / gr-ieee802-11 over USRP setup
```

## 5G Phase 1

Key files:

```text
5g_phase1/docs/PHASE1_PROGRESS_REPORT.md
5g_phase1/docs/PHASE1_ZMQ_RUNBOOK.md
5g_phase1/docs/PHASE1_EXPERIMENT_SUMMARY.md
5g_phase1/scripts/phase1_zmq_broker_headless.py
5g_phase1/scripts/phase1_collect_metrics.py
5g_phase1/results/
```

The srsRAN source trees remain separate and ignored by the root repository:

```text
srsRAN_Project/
srsRAN_4G/
```

## Wi-Fi over USRP

Key files:

```text
wifi_usrp/env.sh
wifi_usrp/open_gnuradio_wifi.sh
wifi_usrp/docs/WIFI_USRP_RUNBOOK.md
```

Before opening Wi-Fi examples in GNU Radio Companion:

```bash
cd /home/jenny/USRP
source wifi_usrp/env.sh
./wifi_usrp/open_gnuradio_wifi.sh
```

Third-party Wi-Fi modules are cloned locally but ignored by the root repository:

```text
wifi_usrp/src/gr-foo/
wifi_usrp/src/gr-ieee802-11/
wifi_usrp/install/
```

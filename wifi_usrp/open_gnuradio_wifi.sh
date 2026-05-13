#!/usr/bin/env bash
set -euo pipefail

cd /home/jenny/USRP
source wifi_usrp/env.sh
cd wifi_usrp/src/gr-ieee802-11
exec gnuradio-companion "${1:-examples/wifi_loopback.grc}"

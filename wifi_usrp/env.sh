#!/usr/bin/env bash
# Environment for locally installed gr-foo and gr-ieee802-11.

export WIFI_USRP_ROOT="/home/jenny/USRP/wifi_usrp"
export WIFI_USRP_PREFIX="$WIFI_USRP_ROOT/install"

export PYTHONPATH="$HOME/.grc_gnuradio:$WIFI_USRP_PREFIX/lib/python3.12/site-packages${PYTHONPATH:+:$PYTHONPATH}"
export LD_LIBRARY_PATH="$WIFI_USRP_PREFIX/lib/x86_64-linux-gnu:$WIFI_USRP_PREFIX/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export CMAKE_PREFIX_PATH="$WIFI_USRP_PREFIX${CMAKE_PREFIX_PATH:+:$CMAKE_PREFIX_PATH}"
export PKG_CONFIG_PATH="$WIFI_USRP_PREFIX/lib/x86_64-linux-gnu/pkgconfig:$WIFI_USRP_PREFIX/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
export GRC_BLOCKS_PATH="$WIFI_USRP_PREFIX/share/gnuradio/grc/blocks${GRC_BLOCKS_PATH:+:$GRC_BLOCKS_PATH}"

# GNU Radio also reads this setting for local GRC block definitions.
mkdir -p "$HOME/.gnuradio"
if ! grep -q "local_blocks_path = $WIFI_USRP_PREFIX/share/gnuradio/grc/blocks" "$HOME/.gnuradio/config.conf" 2>/dev/null; then
  {
    echo ""
    echo "[grc]"
    echo "local_blocks_path = $WIFI_USRP_PREFIX/share/gnuradio/grc/blocks"
  } >> "$HOME/.gnuradio/config.conf"
fi

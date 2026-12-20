#!/usr/bin/env bash
# Put the Alfa AWUS036ACM (or another USB Wi-Fi adapter) into monitor mode.
# Receive-only: this script never enables injection or association.
set -euo pipefail

IFACE="${1:-${WIFI_IFACE:-}}"

detect_iface() {
  if [[ -n "${IFACE}" ]]; then
    echo "${IFACE}"
    return
  fi
  for candidate in /sys/class/net/*; do
    name="$(basename "${candidate}")"
    if [[ -d "${candidate}/phy80211" || -d "${candidate}/wireless" ]]; then
      driver=""
      if [[ -L "${candidate}/device/driver" ]]; then
        driver="$(basename "$(readlink -f "${candidate}/device/driver")")"
      fi
      if [[ "${driver}" == *mt76* || "${name}" != "wlan0" ]]; then
        echo "${name}"
        return
      fi
    fi
  done
  if [[ -d /sys/class/net/wlan0 ]]; then
    echo "wlan0"
  fi
}

IFACE="$(detect_iface)"
if [[ -z "${IFACE}" ]]; then
  echo "No wireless interface found. Plug in the Alfa AWUS036ACM and retry." >&2
  exit 1
fi

echo "Using interface ${IFACE}"
ip link set "${IFACE}" down
if ! iw dev "${IFACE}" set type monitor; then
  iwconfig "${IFACE}" mode monitor
fi
ip link set "${IFACE}" up
iw dev "${IFACE}" info || true
echo "${IFACE} is in monitor mode (listen-only)."

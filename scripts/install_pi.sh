#!/usr/bin/env bash
# Beginner-friendly Raspberry Pi installer for pooplesOS.
# Run from the repo root:  sudo bash scripts/install_pi.sh
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run with sudo:  sudo bash scripts/install_pi.sh" >&2
  exit 1
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL_DIR="${INSTALL_DIR:-/opt/pooplesOS}"
WIFI_IFACE="${WIFI_IFACE:-}"
PI_USER="${SUDO_USER:-pi}"

echo "==> Installing system packages"
apt-get update
apt-get install -y \
  python3 python3-pip python3-venv python3-dev \
  iw wireless-tools rfkill \
  bluetooth bluez \
  gpsd gpsd-clients \
  ieee-data \
  curl git \
  chromium-browser || apt-get install -y chromium || true

echo "==> Copying project to ${INSTALL_DIR}"
mkdir -p "${INSTALL_DIR}"
if command -v rsync >/dev/null 2>&1; then
  rsync -a --delete --exclude '.git' --exclude '.venv' --exclude '__pycache__' "${ROOT}/" "${INSTALL_DIR}/"
else
  cp -a "${ROOT}/." "${INSTALL_DIR}/"
fi

echo "==> Creating Python virtualenv"
python3 -m venv "${INSTALL_DIR}/.venv"
"${INSTALL_DIR}/.venv/bin/pip" install --upgrade pip
"${INSTALL_DIR}/.venv/bin/pip" install -r "${INSTALL_DIR}/requirements.txt"

mkdir -p "${INSTALL_DIR}/data"
chown -R "${PI_USER}:${PI_USER}" "${INSTALL_DIR}/data" || true

echo "==> Detecting Wi-Fi interfaces"
ip -br link || true
iw dev || true

if [[ -z "${WIFI_IFACE}" ]]; then
  for candidate in /sys/class/net/*; do
    name="$(basename "${candidate}")"
    if [[ -d "${candidate}/phy80211" || -d "${candidate}/wireless" ]]; then
      driver=""
      if [[ -L "${candidate}/device/driver" ]]; then
        driver="$(basename "$(readlink -f "${candidate}/device/driver")")"
      fi
      if [[ "${driver}" == *mt76* ]]; then
        WIFI_IFACE="${name}"
        break
      fi
      if [[ "${name}" != "wlan0" && -z "${WIFI_IFACE}" ]]; then
        WIFI_IFACE="${name}"
      fi
    fi
  done
fi
WIFI_IFACE="${WIFI_IFACE:-wlan1}"
echo "    Using Wi-Fi interface: ${WIFI_IFACE}"
echo "    If this is wrong, edit /etc/systemd/system/pooplesos.service and set WIFI_IFACE."

echo "==> Enabling Bluetooth (passive BLE uses the Pi 4 onboard adapter)"
systemctl enable bluetooth || true
systemctl start bluetooth || true
rfkill unblock bluetooth || true
rfkill unblock wifi || true

echo "==> Installing systemd units"
sed "s/wlan1/${WIFI_IFACE}/g" "${INSTALL_DIR}/systemd/pooplesos.service" > /etc/systemd/system/pooplesos.service
sed "s/User=pi/User=${PI_USER}/" "${INSTALL_DIR}/systemd/pooplesos-kiosk.service" > /etc/systemd/system/pooplesos-kiosk.service
chmod +x "${INSTALL_DIR}/scripts/"*.sh

systemctl daemon-reload
systemctl enable pooplesos.service
systemctl restart pooplesos.service

# Desktop autostart for Raspberry Pi OS with desktop / Waveshare kiosk.
AUTOSTART_DIR="/home/${PI_USER}/.config/autostart"
mkdir -p "${AUTOSTART_DIR}"
cat > "${AUTOSTART_DIR}/pooplesos-kiosk.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=pooplesOS Kiosk
Exec=${INSTALL_DIR}/scripts/start_kiosk.sh
X-GNOME-Autostart-enabled=true
EOF
chown -R "${PI_USER}:${PI_USER}" "/home/${PI_USER}/.config"

# Also enable the kiosk unit for graphical boots.
systemctl enable pooplesos-kiosk.service || true

echo
echo "============================================================"
echo " pooplesOS is installed."
echo " Open http://127.0.0.1:8080 on the Pi, or http://<pi-ip>:8080"
echo
echo " Demo mode (no Alfa required):"
echo "   sudo systemctl stop pooplesos"
echo "   ${INSTALL_DIR}/.venv/bin/python -m pooplesos --demo"
echo
echo " Live mode uses ${WIFI_IFACE} in monitor mode."
echo " Plug in the Alfa AWUS036ACM, reboot, and the kiosk UI"
echo " should start automatically on the 800x480 touchscreen."
echo "============================================================"

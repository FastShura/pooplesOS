"""CLI entry point: python -m pooplesos [--demo] [--iface wlan1]."""

from __future__ import annotations

import argparse
import logging

import uvicorn

from pooplesos.app import create_app
from pooplesos.config import Settings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="pooplesOS passive Wi-Fi / BLE patrol detector")
    parser.add_argument("--demo", action="store_true", help="Stream simulated devices (no radio hardware)")
    parser.add_argument("--iface", help="Monitor-mode Wi-Fi interface, e.g. wlan1")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--db", default=None, help="SQLite database path")
    parser.add_argument("--ble", action="store_true", help="Start BLE scanning immediately")
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args()
    settings = Settings.from_env(
        demo_mode=True if args.demo else None,
        wifi_iface=args.iface,
        host=args.host,
        port=args.port,
        db_path=args.db,
        enable_ble_on_start=True if args.ble else None,
    )
    if args.demo:
        settings.demo_mode = True
    app = create_app(settings)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()

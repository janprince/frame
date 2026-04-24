"""Entry point used by PyInstaller and `python -m clipforge`.

Prints the bound port to stdout as the first line so the Tauri shell can
capture it and point the frontend at the sidecar. Picks an ephemeral port
when `--port 0` is passed (the default).
"""
from __future__ import annotations

import argparse
import socket
import sys

import uvicorn

from clipforge.server import app


def _pick_port(requested: int) -> int:
    if requested != 0:
        return requested
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> None:
    parser = argparse.ArgumentParser(prog="clipforge-server")
    parser.add_argument("--port", type=int, default=0, help="0 = ephemeral")
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    port = _pick_port(args.port)
    # Machine-readable first line for the Tauri sidecar parser.
    print(f"CLIPFORGE_PORT={port}", flush=True)

    uvicorn.run(app, host=args.host, port=port, log_level="info")


if __name__ == "__main__":
    sys.exit(main())

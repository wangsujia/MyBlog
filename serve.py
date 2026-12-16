#!/usr/bin/env python3
"""
Local development preview + Studio server entry point.
Usage:
  python3 serve.py                   # blog preview (internal) + /studio on :8000
  python3 serve.py --target public   # blog preview (public) + /studio on :8000
  python3 serve.py --port 4000
"""

from __future__ import annotations

import argparse

from studio import run_studio_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve local blog and writing studio.")
    parser.add_argument("--target", choices=["public", "internal"], default="internal")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    run_studio_server(target=args.target, host=args.host, port=args.port)


if __name__ == "__main__":
    main()

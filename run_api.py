#!/usr/bin/env python3

import argparse
import os

import uvicorn


def main() -> None:
    p = argparse.ArgumentParser(description="Run GPR API server.")
    p.add_argument(
        "--config",
        default=None,
        help="Path to config JSON (sets env GPR_CONFIG_PATH). Default: config.json",
    )
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true", help="Auto-reload on code changes (dev).")
    args = p.parse_args()

    if args.config:
        os.environ["GPR_CONFIG_PATH"] = args.config

    uvicorn.run(
        "gpr_api.api.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()

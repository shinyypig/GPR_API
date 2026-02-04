#!/usr/bin/env python3

import uvicorn


def main() -> None:
    uvicorn.run("gpr_api.api.app:create_app", factory=True, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()


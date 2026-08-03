#!/usr/bin/env python3
"""
Simple integration helper to test the `{ code, pin }` login endpoint.

Usage:
  python scripts/integration_login_test.py --code F1 --pin 123456

Environment:
  API_BASE_URL - base URL of the backend (default: http://localhost:8000)

This uses `httpx` which is already in `requirements.txt`.
"""
import os
import sys
import argparse
from typing import Any
import httpx


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description='Test login via { code, pin }')
    p.add_argument('--code', required=True, help='Login code (e.g. F1 or F1_SC1_C1)')
    p.add_argument('--pin', required=True, help='PIN (e.g. 123456)')
    p.add_argument('--base-url', default=os.getenv('API_BASE_URL', 'http://localhost:8000'), help='API base URL')
    return p.parse_args()


def pretty_print(resp: httpx.Response) -> None:
    print(f'HTTP {resp.status_code} {resp.reason_phrase}')
    try:
        data = resp.json()
    except Exception:
        print(resp.text)
        return
    import json
    print(json.dumps(data, indent=2, ensure_ascii=False))


def main(argv: Any = None) -> int:
    args = parse_args() if argv is None else parse_args()
    base = args.base_url.rstrip('/')
    login_url = f"{base}/auth/login"

    payload = {"code": args.code, "pin": args.pin}
    print(f'POST {login_url} -> payload: {payload}')

    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.post(login_url, json=payload)
    except Exception as e:
        print(f'Error connecting to backend: {e}', file=sys.stderr)
        return 2

    pretty_print(r)
    return 0 if r.status_code == 200 else 1


if __name__ == '__main__':
    raise SystemExit(main())

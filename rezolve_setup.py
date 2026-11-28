"""Rezolve Labs Knowledge Base setup helper (Managed Knowledge Retrieval).

Implements the 3-step Rezolve Labs onboarding flow from DATA/README.md using
pure Python standard library:
    1. Create a Knowledge Base (POST /developer-platform/knowledge-bases)
    2. Upload DATA/catalogue.csv as a multipart document
    3. Poll document status until "ready"

Usage:
    set REZOLVE_API_KEY=your_key_here
    python rezolve_setup.py --name "AgentX PS1 Catalogue"
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
import urllib.request
from pathlib import Path

API_BASE = "https://api.rezolvelabs.com/api/v1"


def _api_json(url: str, api_key: str, data: Optional[dict[str, Any]] = None) -> dict:
    """Send a JSON GET or POST request to Rezolve Labs."""
    body = json.dumps(data).encode("utf-8") if data is not None else None
    headers = {"X-API-KEY": api_key}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        url, data=body, method="POST" if body is not None else "GET", headers=headers
    )
    with urllib.request.urlopen(req, timeout=15.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _upload_multipart(url: str, api_key: str, file_path: Path) -> dict:
    """Upload ``catalogue.csv`` using stdlib multipart/form-data encoding."""
    boundary = f"----AgentXBoundary{uuid.uuid4().hex}"
    file_bytes = file_path.read_bytes()
    parts = [
        f"--{boundary}\r\n".encode("utf-8"),
        (
            f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
            "Content-Type: text/csv\r\n\r\n"
        ).encode("utf-8"),
        file_bytes,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    payload = b"".join(parts)
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "X-API-KEY": api_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    with urllib.request.urlopen(req, timeout=30.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser(description="Upload catalogue.csv to Rezolve Labs KB.")
    ap.add_argument("--name", default="PS1 catalogue")
    ap.add_argument(
        "--catalogue",
        default=str(Path(__file__).resolve().parent / "DATA" / "catalogue.csv"),
    )
    ap.add_argument("--api-key", default=os.environ.get("REZOLVE_API_KEY", ""))
    args = ap.parse_args()

    if not args.api_key:
        print("Error: set REZOLVE_API_KEY or pass --api-key.", file=sys.stderr)
        return 1

    cat_path = Path(args.catalogue)
    if not cat_path.exists():
        print(f"Error: catalogue not found at {cat_path}", file=sys.stderr)
        return 1

    print(f"1/3 Creating knowledge base '{args.name}'...")
    kb_resp = _api_json(
        f"{API_BASE}/developer-platform/knowledge-bases",
        args.api_key,
        {"name": args.name},
    )
    kb_id = kb_resp.get("data", {}).get("id") or kb_resp.get("id")
    print(f"    Knowledge Base ID: {kb_id}")

    print(f"2/3 Uploading {cat_path.name}...")
    doc_resp = _upload_multipart(
        f"{API_BASE}/developer-platform/knowledge-bases/{kb_id}/documents",
        args.api_key,
        cat_path,
    )
    doc_id = doc_resp.get("data", {}).get("id") or doc_resp.get("id")
    print(f"    Document ID: {doc_id}")

    print("3/3 Polling until document is ready...")
    for attempt in range(1, 31):
        status_resp = _api_json(
            f"{API_BASE}/developer-platform/knowledge-bases/{kb_id}/documents/{doc_id}",
            args.api_key,
        )
        doc_data = status_resp.get("data", status_resp)
        status = doc_data.get("status", "unknown")
        print(f"    attempt {attempt}: status={status}")
        if status == "ready":
            available_filters = doc_data.get("availableFilters")
            print(f"    availableFilters: {available_filters}")
            print("\nSetup complete! Export these environment variables:")
            print(f"  export REZOLVE_KB_ID={kb_id}")
            print("  export AGENT_SEARCH_BACKEND=rezolve")
            print(f"  (Windows PowerShell: $env:REZOLVE_KB_ID='{kb_id}'; $env:AGENT_SEARCH_BACKEND='rezolve')")
            return 0
        time.sleep(2.0)

    print("Timed out waiting for document readiness.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

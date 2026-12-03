"""Configurable visual-reference registry + honest research log.

This module NEVER fetches or claims to have analysed a site by itself. It:
  * lists configured sources and what to look for, per category (`plan`)
  * probes reachability with a plain HEAD/GET (`probe`) - result recorded as-is
  * records what Claude/the user *actually* viewed (`record`) so the project log is truthful
"""
from __future__ import annotations

import sys
import pathlib

if __package__ in (None, ""):  # allow `python scripts/<name>.py` without installing anything
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    __package__ = "scripts"

import argparse
import datetime as dt
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

from .common import CONFIG_DIR, InvalidInputError, get_category, load_json, save_json

TYPE_BY_FAMILY = {"graphic": ["case-study", "mockup"], "uiux": ["case-study", "ui-ux", "mockup"]}


def load_sources(extra_path: Path | str | None = None) -> dict:
    data = load_json(CONFIG_DIR / "reference_sources.json")
    if extra_path:  # users can add sources without touching the package
        extra = load_json(extra_path)
        data["sources"] = data["sources"] + extra.get("sources", [])
    return data


def plan(category_id: str, extra_path=None) -> dict:
    cat = get_category(category_id)
    data = load_sources(extra_path)
    wanted = TYPE_BY_FAMILY[cat["family"]]
    srcs = [s for s in data["sources"] if s["type"] in wanted]
    return {"category": category_id, "policy": data["policy"], "checklist": data["study_checklist"],
            "sources": srcs,
            "status": "PLAN ONLY - nothing has been fetched or analysed until a record is added."}


def probe(url: str, timeout: float = 6.0) -> dict:
    """Reachability probe. Does not parse or scrape content."""
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "CaseFlowAI-probe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return {"url": url, "reachable": True, "http_status": r.status}
    except urllib.error.HTTPError as exc:
        # 403/429 etc.: server answered but may block automation - do not work around it
        return {"url": url, "reachable": exc.code < 500, "http_status": exc.code,
                "note": "server responded; automated access may be restricted - do not bypass"}
    except Exception as exc:
        return {"url": url, "reachable": False, "error": f"{type(exc).__name__}: {exc}"}


def record(log_path: Path | str, source_id: str, url: str, notes: str, method: str) -> dict:
    """Append an entry for something that was REALLY viewed. `method` e.g. web_fetch, user-provided, screenshot."""
    if not notes.strip():
        raise InvalidInputError("A reference record needs notes about what was observed.")
    p = Path(log_path)
    log = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"entries": []}
    entry = {"source": source_id, "url": url, "method": method, "notes": notes.strip(),
             "recorded": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
             "usage": "inspiration only - no assets or layouts copied"}
    log["entries"].append(entry)
    save_json(p, log)
    return entry


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Reference source registry & log")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("plan"); p1.add_argument("category"); p1.add_argument("--extra")
    p2 = sub.add_parser("probe"); p2.add_argument("url")
    p3 = sub.add_parser("record")
    p3.add_argument("--log", required=True); p3.add_argument("--source", required=True)
    p3.add_argument("--url", required=True); p3.add_argument("--notes", required=True)
    p3.add_argument("--method", default="web_fetch")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "plan":
            out = plan(a.category, a.extra)
        elif a.cmd == "probe":
            out = probe(a.url)
        else:
            out = record(a.log, a.source, a.url, a.notes, a.method)
    except InvalidInputError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

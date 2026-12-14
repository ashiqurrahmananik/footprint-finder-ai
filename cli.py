#!/usr/bin/env python3
"""CLI:  python cli.py <username> [--ai] [--out DIR] [--category social,developer]

Examples:
  python cli.py torvalds
  python cli.py https://github.com/gaearon --out reports/
  python cli.py somebody --category social,creator --ai
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from footprint.report import build_report, to_html, to_json, to_markdown
from footprint.scanner import available_categories, normalize_username, scan


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Footprint Finder AI - scan a username across public sites.")
    p.add_argument("username", help="Username, @handle, profile URL, or email (local part is scanned)")
    p.add_argument("--category", help="Comma list to limit scan, e.g. social,developer (default: all)")
    p.add_argument("--timeout", type=float, default=8.0, help="Per-site timeout seconds (default 8)")
    p.add_argument("--workers", type=int, default=20, help="Concurrent checks (default 20)")
    p.add_argument("--ai", action="store_true", help="Use Groq/Gemini/OpenAI key from env for the summary")
    p.add_argument("--out", default=".", help="Directory for report files (default: current dir)")
    args = p.parse_args(argv)

    try:
        username, note = normalize_username(args.username)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if note:
        print(note)

    categories = None
    if args.category:
        categories = [c.strip() for c in args.category.split(",") if c.strip()]
        bad = set(categories) - set(available_categories())
        if bad:
            print(f"Unknown categories: {', '.join(sorted(bad))}. Available: {', '.join(available_categories())}", file=sys.stderr)
            return 2

    print(f"Scanning @{username} across sites" + (f" in {', '.join(categories)}" if categories else "") + " ...")
    state = {"last": -1}
    def progress(done, total):
        pct = int(100 * done / total)
        if pct != state["last"]:
            state["last"] = pct
            print(f"\r  {done}/{total} checked ({pct}%)", end="", flush=True)

    result = scan(username, categories=categories, timeout=args.timeout, workers=args.workers, on_progress=progress)
    print()
    report = build_report(result, use_ai=args.ai)

    s = report["scores"]
    print(f"\nFound {report['found_count']} public profiles of {report['checked']} checked "
          f"({report['unknown_count']} unverifiable)")
    print(f"Privacy exposure: {s['risk_score']}/100 ({s['grade']}) · Identity linkage: {s['identity_linkage']}")
    for r in report["found"]:
        print(f"  FOUND  [{r['category']:<12}] {r['site']:<18} {r['url']}")
    print("\n" + report["summary"] + "\n")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = report["scanned_at"][:10]
    (out / f"footprint_{username}_{stamp}.json").write_text(to_json(report), encoding="utf-8")
    (out / f"footprint_{username}_{stamp}.md").write_text(to_markdown(report), encoding="utf-8")
    (out / f"footprint_{username}_{stamp}.html").write_text(to_html(report), encoding="utf-8")
    print(f"Reports written to {out.resolve()} (json / md / html)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Concurrent username scanner.

Only stdlib is used so the engine runs anywhere (CLI, serverless, Streamlit).
Detection is heuristic, in the same spirit as Sherlock/Maigret:

* ``status``  - HTTP 200 usually means "profile exists", 404 means it does not.
* ``message`` - the site returns 200 even for missing profiles, so we look for
  the site's "not found" copy in the response body.
* 403 / 429 / 999 (bot walls) are reported as ``unknown`` - never guessed.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 FootprintFinderAI/1.0"
)
BLOCKED_CODES = {401, 403, 429, 999}
SITES_PATH = Path(__file__).with_name("sites.json")

_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,49}$")


@dataclass
class SiteResult:
    site: str
    category: str
    sensitivity: str
    url: str
    status: str  # found | not_found | unknown
    confidence: str  # high | medium | low
    http_status: int | None = None
    detail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def load_sites(categories: list[str] | None = None) -> list[dict]:
    data = json.loads(SITES_PATH.read_text(encoding="utf-8"))
    sites = data["sites"]
    if categories:
        sites = [s for s in sites if s["category"] in categories]
    return sites


def available_categories() -> list[str]:
    return sorted({s["category"] for s in load_sites()})


def normalize_username(raw: str) -> tuple[str, str]:
    """Accept a bare username, a profile URL, an @handle or an email.

    Returns ``(username, note)`` where note explains any transformation
    (useful UI feedback, e.g. "scanned the part before @").
    """
    value = (raw or "").strip()
    if not value:
        raise ValueError("Enter a username to scan.")
    note = ""
    if "@" in value and "://" not in value and "/" not in value and "." not in value.split("@")[-1]:
        # plain @handle
        value = value.lstrip("@")
        note = "Stripped the leading @."
    elif "@" in value and "." in value.split("@")[-1] and "/" not in value and "://" not in value:
        local, domain = value.split("@", 1)
        value = local
        note = f"That looks like an email - scanning the local part only (before @{domain})."
    elif "://" in value or "/" in value:
        path = urllib.parse.urlparse(value if "://" in value else f"https://{value}").path
        parts = [p for p in path.split("/") if p]
        if parts:
            value = parts[-1].lstrip("@")
            note = "Extracted the username from the URL you pasted."
    if not _USERNAME_RE.match(value):
        raise ValueError(
            "Usernames with spaces or special characters can't be scanned. "
            "Try letters, numbers, dots, underscores or hyphens (2-50 chars)."
        )
    return value, note


def fetch_url(url: str, timeout: float = 8.0) -> tuple[int | None, str, str]:
    """GET ``url`` -> (http_status, body_text_capped, final_url). Never raises."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - public profile URLs
            body = resp.read(262_144).decode("utf-8", errors="ignore")
            return resp.status, body, resp.geturl()
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read(65_536).decode("utf-8", errors="ignore")
        except Exception:
            pass
        return exc.code, body, url
    except Exception as exc:  # DNS, timeout, TLS, ...
        return None, "", f"{type(exc).__name__}: {exc}"


def check_site(site: dict, username: str, timeout: float = 8.0, fetcher=fetch_url) -> SiteResult:
    url = site["url"].format(username=urllib.parse.quote(username, safe="._-"))
    base = SiteResult(
        site=site["name"], category=site["category"],
        sensitivity=site.get("sensitivity", "low"), url=url,
        status="unknown", confidence="low",
    )
    status_code, body, final_url = fetcher(url, timeout=timeout)
    base.http_status = status_code

    if status_code is None:
        base.detail = "Request failed or timed out"
        return base
    if status_code in BLOCKED_CODES:
        base.detail = "Site blocked the automated check (bot wall) - verify manually"
        return base
    if status_code == 404:
        base.status, base.confidence = "not_found", "high"
        return base
    if status_code != 200:
        base.detail = f"Unexpected HTTP {status_code}"
        return base

    # HTTP 200 from here.
    if "/login" in final_url and "login" in final_url.split("?")[0]:
        base.detail = "Redirected to a login page - can't tell automatically"
        return base

    if site.get("check") == "message":
        lowered = body.lower()
        markers = site.get("markers", [])
        if any(m in lowered for m in markers):
            base.status, base.confidence = "not_found", "high"
        else:
            base.status, base.confidence = "found", "high"
            base.detail = "Profile page exists (not-found message absent)"
        return base

    base.status, base.confidence = "found", "medium"
    base.detail = "HTTP 200 - profile page exists"
    return base


def scan(
    username: str,
    categories: list[str] | None = None,
    timeout: float = 8.0,
    workers: int = 20,
    fetcher=fetch_url,
    on_progress=None,
) -> dict:
    """Scan all matching sites concurrently. Returns a plain report dict."""
    sites = load_sites(categories)
    results: list[SiteResult] = []
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {
            pool.submit(check_site, site, username, timeout, fetcher): site
            for site in sites
        }
        for fut in as_completed(futures):
            try:
                results.append(fut.result())
            except Exception as exc:  # check_site shouldn't raise, but stay safe
                site = futures[fut]
                results.append(SiteResult(
                    site=site["name"], category=site["category"],
                    sensitivity=site.get("sensitivity", "low"),
                    url=site["url"].format(username=username),
                    status="unknown", confidence="low", detail=str(exc),
                ))
            done += 1
            if on_progress:
                on_progress(done, len(sites))

    order = {s["name"]: i for i, s in enumerate(sites)}
    results.sort(key=lambda r: order.get(r.site, 999))
    found = [r for r in results if r.status == "found"]
    unknown = [r for r in results if r.status == "unknown"]
    return {
        "username": username,
        "checked": len(results),
        "found_count": len(found),
        "unknown_count": len(unknown),
        "found": [r.to_dict() for r in found],
        "unknown": [r.to_dict() for r in unknown],
        "all": [r.to_dict() for r in results],
    }

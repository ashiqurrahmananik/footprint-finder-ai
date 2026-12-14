"""Local (no-API-key) persona summary built purely from scan findings.

This is the zero-config fallback: if no LLM key is configured, the app still
produces a useful narrative from the categories the handle was found in.
"""
from __future__ import annotations

from collections import Counter

CATEGORY_PERSONA = {
    "developer": ("The Builder", "publishes code and technical work in public"),
    "social": ("The Social Poster", "maintains a public social presence worth auditing for photos/friends/location"),
    "professional": ("The Professional", "is findable by employers/clients under this handle"),
    "creator": ("The Creator", "publishes video/streaming content publicly"),
    "gaming": ("The Gamer", "has public gaming profiles that may link to friend/social graphs"),
    "blog": ("The Writer", "publishes long-form writing under this handle"),
    "design": ("The Designer", "shows a public design portfolio"),
    "music": ("The Musician", "shares music/audio publicly"),
    "community": ("The Community Member", "is active in niche communities/supporter platforms"),
}

# Order personas by how "identifying" they are for the headline.
_PRIORITY = ["professional", "developer", "creator", "social", "design", "blog", "music", "gaming", "community"]


def local_summary(report: dict, scores: dict) -> str:
    found = report.get("found", [])
    username = report.get("username", "")
    if not found:
        return (
            f"No public profiles were detected for **@{username}** across the "
            f"{report.get('checked', 0)} sites checked. Either the handle is unused, "
            "very new, or every account under it is private/login-walled. "
            f"Privacy exposure: **{scores['grade']} ({scores['risk_score']}/100)**."
        )

    cats = Counter(r["category"] for r in found)
    headline_cat = next((c for c in _PRIORITY if c in cats), next(iter(cats)))
    headline, _ = CATEGORY_PERSONA.get(headline_cat, ("Unknown", ""))
    site_names = ", ".join(r["site"] for r in found[:8])
    extra = f" and {len(found) - 8} more" if len(found) > 8 else ""

    lines = [
        f"**@{username}** looks like **{headline}** online: found on {len(found)} of "
        f"{report['checked']} checked profiles ({site_names}{extra}).",
        "",
        "Presence breakdown: " + ", ".join(f"{k.title()} x{v}" for k, v in sorted(cats.items())) + ".",
        f"Identity linkage is **{scores['identity_linkage']}** - the same handle ties these "
        f"categories together, so a stranger can move between them in one search.",
        f"Privacy exposure: **{scores['grade']} ({scores['risk_score']}/100)** "
        f"(breakdown: exposure {scores['breakdown']['exposure']}, volume {scores['breakdown']['account_volume']}, "
        f"sensitivity {scores['breakdown']['platform_sensitivity']}, linkage {scores['breakdown']['cross_category_linkage']}).",
    ]
    if len(found) >= 10:
        lines.append(
            "Main risk: handle reuse. Treat every account above as publicly linked to the others "
            "unless you deliberately separate personal from professional handles."
        )
    return "\n".join(lines)

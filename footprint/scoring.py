"""Privacy scoring + recommendations from scan findings.

The score is an *exposure* heuristic, not a judgement: reusing one handle
everywhere makes cross-platform linkage trivial, and linking a real-name
professional profile with personal social accounts is what makes people
findable. It only uses the public findings of the scan itself.
"""
from __future__ import annotations

from collections import Counter

SENSITIVITY_WEIGHT = {"high": 3, "medium": 2, "low": 1}

CATEGORY_LABELS = {
    "developer": "Developer",
    "social": "Social",
    "professional": "Professional",
    "creator": "Creator",
    "gaming": "Gaming",
    "blog": "Blogging",
    "design": "Design",
    "music": "Music",
    "community": "Community",
}


def grade_for(score: int) -> str:
    if score < 25:
        return "Minimal"
    if score < 45:
        return "Low"
    if score < 65:
        return "Moderate"
    if score < 85:
        return "High"
    return "Severe"


def compute_scores(report: dict) -> dict:
    found = report.get("found", [])
    checked = max(report.get("checked", 0), 1)
    categories = Counter(r["category"] for r in found)
    sensitivity_points = sum(SENSITIVITY_WEIGHT.get(r.get("sensitivity", "low"), 1) for r in found)

    exposure = round(100 * len(found) / checked)
    # 0-40: how much of the checked web carries this handle
    exposure_pts = 40 * len(found) / checked
    # 0-25: volume of linked accounts (log-ish, saturates around 20 profiles)
    volume_pts = 25 * min(len(found) / 20, 1.0)
    # 0-20: sensitivity of the platforms actually found
    sensitivity_pts = 20 * min(sensitivity_points / 45, 1.0)
    # 0-15: identity linkage - same handle tying categories together
    spread_pts = 15 * min(max(len(categories) - 1, 0) / 4, 1.0)

    score = int(round(exposure_pts + volume_pts + sensitivity_pts + spread_pts))
    score = max(0, min(100, score))

    linked = len(categories) >= 3
    return {
        "risk_score": score,
        "grade": grade_for(score),
        "exposure_pct": exposure,
        "identity_linkage": "High" if linked else ("Medium" if len(categories) == 2 else "Low"),
        "categories": {CATEGORY_LABELS.get(k, k.title()): v for k, v in sorted(categories.items())},
        "sensitivity_points": sensitivity_points,
        "breakdown": {
            "exposure": round(exposure_pts, 1),
            "account_volume": round(volume_pts, 1),
            "platform_sensitivity": round(sensitivity_pts, 1),
            "cross_category_linkage": round(spread_pts, 1),
        },
    }


def recommendations(report: dict, scores: dict) -> list[dict]:
    """Actionable, finding-driven advice. Each item: title, why, severity."""
    found = report.get("found", [])
    cats = {r["category"] for r in found}
    names = {r["site"] for r in found}
    recs: list[dict] = []

    def add(title, why, severity="medium"):
        recs.append({"title": title, "why": why, "severity": severity})

    if len(found) >= 10:
        add(
            "Split your identity",
            f"This handle appears on {len(found)} public profiles. Anyone who finds one "
            "can find them all. Use a different handle (or at least a different avatar/bio) "
            "for personal social accounts vs. professional/developer ones.",
            "high",
        )
    if "social" in cats and "professional" in cats:
        add(
            "Professional and personal are linked",
            "The same handle is on both professional and personal-social platforms, so an "
            "employer/colleague can walk straight from your work profile to your personal life. "
            "Consider separating them.",
            "high",
        )
    if "social" in cats:
        add(
            "Lock down social profiles",
            "Set personal accounts to private, turn off location tagging, and audit old posts. "
            "Social profiles are usually the richest source (photos, friends, routines).",
            "medium",
        )
    if "developer" in cats:
        add(
            "Scrub developer profiles",
            "Remove personal email addresses, home location and employer details from public "
            "developer profiles (e.g. GitHub profile README). Code is public - contact details don't have to be.",
            "medium",
        )
    if "LinkedIn" in names:
        add(
            "Check your LinkedIn discovery settings",
            "LinkedIn can broadcast profile changes to your network and is searchable by "
            "people outside it. Review 'Profile visibility' and who you're listed as reachable by.",
            "medium",
        )
    if "gaming" in cats and "professional" in cats:
        add(
            "Gaming + professional linkage",
            "Your gaming handle matches your professional handle. Gamertags often leak "
            "friend lists, playtime patterns and voice/social graphs. Use a separate gamertag.",
            "low",
        )
    if report.get("unknown_count", 0) >= 5:
        add(
            f"{report['unknown_count']} sites couldn't be checked automatically",
            "Some platforms block automated checks. Manually open the 'unknown' profiles in "
            "your report export and confirm whether an account exists there.",
            "low",
        )
    if not found:
        add(
            "Small footprint - keep it that way",
            "No public profiles were detected for this handle. Prefer private accounts and "
            "unique handles for anything sensitive.",
            "low",
        )
    if scores["risk_score"] < 45 and found:
        add(
            "You're in decent shape",
            "Exposure is limited. The main remaining risks are handle reuse (above) and "
            "never reusing this handle on sensitive services (banking, health, email recovery).",
            "low",
        )
    order = {"high": 0, "medium": 1, "low": 2}
    recs.sort(key=lambda r: order.get(r["severity"], 1))
    return recs

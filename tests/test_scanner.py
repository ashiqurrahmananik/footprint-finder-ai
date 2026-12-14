import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from footprint.scanner import check_site, load_sites, normalize_username
from footprint.scoring import compute_scores, grade_for


def test_sites_db_is_valid():
    sites = load_sites()
    assert len(sites) >= 45, f"expected 45+ sites, got {len(sites)}"
    names = [s["name"] for s in sites]
    assert len(names) == len(set(names)), "duplicate site names"
    for s in sites:
        assert "{username}" in s["url"], s
        assert s["category"] and s["sensitivity"] in {"low", "medium", "high"}
        if s["check"] == "message":
            assert s.get("markers"), f"message-check site needs markers: {s['name']}"


def test_normalize_username():
    assert normalize_username("torvalds")[0] == "torvalds"
    assert normalize_username("@torvalds")[0] == "torvalds"
    assert normalize_username("https://github.com/gaearon")[0] == "gaearon"
    assert normalize_username("github.com/gaearon")[0] == "gaearon"
    name, note = normalize_username("someone@gmail.com")
    assert name == "someone" and "email" in note
    for bad in ["", "has space", "x"]:
        try:
            normalize_username(bad)
            raise AssertionError(f"should reject {bad!r}")
        except ValueError:
            pass


SITE_STATUS = {"name": "GitHub", "category": "developer", "sensitivity": "medium",
               "url": "https://github.com/{username}", "check": "status"}
SITE_MSG = {"name": "X (Twitter)", "category": "social", "sensitivity": "high",
            "url": "https://x.com/{username}", "check": "message",
            "markers": ["this account doesn't exist"]}


def _fake(code, body=""):
    return lambda url, timeout=8.0: (code, body, url)


def test_status_checks():
    assert check_site(SITE_STATUS, "torvalds", fetcher=_fake(200)).status == "found"
    r = check_site(SITE_STATUS, "nope", fetcher=_fake(404))
    assert r.status == "not_found" and r.confidence == "high"


def test_message_checks():
    found = check_site(SITE_MSG, "jack", fetcher=_fake(200, "<html>Jack's timeline</html>"))
    assert found.status == "found"
    missing = check_site(SITE_MSG, "nope", fetcher=_fake(200, "This account doesn't exist"))
    assert missing.status == "not_found"


def test_blocked_is_unknown_never_guessed():
    for code in (403, 429, 999):
        r = check_site(SITE_STATUS, "someone", fetcher=_fake(code))
        assert r.status == "unknown"
    r = check_site(SITE_STATUS, "someone", fetcher=lambda u, timeout=8.0: (None, "", "Timeout"))
    assert r.status == "unknown"


def test_scoring_bounds_and_grades():
    assert grade_for(0) == "Minimal" and grade_for(100) == "Severe"
    empty = compute_scores({"found": [], "checked": 50})
    assert empty["risk_score"] == 0 and empty["grade"] == "Minimal"

    many = [{"category": c, "sensitivity": "high"} for c in
            ["social"] * 6 + ["professional"] * 3 + ["developer"] * 4 + ["creator"] * 3]
    s = compute_scores({"found": many, "checked": 50})
    assert 0 <= s["risk_score"] <= 100
    assert s["risk_score"] >= 45
    assert s["identity_linkage"] == "High"

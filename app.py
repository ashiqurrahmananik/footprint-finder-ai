"""Footprint Finder AI - Streamlit web app.

Run locally:  pip install -r requirements.txt && streamlit run app.py
Deploy free:  Hugging Face Spaces / Streamlit Cloud (set secrets for an AI key).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import streamlit as st

from footprint.card import make_card_png
from footprint.report import build_report, to_html, to_json, to_markdown
from footprint.scanner import available_categories, normalize_username, scan

st.set_page_config(page_title="Footprint Finder AI", page_icon="🕵️", layout="wide")

st.markdown(
    """
    <style>
      .hero {text-align:center; padding: 1.2rem 0 .4rem;}
      .hero h1 {font-size: 2.6rem; margin-bottom: .2rem;}
      .hero p {color:#8b98b4; font-size: 1.05rem;}
      .pill {display:inline-block; border:1px solid #2b3650; border-radius:999px;
             padding:.25rem .8rem; margin:.15rem; font-size:.82rem; color:#aeb9cf;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero">
      <h1>🕵️ Footprint Finder AI</h1>
      <p>One username. <strong>50+ sites.</strong> Your full public footprint, privacy score and fix-it checklist.</p>
      <span class="pill">🔐 Audit your own footprint</span>
      <span class="pill">🌐 50+ platforms</span>
      <span class="pill">🤖 Optional AI summary</span>
      <span class="pill">🃏 Shareable score card</span>
    </div>
    """,
    unsafe_allow_html=True,
)

# --- secrets / env for optional AI -------------------------------------------
env: dict = dict(os.environ)
try:
    for key in ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY"):
        if key in st.secrets:
            env[key] = str(st.secrets[key])
except Exception:
    pass
has_ai = any(env.get(k) for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY"))

# --- inputs -------------------------------------------------------------------
username_raw = st.text_input(
    "Username, @handle, profile URL, or email",
    placeholder="e.g. torvalds  ·  https://github.com/gaearon  ·  you@gmail.com",
    help="Emails: only the part before @ is scanned. URLs: the username is extracted.",
)

col1, col2, col3 = st.columns([2, 2, 1])
with col1:
    cats = st.multiselect(
        "Categories",
        options=available_categories(),
        format_func=lambda c: c.title(),
        help="Leave empty to scan all sites.",
    )
with col2:
    use_ai = st.checkbox(
        "AI summary (needs a free Groq/Gemini/OpenAI key in secrets/env)",
        value=False,
        disabled=not has_ai,
    )
    if not has_ai:
        st.caption("No AI key found — the built-in local summary will be used.")
with col3:
    go = st.button("🔎 Scan footprint", type="primary", width="stretch")

if go and username_raw.strip():
    try:
        username, note = normalize_username(username_raw)
    except ValueError as exc:
        st.error(str(exc))
        st.stop()
    if note:
        st.info(note)

    bar = st.progress(0, text=f"Scanning @{username} ...")

    def progress(done, total):
        bar.progress(done / total, text=f"Checked {done}/{total} sites for @{username} ...")

    result = scan(username, categories=cats or None, timeout=8.0, workers=20, on_progress=progress)
    bar.empty()
    report = build_report(result, use_ai=use_ai, env=env)
    st.session_state["report"] = report

report = st.session_state.get("report")
if report:
    s = report["scores"]
    score_color = "🔴" if s["risk_score"] >= 65 else ("🟠" if s["risk_score"] >= 45 else "🟢")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Public profiles found", f"{report['found_count']} / {report['checked']}")
    m2.metric("Privacy exposure", f"{score_color} {s['risk_score']}/100 · {s['grade']}")
    m3.metric("Identity linkage", s["identity_linkage"])
    m4.metric("Unverifiable (bot walls)", report["unknown_count"])

    st.progress(s["risk_score"] / 100)

    left, right = st.columns([3, 2])
    with left:
        st.subheader("🤖 Summary" + ("" if report["summary_source"] == "local" else f" (via {report['summary_source']})"))
        st.markdown(report["summary"])
        if report.get("ai_note"):
            st.caption(report["ai_note"])

        st.subheader("📋 Fix-it checklist")
        for rec in report["recommendations"]:
            icon = {"high": "🔴", "medium": "🟠", "low": "⚪"}.get(rec["severity"], "⚪")
            with st.expander(f"{icon} [{rec['severity'].upper()}] {rec['title']}", expanded=rec["severity"] == "high"):
                st.write(rec["why"])

    with right:
        st.subheader("🗂️ Presence by category")
        if s["categories"]:
            st.bar_chart(s["categories"])
        else:
            st.write("No profiles detected.")

        card = make_card_png(report)
        if card:
            st.subheader("🃏 Your share card")
            st.image(card, caption="Post this card — it brings people back to scan their own handle.")
        else:
            st.caption("Install Pillow (`pip install pillow`) to enable the share card.")

    st.subheader("🌐 Detected public profiles")
    if report["found"]:
        rows = [
            {"Site": r["site"], "Category": r["category"].title(), "Sensitivity": r["sensitivity"].title(),
             "Confidence": r["confidence"].title(), "Profile": r["url"]}
            for r in report["found"]
        ]
        st.dataframe(rows, width="stretch", hide_index=True,
                     column_config={"Profile": st.column_config.LinkColumn("Profile")})
    else:
        st.success("No public profiles detected for this handle.")

    if report["unknown"]:
        with st.expander(f"❓ {report['unknown_count']} sites couldn't be verified automatically (bot walls) — check manually"):
            for r in report["unknown"]:
                st.markdown(f"- [{r['site']}]({r['url']}) — {r['detail']}")

    st.subheader("⬇️ Download report")
    d1, d2, d3 = st.columns(3)
    d1.download_button("HTML report", to_html(report), file_name=f"footprint_{report['username']}.html", mime="text/html", width="stretch")
    d2.download_button("Markdown", to_markdown(report), file_name=f"footprint_{report['username']}.md", mime="text/markdown", width="stretch")
    d3.download_button("JSON", to_json(report), file_name=f"footprint_{report['username']}.json", mime="application/json", width="stretch")

st.divider()
st.caption(
    "Detection is heuristic (Sherlock-style): status codes + not-found message checks. "
    "Some sites return false positives/negatives and bot-walled sites are marked unknown — always verify manually. "
    "Only audit your own accounts, or accounts you have permission to audit. Public data only."
)

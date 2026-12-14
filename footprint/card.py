"""Shareable 1200x630 result card (PNG) via Pillow, if available.

This is the growth loop: users post the card, the card carries the repo name,
new users come to scan their own handle.
"""
from __future__ import annotations

import io


def make_card_png(report: dict) -> bytes | None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None

    s = report["scores"]
    score = s["risk_score"]
    accent = (229, 72, 77) if score >= 65 else ((245, 165, 36) if score >= 45 else (48, 164, 108))

    img = Image.new("RGB", (1200, 630), (11, 15, 23))
    d = ImageDraw.Draw(img)
    try:
        font_big = ImageFont.load_default(size=72)
        font_med = ImageFont.load_default(size=40)
        font_small = ImageFont.load_default(size=28)
        font_tiny = ImageFont.load_default(size=22)
    except TypeError:  # older Pillow without size= kwarg
        font_big = font_med = font_small = font_tiny = ImageFont.load_default()

    d.text((60, 48), "FOOTPRINT FINDER AI", font=font_small, fill=(108, 182, 255))
    d.text((60, 100), f"@{report['username']}", font=font_big, fill=(230, 237, 243))

    # score ring (two arcs: track + value)
    box = [820, 80, 1080, 340]
    d.ellipse(box, outline=(38, 48, 74), width=22)
    d.arc(box, start=-90, end=-90 + int(360 * score / 100), fill=accent, width=22)
    label = str(score)
    tw = d.textlength(label, font=font_big)
    d.text((950 - tw / 2, 165), label, font=font_big, fill=(230, 237, 243))
    sub = "/100"
    d.text((950 - d.textlength(sub, font=font_small) / 2, 245), sub, font=font_small, fill=(139, 152, 180))

    d.text((60, 230), f"Exposure: {s['grade']}  ·  Linkage: {s['identity_linkage']}", font=font_med, fill=accent)
    d.text((60, 300), f"Found on {report['found_count']} of {report['checked']} sites checked", font=font_med, fill=(230, 237, 243))

    top = ", ".join(r["site"] for r in report["found"][:6])
    if top:
        d.text((60, 365), f"Detected: {top}", font=font_small, fill=(139, 152, 180))

    cats = "  ·  ".join(f"{k} x{v}" for k, v in list(s["categories"].items())[:5])
    if cats:
        d.text((60, 420), cats, font=font_small, fill=(139, 152, 180))

    d.line([(60, 530), (1140, 530)], fill=(38, 48, 74), width=2)
    d.text((60, 555), "Scan your own footprint -> footprint-finder-ai", font=font_tiny, fill=(108, 182, 255))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

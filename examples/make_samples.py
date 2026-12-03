"""Generate ORIGINAL synthetic sample projects (no third-party artwork) + a tiny synthetic mockup library.

Usage: python examples/make_samples.py [--out examples]
The artwork is deliberately simple; it exists to exercise the pipeline, not to show design quality.
"""
from __future__ import annotations

import sys
import pathlib

if __package__ in (None, ""):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

from scripts.fonts import load_font


def _f(size, bold=True):
    return load_font("sans-bold" if bold else "sans", size)


def _text(d, xy, t, size, fill, bold=True, anchor="la"):
    d.text(xy, t, font=_f(size, bold), fill=fill, anchor=anchor)


# ----------------------------------------------------------------- branding (concept: "Lumen Coffee")
def branding(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    cream, brown, amber = (245, 236, 220), (58, 36, 24), (214, 134, 38)
    im = Image.new("RGB", (1600, 1600), cream); d = ImageDraw.Draw(im)
    d.ellipse((560, 330, 1040, 810), fill=brown); d.ellipse((650, 420, 950, 720), fill=amber)
    d.pieslice((650, 420, 950, 720), 200, 340, fill=cream)
    _text(d, (800, 1000), "LUMEN", 150, brown, anchor="mm"); _text(d, (800, 1130), "COFFEE ROASTERS", 54, amber, anchor="mm")
    im.save(out / "logo-primary.png")
    im = Image.new("RGB", (1800, 1100), brown); d = ImageDraw.Draw(im)
    d.rounded_rectangle((220, 190, 1580, 910), 30, fill=cream)
    d.ellipse((330, 330, 610, 610), fill=brown); d.ellipse((385, 385, 555, 555), fill=amber)
    _text(d, (700, 380), "Maya Hassan", 76, brown); _text(d, (700, 480), "Head Roaster", 44, amber, bold=False)
    _text(d, (700, 720), "maya@lumen.example", 40, brown, bold=False)
    im.save(out / "business-card.png")
    im = Image.new("RGB", (1500, 1000), amber); d = ImageDraw.Draw(im)
    for k in range(6):
        d.ellipse((90 + k * 230, 120 + (k % 2) * 330, 300 + k * 230, 330 + (k % 2) * 330), fill=brown if k % 2 else cream)
    _text(d, (750, 880), "Slow roasted. Brightly told.", 56, brown, anchor="mm")
    im.save(out / "pattern-application.png")
    im = Image.new("RGB", (1200, 1500), cream); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 1200, 360), fill=brown); _text(d, (600, 180), "LUMEN", 120, cream, anchor="mm")
    for k in range(5):
        d.rectangle((120, 470 + k * 170, 1080, 490 + k * 170), fill=amber if k == 0 else brown)
    im.save(out / "stationery-letterhead-application.png")
    (out.parent / "brief.json").write_text(json.dumps({
        "name": "Lumen Coffee Roasters", "tagline": "A warm identity for a small-batch roaster",
        "description": "Concept brand identity for a fictional specialty coffee roaster, built around a rising-sun bean mark.",
        "client_type": "concept", "role": "Brand designer", "timeline": "3 weeks", "tools": ["Illustrator", "Figma"],
        "audience": "Urban coffee enthusiasts aged 22-40 who care about origin and craft.",
        "objectives": ["Create a memorable, warm mark", "Make the identity work on packaging, stationery and social"],
        "creative_direction": "Warm neutrals with a single amber accent; rounded geometry inspired by roasting drums.",
        "concept": "Every cup is a small sunrise.",
        "hint": "brand identity logo", "depth": "standard"}, indent=2), encoding="utf-8")


# ----------------------------------------------------------------- mobile UI ("Fitly" concept)
def mobile(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    W, H = 1170, 2532
    navy, mint, white, grey = (24, 32, 64), (60, 214, 170), (255, 255, 255), (236, 239, 247)
    def base(title, bg=white):
        im = Image.new("RGB", (W, H), bg); d = ImageDraw.Draw(im)
        d.rectangle((0, 0, W, 190), fill=navy); _text(d, (70, 100), "9:41", 44, white, anchor="lm")
        _text(d, (W // 2, 330), title, 78, navy, anchor="mm")
        return im, d
    im, d = base("Welcome back")
    d.rounded_rectangle((70, 480, W - 70, 1000), 50, fill=navy); _text(d, (130, 560), "Today", 46, mint)
    _text(d, (130, 650), "7,482 steps", 96, white); d.rounded_rectangle((130, 840, W - 130, 880), 20, fill=(70, 80, 120)); d.rounded_rectangle((130, 840, 800, 880), 20, fill=mint)
    for k in range(3):
        d.rounded_rectangle((70, 1100 + k * 330, W - 70, 1380 + k * 330), 40, fill=grey)
        d.ellipse((120, 1160 + k * 330, 300, 1340 + k * 330), fill=mint)
    d.rounded_rectangle((70, 2240, W - 70, 2400), 80, fill=mint); _text(d, (W // 2, 2320), "Start workout", 58, navy, anchor="mm")
    im.save(out / "01-home-screen.png")
    im, d = base("Weekly progress", grey)
    for k, hgt in enumerate([380, 620, 480, 820, 560, 700, 300]):
        d.rounded_rectangle((90 + k * 148, 1500 - hgt, 200 + k * 148, 1500), 30, fill=mint if k == 3 else navy)
    d.rounded_rectangle((70, 1700, W - 70, 2100), 50, fill=white); _text(d, (130, 1800), "Best day", 44, navy, bold=False); _text(d, (130, 1900), "Thursday", 90, navy)
    im.save(out / "02-progress-screen.png")
    im, d = base("Plan your week")
    for r in range(5):
        d.rounded_rectangle((70, 480 + r * 300, W - 70, 720 + r * 300), 40, fill=grey if r % 2 else (225, 250, 241))
        _text(d, (130, 560 + r * 300), ["Run", "Yoga", "Strength", "Swim", "Rest"][r], 64, navy)
    im.save(out / "03-plan-screen.png")
    im, d = base("Profile", navy)
    d.ellipse((W // 2 - 190, 480, W // 2 + 190, 860), fill=mint)
    for r in range(4):
        d.rounded_rectangle((90, 1100 + r * 260, W - 90, 1300 + r * 260), 40, fill=(44, 54, 96))
    im.save(out / "04-profile-screen.png")
    (out.parent / "brief.json").write_text(json.dumps({
        "name": "Fitly - Fitness Tracking App", "description": "Concept mobile app that turns daily activity into a simple weekly plan.",
        "client_type": "concept", "role": "UI/UX designer", "tools": ["Figma"],
        "problem": "Casual exercisers abandon trackers because dashboards feel like homework.",
        "goals": ["Show today's progress at a glance", "Make planning a week take under a minute"],
        "audience": "Busy adults who want light-touch fitness structure.",
        "hint": "mobile app ios screens", "depth": "standard"}, indent=2), encoding="utf-8")


# ----------------------------------------------------------------- social media ("Greenleaf Market" concept)
def social(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    pal = [((34, 112, 74), (255, 244, 214)), ((255, 196, 61), (34, 60, 48)), ((246, 107, 76), (255, 250, 240)),
           ((255, 244, 214), (34, 112, 74)), ((25, 66, 50), (255, 196, 61))]
    heads = ["Fresh\nthis\nweek", "Meet your\nfarmer", "Sunday\nbasket", "Seasonal\nspecial", "Zero\nwaste"]
    for k, ((bg, fg), t) in enumerate(zip(pal, heads), 1):
        im = Image.new("RGB", (1080, 1350), bg); d = ImageDraw.Draw(im)
        d.ellipse((560 + 40 * k, 780, 1260, 1480), fill=fg)
        d.text((80, 130), t, font=_f(150), fill=fg, spacing=14)
        d.rounded_rectangle((80, 1140, 560, 1240), 50, outline=fg, width=6); _text(d, (320, 1190), "greenleaf.example", 40, fg, anchor="mm")
        im.save(out / f"post-{k:02d}.png")
    (out.parent / "brief.json").write_text(json.dumps({
        "name": "Greenleaf Market - Launch Campaign", "description": "Concept Instagram launch campaign for a fictional farm-box market.",
        "client_type": "concept", "role": "Social media designer", "tools": ["Photoshop"],
        "objectives": "Introduce the brand and drive sign-ups for the first weekly box.",
        "audience": "Health-minded families in mid-size cities.",
        "concept": "Short, bold headlines on warm colour blocks that read well in a feed.",
        "hint": "instagram posts campaign", "depth": "standard"}, indent=2), encoding="utf-8")


# ----------------------------------------------------------------- website ("Nordkind Studio" concept)
def website(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    W, H = 1920, 1200
    ink, sand, coral, white = (28, 30, 38), (245, 240, 232), (232, 92, 73), (255, 255, 255)
    def nav(d, bg):
        d.rectangle((0, 0, W, 110), fill=bg); _text(d, (120, 55), "NORDKIND", 40, coral if bg == ink else ink, anchor="lm")
        for k, t in enumerate(["Work", "Studio", "Journal", "Contact"]):
            _text(d, (1100 + k * 190, 55), t, 30, white if bg == ink else ink, bold=False, anchor="lm")
    im = Image.new("RGB", (W, H), sand); d = ImageDraw.Draw(im); nav(d, ink)
    d.text((120, 300), "Furniture that\nlistens to the room.", font=_f(120), fill=ink, spacing=16)
    d.rounded_rectangle((120, 700, 480, 810), 55, fill=coral); _text(d, (300, 755), "See the work", 36, white, anchor="mm")
    d.rectangle((1100, 260, 1800, 1000), fill=(210, 196, 175)); d.ellipse((1250, 420, 1650, 820), fill=coral)
    im.save(out / "home-desktop.png")
    im = Image.new("RGB", (W, H), white); d = ImageDraw.Draw(im); nav(d, white)
    for c in range(3):
        for r in range(2):
            x, y = 120 + c * 560, 210 + r * 470
            d.rectangle((x, y, x + 520, y + 330), fill=[sand, (220, 205, 185), (240, 200, 190)][(c + r) % 3])
            _text(d, (x, y + 360), f"Piece {c + 1}{r + 1}", 34, ink)
    im.save(out / "catalogue-desktop.png")
    im = Image.new("RGB", (W, H), ink); d = ImageDraw.Draw(im); nav(d, ink)
    d.text((120, 260), "Our process", font=_f(100), fill=white)
    for k in range(4):
        d.rounded_rectangle((120 + k * 440, 520, 520 + k * 440, 980), 24, outline=coral, width=4); _text(d, (160 + k * 440, 570), f"0{k + 1}", 70, coral)
    im.save(out / "process-desktop.png")
    (out.parent / "brief.json").write_text(json.dumps({
        "name": "Nordkind Studio - Website Redesign", "description": "Concept redesign of a furniture studio's marketing site focused on calm, editorial browsing.",
        "client_type": "concept", "role": "Web designer", "tools": ["Figma"],
        "problem": "The existing site buries the portfolio behind heavy navigation.",
        "goals": ["Lead with the work", "Make enquiries a two-click action"],
        "prototype_url": "https://example.com/prototype",
        "hint": "website landing homepage", "depth": "standard"}, indent=2), encoding="utf-8")


# ----------------------------------------------------------------- synthetic mockup library
def mockup_library(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    meta = {"license": "CC0 - generated by CaseFlow sample script", "source": "caseflow-samples", "commercial_use_verified": True}
    def device(name, size, screen, radius, body=(30, 30, 34, 255), tags=()):
        im = Image.new("RGBA", size, (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=body)
        x, y, w, h = screen
        hole = Image.new("L", size, 255); ImageDraw.Draw(hole).rounded_rectangle((x, y, x + w, y + h), radius=max(6, radius // 3), fill=0)
        alpha = Image.composite(im.split()[-1], Image.new("L", size, 0), hole)
        im.putalpha(alpha)
        im.save(out / f"{name}.png")
        (out / f"{name}.json").write_text(json.dumps({**meta, "tags": list(tags), "screen": list(screen)}), encoding="utf-8")
    device("iphone-phone-mockup", (1100, 2200), (60, 60, 980, 2080), 150, tags=["phone", "smartphone"])
    device("macbook-laptop-mockup", (2400, 1500), (260, 110, 1880, 1180), 60, body=(190, 192, 198, 255), tags=["laptop", "browser"])
    device("business-card-mockup", (1800, 1200), (200, 250, 1400, 800), 40, body=(238, 232, 220, 255), tags=["business-card", "stationery"])
    # a PSD placeholder must be reported as unusable, never silently used
    (out / "tshirt-mockup.psd").write_bytes(b"8BPS" + b"\x00" * 64)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).parent))
    a = ap.parse_args()
    base = Path(a.out)
    branding(base / "branding-project" / "designs"); mobile(base / "mobile-ui-project" / "designs")
    social(base / "social-media-project" / "designs"); website(base / "website-project" / "designs")
    mockup_library(base / "mockup-library")
    print("samples written to", base)


if __name__ == "__main__":
    main()

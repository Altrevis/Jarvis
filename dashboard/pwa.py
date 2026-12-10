"""
dashboard/pwa.py — what makes the phone page an installable app.

Three things a phone needs before it offers "Install app":
  • a manifest (name, colours, start page, icons),
  • icons at 192 and 512 px — drawn here in the accent colour the user picked
    in Customise, so the home-screen icon matches the desktop window,
  • a service worker (static/sw.js) on a trusted HTTPS origin — see
    _ensure_certs() in server.py for the certificate side.

The palette mirrors class C of ui.py (the command-centre look). Only the
accent family follows the colour picker, exactly as on the desktop.
"""

import colorsys
import io
import re
from functools import lru_cache

from memory.config_manager import get_ui_theme, load_api_keys

# The page, the cards and the accent of ui.py's class C — dark, then daylight.
_BASE = {
    "dark":  {"bg": "#040a14", "panel": "#0a1526",
              "pri": "#38d6ff", "pri-dim": "#1d7ea6", "pri-gho": "#0b2a42"},
    "light": {"bg": "#eaf1f8", "panel": "#ffffff",
              "pri": "#0a7ea8", "pri-dim": "#5aa9c9", "pri-gho": "#dcf0f8"},
}
_ACCENT_KEYS = ("pri", "pri-dim", "pri-gho")


def _hsv(h: str) -> tuple[float, float, float]:
    return colorsys.rgb_to_hsv(int(h[1:3], 16) / 255, int(h[3:5], 16) / 255,
                               int(h[5:7], 16) / 255)


def _hex(r: float, g: float, b: float) -> str:
    return "#{:02x}{:02x}{:02x}".format(int(r * 255 + 0.5), int(g * 255 + 0.5),
                                        int(b * 255 + 0.5))


def _rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def _valid(h: str) -> bool:
    if not (h.startswith("#") and len(h) == 7):
        return False
    try:
        int(h[1:], 16)
        return True
    except ValueError:
        return False


def palette() -> dict[str, str]:
    """The colours of the phone page right now: theme + saved accent.

    Same rule as ui.apply_ui_accent(): the accent family is hue-shifted to the
    colour saved in Customise ("ui_color"), saturation and brightness kept, a
    near-grey choice desaturates it. Nothing saved → the theme's own cyan."""
    theme = get_ui_theme()
    pal = dict(_BASE[theme])
    chosen = str(load_api_keys().get("ui_color") or "").strip().lower()
    if _valid(chosen) and chosen != pal["pri"]:
        dh = _hsv(chosen)[0] - _hsv(pal["pri"])[0]
        grey = _hsv(chosen)[1] < 0.08
        for key in _ACCENT_KEYS:
            h, s, v = _hsv(pal[key])
            if grey:
                s *= 0.15
            pal[key] = _hex(*colorsys.hsv_to_rgb((h + dh) % 1.0, s, v))
    pal["theme"] = theme
    return pal


def accent_css(pal: dict[str, str]) -> str:
    """The accent as CSS variables, placed after hud.css in every page.
    `html:root[data-theme]` outranks both theme blocks of hud.css."""
    r, g, b = _rgb(pal["pri"])
    return (f"html:root[data-theme] {{ --pri: {pal['pri']}; --pri-dim: {pal['pri-dim']}; "
            f"--pri-gho: {pal['pri-gho']}; --pri-rgb: {r}, {g}, {b}; }}")


def assistant_name() -> str:
    """The name chosen in Customise, upper-case. It is written into HTML and
    into a script string, so only letters, digits, spaces, dots and dashes
    are kept — a quote or a bracket in it can never break a page."""
    raw = str(load_api_keys().get("assistant_name") or "")
    name = re.sub(r"[^\w .\-]", "", raw).strip()[:24]
    return (name or "JARVIS").upper()


def manifest() -> dict:
    """The web app manifest. start_url "/" is the remote itself; it only
    answers while JARVIS runs on the PC (the service worker shows the
    "PC offline" screen otherwise)."""
    pal = palette()
    name = assistant_name()
    return {
        "id": "/",
        "name": name,
        "short_name": name,
        "description": f"{name} on your phone — works while {name} runs on your PC.",
        "lang": "fr",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": pal["bg"],
        "theme_color": pal["bg"],
        "icons": [
            {"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/icons/maskable-192.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
            {"src": "/icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }


# ── Icons ─────────────────────────────────────────────────────────────────────
# name → (size in px, maskable). "maskable" fills the whole square (Android cuts
# it to a circle, a squircle… so the drawing stays in the central 80 %);
# apple-touch is the same, as iOS shows transparency as black.
ICONS = {
    "icon-192":     (192, False),
    "icon-512":     (512, False),
    "maskable-192": (192, True),
    "maskable-512": (512, True),
    "apple-touch":  (180, True),
    "favicon":      (48, False),
}


def icon_png(name: str) -> bytes | None:
    """One of ICONS as PNG bytes, in the current accent. None if unknown or
    Pillow is missing (the page then simply has no icon)."""
    if name not in ICONS:
        return None
    size, maskable = ICONS[name]
    pal = palette()
    return _render_icon(size, maskable, pal["pri"], pal["bg"])


@lru_cache(maxsize=32)
def _render_icon(size: int, maskable: bool, accent: str, page: str) -> bytes | None:
    """The desktop's reactor icon (ui.py _build_jarvis_icon), in `accent`.
    Drawn 4× larger and scaled down, which is Pillow's only anti-aliasing."""
    try:
        import math
        from PIL import Image, ImageDraw, ImageFilter
    except ImportError:
        return None

    S = size * 4
    acc = _rgb(accent)
    navy = _rgb(page) if maskable else (4, 10, 20)
    disc = (3, 8, 16)
    dim = tuple(int(a * 0.45 + n * 0.55) for a, n in zip(acc, disc))
    core = tuple(int(a * 0.25 + 255 * 0.75) for a in acc)

    img = Image.new("RGBA", (S, S), (*navy, 255) if maskable else (0, 0, 0, 0))
    cx = cy = S / 2
    # Maskable: the reactor inside the 80 % safe circle, with a margin.
    R = S * (0.34 if maskable else 0.48)

    def box(r: float) -> list[float]:
        return [cx - r, cy - r, cx + r, cy + r]

    # The light round the rim and the core, blurred on a layer of its own.
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse(box(R), outline=(*acc, 170), width=int(S * 0.035))
    g.ellipse(box(R * 0.24), fill=(*acc, 200))
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.025))

    d = ImageDraw.Draw(img)
    d.ellipse(box(R), fill=(*disc, 255))
    img.alpha_composite(glow)
    d = ImageDraw.Draw(img)

    lw = max(2, int(S * 0.022))
    d.ellipse(box(R), outline=(*acc, 255), width=lw)                     # rim
    d.ellipse(box(R * 0.72), outline=(*dim, 255), width=max(1, lw // 2))  # middle ring
    for i in range(6):                                                    # spokes
        a = math.radians(i * 60 - 30)
        d.line([cx + R * 0.32 * math.cos(a), cy + R * 0.32 * math.sin(a),
                cx + R * 0.62 * math.cos(a), cy + R * 0.62 * math.sin(a)],
               fill=(*acc, 220), width=max(1, int(S * 0.012)))
    for i in range(12):                                                   # ticks
        a = math.radians(i * 30)
        d.line([cx + R * 0.80 * math.cos(a), cy + R * 0.80 * math.sin(a),
                cx + R * 0.88 * math.cos(a), cy + R * 0.88 * math.sin(a)],
               fill=(*dim, 255), width=max(1, int(S * 0.008)))
    d.ellipse(box(R * 0.26), outline=(*acc, 255), width=lw)               # core ring
    d.ellipse(box(R * 0.16), fill=(*core, 255))                           # core

    out = io.BytesIO()
    img.resize((size, size), Image.LANCZOS).save(out, format="PNG", optimize=True)
    return out.getvalue()

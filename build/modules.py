#!/usr/bin/env python3
"""Membangun ikon modul Zekaa: SVG, PNG ubin, dan pratinjau keluarga."""
from __future__ import annotations

import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = Path(__file__).resolve().parent
SVG_DIR = ROOT / "modules" / "svg"
PNG_DIR = ROOT / "modules" / "png"
SIZES = (16, 32, 64, 128, 256, 512)


ARUS = "#0B7A64"
ARUS_TERANG = "#0E9D81"
ARANG = "#1C2624"
WHITE = "#FFFFFF"
BLACK = "#000000"
LIGHT_BG = "#F4F6F5"
DARK_BG = "#0F1514"
PAPER = "#F4F6F5"
MUTED_LIGHT = "#5A6B67"
MUTED_DARK = "#8A9B97"
TILE = 256
TILE_RX = 56


def n(value: float) -> str:
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def svg_doc(body: str, title: str, width: float = 256, height: float | None = None) -> str:
    h = width if height is None else height
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n(width)} {n(h)}" '
        f'width="{n(width)}" height="{n(h)}" role="img" aria-labelledby="title">'
        f'<title id="title">{title}</title>{body}</svg>\n'
    )


def tile_rect(fill: str = ARUS) -> str:
    return f'<rect width="{TILE}" height="{TILE}" rx="{TILE_RX}" fill="{fill}"/>'


def rounded_poly(pts, radii) -> str:
    count = len(pts)
    if isinstance(radii, (int, float)):
        radii = [radii] * count
    parts = []
    started = False
    for i in range(count):
        prev_p = pts[(i - 1) % count]
        p = pts[i]
        next_p = pts[(i + 1) % count]
        ri = radii[i]
        v1 = (prev_p[0] - p[0], prev_p[1] - p[1])
        v2 = (next_p[0] - p[0], next_p[1] - p[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        if ri <= 0 or l1 < 1e-6 or l2 < 1e-6:
            parts.append(f"{'M' if not started else 'L'}{n(p[0])} {n(p[1])}")
            started = True
            continue
        ri = min(ri, l1 * 0.49, l2 * 0.49)
        if ri <= 0.2:
            parts.append(f"{'M' if not started else 'L'}{n(p[0])} {n(p[1])}")
            started = True
            continue
        u1 = (v1[0] / l1, v1[1] / l1)
        u2 = (v2[0] / l2, v2[1] / l2)
        p1 = (p[0] + u1[0] * ri, p[1] + u1[1] * ri)
        p2 = (p[0] + u2[0] * ri, p[1] + u2[1] * ri)
        incoming = (-u1[0], -u1[1])
        cross = incoming[0] * u2[1] - incoming[1] * u2[0]
        sweep = 1 if cross > 0 else 0
        if not started:
            parts.append(f"M{n(p1[0])} {n(p1[1])}")
            started = True
        else:
            parts.append(f"L{n(p1[0])} {n(p1[1])}")
        parts.append(f"A{n(ri)} {n(ri)} 0 0 {sweep} {n(p2[0])} {n(p2[1])}")
    parts.append("Z")
    return " ".join(parts)


def rounded_rect_path(x, y, w, h, rx) -> str:
    rx = min(rx, w / 2, h / 2)
    return rounded_poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], rx)


def circle_path(cx, cy, r) -> str:
    return (
        f"M{n(cx + r)} {n(cy)} "
        f"A{n(r)} {n(r)} 0 1 1 {n(cx - r)} {n(cy)} "
        f"A{n(r)} {n(r)} 0 1 1 {n(cx + r)} {n(cy)} Z"
    )


def path_els(sym, fill: str, evenodd: bool = True) -> str:
    if isinstance(sym, dict):
        out = []
        if "solid" in sym:
            solids = sym["solid"] if isinstance(sym["solid"], list) else [sym["solid"]]
            out.extend(f'<path fill="{fill}" d="{d}"/>' for d in solids)
        if "evenodd" in sym:
            ev = sym["evenodd"] if isinstance(sym["evenodd"], list) else [sym["evenodd"]]
            out.extend(f'<path fill="{fill}" fill-rule="evenodd" d="{d}"/>' for d in ev)
        return "".join(out)
    paths = sym if isinstance(sym, list) else [sym]
    rule = ' fill-rule="evenodd"' if evenodd else ""
    return "".join(f'<path fill="{fill}"{rule} d="{d}"/>' for d in paths)


def tiled_svg(sym, title: str, tile=ARUS, glyph=WHITE) -> str:
    return svg_doc(f"{tile_rect(tile)}{path_els(sym, glyph)}", title)


def glyph_svg(sym, title: str, fill: str) -> str:
    return svg_doc(path_els(sym, fill), title)


def inner(svg_text: str) -> str:
    import re
    body = re.search(r"<svg[^>]*>(.*)</svg>", svg_text, re.S).group(1)
    return re.sub(r"<title[^>]*>.*?</title>", "", body)


def arc_flags(center, start, end, preferred="cw"):
    a0 = math.atan2(start[1] - center[1], start[0] - center[0])
    a1 = math.atan2(end[1] - center[1], end[0] - center[0])
    if preferred == "cw":
        delta = (a1 - a0) % (2 * math.pi)
        return (1 if delta > math.pi else 0), 1
    delta = (a0 - a1) % (2 * math.pi)
    return (1 if delta > math.pi else 0), 0


def leaf_path(tip, base, width) -> str:
    dx, dy = tip[0] - base[0], tip[1] - base[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    k = width * 0.55
    along = 0.34 * length
    c1 = (tip[0] - ux * along + px * k, tip[1] - uy * along + py * k)
    c2 = (base[0] + ux * along + px * k, base[1] + uy * along + py * k)
    c3 = (base[0] + ux * along - px * k, base[1] + uy * along - py * k)
    c4 = (tip[0] - ux * along - px * k, tip[1] - uy * along - py * k)
    return (
        f"M{n(tip[0])} {n(tip[1])} "
        f"C{n(c1[0])} {n(c1[1])} {n(c2[0])} {n(c2[1])} {n(base[0])} {n(base[1])} "
        f"C{n(c3[0])} {n(c3[1])} {n(c4[0])} {n(c4[1])} {n(tip[0])} {n(tip[1])} Z"
    )


def heart_path(cx, s, r, lobe_cy, bottom_y, tip_r) -> str:
    bottom = (cx, bottom_y)
    lc = (cx - s, lobe_cy)
    rc = (cx + s, lobe_cy)
    h = math.sqrt(max(r * r - s * s, 0.0))
    cleft = (cx, lobe_cy - h)

    def outer_tangent(center, point, radius, side):
        dx, dy = point[0] - center[0], point[1] - center[1]
        d = math.hypot(dx, dy)
        ang = math.atan2(dy, dx)
        off = math.acos(max(min(radius / d, 1.0), -1.0))
        cands = []
        for sign in (-1, 1):
            a = ang + sign * off
            cands.append((center[0] + radius * math.cos(a), center[1] + radius * math.sin(a)))
        return min(cands, key=lambda t: t[0]) if side == "left" else max(cands, key=lambda t: t[0])

    lt = outer_tangent(lc, bottom, r, "left")
    rt = outer_tangent(rc, bottom, r, "right")
    vL = (lt[0] - bottom[0], lt[1] - bottom[1])
    vR = (rt[0] - bottom[0], rt[1] - bottom[1])
    cross = vL[0] * vR[1] - vL[1] * vR[0]
    dot = vL[0] * vR[0] + vL[1] * vR[1]
    interior = abs(math.atan2(cross, dot))
    d = tip_r / math.tan(interior / 2)

    def inset(from_pt, to_pt, dist):
        dx, dy = to_pt[0] - from_pt[0], to_pt[1] - from_pt[1]
        L = math.hypot(dx, dy)
        return (to_pt[0] - dx / L * dist, to_pt[1] - dy / L * dist)

    pL, pR = inset(lt, bottom, d), inset(rt, bottom, d)
    large_l, sweep_l = arc_flags(lc, lt, cleft, "cw")
    large_r, sweep_r = arc_flags(rc, cleft, rt, "cw")
    return (
        f"M{n(lt[0])} {n(lt[1])} "
        f"A{n(r)} {n(r)} 0 {large_l} {sweep_l} {n(cleft[0])} {n(cleft[1])} "
        f"A{n(r)} {n(r)} 0 {large_r} {sweep_r} {n(rt[0])} {n(rt[1])} "
        f"L{n(pR[0])} {n(pR[1])} "
        f"A{n(tip_r)} {n(tip_r)} 0 0 1 {n(pL[0])} {n(pL[1])} "
        f"L{n(lt[0])} {n(lt[1])} Z"
    )

# Shared optical box: 44–212 (padding 44, 168×168). Stem weight ~44.


def arrow_path(tip_x, mid_y, direction: int, stem=44, head_depth=72, overhang=14, back_x=44, r=8) -> str:
    half = stem / 2
    wing = stem / 2 + overhang
    base_x = tip_x - direction * head_depth
    if direction == 1:
        pts = [
            (tip_x, mid_y),
            (base_x, mid_y - wing),
            (base_x, mid_y - half),
            (back_x, mid_y - half),
            (back_x, mid_y + half),
            (base_x, mid_y + half),
            (base_x, mid_y + wing),
        ]
    else:
        pts = [
            (tip_x, mid_y),
            (base_x, mid_y + wing),
            (base_x, mid_y + half),
            (back_x, mid_y + half),
            (back_x, mid_y - half),
            (base_x, mid_y - half),
            (base_x, mid_y - wing),
        ]
    return rounded_poly(pts, [r, r, 0, r, r, 0, r])


def symbol_flow():
    """Transfer arrows. Stem 44, vertical span fills the 44–212 box."""
    top = arrow_path(212, 80, 1, stem=44, head_depth=72, overhang=14, back_x=44, r=8)
    bot = arrow_path(44, 176, -1, stem=44, head_depth=72, overhang=14, back_x=212, r=8)
    return [top, bot]


def symbol_give():
    """Heart on a wide, shallow offering tray — stays a heart-on-a-base at 16px."""
    # Wider, more open cleft so the dip can survive at 16px (~1.5 px).
    heart = heart_path(cx=128.0, s=40.0, r=46.0, lobe_cy=96.0, bottom_y=168.0, tip_r=14.0)
    # Shallow chunky tray, slightly overlapping the heart tip, pad 44 at the sides
    # and bottom. Height 44 (2.75 px at 16 px) so it reads as a bar, not a second blob.
    # Tray sits high enough to meet the rounded heart tip (the tip arc
    # never reaches bottom_y), so the two shapes join at 32px+.
    tray = rounded_poly(
        [(48, 156), (208, 156), (196, 212), (60, 212)],
        [14, 14, 18, 18],
    )
    return [tray, heart]


def symbol_impact():
    """Seedling: stem 40, fatter leaves, optically centered in the 44–212 box."""
    stem = rounded_rect_path(108, 114, 40, 98, 10)
    left = leaf_path(tip=(44, 56), base=(118, 148), width=62)
    right = leaf_path(tip=(212, 44), base=(138, 134), width=64)
    return [stem, left, right]


def _bubble(x, y, w, h, rx, tip, tail_l, tail_r, tip_r) -> str:
    by = y + h
    tail_right = (tail_r, by)
    tail_left = (tail_l, by)
    v1 = (tail_right[0] - tip[0], tail_right[1] - tip[1])
    v2 = (tail_left[0] - tip[0], tail_left[1] - tip[1])
    ang = abs(math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1[0] * v2[0] + v1[1] * v2[1]))
    d = tip_r / math.tan(ang / 2)
    l1, l2 = math.hypot(*v1), math.hypot(*v2)
    p_r = (tip[0] + v1[0] / l1 * d, tip[1] + v1[1] / l1 * d)
    p_l = (tip[0] + v2[0] / l2 * d, tip[1] + v2[1] / l2 * d)
    r = rx
    return (
        f"M{n(x + r)} {n(y)} "
        f"L{n(x + w - r)} {n(y)} "
        f"A{n(r)} {n(r)} 0 0 1 {n(x + w)} {n(y + r)} "
        f"L{n(x + w)} {n(y + h - r)} "
        f"A{n(r)} {n(r)} 0 0 1 {n(x + w - r)} {n(by)} "
        f"L{n(tail_right[0])} {n(tail_right[1])} "
        f"L{n(p_r[0])} {n(p_r[1])} "
        f"A{n(tip_r)} {n(tip_r)} 0 0 1 {n(p_l[0])} {n(p_l[1])} "
        f"L{n(tail_left[0])} {n(tail_left[1])} "
        f"L{n(x + r)} {n(by)} "
        f"A{n(r)} {n(r)} 0 0 1 {n(x)} {n(by - r)} "
        f"L{n(x)} {n(y + r)} "
        f"A{n(r)} {n(r)} 0 0 1 {n(x + r)} {n(y)} Z"
    )


def symbol_care():
    """Bubble with two message-bar holes. Thinner bars and a wider gap for 16px."""
    bubble = _bubble(44, 44, 168, 128, 26, tip=(56, 212), tail_l=68, tail_r=130, tip_r=12)
    # Bars: height 22, gap 24 (1.4 px and 1.5 px at 16 px), thick bubble frame.
    bar1 = rounded_rect_path(76, 80, 104, 22, 11)
    bar2 = rounded_rect_path(76, 126, 72, 22, 11)
    return {"evenodd": f"{bubble} {bar1} {bar2}"}


def symbol_amil():
    """Head on a rounded ID plate, padded to the shared 44–212 box."""
    head = circle_path(128, 88, 40)  # top 48, bottom 128
    card = rounded_rect_path(44, 116, 168, 96, 24)  # overlap 12, bottom 212
    return [card, head]


def symbol_zekaaqu():
    """Phone: frame 40, deeper chin, screen hole that holds at 16px.

    The tile also serves as the Zekaaqu app icon on a phone home screen.
    """
    body = rounded_rect_path(60, 44, 136, 168, 26)
    screen = rounded_rect_path(100, 72, 56, 92, 12)
    return {"evenodd": f"{body} {screen}"}


def symbol_persona():
    """Org chart: three nodes filling the 44–212 box, T-stem 32 with sharp inner corners."""
    r = 30
    top = circle_path(128.0, 74.0, r)       # 44–104
    left = circle_path(74.0, 182.0, r)      # 44–104 x, 152–212 y
    right = circle_path(182.0, 182.0, r)    # 152–212 x
    tee = rounded_poly(
        [
            (112, 88),
            (144, 88),
            (144, 112),
            (198, 112),
            (198, 172),
            (166, 172),
            (166, 144),
            (90, 144),
            (90, 172),
            (58, 172),
            (58, 112),
            (112, 112),
        ],
        [10, 10, 0, 10, 10, 10, 0, 0, 10, 10, 10, 0],
    )
    return [top, left, right, tee]


MODULES = {
    "flow": {"label": "Zekaa Flow", "hint": "Dana dan arus kas", "symbol": symbol_flow},
    "give": {"label": "Zekaa Give", "hint": "Penggalangan donasi", "symbol": symbol_give},
    "impact": {"label": "Zekaa Impact", "hint": "Hasil program", "symbol": symbol_impact},
    "care": {"label": "Zekaa Care", "hint": "Layanan donatur", "symbol": symbol_care},
    "zekaamil": {"label": "Zekaamil", "hint": "Staf amil", "symbol": symbol_amil},
    "zekaaqu": {"label": "Zekaaqu", "hint": "Aplikasi ponsel donatur", "symbol": symbol_zekaaqu},
    "persona": {"label": "Zekaa Persona", "hint": "Modul HRD", "symbol": symbol_persona},
}

PREVIEW_SIZE = (1920, 1240)


CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
    "chromium-browser",
]

CSS = (
    "<style>@font-face{font-family:'Plus Jakarta Sans';font-weight:100 800;"
    "src:local('Plus Jakarta Sans');}"
    "text{font-family:'Plus Jakarta Sans',sans-serif;}</style>"
)


def find_chrome() -> str:
    for candidate in CHROME_CANDIDATES:
        if Path(candidate).is_absolute() and Path(candidate).exists():
            return candidate
        found = shutil.which(candidate)
        if found:
            return found
    raise SystemExit("Chrome or Chromium not found")


def render_svg(chrome: str, svg_text: str, dest: Path, width: int, height: int | None = None, transparent: bool = False):
    match = re.search(r'viewBox="([^"]+)"', svg_text)
    _, _, box_width, box_height = match.group(1).split()
    if height is None:
        height = round(width * float(box_height) / float(box_width))
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    text = re.sub(r'width="[^"]+"', f'width="{width}"', svg_text, count=1)
    text = re.sub(r'height="[^"]+"', f'height="{height}"', text, count=1)
    with tempfile.TemporaryDirectory() as tmp:
        svg_path = Path(tmp) / "in.svg"
        svg_path.write_text(text)
        cmd = [
            chrome,
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            f"--window-size={width},{height}",
            f"--screenshot={dest}",
        ]
        if transparent:
            cmd.insert(-1, "--default-background-color=00000000")
        cmd.append(svg_path.as_uri())
        subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=25,
        )
    print(dest.relative_to(ROOT), f"{width}x{height}")


def write_svgs():
    SVG_DIR.mkdir(parents=True, exist_ok=True)
    for mid, info in MODULES.items():
        sym = info["symbol"]()
        label = info["label"]
        (SVG_DIR / f"zekaa-{mid}-tile-light.svg").write_text(
            tiled_svg(sym, f"{label}", ARUS, WHITE)
        )
        (SVG_DIR / f"zekaa-{mid}-tile-dark.svg").write_text(
            tiled_svg(sym, f"{label}", ARUS, WHITE)
        )
        (SVG_DIR / f"zekaa-{mid}-glyph-light.svg").write_text(
            glyph_svg(sym, f"{label}", ARUS)
        )
        (SVG_DIR / f"zekaa-{mid}-glyph-dark.svg").write_text(
            glyph_svg(sym, f"{label}", ARUS_TERANG)
        )
        (SVG_DIR / f"zekaa-{mid}-glyph-mono.svg").write_text(
            glyph_svg(sym, f"{label}", WHITE)
        )
        print(f"modules/svg/zekaa-{mid}-*.svg")


def write_pngs(chrome: str):
    PNG_DIR.mkdir(parents=True, exist_ok=True)
    for mid in MODULES:
        svg = (SVG_DIR / f"zekaa-{mid}-tile-light.svg").read_text()
        for size in SIZES:
            render_svg(
                chrome,
                svg,
                PNG_DIR / f"zekaa-{mid}-tile-{size}.png",
                size,
                size,
                transparent=True,
            )


def preview_sheet(chrome: str):
    width, height = PREVIEW_SIZE
    parts = [
        f'<rect width="{width}" height="{height}" fill="#E8EEEC"/>',
        CSS,
        '<text x="64" y="48" font-size="26" font-weight="800" fill="#1C2624">Ikon modul Zekaa</text>',
        '<text x="64" y="72" font-size="13" font-weight="500" fill="#5A6B67">'
        "Keluarga glif mandiri  ·  Flow, Give, Impact, Care, Zekaamil, Zekaaqu, Persona  ·  128, 32, dan 16 px</text>",
    ]

    def band(y, bg, title, subtitle, recipe, tile_c, glyph_c, loose, text, muted):
        parts.append(f'<rect x="0" y="{y}" width="{width}" height="540" fill="{bg}"/>')
        parts.append(f'<text x="64" y="{y + 38}" font-size="20" font-weight="800" fill="{text}">{title}</text>')
        parts.append(f'<text x="64" y="{y + 60}" font-size="13" font-weight="500" fill="{muted}">{subtitle}</text>')
        parts.append(f'<text x="64" y="{y + 84}" font-size="13" font-weight="600" fill="{muted}">{recipe}</text>')
        col_w = (width - 128) / len(MODULES)
        for row_i, (row_title, kind) in enumerate((("Ubin", "tile"), ("Glif saja", "glyph"))):
            ry = y + 112 + row_i * 210
            parts.append(f'<text x="64" y="{ry}" font-size="13" font-weight="700" fill="{text}">{row_title}</text>')
            for i, (mid, info) in enumerate(MODULES.items()):
                sym = info["symbol"]()
                icon = tiled_svg(sym, mid, tile_c, glyph_c) if kind == "tile" else glyph_svg(sym, mid, loose)
                cx = 64 + col_w * i + col_w / 2
                ix, iy = cx - 88, ry + 14
                inn = inner(icon)
                parts.append(f'<g transform="translate({ix} {iy}) scale({128 / 256})">{inn}</g>')
                parts.append(f'<g transform="translate({ix + 144} {iy + 16}) scale({32 / 256})">{inn}</g>')
                parts.append(f'<g transform="translate({ix + 144} {iy + 60}) scale({16 / 256})">{inn}</g>')
                parts.append(
                    f'<text x="{cx}" y="{iy + 160}" text-anchor="middle" font-size="13" '
                    f'font-weight="700" fill="{text}">{info["label"]}</text>'
                )

    band(
        y=96,
        bg=LIGHT_BG,
        title="Light mode",
        subtitle=f"Latar antarmuka  {LIGHT_BG}",
        recipe=f"Ubin  Arus {ARUS}  ·  glif  Putih {WHITE}      ·      Glif saja  Arus {ARUS}",
        tile_c=ARUS,
        glyph_c=WHITE,
        loose=ARUS,
        text=ARANG,
        muted=MUTED_LIGHT,
    )
    band(
        y=646,
        bg=DARK_BG,
        title="Dark mode",
        subtitle=f"Latar antarmuka  {DARK_BG}  (dekat Arang {ARANG})",
        recipe=f"Ubin  Arus {ARUS}  ·  glif  Putih {WHITE}      ·      Glif saja  Arus terang {ARUS_TERANG}",
        tile_c=ARUS,
        glyph_c=WHITE,
        loose=ARUS_TERANG,
        text=WHITE,
        muted=MUTED_DARK,
    )
    parts.append(
        f'<text x="64" y="1216" font-size="12" font-weight="500" fill="#5A6B67">'
        f"Ubin light dan dark memakai karya yang sama. Glif mono (putih) untuk latar Arus. "
        f"Kontras: putih di Arus 5,27:1 · Arus di {LIGHT_BG} 4,86:1 · Arus terang di {DARK_BG} 5,41:1.</text>"
    )
    svg = svg_doc("".join(parts), "Ikon modul Zekaa", width, height)
    preview_svg = ROOT / "modules" / "zekaa-modules.svg"
    preview_png = ROOT / "modules" / "zekaa-modules.png"
    preview_svg.parent.mkdir(parents=True, exist_ok=True)
    preview_svg.write_text(svg)
    render_svg(chrome, svg, preview_png, width, height, transparent=False)


def main():
    write_svgs()
    chrome = find_chrome()
    write_pngs(chrome)
    preview_sheet(chrome)
    print("done")


if __name__ == "__main__":
    main()

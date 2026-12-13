#!/usr/bin/env python3
"""Generate seamless dark-mode editorial SVGs for jhanavishukla's GitHub profile.

Outputs (under assets/):
  - hero.svg    (viewBox="0 0 1000 430"): Vector Instrument Serif hero + SMIL 3D globe
  - metrics.svg (viewBox="0 0 1000 110"): 4-column stat strip
  - record.svg  (viewBox="0 0 1000 470"): (01) RECORD 5-row timeline
  - signal.svg  (viewBox="0 0 1000 200"): (02) SIGNAL 52x7 dot-grid matrix

All SVGs use #0D1117 background with no outer border or rounded corners so they
blend seamlessly into GitHub's dark README container, and contain zero <script>
tags or external @import rules.
"""

from __future__ import annotations

import math
import random
import tempfile
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"

FONT_URLS = {
    "regular": "https://raw.githubusercontent.com/google/fonts/main/ofl/instrumentserif/InstrumentSerif-Regular.ttf",
    "italic": "https://raw.githubusercontent.com/google/fonts/main/ofl/instrumentserif/InstrumentSerif-Italic.ttf",
}

FONT_SEARCH_DIRS = [
    ROOT_DIR / "scripts" / "fonts",
    Path(tempfile.gettempdir()) / "editorial-fonts",
    Path(
        r"C:\Users\JHANAVI SHUKLA\.gemini\antigravity\brain\64c4614f-5c16-461b-b2c8-75f85d80ac28\scratch\fonts"
    ),
]

MONO_FONT = "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
SANS_FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"


def ensure_fonts() -> Dict[str, Path]:
    """Locate or download Instrument Serif Regular & Italic TTF files."""
    filenames = {
        "regular": "InstrumentSerif-Regular.ttf",
        "italic": "InstrumentSerif-Italic.ttf",
    }
    resolved: Dict[str, Path] = {}

    for style, fname in filenames.items():
        for directory in FONT_SEARCH_DIRS:
            candidate = directory / fname
            if candidate.is_file() and candidate.stat().st_size > 10_000:
                resolved[style] = candidate
                break

    if len(resolved) < 2:
        cache_dir = Path(tempfile.gettempdir()) / "editorial-fonts"
        cache_dir.mkdir(parents=True, exist_ok=True)
        for style, fname in filenames.items():
            if style not in resolved:
                dest = cache_dir / fname
                urllib.request.urlretrieve(FONT_URLS[style], dest)
                resolved[style] = dest

    return resolved


class VectorTextRenderer:
    """Convert TTF strings into SVG <path> data with GPOS kerning support."""

    def __init__(self, font_path: Path):
        self.font = TTFont(str(font_path))
        self.glyph_set = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.hmtx = self.font["hmtx"]
        self.upm = float(self.font["head"].unitsPerEm)
        self.kern_pairs = self._extract_gpos_kerning()

    def _extract_gpos_kerning(self) -> Dict[Tuple[str, str], int]:
        pairs: Dict[Tuple[str, str], int] = {}
        if "GPOS" not in self.font:
            return pairs
        gpos = self.font["GPOS"].table
        if not gpos.LookupList:
            return pairs

        for lookup in gpos.LookupList.Lookup:
            subtables = []
            if lookup.LookupType == 2:
                subtables = lookup.SubTable
            elif lookup.LookupType == 9:
                subtables = [
                    st.ExtSubTable for st in lookup.SubTable if st.ExtensionLookupType == 2
                ]
            for st in subtables:
                fmt = getattr(st, "Format", None)
                cov = getattr(st, "Coverage", None)
                if fmt == 1 and cov:
                    for g1, pair_set in zip(cov.glyphs, st.PairSet):
                        for rec in pair_set.PairValueRecord:
                            if rec.Value1 and rec.Value1.XAdvance:
                                pairs[(g1, rec.SecondGlyph)] = rec.Value1.XAdvance
                elif fmt == 2 and cov:
                    c1_map = dict(st.ClassDef1.classDefs) if st.ClassDef1 else {}
                    c2_map = dict(st.ClassDef2.classDefs) if st.ClassDef2 else {}
                    c2_by_class: Dict[int, List[str]] = {}
                    for g, cls in c2_map.items():
                        c2_by_class.setdefault(cls, []).append(g)
                    for g1 in cov.glyphs:
                        cls1 = c1_map.get(g1, 0)
                        if cls1 >= len(st.Class1Record):
                            continue
                        c1_rec = st.Class1Record[cls1]
                        for cls2_idx, c2_rec in enumerate(c1_rec.Class2Record):
                            val = c2_rec.Value1.XAdvance if c2_rec.Value1 else 0
                            if val:
                                for g2 in c2_by_class.get(cls2_idx, []):
                                    pairs[(g1, g2)] = val
        return pairs

    def measure_width(self, text: str, font_size: float, tracking: float = 0.0) -> float:
        scale = font_size / self.upm
        x = 0.0
        prev_glyph: Optional[str] = None
        for idx, ch in enumerate(text):
            gname = self.cmap.get(ord(ch), ".notdef")
            if prev_glyph is not None:
                x += self.kern_pairs.get((prev_glyph, gname), 0) * scale
            adv_w, _ = self.hmtx[gname]
            x += adv_w * scale
            if idx < len(text) - 1:
                x += tracking
            prev_glyph = gname
        return x

    def text_to_path(
        self,
        text: str,
        x: float,
        y: float,
        font_size: float,
        tracking: float = 0.0,
        scale_x: float = 1.0,
    ) -> Tuple[str, float]:
        """Return (svg_path_d, advance_width_px) with baseline at (x, y)."""
        scale_y = font_size / self.upm
        scale_x_abs = scale_y * scale_x
        pen = SVGPathPen(self.glyph_set)
        cursor_x = x
        prev_glyph: Optional[str] = None

        for idx, ch in enumerate(text):
            gname = self.cmap.get(ord(ch), ".notdef")
            if prev_glyph is not None:
                cursor_x += self.kern_pairs.get((prev_glyph, gname), 0) * scale_x_abs

            glyph = self.glyph_set[gname]
            tpen = TransformPen(pen, (scale_x_abs, 0, 0, -scale_y, cursor_x, y))
            glyph.draw(tpen)

            adv_w, _ = self.hmtx[gname]
            cursor_x += adv_w * scale_x_abs
            if idx < len(text) - 1:
                cursor_x += tracking
            prev_glyph = gname

        return pen.getCommands(), (cursor_x - x)

    def text_to_char_paths(
        self,
        text: str,
        x: float,
        y: float,
        font_size: float,
        tracking: float = 0.0,
        scale_x: float = 1.0,
    ) -> Tuple[List[str], float]:
        """Return ([per_char_svg_path_d], total_width_px) for calligraphy stroke animation."""
        scale_y = font_size / self.upm
        scale_x_abs = scale_y * scale_x
        paths: List[str] = []
        cursor_x = x
        prev_glyph: Optional[str] = None

        for idx, ch in enumerate(text):
            gname = self.cmap.get(ord(ch), ".notdef")
            if prev_glyph is not None:
                cursor_x += self.kern_pairs.get((prev_glyph, gname), 0) * scale_x_abs

            if ch != " ":
                pen = SVGPathPen(self.glyph_set)
                glyph = self.glyph_set[gname]
                tpen = TransformPen(pen, (scale_x_abs, 0, 0, -scale_y, cursor_x, y))
                glyph.draw(tpen)
                cmd = pen.getCommands()
                if cmd:
                    paths.append(cmd)

            adv_w, _ = self.hmtx[gname]
            cursor_x += adv_w * scale_x_abs
            if idx < len(text) - 1:
                cursor_x += tracking
            prev_glyph = gname

        return paths, (cursor_x - x)


def project_3d(
    lat_deg: float,
    lon_deg: float,
    cx: float,
    cy: float,
    r: float,
    pitch_deg: float = 15.0,
    roll_deg: float = -23.5,
) -> Tuple[float, float, float]:
    """Project (lat, lon) onto 2D screen (px, py, z_norm) with 23.5° axial tilt."""
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    pitch = math.radians(pitch_deg)
    roll = math.radians(roll_deg)

    x = math.cos(lat) * math.sin(lon)
    y = math.sin(lat)
    z = math.cos(lat) * math.cos(lon)

    y1 = y * math.cos(pitch) - z * math.sin(pitch)
    z1 = y * math.sin(pitch) + z * math.cos(pitch)

    x2 = x * math.cos(roll) - y1 * math.sin(roll)
    y2 = x * math.sin(roll) + y1 * math.cos(roll)

    return cx + r * x2, cy - r * y2, z1


def build_hero_svg(reg: VectorTextRenderer, ita: VectorTextRenderer) -> str:
    """Build animated editorial assets/hero.svg (viewBox='0 0 1000 660') with pure CSS."""
    # 1. Per-character calligraphy stroke-draw paths for "Jhanavi" and "Shukla"
    name1_chars, _ = reg.text_to_char_paths(
        "Jhanavi", x=48, y=206, font_size=132, tracking=-1.5, scale_x=1.18
    )
    name2_chars, _ = ita.text_to_char_paths(
        "Shukla", x=50, y=318, font_size=132, tracking=-1.5, scale_x=1.18
    )
    tagline_d, _ = ita.text_to_path(
        "Learning to build systems that scale.", x=50, y=376, font_size=23, tracking=0.2
    )

    char_paths_svg: List[str] = []
    delay_css: List[str] = []
    for idx, d in enumerate(name1_chars):
        delay = idx * 0.035
        delay_css.append(f"    .hs-{idx} {{ animation-delay: {delay:.3f}s; }}")
        char_paths_svg.append(
            f'    <path class="hero-stroke hs-{idx}" pathLength="1000" d="{d}" />'
        )
    offset = len(name1_chars)
    for idx, d in enumerate(name2_chars):
        delay = 0.14 + idx * 0.035
        c_idx = offset + idx
        delay_css.append(f"    .hs-{c_idx} {{ animation-delay: {delay:.3f}s; }}")
        char_paths_svg.append(
            f'    <path class="hero-stroke hs-{c_idx}" pathLength="1000" d="{d}" />'
        )

    # 2. Structured 3D Latitude & Longitude Wireframe Dot Globe with CSS 3D Rotation
    # Centered cx=775, cy=228, r=132, ~22° axial tilt showing concentric polar rings at top
    # Uses pre-computed 20-step CSS @keyframes (transform: translate() scale() + opacity)
    gcx, gcy, gr = 775.0, 228.0, 132.0
    pitch_deg, roll_deg = 22.0, -22.0
    lon0_deg = 107.0  # puts Nagpur (21.15° N, 79.09° E) in upper-left front quadrant at t=0
    orbit_dur = 18.0
    n_steps = 20

    wireframe_paths: List[str] = []
    orbit_keyframes_css: List[str] = []
    orbit_dots_svg: List[str] = []

    lat_levels = list(range(-75, 76, 15))  # every 15° from -75° to +75°
    lon_levels = list(range(0, 360, 15))   # every 15° around the sphere (24 meridians)

    # Smooth elliptical <path> curves along latitude parallels (including concentric polar rings)
    for lat in lat_levels:
        pts: List[str] = []
        for lon_step in range(0, 361, 4):
            px, py, _ = project_3d(lat, lon_step - lon0_deg, gcx, gcy, gr, pitch_deg, roll_deg)
            cmd = "M" if lon_step == 0 else "L"
            pts.append(f"{cmd}{px:.1f},{py:.1f}")
        wireframe_paths.append(
            f'    <path d="{" ".join(pts)} Z" fill="none" stroke="#ffffff" stroke-opacity="0.10" stroke-width="0.6" stroke-dasharray="1 3" />'
        )

    # Smooth elliptical <path> curves along longitude meridians (12 full great-circle arcs)
    for m_lon in range(0, 180, 15):
        pts = []
        for a in range(0, 361, 4):
            if a <= 180:
                lat_val = -90.0 + a
                lon_val = float(m_lon)
            else:
                lat_val = 90.0 - (a - 180)
                lon_val = float(m_lon + 180)
            px, py, _ = project_3d(lat_val, lon_val - lon0_deg, gcx, gcy, gr, pitch_deg, roll_deg)
            cmd = "M" if a == 0 else "L"
            pts.append(f"{cmd}{px:.1f},{py:.1f}")
        wireframe_paths.append(
            f'    <path d="{" ".join(pts)} Z" fill="none" stroke="#ffffff" stroke-opacity="0.07" stroke-width="0.6" stroke-dasharray="1 3" />'
        )

    # Pre-compute 20-step 3D orbital @keyframes per latitude parallel
    phase_css: List[str] = []
    for p_idx, lon in enumerate(lon_levels):
        phase_deg = (lon - lon0_deg) % 360.0
        delay_s = -(phase_deg / 360.0) * orbit_dur
        phase_css.append(f"    .p{p_idx} {{ animation-delay: {delay_s:.2f}s; }}")

    for l_idx, lat in enumerate(lat_levels):
        kf_name = f"orbLat{l_idx}"
        kf_lines = [f"    @keyframes {kf_name} {{"]
        for k in range(n_steps + 1):
            pct = (100.0 * k) / n_steps
            lon_deg = (360.0 * k) / n_steps
            dx, dy, z = project_3d(lat, lon_deg, 0.0, 0.0, gr, pitch_deg, roll_deg)
            if z > 0:
                sc = 1.00 + 0.20 * (z ** 0.85)   # 1.00 .. 1.20
                op = 0.75 + 0.20 * (z ** 0.85)   # 0.75 .. 0.95
            else:
                depth_back = 1.0 + z
                sc = 0.45 + 0.15 * depth_back    # 0.45 .. 0.60
                op = 0.12 + 0.13 * depth_back    # 0.12 .. 0.25
            kf_lines.append(
                f"      {pct:.0f}% {{ transform: translate({dx:.1f}px, {dy:.1f}px) scale({sc:.2f}); opacity: {op:.2f}; }}"
            )
        kf_lines.append("    }")
        orbit_keyframes_css.append("\n".join(kf_lines))
        orbit_keyframes_css.append(
            f"    .l{l_idx} {{ animation-name: {kf_name}; animation-duration: {orbit_dur:.0f}s; animation-timing-function: linear; animation-iteration-count: infinite; }}"
        )

        # 24 grid intersection dots orbiting along this latitude parallel via phase class
        for p_idx in range(len(lon_levels)):
            orbit_dots_svg.append(
                f'    <circle class="globe-dot l{l_idx} p{p_idx}" cx="0" cy="0" r="1.65" fill="#ffffff" />'
            )

    # Fixed North & South Poles along the 22° tilted spin axis
    for pole_lat in (90.0, -90.0):
        dx, dy, pz = project_3d(pole_lat, 0.0, 0.0, 0.0, gr, pitch_deg, roll_deg)
        p_rad = 1.55 if pz > 0 else 0.85
        p_op = 0.85 if pz > 0 else 0.20
        orbit_dots_svg.append(
            f'    <circle cx="{dx:.1f}" cy="{dy:.1f}" r="{p_rad:.2f}" fill="#ffffff" fill-opacity="{p_op:.2f}" />'
        )

    # Pre-compute 20-step 3D orbital @keyframes for Nagpur pin (21.15° N, 79.09° E) in sync
    nagpur_kf_lines = ["    @keyframes orbNagpur {"]
    for k in range(n_steps + 1):
        pct = (100.0 * k) / n_steps
        lon_deg = (79.09 - lon0_deg) + (360.0 * k) / n_steps
        dx, dy, z = project_3d(21.15, lon_deg, 0.0, 0.0, gr, pitch_deg, roll_deg)
        if z > 0:
            sc = 0.96 + 0.12 * (z ** 0.85)  # ~0.96 .. 1.08
            op = 0.82 + 0.18 * (z ** 0.85)  # 0.82 .. 1.00
        else:
            depth_back = 1.0 + z
            sc = 0.72 + 0.14 * depth_back
            op = 0.16 + 0.12 * depth_back  # dims smoothly behind sphere
        nagpur_kf_lines.append(
            f"      {pct:.0f}% {{ transform: translate({dx:.1f}px, {dy:.1f}px) scale({sc:.2f}); opacity: {op:.2f}; }}"
        )
    nagpur_kf_lines.append("    }")
    orbit_keyframes_css.append("\n".join(nagpur_kf_lines))

    # 3. 4-Column Odometer Metric Strip (y=445..558)
    # Column definitions: (col_x, div_x, label, main_strip, sub_text, delay)
    metric_cols = [
        (48.0, None, "HACKATHON", ["01", "RBU", "SIH"], "Qualifier", "0.4s", "odo-roll-3"),
        (282.0, 250.0, "COMMUNITY", ["DEV", "CLD", "AWS"], "Builder", "0.5s", "odo-roll-3"),
        (532.0, 500.0, "FOCUS", ["API", "ML", "Backend"], "& AI", "0.6s", "odo-roll-3"),
        (782.0, 750.0, "B.TECH CSE", ["0", "1", "2"], "nd", "0.7s", "odo-roll-digit"),
    ]

    metrics_svg: List[str] = [
        '  <line x1="0" y1="445" x2="1000" y2="445" stroke="#21262d" stroke-width="1" />',
        '  <line x1="0" y1="558" x2="1000" y2="558" stroke="#21262d" stroke-width="1" />',
    ]
    clip_defs: List[str] = []

    for idx, (cx_col, div_x, label, strip_vals, suffix, delay, roll_cls) in enumerate(metric_cols):
        if div_x is not None:
            metrics_svg.append(
                f'  <line x1="{div_x:.0f}" y1="445" x2="{div_x:.0f}" y2="558" stroke="#21262d" stroke-width="1" />'
            )

        # Micro-label
        metrics_svg.append(
            f'  <text class="fade-in d-{delay.replace(".", "")}" x="{cx_col:.0f}" y="476" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="2.2" fill="#8b949e">{label}</text>'
        )

        # Odometer clip box for large serif value (y=486..534, baseline y=522)
        clip_id = f"odo-clip-{idx}"
        clip_defs.append(
            f'    <clipPath id="{clip_id}"><rect x="{cx_col - 2:.0f}" y="484" width="210" height="48" /></clipPath>'
        )

        step_h = 46.0
        # Build vertical odometer strip: final item sits at baseline y=522, earlier items at +step_h, +2*step_h
        # Wait: rolling UPWARD means start shifted DOWN (+2*step_h) and translateY -> 0!
        strip_paths: List[str] = []
        n_items = len(strip_vals)
        for s_idx, sval in enumerate(strip_vals):
            # s_idx = 0 is top of scroll (2*step_h below when starting at +92px, wait:
            # if final item is at y=522, and start is translateY(-92px) or translateY(+92px):
            # When translateY starts at +92px and ends at 0px, items at y=522 + 0, 522 - 46, 522 - 92
            # scroll UPWARD into the window! Let's place final value at y=522, intermediate at 522+46=568, start at 522+92=614,
            # and animate translateY(0 -> -92px) OR place start at 522, intermediate at 568, final at 614 and end at translateY(-92px)!
            # Actually: start at translateY(+92px) with final value at y=522, prev at 476, first at 430 -> moving +92 -> 0 pushes items DOWN.
            # Moving UPWARD like an odometer: put first item at y=522, mid at y=568, FINAL item at y=614, and animate translateY(0px) -> translateY(-92px)!
            item_y = 522.0 + s_idx * step_h
            val_d, _ = reg.text_to_path(sval, x=cx_col, y=item_y, font_size=36.0, tracking=-0.2)
            strip_paths.append(f'        <path d="{val_d}" fill="#ffffff" />')

        if idx < 3:
            # Subtitle/badge right next to final value (e.g. SIH Qualifier, AWS Builder, Backend & AI)
            final_w = reg.measure_width(strip_vals[-1], 36.0, -0.2)
            sub_d, _ = ita.text_to_path(
                suffix, x=cx_col + final_w + 8.0, y=522.0 + (n_items - 1) * step_h, font_size=22.0, tracking=0.0
            )
            strip_paths.append(f'        <path d="{sub_d}" fill="#8b949e" />')
        else:
            # Column 4: "2" rolls up vertically (0 -> 1 -> 2), paired with "nd" and rolling "'25 -> '26 -> '27"
            w_two = reg.measure_width("2", 36.0, -0.2)
            nd_d, w_nd = reg.text_to_path(
                "nd", x=cx_col + w_two + 1.0, y=522.0 + (n_items - 1) * step_h, font_size=24.0, tracking=0.0
            )
            strip_paths.append(f'        <path d="{nd_d}" fill="#ffffff" />')
            for yr_idx, yr_lbl in enumerate(("Year · '25", "Year · '26", "Year · '27")):
                yr_y = 522.0 + yr_idx * step_h
                yr_d, _ = ita.text_to_path(
                    yr_lbl, x=cx_col + w_two + w_nd + 10.0, y=yr_y, font_size=22.0, tracking=0.0
                )
                strip_paths.append(f'        <path d="{yr_d}" fill="#8b949e" />')

        metrics_svg.append(f'  <g clip-path="url(#{clip_id})">')
        metrics_svg.append(f'    <g class="{roll_cls} d-{delay.replace(".", "")}">')
        metrics_svg.extend(strip_paths)
        metrics_svg.append("    </g>")
        metrics_svg.append("  </g>")

    return "\n".join(
        [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 660" width="1000" height="660" role="img" aria-label="Jhanavi Shukla — Systems &amp; AI/ML">',
            "  <defs>",
            '    <radialGradient id="nagpur-glow" cx="50%" cy="50%" r="50%">',
            '      <stop offset="0%" stop-color="#F35627" stop-opacity="0.55" />',
            '      <stop offset="100%" stop-color="#F35627" stop-opacity="0" />',
            "    </radialGradient>",
            *clip_defs,
            "  </defs>",
            "",
            "  <style>",
            "    @keyframes strokeDraw {",
            "      0% { stroke-dashoffset: 1000; fill-opacity: 0; stroke-opacity: 1; }",
            "      61% { stroke-dashoffset: 0; fill-opacity: 0; stroke-opacity: 1; }",
            "      100% { stroke-dashoffset: 0; fill-opacity: 1; stroke-opacity: 0.15; }",
            "    }",
            "    @keyframes fadeUp {",
            "      0% { opacity: 0; transform: translateY(8px); }",
            "      100% { opacity: 1; transform: translateY(0); }",
            "    }",
            "    @keyframes fadeIn {",
            "      0% { opacity: 0; }",
            "      100% { opacity: 1; }",
            "    }",
            "    @keyframes pulseRing {",
            "      0%, 100% { transform: scale(0.92); }",
            "      50% { transform: scale(1.10); }",
            "    }",
            "    @keyframes odoRoll {",
            "      0% { transform: translateY(0px); }",
            "      100% { transform: translateY(-92px); }",
            "    }",
            *orbit_keyframes_css,
            *phase_css,
            *delay_css,
            "    .d-02s { animation-delay: 0.2s; }",
            "    .d-03s { animation-delay: 0.3s; }",
            "    .d-04s { animation-delay: 0.4s; }",
            "    .d-05s { animation-delay: 0.5s; }",
            "    .d-06s { animation-delay: 0.6s; }",
            "    .d-07s { animation-delay: 0.7s; }",
            "    .d-08s { animation-delay: 0.8s; }",
            "    .d-11s { animation-delay: 1.1s; }",
            "    .hero-stroke {",
            "      fill: #ffffff;",
            "      stroke: #ffffff;",
            "      stroke-width: 1.2;",
            "      stroke-linecap: round;",
            "      stroke-linejoin: round;",
            "      stroke-dasharray: 1000;",
            "      stroke-dashoffset: 1000;",
            "      fill-opacity: 0;",
            "      animation: strokeDraw 1.8s ease-out both;",
            "    }",
            "    .tagline-fade {",
            "      opacity: 0;",
            "      animation: fadeUp 0.7s ease-out 1.2s both;",
            "    }",
            "    .fade-in {",
            "      opacity: 0;",
            "      animation: fadeIn 0.7s ease-out both;",
            "    }",
            "    .bio-fade {",
            "      opacity: 0;",
            "      animation: fadeUp 0.8s ease-out both;",
            "    }",
            "    .nagpur-orbit {",
            "      transform-origin: 0px 0px;",
            f"      animation: orbNagpur {orbit_dur:.0f}s linear infinite;",
            "    }",
            "    .globe-dot {",
            "      transform-origin: 0px 0px;",
            "    }",
            "    .nagpur-ring {",
            "      transform-origin: 0px 0px;",
            "      animation: pulseRing 3s ease-in-out infinite;",
            "    }",
            "    .odo-roll-3 {",
            "      animation: odoRoll 1.05s cubic-bezier(0.16, 1, 0.3, 1) both;",
            "    }",
            "    .odo-roll-digit {",
            "      animation: odoRoll 1.15s cubic-bezier(0.16, 1, 0.3, 1) both;",
            "    }",
            "  </style>",
            "",
            "  <!-- Card Container -->",
            '  <rect x="0.5" y="0.5" width="999" height="659" rx="12" ry="12" fill="#0d1117" stroke="#21262d" stroke-width="1" />',
            "",
            "  <!-- Top Metadata Bar -->",
            f'  <text class="fade-in d-02s" x="48" y="36" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.2" fill="#8b949e">SYSTEMS &amp; AI/ML · RAMDEOBABA UNIVERSITY</text>',
            '  <circle class="fade-in d-03s" cx="721" cy="32" r="4" fill="#F35627" />',
            f'  <text class="fade-in d-03s" x="952" y="36" text-anchor="end" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.2" fill="#8b949e">AWS STUDENT BUILDER GROUP</text>',
            '  <line x1="1" y1="58" x2="999" y2="58" stroke="#21262d" stroke-width="1" />',
            "",
            "  <!-- Left Column: Vector Calligraphy Display Name + Tagline -->",
            '  <g id="hero-name">',
            *char_paths_svg,
            "  </g>",
            f'  <path class="tagline-fade" d="{tagline_d}" fill="#8b949e" />',
            "",
            "  <!-- Right Column: Structured 3D Rotating Latitude/Longitude Wireframe Dot Globe -->",
            '  <g id="globe-wireframe">',
            *wireframe_paths,
            "  </g>",
            f'  <g id="globe-dots" transform="translate({gcx:.0f}, {gcy:.0f})">',
            *orbit_dots_svg,
            '    <g class="nagpur-orbit">',
            '      <circle class="nagpur-ring" cx="0" cy="0" r="13" fill="none" stroke="#F35627" stroke-width="1" stroke-opacity="0.65" />',
            '      <circle cx="0" cy="0" r="3.2" fill="#F35627" />',
            "    </g>",
            "  </g>",
            "",
            f'  <text class="fade-in d-08s" x="775" y="394" text-anchor="middle" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="2.2" fill="#8b949e" xml:space="preserve">21.15° N  79.09° E  INDIA</text>',
            "",
            "  <!-- 4-Column Odometer Metric Strip -->",
            *metrics_svg,
            "",
            "  <!-- 2-Line Editorial Bottom Bio -->",
            f'  <text class="bio-fade d-08s" x="48" y="598" font-family="{SANS_FONT}" font-size="13.5" fill="#8b949e">Second-year Computer Science &amp; Engineering student at Ramdeobaba University, Nagpur.</text>',
            f'  <text class="bio-fade d-11s" x="48" y="622" font-family="{SANS_FONT}" font-size="13.5" fill="#8b949e">Trying to build backend systems and applied AI from the ground up—focused on clean logic, data structures, and projects that work.</text>',
            "</svg>",
            "",
        ]
    )


def build_metrics_svg(reg: VectorTextRenderer) -> str:
    """Build seamless assets/metrics.svg (viewBox='0 0 1000 110')."""
    cols = [
        ("HACKATHON", "SIH Qualifier", 0),
        ("COMMUNITY", "AWS Builder", 250),
        ("PRIMARY FOCUS", "Backend & AI", 500),
        ("ACADEMIC YEAR", "2nd Year CSE", 750),
    ]

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 110" width="1000" height="110" role="img" aria-label="Highlights">',
        '  <rect x="0" y="0" width="1000" height="110" fill="#0D1117" />',
    ]

    for label, value, x_pos in cols:
        lines.append(
            f'  <text x="{x_pos}" y="28" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="2" fill="#8B949E">{label}</text>'
        )
        val_d, _ = reg.text_to_path(value, x=float(x_pos), y=72.0, font_size=38.0, tracking=-0.2)
        lines.append(f'  <path d="{val_d}" fill="#F0F6FC" />')

    lines.extend(
        [
            '  <line x1="0" y1="103" x2="1000" y2="103" stroke="#21262D" stroke-width="1" />',
            "</svg>",
            "",
        ]
    )
    return "\n".join(lines)


def build_record_svg(reg: VectorTextRenderer, ita: VectorTextRenderer) -> str:
    """Build seamless assets/record.svg (viewBox='0 0 1000 470')."""
    entries = [
        (
            "01",
            "AWS Student Builder Group",
            "AWS Cloud Community",
            "2024 – PRESENT",
            "Student-led cloud workshops, architecture sessions, and developer community initiatives.",
        ),
        (
            "02",
            "Smart India Hackathon (SIH)",
            "Internal Round Qualifier",
            "2024",
            "Qualified through institutional evaluation round with a team-built prototype.",
        ),
        (
            "03",
            "Backend Engineering & APIs",
            "Learning FastAPI & Systems",
            "2024 – PRESENT",
            "Practicing REST APIs, database interactions, and server-side logic in Python and Java.",
        ),
        (
            "04",
            "Web & Frontend Foundations",
            "React, HTML5, CSS3",
            "2023 – 2024",
            "Developing responsive user interfaces and modular client-side components.",
        ),
        (
            "05",
            "B.Tech, Computer Science & Engineering",
            "Ramdeobaba University, Nagpur",
            "2023 – 2027",
            "Second-year undergraduate focusing on Data Structures &amp; Algorithms, C, Java, and core CS.",
        ),
    ]

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 470" width="1000" height="470" role="img" aria-label="Record">',
        '  <rect x="0" y="0" width="1000" height="470" fill="#0D1117" />',
        "",
        "  <!-- Section Header -->",
        f'  <text x="0" y="32" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#F35627">(01)</text>',
        f'  <text x="42" y="32" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#8B949E">RECORD</text>',
        f'  <text x="1000" y="32" text-anchor="end" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#8B949E">2023 — NOW</text>',
        '  <line x1="0" y1="52" x2="1000" y2="52" stroke="#21262D" stroke-width="1" />',
    ]

    row_start = 52.0
    row_height = 82.0  # 52 + 5 * 82 = 462

    for idx, (num, title_reg, title_ita, date_str, desc) in enumerate(entries):
        top_y = row_start + idx * row_height
        if idx > 0:
            lines.append(
                f'  <line x1="0" y1="{top_y:.0f}" x2="1000" y2="{top_y:.0f}" stroke="#21262D" stroke-width="1" />'
            )

        title_y = top_y + 36.0
        desc_y = top_y + 60.0

        lines.append(
            f'  <text x="0" y="{title_y - 2:.0f}" font-family="{MONO_FONT}" font-size="11" letter-spacing="2" fill="#8B949E">{num}</text>'
        )

        reg_d, reg_w = reg.text_to_path(title_reg + "  ", x=48.0, y=title_y, font_size=22.0, tracking=-0.1)
        ita_d, _ = ita.text_to_path(title_ita, x=48.0 + reg_w, y=title_y, font_size=22.0, tracking=-0.1)
        lines.append(f'  <path d="{reg_d}" fill="#F0F6FC" />')
        lines.append(f'  <path d="{ita_d}" fill="#F0F6FC" />')

        lines.append(
            f'  <text x="1000" y="{title_y - 2:.0f}" text-anchor="end" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="2" fill="#8B949E">{date_str}</text>'
        )
        lines.append(
            f'  <text x="48" y="{desc_y:.0f}" font-family="{SANS_FONT}" font-size="12.5" fill="#8B949E">{desc}</text>'
        )

    lines.extend(
        [
            '  <line x1="0" y1="462" x2="1000" y2="462" stroke="#21262D" stroke-width="1" />',
            "</svg>",
            "",
        ]
    )
    return "\n".join(lines)


def build_signal_svg() -> str:
    """Build seamless assets/signal.svg (viewBox='0 0 1000 200')."""
    rng = random.Random(20261208)

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 200" width="1000" height="200" role="img" aria-label="Signal">',
        '  <rect x="0" y="0" width="1000" height="200" fill="#0D1117" />',
        "",
        "  <!-- Section Header -->",
        f'  <text x="0" y="30" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#F35627">(02)</text>',
        f'  <text x="42" y="30" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#8B949E">SIGNAL</text>',
        f'  <text x="1000" y="30" text-anchor="end" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#8B949E">CONSISTENT PRACTICE  •  12 MONTHS</text>',
        '  <line x1="0" y1="48" x2="1000" y2="48" stroke="#21262D" stroke-width="1" />',
        "",
        "  <!-- 52x7 Dot Matrix -->",
    ]

    cols, rows = 52, 7
    x_start, x_end = 4.0, 996.0
    y_start, y_end = 70.0, 148.0
    dx = (x_end - x_start) / (cols - 1)
    dy = (y_end - y_start) / (rows - 1)

    hot_weeks = {9, 10, 18, 19, 20, 29, 30, 38, 39, 40, 46, 47, 48, 49, 50, 51}

    for c in range(cols):
        week_boost = 0.28 if c in hot_weeks else 0.0
        for r_idx in range(rows):
            px = x_start + c * dx
            py = y_start + r_idx * dy
            roll = rng.random() + week_boost
            if roll > 1.08:
                fill, op = "#F35627", "0.95"
            elif roll > 0.88:
                fill, op = "#E6EDF3", "0.90"
            elif roll > 0.62:
                fill, op = "#484F58", "0.85"
            elif roll > 0.42:
                fill, op = "#484F58", "0.45"
            else:
                fill, op = "#161B22", "1"
            lines.append(
                f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="{fill}" opacity="{op}" />'
            )

    months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    lines.append("")
    lines.append("  <!-- Month Labels -->")
    for idx, m in enumerate(months):
        mx = x_start + (idx * (cols - 1) / 11.4) * dx
        lines.append(
            f'  <text x="{mx:.1f}" y="178" font-family="{MONO_FONT}" font-size="10" letter-spacing="2" fill="#8B949E">{m}</text>'
        )

    lines.extend(
        [
            '  <line x1="0" y1="196" x2="1000" y2="196" stroke="#21262D" stroke-width="1" />',
            "</svg>",
            "",
        ]
    )
    return "\n".join(lines)


def build_section_header_svg(
    index: str, title: str, right_label: str, aria_label: str
) -> str:
    """Build a seamless 1000x52 section header SVG matching (01) RECORD."""
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 52" width="1000" height="52" role="img" aria-label="{aria_label}">',
            '  <rect x="0" y="0" width="1000" height="52" fill="#0D1117" />',
            f'  <text x="0" y="30" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#F35627">{index}</text>',
            f'  <text x="42" y="30" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#8B949E">{title}</text>',
            f'  <text x="1000" y="30" text-anchor="end" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#8B949E">{right_label}</text>',
            '  <line x1="0" y1="48" x2="1000" y2="48" stroke="#21262D" stroke-width="1" />',
            "</svg>",
            "",
        ]
    )


def build_elsewhere_pill_svg(label: str, width: int, dot_color: str = "#F35627") -> str:
    """Build a minimal dark editorial link pill SVG for the Elsewhere footer."""
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 30" width="{width}" height="30" role="img" aria-label="{label}">',
            f'  <rect x="0.5" y="0.5" width="{width - 1}" height="29" rx="6" ry="6" fill="#161B22" stroke="#21262D" stroke-width="1" />',
            f'  <circle cx="15" cy="15" r="3" fill="{dot_color}" />',
            f'  <text x="27" y="19" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="1.8" fill="#E6EDF3">{label} ↗</text>',
            "</svg>",
            "",
        ]
    )


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    fonts = ensure_fonts()
    reg = VectorTextRenderer(fonts["regular"])
    ita = VectorTextRenderer(fonts["italic"])

    outputs = {
        "hero.svg": build_hero_svg(reg, ita),
        "metrics.svg": build_metrics_svg(reg),
        "record.svg": build_record_svg(reg, ita),
        "signal.svg": build_signal_svg(),
        "snake-header.svg": build_section_header_svg(
            "(02)", "SIGNAL · CONTRIBUTION SNAKE", "LIVE GRAPH · DAILY SYNC", "Signal"
        ),
        "stack-header.svg": build_section_header_svg(
            "(03)", "STACK &amp; ELSEWHERE", "TOOLS · PROJECTS · CONNECT", "Stack and Elsewhere"
        ),
        "link-github.svg": build_elsewhere_pill_svg("GITHUB", 104, "#F35627"),
        "link-linkedin.svg": build_elsewhere_pill_svg("LINKEDIN", 120, "#F35627"),
        "link-email.svg": build_elsewhere_pill_svg("EMAIL", 96, "#F35627"),
    }

    for fname, content in outputs.items():
        path = ASSETS_DIR / fname
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"Generated {path.relative_to(ROOT_DIR)} ({len(content):,} bytes)")


if __name__ == "__main__":
    main()

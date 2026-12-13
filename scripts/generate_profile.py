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
    """Build seamless assets/hero.svg (viewBox='0 0 1000 430')."""
    name1_d, name1_w = reg.text_to_path(
        "Jhanavi", x=0, y=208, font_size=130, tracking=-1.5, scale_x=1.21
    )
    name2_d, name2_w = ita.text_to_path(
        "Shukla", x=2, y=312, font_size=130, tracking=-1.5, scale_x=1.21
    )
    tagline_d, _ = ita.text_to_path(
        "Learning to build systems that scale.", x=2, y=395, font_size=25, tracking=0.2
    )

    cx, cy, r = 825.0, 215.0, 132.0
    n_frames = 30  # 12 deg steps over 20s
    key_times = ";".join(f"{i / n_frames:.3f}" for i in range(n_frames + 1))

    # ~260 spherical grid points along latitude parallels & meridians
    globe_points: List[Tuple[float, float, bool]] = []
    lat_bands = [
        (-75, 8, False),
        (-60, 14, False),
        (-40, 20, False),
        (-20, 26, False),
        (0, 32, True),
        (20, 26, False),
        (40, 20, False),
        (60, 14, False),
        (75, 8, False),
    ]
    for lat, count, is_eq in lat_bands:
        for i in range(count):
            globe_points.append((float(lat), (360.0 * i) / count, is_eq))

    for m in range(12):
        lon = m * 30.0
        for lat in (-70, -50, -30, -10, 10, 30, 50, 70):
            globe_points.append((float(lat), lon, False))

    # Phase so Nagpur (79.09 E) starts cleanly on the front-right hemisphere at t=0
    base_lon_offset = -62.0

    animated_dots: List[str] = []
    for lat, lon, is_eq in globe_points:
        cxs, cys, ops, rs = [], [], [], []
        for f in range(n_frames + 1):
            cur_lon = lon + base_lon_offset + (360.0 * f / n_frames)
            px, py, z = project_3d(lat, cur_lon, cx, cy, r)
            cxs.append(f"{px:.1f}")
            cys.append(f"{py:.1f}")
            if z >= 0:
                op = 0.24 + 0.68 * (z ** 0.85)
                rad = (1.65 if is_eq else 1.35) + 0.35 * z
            else:
                op = 0.08 + 0.14 * (1.0 + z)
                rad = 0.75 + 0.20 * (1.0 + z)
            ops.append(f"{op:.2f}")
            rs.append(f"{rad:.2f}")

        animated_dots.append(
            f'    <circle cx="{cxs[0]}" cy="{cys[0]}" r="{rs[0]}" fill="#E6EDF3" opacity="{ops[0]}">\n'
            f'      <animate attributeName="cx" values="{";".join(cxs)}" keyTimes="{key_times}" dur="20s" repeatCount="indefinite" />\n'
            f'      <animate attributeName="cy" values="{";".join(cys)}" keyTimes="{key_times}" dur="20s" repeatCount="indefinite" />\n'
            f'      <animate attributeName="opacity" values="{";".join(ops)}" keyTimes="{key_times}" dur="20s" repeatCount="indefinite" />\n'
            f'      <animate attributeName="r" values="{";".join(rs)}" keyTimes="{key_times}" dur="20s" repeatCount="indefinite" />\n'
            f"    </circle>"
        )

    # Coral-orange Nagpur marker (21.15° N, 79.09° E)
    ind_cxs, ind_cys, ind_ops, ring_ops = [], [], [], []
    for f in range(n_frames + 1):
        cur_lon = 79.09 + base_lon_offset + (360.0 * f / n_frames)
        px, py, z = project_3d(21.15, cur_lon, cx, cy, r)
        ind_cxs.append(f"{px:.1f}")
        ind_cys.append(f"{py:.1f}")
        if z >= 0.0:
            vis = max(0.0, min(1.0, z / 0.25))
            ind_ops.append(f"{0.35 + 0.65 * vis:.2f}")
            ring_ops.append(f"{0.18 + 0.82 * vis:.2f}")
        else:
            ind_ops.append("0.14")
            ring_ops.append("0.06")

    return "\n".join(
        [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 430" width="1000" height="430" role="img" aria-label="Jhanavi Shukla">',
            '  <rect x="0" y="0" width="1000" height="430" fill="#0D1117" />',
            "",
            "  <!-- Top Metadata Bar -->",
            f'  <text x="0" y="32" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#8B949E" xml:space="preserve">BACKEND &amp; AI/ML&#160;&#160;&#160;/&#160;&#160;&#160;RAMDEOBABA UNIVERSITY</text>',
            '  <circle cx="760" cy="28" r="4" fill="#F35627" />',
            f'  <text x="1000" y="32" text-anchor="end" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#8B949E">AWS STUDENT BUILDER GROUP</text>',
            '  <line x1="0" y1="54" x2="1000" y2="54" stroke="#21262D" stroke-width="1" />',
            "",
            "  <!-- Left Column: Instrument Serif Vector Outlines -->",
            f'  <path d="{name1_d}" fill="#F0F6FC" />',
            f'  <path d="{name2_d}" fill="#F0F6FC" />',
            f'  <path d="{tagline_d}" fill="#8B949E" />',
            "",
            "  <!-- Right Column: 3D Rotating Dotted Globe (23.5° Tilt, SMIL) -->",
            '  <g id="globe-dots">',
            *animated_dots,
            "  </g>",
            "",
            "  <!-- Central India Marker (21.15° N, 79.09° E) -->",
            f'  <circle cx="{ind_cxs[0]}" cy="{ind_cys[0]}" r="22" fill="none" stroke="#F35627" stroke-opacity="0.55" stroke-width="1.2" opacity="{ring_ops[0]}">',
            f'    <animate attributeName="cx" values="{";".join(ind_cxs)}" keyTimes="{key_times}" dur="20s" repeatCount="indefinite" />',
            f'    <animate attributeName="cy" values="{";".join(ind_cys)}" keyTimes="{key_times}" dur="20s" repeatCount="indefinite" />',
            f'    <animate attributeName="opacity" values="{";".join(ring_ops)}" keyTimes="{key_times}" dur="20s" repeatCount="indefinite" />',
            "  </circle>",
            f'  <circle cx="{ind_cxs[0]}" cy="{ind_cys[0]}" r="5" fill="#F35627" opacity="{ind_ops[0]}">',
            f'    <animate attributeName="cx" values="{";".join(ind_cxs)}" keyTimes="{key_times}" dur="20s" repeatCount="indefinite" />',
            f'    <animate attributeName="cy" values="{";".join(ind_cys)}" keyTimes="{key_times}" dur="20s" repeatCount="indefinite" />',
            f'    <animate attributeName="opacity" values="{";".join(ind_ops)}" keyTimes="{key_times}" dur="20s" repeatCount="indefinite" />',
            "  </circle>",
            "",
            f'  <text x="825" y="395" text-anchor="middle" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="2.5" fill="#8B949E" xml:space="preserve">21.15° N&#160;&#160;&#160;79.09° E&#160;&#160;&#160;INDIA</text>',
            '  <line x1="0" y1="422" x2="1000" y2="422" stroke="#21262D" stroke-width="1" />',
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

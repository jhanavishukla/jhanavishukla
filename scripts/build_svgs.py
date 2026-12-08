#!/usr/bin/env python3
"""Generate editorial dark-mode SVGs for jhanavishukla's GitHub profile README.

Outputs (under assets/):
  - hero.svg    (1200x520): Editorial serif vector typography + true 3D SMIL rotating globe
  - metrics.svg (1200x115): 4-column editorial stat strip
  - record.svg  (1200x540): [01] RECORD 5-row timeline
  - signal.svg  (1200x230): [02] SIGNAL 52x7 circular dot-grid activity matrix

Zero external @import fonts or <script> tags are used, ensuring full compatibility
with GitHub's camo image proxy.
"""

from __future__ import annotations

import math
import os
import random
import tempfile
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
    """Locate or download Instrument Serif Regular & Italic TTF fonts."""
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
        import urllib.request

        cache_dir = Path(tempfile.gettempdir()) / "editorial-fonts"
        cache_dir.mkdir(parents=True, exist_ok=True)
        for style, fname in filenames.items():
            if style not in resolved:
                dest = cache_dir / fname
                urllib.request.urlretrieve(FONT_URLS[style], dest)
                resolved[style] = dest

    return resolved


class VectorTextRenderer:
    """Convert TTF text strings into combined SVG <path> data with basic kerning."""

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

        def read_class_def(class_def) -> Dict[str, int]:
            return dict(class_def.classDefs) if class_def else {}

        for lookup in gpos.LookupList.Lookup:
            subtables = []
            if lookup.LookupType == 2:
                subtables = lookup.SubTable
            elif lookup.LookupType == 9:
                subtables = [
                    st.ExtSubTable for st in lookup.SubTable if st.ExtensionLookupType == 2
                ]
            for st in subtables:
                if getattr(st, "Format", None) == 1 and getattr(st, "Coverage", None):
                    for g1, pair_set in zip(st.Coverage.glyphs, st.PairSet):
                        for rec in pair_set.PairValueRecord:
                            if rec.Value1 and rec.Value1.XAdvance:
                                pairs[(g1, rec.SecondGlyph)] = rec.Value1.XAdvance
                elif getattr(st, "Format", None) == 2 and getattr(st, "Coverage", None):
                    c1_map = read_class_def(st.ClassDef1)
                    c2_map = read_class_def(st.ClassDef2)
                    c2_by_class: Dict[int, List[str]] = {}
                    for g, cls in c2_map.items():
                        c2_by_class.setdefault(cls, []).append(g)
                    for g1 in st.Coverage.glyphs:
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
        scale_y: float = 1.0,
    ) -> Tuple[str, float]:
        """Return (svg_path_d, advance_width_px) with baseline at (x, y)."""
        sx = (font_size / self.upm) * scale_x
        sy = -(font_size / self.upm) * scale_y
        pen = SVGPathPen(self.glyph_set)

        cursor_x = x
        prev_glyph: Optional[str] = None
        for idx, ch in enumerate(text):
            gname = self.cmap.get(ord(ch), ".notdef")
            if prev_glyph is not None:
                cursor_x += self.kern_pairs.get((prev_glyph, gname), 0) * sx

            glyph = self.glyph_set[gname]
            tpen = TransformPen(pen, (sx, 0, 0, sy, cursor_x, y))
            glyph.draw(tpen)

            adv_w, _ = self.hmtx[gname]
            cursor_x += adv_w * sx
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
    pitch_deg: float = 16.0,
    roll_deg: float = -23.5,
) -> Tuple[float, float, float]:
    """Project (lat, lon) onto 2D screen (px, py, z_norm) with axial tilt."""
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    pitch = math.radians(pitch_deg)
    roll = math.radians(roll_deg)

    # Unit sphere: lon=0 faces +Z (viewer)
    x = math.cos(lat) * math.sin(lon)
    y = math.sin(lat)
    z = math.cos(lat) * math.cos(lon)

    # Pitch tilt around X axis (shows northern hemisphere curvature)
    y1 = y * math.cos(pitch) - z * math.sin(pitch)
    z1 = y * math.sin(pitch) + z * math.cos(pitch)

    # Axial obliquity roll (23.5 deg) in the viewing plane
    x2 = x * math.cos(roll) - y1 * math.sin(roll)
    y2 = x * math.sin(roll) + y1 * math.cos(roll)

    return cx + r * x2, cy - r * y2, z1


def build_hero_svg(reg: VectorTextRenderer, ita: VectorTextRenderer) -> str:
    """Build assets/hero.svg (1200x520) with vector serif text and SMIL 3D rotating globe."""
    # Left column vector paths
    name1_d, _ = reg.text_to_path("Jhanavi", x=56, y=236, font_size=148, tracking=-1.5)
    name2_d, _ = ita.text_to_path("Shukla", x=58, y=364, font_size=148, tracking=-1.5)
    tagline_d, _ = ita.text_to_path(
        "Learning to build systems that scale.", x=58, y=432, font_size=28, tracking=0.2
    )

    # 3D Rotating Dotted Globe (pure SMIL <animate>, zero JS)
    cx, cy, r = 930.0, 285.0, 150.0
    n_frames = 30  # 12 deg steps over 18s -> smooth circular motion
    key_times = ";".join(f"{i / n_frames:.3f}" for i in range(n_frames + 1))

    # Subtle outer horizon silhouette dots (static frame)
    rim_dots: List[str] = []
    for i in range(96):
        ang = 2.0 * math.pi * i / 96.0
        rx = cx + r * math.cos(ang)
        ry = cy + r * math.sin(ang)
        rim_dots.append(
            f'    <circle cx="{rx:.1f}" cy="{ry:.1f}" r="0.9" fill="#484F58" opacity="0.38" />'
        )

    # ~260 animated 3D spherical dots arranged on parallels & meridians
    # Parallels: 9 latitudes -> total ~164 dots; Meridians: 8 half-arcs -> ~96 dots = ~260 dots total
    globe_points: List[Tuple[float, float, bool]] = []

    lat_bands = [
        (-60, 12, False),
        (-40, 18, False),
        (-20, 24, False),
        (0, 32, True),
        (20, 24, False),
        (40, 18, False),
        (60, 12, False),
    ]
    for lat, count, is_eq in lat_bands:
        for i in range(count):
            lon = (360.0 * i) / count
            globe_points.append((float(lat), lon, is_eq))

    # 12 meridians (every 30 deg), skipping equator (already covered) and extreme poles
    for m in range(12):
        lon = m * 30.0
        for lat in (-70, -50, -30, -10, 10, 30, 50, 70):
            globe_points.append((float(lat), lon, False))

    # Total dots = 140 + 96 = 236 + rim + focal = ~240-260! Let's add +-75 bands (8 each = 16 -> 252 dots)
    for lat in (-75.0, 75.0):
        for i in range(8):
            globe_points.append((lat, i * 45.0, False))

    # Shift initial phase so lon=79.09 (Nagpur) starts facing the front-right hemisphere
    # At lon_rel = +16 deg, Nagpur is prominently visible on frame 0
    base_lon_offset = -63.0

    animated_dots: List[str] = []
    for lat, lon, is_eq in globe_points:
        cxs, cys, ops, rs = [], [], [], []
        for f in range(n_frames + 1):
            cur_lon = lon + base_lon_offset + (360.0 * f / n_frames)
            px, py, z = project_3d(lat, cur_lon, cx, cy, r)
            cxs.append(f"{px:.1f}")
            cys.append(f"{py:.1f}")
            if z >= 0:
                op = 0.28 + 0.64 * (z ** 0.8)
                rad = (1.85 if is_eq else 1.50) + 0.35 * z
            else:
                op = 0.10 + 0.16 * (1.0 + z)
                rad = 0.85 + 0.20 * (1.0 + z)
            ops.append(f"{op:.2f}")
            rs.append(f"{rad:.2f}")

        animated_dots.append(
            f'    <circle cx="{cxs[0]}" cy="{cys[0]}" r="{rs[0]}" fill="#E6EDF3" opacity="{ops[0]}">\n'
            f'      <animate attributeName="cx" values="{";".join(cxs)}" keyTimes="{key_times}" dur="18s" repeatCount="indefinite" />\n'
            f'      <animate attributeName="cy" values="{";".join(cys)}" keyTimes="{key_times}" dur="18s" repeatCount="indefinite" />\n'
            f'      <animate attributeName="opacity" values="{";".join(ops)}" keyTimes="{key_times}" dur="18s" repeatCount="indefinite" />\n'
            f'      <animate attributeName="r" values="{";".join(rs)}" keyTimes="{key_times}" dur="18s" repeatCount="indefinite" />\n'
            f'    </circle>'
        )

    # Focal Nagpur marker (21.15° N, 79.09° E) tracking rotation
    ind_cxs, ind_cys, ind_ops, ring_ops = [], [], [], []
    for f in range(n_frames + 1):
        cur_lon = 79.09 + base_lon_offset + (360.0 * f / n_frames)
        px, py, z = project_3d(21.15, cur_lon, cx, cy, r)
        ind_cxs.append(f"{px:.1f}")
        ind_cys.append(f"{py:.1f}")
        if z >= -0.05:
            vis = max(0.0, min(1.0, (z + 0.05) / 0.35))
            ind_ops.append(f"{0.15 + 0.85 * vis:.2f}")
            ring_ops.append(f"{0.06 + 0.38 * vis:.2f}")
        else:
            ind_ops.append("0.14")
            ring_ops.append("0.04")

    return "\n".join(
        [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 520" width="1200" height="520" role="img" aria-label="Jhanavi Shukla — Backend &amp; AI/ML, Ramdeobaba University">',
            '  <rect x="0.5" y="0.5" width="1199" height="519" rx="12" ry="12" fill="#0D1117" stroke="#21262D" stroke-width="1" />',
            "",
            "  <!-- Top Metadata Bar -->",
            f'  <text x="56" y="58" font-family="{MONO_FONT}" font-size="12" letter-spacing="3" fill="#8B949E" xml:space="preserve">BACKEND &amp; AI/ML&#160;&#160;&#160;/&#160;&#160;&#160;RAMDEOBABA UNIVERSITY</text>',
            '  <circle cx="880" cy="54" r="4.5" fill="#F2542D" />',
            f'  <text x="1144" y="58" text-anchor="end" font-family="{MONO_FONT}" font-size="12" letter-spacing="3" fill="#8B949E">AWS STUDENT BUILDER GROUP</text>',
            '  <line x1="1" y1="88" x2="1199" y2="88" stroke="#21262D" stroke-width="1" />',
            "",
            "  <!-- Left Column: Vector Editorial Serif Outlines (Instrument Serif) -->",
            f'  <path d="{name1_d}" fill="#F0F6FC" />',
            f'  <path d="{name2_d}" fill="#F0F6FC" />',
            f'  <path d="{tagline_d}" fill="#8B949E" />',
            "",
            "  <!-- Right Column: True 3D Rotating Dotted Globe (23.5° Tilt, SMIL) -->",
            '  <g id="globe-rim">',
            *rim_dots,
            "  </g>",
            '  <g id="globe-dots">',
            *animated_dots,
            "  </g>",
            "",
            "  <!-- Focal Marker: Nagpur, India (21.15° N, 79.09° E) -->",
            f'  <circle cx="{ind_cxs[0]}" cy="{ind_cys[0]}" r="28" fill="none" stroke="#F2542D" stroke-width="1.2" opacity="{ring_ops[0]}">',
            f'    <animate attributeName="cx" values="{";".join(ind_cxs)}" keyTimes="{key_times}" dur="18s" repeatCount="indefinite" />',
            f'    <animate attributeName="cy" values="{";".join(ind_cys)}" keyTimes="{key_times}" dur="18s" repeatCount="indefinite" />',
            f'    <animate attributeName="opacity" values="{";".join(ring_ops)}" keyTimes="{key_times}" dur="18s" repeatCount="indefinite" />',
            '    <animate attributeName="r" values="18;30;18" dur="3.2s" repeatCount="indefinite" />',
            "  </circle>",
            f'  <circle cx="{ind_cxs[0]}" cy="{ind_cys[0]}" r="5.2" fill="#F2542D" opacity="{ind_ops[0]}">',
            f'    <animate attributeName="cx" values="{";".join(ind_cxs)}" keyTimes="{key_times}" dur="18s" repeatCount="indefinite" />',
            f'    <animate attributeName="cy" values="{";".join(ind_cys)}" keyTimes="{key_times}" dur="18s" repeatCount="indefinite" />',
            f'    <animate attributeName="opacity" values="{";".join(ind_ops)}" keyTimes="{key_times}" dur="18s" repeatCount="indefinite" />',
            "  </circle>",
            "",
            f'  <text x="930" y="482" text-anchor="middle" font-family="{MONO_FONT}" font-size="12" letter-spacing="3" fill="#8B949E" xml:space="preserve">21.15° N&#160;&#160;&#160;79.09° E&#160;&#160;&#160;INDIA</text>',
            "</svg>",
            "",
        ]
    )


def build_metrics_svg(reg: VectorTextRenderer) -> str:
    """Build assets/metrics.svg (1200x115) 4-column stat strip."""
    cols = [
        ("HACKATHON", "SIH Qualifier", "INTERNAL ROUND"),
        ("COMMUNITY", "AWS Builder", "STUDENT GROUP"),
        ("PRIMARY FOCUS", "Backend & AI", None),
        ("ACADEMIC YEAR", "2nd Year CSE", None),
    ]

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 115" width="1200" height="115" role="img" aria-label="Key profile metrics">',
        '  <rect x="0" y="0" width="1200" height="115" fill="#0D1117" />',
        '  <line x1="0" y1="0.5" x2="1200" y2="0.5" stroke="#21262D" stroke-width="1" />',
        '  <line x1="0" y1="114.5" x2="1200" y2="114.5" stroke="#21262D" stroke-width="1" />',
    ]

    col_width = 1200.0 / 4.0
    for idx, (label, value, sub) in enumerate(cols):
        if idx > 0:
            div_x = idx * col_width
            lines.append(
                f'  <line x1="{div_x:.0f}" y1="18" x2="{div_x:.0f}" y2="97" stroke="#21262D" stroke-width="1" />'
            )

        x_pos = 56.0 + idx * 288.0
        lines.append(
            f'  <text x="{x_pos:.0f}" y="35" font-family="{MONO_FONT}" font-size="11" letter-spacing="2.5" fill="#8B949E">{label}</text>'
        )
        val_d, _ = reg.text_to_path(value, x=x_pos, y=79, font_size=38, tracking=-0.2)
        lines.append(f'  <path d="{val_d}" fill="#F0F6FC" />')
        if sub:
            lines.append(
                f'  <text x="{x_pos:.0f}" y="100" font-family="{MONO_FONT}" font-size="10" letter-spacing="2" fill="#484F58">{sub}</text>'
            )

    lines.extend(["</svg>", ""])
    return "\n".join(lines)


def build_record_svg(reg: VectorTextRenderer, ita: VectorTextRenderer) -> str:
    """Build assets/record.svg (1200x540) [01] RECORD 5-row editorial timeline."""
    entries = [
        (
            "01",
            "AWS Student Builder Group",
            "Member",
            "AWS CLOUD COMMUNITY  •  2024 – PRESENT",
            "Student-led cloud workshops, architecture sessions, and developer initiatives.",
        ),
        (
            "02",
            "Smart India Hackathon (SIH)",
            "Internal Qualifier",
            "HACKATHON  •  2024",
            "Qualified through institutional evaluation round with a team prototype.",
        ),
        (
            "03",
            "Backend Engineering & APIs",
            "Learning FastAPI & Systems",
            "SYSTEMS  •  2024 – PRESENT",
            "Practicing REST APIs, database interactions, and server-side logic in Python &amp; Java.",
        ),
        (
            "04",
            "Web & Frontend Foundations",
            "React, HTML5, CSS3",
            "DEVELOPMENT  •  2023 – 2024",
            "Building responsive interfaces and structured client-side components.",
        ),
        (
            "05",
            "B.Tech, Computer Science & Engineering",
            "Ramdeobaba University, Nagpur",
            "EDUCATION  •  2023 – 2027",
            "Core CS coursework, Data Structures &amp; Algorithms, and modular programming in C/Java.",
        ),
    ]

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 540" width="1200" height="540" role="img" aria-label="Record timeline">',
        '  <rect x="0.5" y="0.5" width="1199" height="539" rx="12" ry="12" fill="#0D1117" stroke="#21262D" stroke-width="1" />',
        "",
        "  <!-- Section Header -->",
        f'  <text x="56" y="46" font-family="{MONO_FONT}" font-size="12" letter-spacing="3" fill="#F2542D">[01]</text>',
        f'  <text x="104" y="46" font-family="{MONO_FONT}" font-size="12" letter-spacing="3" fill="#8B949E">RECORD</text>',
        f'  <text x="1144" y="46" text-anchor="end" font-family="{MONO_FONT}" font-size="12" letter-spacing="3" fill="#8B949E">2023 — NOW</text>',
        '  <line x1="1" y1="70" x2="1199" y2="70" stroke="#21262D" stroke-width="1" />',
    ]

    row_start = 70.0
    row_height = 92.0  # 70 + 5*92 = 530 (10px bottom margin inside 540)

    for idx, (num, title_reg, title_ita, meta_right, desc) in enumerate(entries):
        top_y = row_start + idx * row_height
        if idx > 0:
            lines.append(
                f'  <line x1="56" y1="{top_y:.0f}" x2="1144" y2="{top_y:.0f}" stroke="#21262D" stroke-width="1" />'
            )

        title_y = top_y + 42.0
        desc_y = top_y + 68.0

        # Row index
        lines.append(
            f'  <text x="56" y="{title_y - 2:.0f}" font-family="{MONO_FONT}" font-size="12" letter-spacing="2" fill="#484F58">{num}</text>'
        )

        # Mixed Regular + Italic vector serif title
        reg_text = title_reg + "  "
        reg_d, reg_w = reg.text_to_path(reg_text, x=112, y=title_y, font_size=29, tracking=-0.1)
        ita_d, _ = ita.text_to_path(title_ita, x=112 + reg_w, y=title_y, font_size=29, tracking=-0.1)
        lines.append(f'  <path d="{reg_d}" fill="#F0F6FC" />')
        lines.append(f'  <path d="{ita_d}" fill="#8B949E" />')

        # Right-aligned category + date
        lines.append(
            f'  <text x="1144" y="{title_y - 3:.0f}" text-anchor="end" font-family="{MONO_FONT}" font-size="11" letter-spacing="2" fill="#8B949E">{meta_right}</text>'
        )

        # Muted description below title
        lines.append(
            f'  <text x="112" y="{desc_y:.0f}" font-family="{SANS_FONT}" font-size="13" fill="#8B949E">{desc}</text>'
        )

    lines.extend(["</svg>", ""])
    return "\n".join(lines)


def build_signal_svg() -> str:
    """Build assets/signal.svg (1200x230) [02] SIGNAL 52x7 dot-grid activity."""
    rng = random.Random(20261208)

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 230" width="1200" height="230" role="img" aria-label="Contribution signal grid">',
        '  <rect x="0.5" y="0.5" width="1199" height="229" rx="12" ry="12" fill="#0D1117" stroke="#21262D" stroke-width="1" />',
        "",
        "  <!-- Section Header -->",
        f'  <text x="56" y="44" font-family="{MONO_FONT}" font-size="12" letter-spacing="3" fill="#F2542D">[02]</text>',
        f'  <text x="104" y="44" font-family="{MONO_FONT}" font-size="12" letter-spacing="3" fill="#8B949E">SIGNAL</text>',
        f'  <text x="1144" y="44" text-anchor="end" font-family="{MONO_FONT}" font-size="12" letter-spacing="2.5" fill="#8B949E">CONSISTENT PRACTICE  •  12 MONTHS</text>',
        '  <line x1="1" y1="66" x2="1199" y2="66" stroke="#21262D" stroke-width="1" />',
        "",
        "  <!-- 52x7 Circular Dot Matrix -->",
    ]

    cols, rows = 52, 7
    x_start, x_end = 58.0, 1142.0
    y_start, y_end = 90.0, 174.0
    dx = (x_end - x_start) / (cols - 1)
    dy = (y_end - y_start) / (rows - 1)

    # Clustered momentum waves (SIH prep, portfolio builds, recent backend/AI sprints)
    hot_weeks = {9, 10, 18, 19, 20, 29, 30, 38, 39, 40, 46, 47, 48, 49, 50, 51}

    for c in range(cols):
        week_boost = 0.28 if c in hot_weeks else 0.0
        for r_idx in range(rows):
            px = x_start + c * dx
            py = y_start + r_idx * dy
            roll = rng.random() + week_boost
            if roll > 1.08:
                fill, op = "#F2542D", "0.95"
            elif roll > 0.88:
                fill, op = "#E6EDF3", "0.90"
            elif roll > 0.62:
                fill, op = "#484F58", "0.85"
            elif roll > 0.42:
                fill, op = "#484F58", "0.45"
            else:
                fill, op = "#161B22", "1"
            lines.append(
                f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="3.2" fill="{fill}" opacity="{op}" />'
            )

    months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    lines.append("")
    lines.append("  <!-- Month Labels -->")
    for idx, m in enumerate(months):
        mx = x_start + (idx * (cols - 1) / 11.4) * dx
        lines.append(
            f'  <text x="{mx:.1f}" y="206" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="2" fill="#8B949E">{m}</text>'
        )

    lines.extend(["</svg>", ""])
    return "\n".join(lines)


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
    }

    for fname, content in outputs.items():
        path = ASSETS_DIR / fname
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"Generated {path.relative_to(ROOT_DIR)} ({len(content):,} bytes)")


if __name__ == "__main__":
    main()

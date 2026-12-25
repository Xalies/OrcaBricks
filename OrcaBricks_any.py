# /// script
# requires-python = ">=3.12"
# dependencies = []
#
# [tool.orcaslicer.plugin]
# name = "OrcaBricks Prime Tower"
# description = "Turns prime towers into stackable bricks. Limit extra filament or favour smaller pieces, then preview after export. Get an HTML report if conversion is skipped or fails."
# author = "Sonny Gilbert"
# version = "0.8.3"
# ///

# Turn prime-tower purge into a stack of printable bricks.

import json
import math
import os
import re
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass, field, replace
from html import escape
from typing import NamedTuple

PLUGIN_VERSION = "0.8.3"

STUD_H = 1.7
STUD_TIP_RADIUS = 0.2
DECK_T = 1.0
Z_OFFSET_LAYER = 0.2  # Scale a negative tower Z offset down on first layers thinner than this.
SOCKET_D = 2.3  # Leave room for the studs and a little sag inside the socket.


DEFAULTS: dict = {
    "enabled": True,
    "allow_mixed_materials": False,
    "brick_sizes": "2x4,2x3,2x2,1x4,1x3,1x2,1x1",
    "prefer_smaller_bricks": False,
    "same_size_percent": 50,
    "allow_medium_bricks": True,
    "allow_plates": True,
    "allow_4x4_plates": False,
    "allow_round_4x4_plates": False,
    "allow_tiles": True,
    "allow_slopes": True,
    "allow_corner_slopes": True,
    "allow_round": True,
    "alternate_levels": True,
    "finish_top_block": True,
    "extra_filament_percent": None,
    "line_width": 0.45,
    "brick_speed": 40.0,
    "first_layer_speed": 20.0,
    "bridge_speed": 0.0,
    "travel_speed": 150.0,
    "max_purge_speed": 150.0,
    "brick_gap": 1.0,
    "breakaway_gap": 0.4,
    "underside_gap": 0.25,
    "capped_stud_lift": 0.05,
    "spacer_stud_relief": 0.15,
    "spacer_density": 0.25,
    "spacer_interface_density": 0.5,
    "brick_density": 0.4,
    "scaffold_density": 0.15,
    "scaffold_side_clearance": 0.25,
    "scaffold_brick_extra_g": 0.75,
    "stud_clearance": 0.06,
    "stud_diameter": 4.98,
    "stud_height": STUD_H,
    "stud_tip_radius": STUD_TIP_RADIUS,
    "socket_depth": SOCKET_D,
    "socket_entry_layers": 2,
    "socket_mouth_relief": 0.0,
    "deck_thickness": DECK_T,
    "spacer_clearance": 0.6,
    "brim_loops": 3,
    "max_hidden_flow": 1.5,
    "footprint_grow": 0.0,
    "tower_z_offset": -0.05,
    "z_lift": 0.6,
}

TUNING_LIMITS = {
    "extra_filament_percent": (0, 100),
    "same_size_percent": (20, 100),
    "brick_gap": (0.0, math.inf),
    "underside_gap": (0.0, math.inf),
    "spacer_clearance": (0.0, math.inf),
    "travel_speed": (1.0, math.inf),
    "max_purge_speed": (1.0, math.inf),
    "z_lift": (0.01, math.inf),
    "socket_depth": (0.1, 3.0),
    "deck_thickness": (0.1, 3.0),
    "stud_height": (0.2, 3.0),
    "stud_tip_radius": (0.0, 1.0),
    "socket_entry_layers": (0, math.inf),
    "spacer_density": (0.05, 1.0),
    "spacer_interface_density": (0.05, 1.0),
    "brick_density": (0.1, 1.0),
    "scaffold_density": (0.05, 1.0),
    "scaffold_side_clearance": (0.0, 1.0),
    "scaffold_brick_extra_g": (0.0, math.inf),
    "socket_mouth_relief": (0.0, math.inf),
    "spacer_stud_relief": (0.0, math.inf),
    "capped_stud_lift": (0.0, math.inf),
    "bridge_speed": (0.0, math.inf),
}
PITCH = 8.0
BRICK_H = 9.6
MEDIUM_BRICK_H = 6.4
PLATE_H = 3.2
EDGE = 0.1
ROUND_4X4_RADIUS = 2 * PITCH - EDGE - 0.1
# Put extra purge into hidden lines so the fit surfaces keep their shape.
# Pieces can cross a gap this wide, or stick out this far, without support underneath.
BRIDGE_GAP = 1.5
SMALL_OVERHANG = 0.5
# Let the corner supports around a round overlap the scaffold beside them, so they print as one part.
TAB_OVERLAP = 0.7
INTERNAL_KINDS = {"fill", "socket", "socket_entry_fill", "spacer", "scaffold"}
LINK_MAX = 2.5
PRIME_KINDS = {"fill", "socket", "scaffold", "spacer", "deck", "wall", "stud"}
PRIME_RUN = 4.5  # Leave a straight run for the short line the slicer prints before it rubs the nozzle.
PRIME_SPACING = 3.0
PRIME_MEMORY = 2.0
NO_LINK = {"stud", "hole", "socket_bridge"}


def scaffold_paths(cells, z, t, d, w, along_y):
    paths = []
    for ci, b in enumerate(cells):
        x0, y0, x1, y1 = b.outer
        x0, y0, x1, y1 = x0 + 0.3, y0 + 0.3, x1 - 0.3, y1 - 0.3
        span = min(x1 - x0, y1 - y0)
        if span < 2 * w + 0.3:
            # A narrow support only needs one line down its middle.
            bw = min(w, span)
            if bw < 0.65 * w - 1e-6:
                continue
            if x1 - x0 > y1 - y0:
                cy = (y0 + y1) / 2
                pts = [(x0, cy), (x1, cy)]
            else:
                cx = (x0 + x1) / 2
                pts = [(cx, y0), (cx, y1)]
            paths.append(Path(pts, z, bw, t, "scaffold", 1000 + ci))
            continue
        pp = clipped_lines(x0 + w, y0 + w, x1 - w, y1 - w, w / max(d, 0.05), along_y, [], z, t,
                           "scaffold", bead_w=w)
        pp.append(Path(rect_loop(x0 + w / 2, y0 + w / 2, x1 - w / 2, y1 - w / 2), z, w, t, "scaffold"))
        for q in pp:
            q.grp = 1000 + ci
        paths += pp
    return paths


def setting_enabled(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def load_settings(raw: dict | None) -> dict:
    raw = raw or {}
    s = dict(DEFAULTS)
    for k, v in raw.items():
        if k not in DEFAULTS:
            continue
        d = DEFAULTS[k]
        try:
            if k == "extra_filament_percent":
                percent = float(v)
                if isinstance(v, bool) or not percent.is_integer():
                    continue
                value = int(percent)
            elif isinstance(d, bool):
                value = setting_enabled(v)
            elif isinstance(d, int):
                value = int(v)
            elif isinstance(d, float):
                value = float(v)
                if not math.isfinite(value):
                    continue
            else:
                value = str(v)
            if k in TUNING_LIMITS:
                low, high = TUNING_LIMITS[k]
                if not low <= value <= high:
                    continue
            s[k] = value
        except (TypeError, ValueError, OverflowError):
            pass
    if "finish_top_block" not in raw and ("finish_last_brick" in raw or "extra_finish_visits" in raw):
        old_finish = setting_enabled(raw.get("finish_last_brick", True))
        s["finish_top_block"] = old_finish and setting_enabled(raw.get("extra_finish_visits", False))
        if not old_finish:
            s["_stop_at_last_purge"] = True
    if "underside_gap" not in raw:
        # Older settings used one gap on both sides, so keep a smaller one they chose.
        s["underside_gap"] = max(0.0, min(s["underside_gap"], s["breakaway_gap"]))
    return s


def parse_sizes(text: str) -> list[tuple[int, int]]:
    out = []
    for part in re.split(r"[,\s;]+", text or ""):
        m = re.fullmatch(r"(\d+)\s*[xX*]\s*(\d+)", part.strip())
        if m:
            a, b = sorted((int(m.group(1)), int(m.group(2))))
            if (a, b) in ((1, 6), (2, 6)):
                continue
            if 1 <= a <= 8 and 1 <= b <= 16 and (a, b) not in out:
                out.append((a, b))
    out.sort(key=lambda ab: -ab[0] * ab[1])
    return out or [(2, 4)]


class Skip(Exception):
    def __init__(self, reason, *, title="Brick tower skipped", next_step="", details="", needs_room=False):
        super().__init__(reason)
        self.title = title
        self.needs_room = needs_room
        self.next_step = next_step
        self.details = details


CMD_RE = re.compile(r"^\s*([GMT])(\d+)(?:\.(\d+))?", re.I)
WORD_RE = re.compile(r"([A-Za-z])\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")
LAYER_TAG_RE = re.compile(r"^;\s*(LAYER_CHANGE|CHANGE_LAYER)\s*$")
Z_TAG_RE = re.compile(r"^;\s*(?:Z|Z_HEIGHT)\s*:\s*([-+]?[\d.]+)")
H_TAG_RE = re.compile(r"^;\s*(?:HEIGHT|LAYER_HEIGHT)\s*:\s*([-+]?[\d.]+)")
FEATURE_RE = re.compile(r"^;\s*(TYPE|FEATURE)\s*:\s*(.+?)\s*$")
WT_START_RE = re.compile(r"^;\s*WIPE_TOWER_START\b")
WT_END_RE = re.compile(r"^;\s*WIPE_TOWER_END\b")
WT_BRIM_START_RE = re.compile(r"^;\s*WIPE_TOWER_BRIM_START\b")
WT_BRIM_END_RE = re.compile(r"^;\s*WIPE_TOWER_BRIM_END\b")
CUSTOM_START_RE = re.compile(r"^\s*M620\s+S", re.I)
CUSTOM_END_RE = re.compile(r"^\s*M621\s+S", re.I)
CP_START_RE = re.compile(r"^;\s*CP TOOLCHANGE START")
CP_END_RE = re.compile(r"^;\s*CP TOOLCHANGE END")
CONFIG_START_RE = re.compile(r"^;\s*CONFIG_BLOCK_START")
CONFIG_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$")
TOWER_FEATURES = {"prime tower", "wipe tower"}
# Furthest the tower may grow by itself on each side, and the space it keeps from the model (mm).
MAX_AUTO_GROW = 1.0
AUTO_GROW_STEP = 0.05
AUTO_GROW_CLEARANCE = 1.0
# The brick's fit never changes. Its inner fill and layer heights follow the purge.
MIN_LAYER_SCALE = 0.7
MAX_LAYER_SCALE = 1.15
SOCKET_FLOW_TARGET = 1.25
MARK = "; BRICKTOWER"


@dataclass
class Cmd:
    letter: str = ""
    num: int = -1
    words: dict = field(default_factory=dict)

    @property
    def is_move(self):
        return self.letter == "G" and self.num in (0, 1, 2, 3)


_WORD_LETTERS = set("XYZEFIJRSPKL")


def parse_cmd(line: str) -> Cmd | None:
    code = line.split(";", 1)[0]
    if not code:
        return None
    c0 = code[0]
    if c0 in "Gg":
        toks = code.split()
        head = toks[0][1:] if toks else ""
        if head.isdigit():
            words = {}
            try:
                for tok in toks[1:]:
                    L = tok[0].upper()
                    if L in _WORD_LETTERS:
                        words[L] = float(tok[1:])
                    else:
                        raise ValueError
                return Cmd("G", int(head), words)
            except (ValueError, IndexError):
                pass
    elif c0 not in "MmTt \t":
        return None
    m = CMD_RE.match(code)
    if not m:
        return None
    letter = m.group(1).upper()
    num = int(m.group(2))
    rest = code[m.end():]
    words = {}
    if letter != "T":
        for k, v in WORD_RE.findall(rest):
            try:
                words[k.upper()] = float(v)
            except ValueError:
                pass
    return Cmd(letter, num, words)


def arc_length(sx, sy, ex, ey, w, clockwise):
    if "I" in w or "J" in w:
        cx, cy = sx + w.get("I", 0.0), sy + w.get("J", 0.0)
        r = math.hypot(sx - cx, sy - cy)
        a0 = math.atan2(sy - cy, sx - cx)
        a1 = math.atan2(ey - cy, ex - cx)
        sweep = a0 - a1 if clockwise else a1 - a0
        while sweep <= 1e-9:
            sweep += 2 * math.pi
        return r * sweep
    return math.hypot(ex - sx, ey - sy)


class Tracker:

    def __init__(self, per_tool=False):
        self.x = self.y = self.z = 0.0
        self.e = 0.0
        self.f = 3000.0
        self.abs_xyz = True
        self.abs_e = True
        self.tool = 0
        self.per_tool = per_tool
        self._ret = {}
        self.fw_retracted = False

    @property
    def retract(self):
        return self._ret.get(self.tool if self.per_tool else 0, 0.0)

    @retract.setter
    def retract(self, v):
        self._ret[self.tool if self.per_tool else 0] = v

    def feed(self, cmd: Cmd | None):
        if cmd is None:
            return None
        L, n, w = cmd.letter, cmd.num, cmd.words
        if L == "T":
            self.tool = n
            return None
        if L == "M":
            if n == 82:
                self.abs_e = True
            elif n == 83:
                self.abs_e = False
            return None
        if L != "G":
            return None
        if n == 90:
            self.abs_xyz = True
        elif n == 91:
            self.abs_xyz = False
        elif n == 92:
            if "E" in w:
                self.e = w["E"]
            for a in ("X", "Y", "Z"):
                if a in w:
                    setattr(self, a.lower(), w[a])
        elif n == 10:
            self.fw_retracted = True
        elif n == 11:
            self.fw_retracted = False
        elif n in (0, 1, 2, 3):
            sx, sy, sz = self.x, self.y, self.z
            if self.abs_xyz:
                ex, ey, ez = w.get("X", sx), w.get("Y", sy), w.get("Z", sz)
            else:
                ex, ey, ez = sx + w.get("X", 0.0), sy + w.get("Y", 0.0), sz + w.get("Z", 0.0)
            de = 0.0
            if "E" in w:
                de = (w["E"] - self.e) if self.abs_e else w["E"]
                self.e = w["E"] if self.abs_e else self.e + w["E"]
            if "F" in w:
                self.f = w["F"]
            has_xy = "X" in w or "Y" in w
            if n in (2, 3):
                length = arc_length(sx, sy, ex, ey, w, n == 2)
            else:
                length = math.hypot(ex - sx, ey - sy)
            self.x, self.y, self.z = ex, ey, ez
            # Count the filament that undoes a retraction separately from what gets printed.
            eff = refill = 0.0
            if de < 0:
                self.retract += de
            elif de > 0:
                refill = min(de, -self.retract)
                self.retract += refill
                eff = de - refill
            return {"sx": sx, "sy": sy, "sz": sz, "ex": ex, "ey": ey, "ez": ez, "de": de,
                    "eff": eff, "refill": refill,
                    "f": self.f, "len": length, "has_xy": has_xy, "has_z": "Z" in w,
                    "has_e": "E" in w, "arc": n in (2, 3)}
        return None


@dataclass
class Brick:
    x: float
    y: float
    nx: int
    ny: int
    shape: str = "rect"
    axis: str = "y"
    framed: bool = False  # Scaffold fills the corners around this round, so a square piece can sit above it.

    @property
    def outer(self):
        return (self.x + EDGE, self.y + EDGE, self.x + PITCH * self.nx - EDGE, self.y + PITCH * self.ny - EDGE)

    def studs(self):
        large_round = self.shape == "round" and self.nx == self.ny == 4
        return [(self.x + PITCH * (i + 0.5), self.y + PITCH * (j + 0.5))
                for i in range(self.nx) for j in range(self.ny)
                if not (large_round and i in (0, 3) and j in (0, 3))]

    def top_studs(self):
        # A slope only has studs on the raised row.
        if self.shape == "slope":
            if self.axis == "y":
                return [(sx, sy) for (sx, sy) in self.studs() if sy > self.y + PITCH]
            return [(sx, sy) for (sx, sy) in self.studs() if sx > self.x + PITCH]
        if self.shape == "corner":
            # One stud, diagonally across from the low corner.
            low_x, low_y = self.axis
            return [(sx, sy) for (sx, sy) in self.studs()
                    if (sx > self.x + PITCH) == (low_x == "w") and (sy > self.y + PITCH) == (low_y == "s")]
        return self.studs()


def theme_pieces(cells, theme):
    if theme == "round_4x4":
        return [replace(b, shape="round") for b in cells]
    if theme == "corner":
        # Each 2x2 slopes away from the middle of the level. The axis names its low corner.
        mid_x, mid_y = (sum(b.x for b in cells) / len(cells), sum(b.y for b in cells) / len(cells))
        return [replace(b, shape="corner", axis=("w" if b.x < mid_x else "e") + ("s" if b.y < mid_y else "n"))
                for b in cells]
    out = []
    for b in cells:
        if b.framed:
            out.append(b)
        elif theme == "round":
            used = set()
            for i in range(0, b.nx - 1, 2):
                for j in range(0, b.ny - 1, 2):
                    out.append(Brick(b.x + PITCH * i, b.y + PITCH * j, 2, 2, "round"))
                    used |= {(i, j), (i + 1, j), (i, j + 1), (i + 1, j + 1)}
            for i in range(b.nx):
                for j in range(b.ny):
                    if (i, j) not in used:
                        out.append(Brick(b.x + PITCH * i, b.y + PITCH * j, 1, 1, "round"))
        elif theme == "slope" and b.ny == 2:
            out.append(Brick(b.x, b.y, b.nx, 2, "slope", "y"))
        elif theme == "slope" and b.nx == 2:
            out.append(Brick(b.x, b.y, 2, b.ny, "slope", "x"))
        else:
            out.append(Brick(b.x, b.y, b.nx, b.ny))
    return out


@dataclass
class Path:
    pts: list
    z: float
    w: float
    t: float
    kind: str
    grp: int = 0
    front_edge: int | None = None  # The first sloped side of a closed outline.
    front_sides: int = 1
    surface: str | None = None
    after_purge: bool = False


def order_paths(paths, *, stud_rims_last=False):
    out = []
    finishes = []
    z = None
    i = 0
    while i < len(paths):
        if paths[i].z != z:
            out += finishes
            finishes = []
            z = paths[i].z
        j = i
        while j < len(paths) and paths[j].grp == paths[i].grp and paths[j].z == z:
            j += 1
        run = paths[i:j]
        i = j
        holes, bridges, outer, lines_, other = [], [], [], [], []
        for q in run:
            if q.after_purge:
                finishes.append(q)
            elif q.kind == "hole":
                holes.append(q)
            elif q.kind in ("socket_entry", "socket_entry_fill", "socket_bridge"):
                bridges.append(q)
            elif q.kind in ("wall", "deck_edge", "brim") or (stud_rims_last and q.surface == "stud"):
                outer.append(q)
            elif len(q.pts) == 2:
                lines_.append(q)
            elif q.kind not in NO_LINK and len(q.pts) > 3 and q.pts[0] == q.pts[-1]:
                lines_.append(q)
            else:
                other.append(q)
        # Start with a long purge line, then take the shortest hops between paths.
        if len(lines_) > 2 and any(len(q.pts) == 2 for q in lines_):
            first = max((q for q in lines_ if len(q.pts) == 2),
                        key=lambda q: math.hypot(q.pts[1][0] - q.pts[0][0], q.pts[1][1] - q.pts[0][1]))
            rest = [q for q in lines_ if q is not first]
            chain = [first]
            cx, cy = first.pts[1]
            while rest:
                bi, bd, at = 0, 1e18, 0
                for k, q in enumerate(rest):
                    pts = q.pts
                    cand = (0, 1) if len(pts) == 2 else range(len(pts) - 1)
                    for v in cand:
                        ax, ay = pts[v]
                        d = (ax - cx) * (ax - cx) + (ay - cy) * (ay - cy)
                        if d < bd:
                            bi, bd, at = k, d, v
                q = rest.pop(bi)
                if at:
                    if len(q.pts) == 2:
                        q = replace(q, pts=[q.pts[1], q.pts[0]])
                    else:
                        ring = q.pts[:-1]
                        ring = ring[at:] + ring[:at]
                        q = replace(q, pts=ring + [ring[0]])
                chain.append(q)
                cx, cy = q.pts[-1]
            lines_ = chain
        if holes or bridges:
            # Print the walls and grid first so the hole rings have lines to land against.
            out += outer + bridges + lines_ + other + holes
        else:
            out += lines_ + other + outer
    # Finish these contours together without going back down under a spacer.
    return out + finishes


def circle_segments(r):
    return max(12, int(math.tau * r / 0.35))


def circle(cx, cy, r, start_angle=0.0):
    n = circle_segments(r)
    return [(cx + r * math.cos(start_angle + 2 * math.pi * k / n),
             cy + r * math.sin(start_angle + 2 * math.pi * k / n)) for k in range(n + 1)]


def rect_loop(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def ring_paths(cx, cy, r_in, r_out, w, z, t, kind):
    paths = []
    width = r_out - r_in
    if width <= 0:
        return paths
    if r_in <= 1e-6:
        n = max(1, int(round(r_out / w)))
        lw = r_out / n
        for k in range(n):
            r = r_out - lw * (k + 0.5)
            if r < lw * 0.6:
                d = max(r, 0.15)
                paths.append(Path([(cx - d, cy), (cx + d, cy)], z, lw, t, kind))
            else:
                paths.append(Path(circle(cx, cy, r, k * 0.7), z, lw, t, kind))
        paths.reverse()
    else:
        n = max(1, int(round(width / w)))
        lw = width / n
        for k in range(n):
            r = r_in + lw * (k + 0.5)
            paths.append(Path(circle(cx, cy, r, k * 0.7), z, lw, t, kind))
    if kind == "hole":
        paths[0].surface = "socket"
    elif kind == "stud":
        paths[-1].surface = "stud"
    elif kind in ("wall", "deck_edge"):
        paths[-1].surface = "wall"
    return paths


def zigzag(x0, y0, x1, y1, w, along_y, z, t, kind):
    if x1 - x0 < w * 0.5 or y1 - y0 < w * 0.5:
        return []
    pts = []
    if along_y:
        n = max(1, int(round((x1 - x0) / w)))
        sp = (x1 - x0) / n
        for k in range(n):
            x = x0 + sp * (k + 0.5)
            ya, yb = (y0, y1) if k % 2 == 0 else (y1, y0)
            pts += [(x, ya), (x, yb)]
    else:
        n = max(1, int(round((y1 - y0) / w)))
        sp = (y1 - y0) / n
        for k in range(n):
            y = y0 + sp * (k + 0.5)
            xa, xb = (x0, x1) if k % 2 == 0 else (x1, x0)
            pts += [(xa, y), (xb, y)]
    return [Path(pts, z, sp, t, kind)]


def clipped_lines(x0, y0, x1, y1, w, along_y, holes, z, t, kind, bead_w=None, gaps=()):
    # Trim straight fill lines around the circular openings.
    paths = []
    if x1 - x0 < 0.3 or y1 - y0 < 0.3:
        return paths
    low, high, start, end = (x0, x1, y0, y1) if along_y else (y0, y1, x0, x1)
    count = max(1, int(round((high - low) / w)))
    spacing = (high - low) / count
    bw = bead_w or spacing
    positions = [low + spacing * (k + 0.5) for k in range(count)]
    for k, pos in enumerate(positions):
        cuts = list(gaps)
        for cx, cy, r in holes:
            cross, center = (cx, cy) if along_y else (cy, cx)
            delta = abs(pos - cross)
            if delta < r:
                half = math.sqrt(r * r - delta * delta)
                cuts.append((center - half, center + half))
        segments = _subtract(start, end, cuts)
        if k % 2:
            segments = [(b, a) for a, b in reversed(segments)]
        for a, b in segments:
            if abs(b - a) >= bw * 0.8:
                points = [(pos, a), (pos, b)] if along_y else [(a, pos), (b, pos)]
                paths.append(Path(points, z, bw, t, kind))
    return paths


def _subtract(a, b, cuts):
    segs = [(a, b)]
    for (c0, c1) in sorted(cuts):
        nxt = []
        for (s0, s1) in segs:
            if c1 <= s0 or c0 >= s1:
                nxt.append((s0, s1))
                continue
            if c0 > s0:
                nxt.append((s0, c0))
            if c1 < s1:
                nxt.append((c1, s1))
        segs = nxt
    return segs


def spacer_cross_ties(x0, y0, x1, y1, holes, w, along_y, z, t):
    # Bridge from wall to wall between stud rows so short runs have an anchor.
    if x1 - x0 < 0.3 or y1 - y0 < 0.3:
        return [], []
    lo, hi, start, end = (x0, x1, y0, y1) if along_y else (y0, y1, x0, x1)
    stud_axes = ((x, y, r) if along_y else (y, x, r) for x, y, r in holes)
    cuts = [(center - radius, center + radius) for cross, center, radius in stud_axes
            if cross + radius > lo and cross - radius < hi]
    positions = [(a + b) / 2 for a, b in _subtract(start, end, cuts)
                 if a > start + 1e-6 and b < end - 1e-6]
    ties = [Path([(lo, pos), (hi, pos)] if along_y else [(pos, lo), (pos, hi)],
                 z, w, t, "spacer") for pos in positions]
    # Let the ends touch the ties without printing over their centerlines.
    end_gap = w * 0.9
    return ties, [(pos - end_gap, pos + end_gap) for pos in positions]


def socket_entry_paths(x0, y0, x1, y1, studs, r, w, z, t):
    # Run the long strips between the holes across the short side of the brick.
    transpose = x1 - x0 < y1 - y0
    if transpose:
        x0, y0, x1, y1 = y0, x0, y1, x1
        studs = [(y, x) for x, y in studs]

    x_strips = _subtract(x0 - w / 2, x1 + w / 2, {(x - r, x + r) for x, _ in studs})
    y_strips = _subtract(y0 - w / 2, y1 + w / 2, {(y - r, y + r) for _, y in studs})
    paths = []

    def add_strip(xlo, ylo, xhi, yhi, along_y):
        for path in zigzag(xlo, ylo, xhi, yhi, w, along_y, z, t, "socket_entry"):
            if len(path.pts) <= 4:
                paths.append(path)
                continue
            # The middle of a strip can take more purge. Keep its edges at regular flow.
            paths.extend((Path(path.pts[:2], z, path.w, t, "socket_entry"),
                          Path(path.pts[1:-1], z, path.w, t, "socket_entry_fill"),
                          Path(path.pts[-2:], z, path.w, t, "socket_entry")))

    for a, b in x_strips:
        add_strip(a, y0, b, y1, True)
    # Fill the gaps between those strips with short runs that land on them.
    overlap = w * 0.15
    for a, b in _subtract(x0, x1, x_strips):
        for ylo, yhi in y_strips:
            add_strip(max(x0, a - overlap), ylo, min(x1, b + overlap), yhi, False)

    # Short spans cut off the square corners and support the round rim higher up.
    edge = r + w / 2
    corner = edge * (math.sqrt(2) - 1)
    for x, y in studs:
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            ends = [(x + sx * edge, y + sy * corner), (x + sx * corner, y + sy * edge)]
            paths.append(Path(ends, z, w, t, "socket_entry"))
    if transpose:
        for path in paths:
            path.pts = [(y, x) for x, y in path.pts]
    return paths


def size_counts(pieces):
    return Counter((min(nx, ny), max(nx, ny)) for nx, ny in pieces)


def size_repeats(counts):
    """Share of same-size pairs: 1 when every piece matches, lower for a better mix."""
    total = sum(counts.values())
    return round(sum(n * n for n in counts.values()) / (total * total), 4) if total else 1.0


def same_size_excess(counts, percent):
    """Count the pieces past the limit for one size. A pair is always fine."""
    allowed = max(2, int(sum(counts.values()) * percent / 100 + 1e-9))
    return sum(max(0, n - allowed) for n in counts.values())


def mix_bricks(w: float, h: float, sizes, gap: float, *, long_axis=None, fewest=False):
    """Return layouts that cover the most studs, with the best mix of sizes (or the fewest pieces) first."""
    sizes = sorted(sizes, key=lambda size: size[0] * size[1])
    # Compare fewer layouts on big towers, where every extra one costs more time.
    keep = int(min(12, max(3, 300 * PITCH * PITCH / (w * h))))
    memo = {}

    def rank(items):
        counts = size_counts((p, q) for (_, _, p, q) in items)
        studs, most = sum(p * q for (_, _, p, q) in items), max(counts.values(), default=0)
        return (-studs, len(items), most) if fewest else (-studs, -len(counts), most, -len(items))

    def solve(W, H):
        key = (round(W, 2), round(H, 2))
        if key in memo:
            return memo[key]
        found = {}

        def add(items):
            mix = tuple(sorted(size_counts((p, q) for (_, _, p, q) in items).items()))
            found.setdefault(mix, items)

        for (a, b) in sizes:
            for (nx, ny) in sorted({(b, a), (a, b)}):
                if (long_axis == "x" and nx < ny) or (long_axis == "y" and ny < nx):
                    continue
                cw, ch = PITCH * nx + gap, PITCH * ny + gap
                cx, cy = int((W + gap + 1e-9) // cw), int((H + gap + 1e-9) // ch)
                if cx < 1 or cy < 1:
                    continue
                # A full block keeps the best coverage. Small ones leave room for other sizes.
                for i, j in sorted({(cx, cy), (1, 1), (min(2, cx), 1), (1, min(2, cy))}):
                    block = [(m * cw, n * ch, nx, ny) for m in range(i) for n in range(j)]
                    used_w, used_h = i * cw, j * ch
                    for right_h, top_w in ((used_h - gap, W), (H, used_w - gap)):
                        rights = solve(W - used_w, right_h) if W - used_w > PITCH - 1e-6 else [[]]
                        tops = solve(top_w, H - used_h) if H - used_h > PITCH - 1e-6 else [[]]
                        for right in rights:
                            for top in tops:
                                add(block + [(x + used_w, y, p, q) for (x, y, p, q) in right]
                                    + [(x, y + used_h, p, q) for (x, y, p, q) in top])
        memo[key] = sorted(found.values(), key=rank)[:keep] or [[]]
        return memo[key]

    layouts = solve(w, h)
    studs = rank(layouts[0])[0]
    return [items for items in layouts if rank(items)[0] == studs]


def pack_bricks(w: float, h: float, sizes, gap: float, *, prefer_smaller=False, long_axis=None):
    if prefer_smaller:
        return mix_bricks(w, h, sizes, gap, long_axis=long_axis)[0]
    memo = {}

    def solve(W, H):
        key = (round(W, 2), round(H, 2))
        if key in memo:
            return memo[key]
        best = (0, 0, [])
        for (a, b) in sizes:
            for (nx, ny) in ((b, a), (a, b)):
                if (long_axis == "x" and nx < ny) or (long_axis == "y" and ny < nx):
                    continue
                cw, ch = PITCH * nx, PITCH * ny
                cx = int((W + gap + 1e-9) // (cw + gap))
                cy = int((H + gap + 1e-9) // (ch + gap))
                if cx < 1 or cy < 1:
                    continue
                cells = [(i * (cw + gap), j * (ch + gap), nx, ny) for i in range(cx) for j in range(cy)]
                used_w = cx * (cw + gap)
                used_h = cy * (ch + gap)
                right = solve(W - used_w, used_h - gap) if W - used_w > PITCH else (0, 0, [])
                top = solve(W, H - used_h) if H - used_h > PITCH else (0, 0, [])
                items = cells + [(x + used_w, y, p, q) for (x, y, p, q) in right[2]] \
                              + [(x, y + used_h, p, q) for (x, y, p, q) in top[2]]
                studs = sum(p * q for (_, _, p, q) in items)
                score = (studs, -len(items))
                if score > (best[0], best[1]):
                    best = (*score, items)
        memo[key] = best
        return best

    return solve(w, h)[2]


@dataclass
class LayerSpec:
    idx: int
    z: float  # Nozzle height for the brick paths.
    t: float  # Thickness of the printed layer.
    region: str
    deck_n: int
    first: bool
    elem_first: bool
    spacer: bool
    spacer_z: float
    elem: int
    kind: str
    v: float = 0.0  # Halfway through this layer, measured from the brick base.
    spacer_first: bool = False
    spacer_top: bool = False
    spacer_last: bool = False
    spacer_stud_clearance: float | None = None
    spacer_cap: bool = False
    stud_tip_inset: float = 0.0
    socket_roof: bool = False
    socket_entry: int = 0
    fill_density: float = 1.0


def lightest_body(spec, st):
    # Keep the layers that bridge the sockets solid.
    if spec.region == "cavity" and not spec.socket_roof and spec.v >= st["socket_depth"] + 2 * spec.t:
        return st["brick_density"]
    return 1.0


def spacer_clearance_limits(st, capped):
    # Leave room around the stud and space for the grid between studs.
    available = PITCH / 2 - EDGE - st["stud_diameter"] / 2 - st["line_width"]
    relief = st["spacer_stud_relief"]
    outer = min(st["spacer_clearance"] + relief, available)
    inner = max(st["stud_clearance"], 0.20 if capped else 0.10) + relief
    return min(outer, inner), outer


def spacer_hole_radius(spec, st):
    clearance = spec.spacer_stud_clearance
    if clearance is None and spec.spacer_last and spec.spacer_z - spec.t >= spec.z - 1e-6:
        clearance, _ = spacer_clearance_limits(st, spec.spacer_cap)
    if clearance is None or clearance <= 0:
        clearance = st["spacer_clearance"] + st["spacer_stud_relief"]
    return st["stud_diameter"] / 2 + clearance + st["line_width"] / 2


def plan_layers(layers, last_tower, max_layer, settings, gap, under_gap, fit_height, layer_cost=None, planning_limit=None, *,
                plates_between_levels=True, require_top_plate=False):
    # Fit each brick's body, top and studs to the available slicer layers.
    allow_plates = settings["allow_plates"]
    socket_depth = settings["socket_depth"]
    stud_height = settings["stud_height"]
    tip_radius = min(settings["stud_tip_radius"], stud_height, settings["stud_diameter"] / 2)
    notes = []
    specs = {}
    elements = []
    # Consider the intended top shape, then stop it at the last stock visit.
    planning_limit = max_layer if planning_limit is None else planning_limit

    def simulate(start_idx, base, H, stud_h=stud_height):
        out = []
        i = start_idx
        top = base
        deck_n = 0
        n_in_elem = 0
        # The deck must clear the socket even on a thin plate.
        deck_start = max(H - settings["deck_thickness"], socket_depth)
        while i <= planning_limit:
            Z, t = layers[i]
            if i > 0 and max(top, base) + t / 2 - base < socket_depth:
                # A thicker layer makes up for the space the sockets take from a large purge.
                t = max(t, fit_height(i, True, t))
            if i == 0:
                z = Z
            elif n_in_elem == 0:
                z = base + t
            else:
                z = top + t
                v_next_mid = (top + z) / 2 - base
                if z > Z + 1e-6 and n_in_elem >= 2 and v_next_mid < deck_start - t:
                    # Thin the layers with room to spare to catch up after a breakaway gap.
                    t = layers[i][1]
                    height = fit_height(i, False, t)
                    if top + height / 2 - base < socket_depth:
                        height = fit_height(i, True, t)
                    z = max(Z, top + height)
            mid = (max(top, base) + z) / 2 - base
            if mid >= H + stud_h:
                return i, out
            if i >= settings.get("_post_first", math.inf) and z > settings["_post_max_z"] + 1e-6:
                # The gaps can hold the tower above the model, so check its real height.
                break
            if mid < deck_start:
                region = "cavity"
            elif mid < H:
                region = "deck"
            else:
                region = "studs"
            spec = LayerSpec(i, z, z - max(top, base) if n_in_elem else (z if i == 0 else t),
                             region, deck_n, i == 0, n_in_elem == 0, False, 0.0, -1, "", mid)
            if start_idx > 0 and out and out[-1].v < socket_depth <= mid:
                spec.socket_roof = True
            if start_idx > 0 and mid < socket_depth and n_in_elem < settings["socket_entry_layers"]:
                spec.socket_entry = n_in_elem + 1
            if region == "studs":
                # Round just the tips so the studs start into the sockets more easily.
                rise = max(0.0, min(tip_radius, mid - (H + stud_h - tip_radius)))
                spec.stud_tip_inset = tip_radius - math.sqrt(tip_radius ** 2 - rise ** 2)
            out.append(spec)
            if region == "deck":
                deck_n += 1
            top = z
            n_in_elem += 1
            i += 1
        if out and top - base >= H + stud_h - 0.05:
            return planning_limit + 1, out
        return None, out

    def legacy_choice(i, base):
        brick_end, brick_specs = simulate(i, base, BRICK_H)
        plate_end, plate_specs = simulate(i, base, PLATE_H) if allow_plates else (None, None)
        kind, end, sp = "brick", brick_end, brick_specs
        if allow_plates and plate_specs:
            if (plate_end is not None and plate_end > last_tower) or brick_end is None:
                kind, end, sp = "plate", plate_end, plate_specs
        if kind == "plate" and settings.get("allow_tiles") and (end is None or end > last_tower):
            tile_end, tile_specs = simulate(i, base, PLATE_H, stud_h=0.0)
            if tile_end is not None and tile_end > last_tower:
                kind, end, sp = "tile", tile_end, tile_specs
        return kind, end, sp

    def prepare(kind, end, sp):
        has_next = end is not None and end <= last_tower
        use_cap = has_next and gap > 0
        # Give the studs a little more room below the cap.
        extra_lift = settings["capped_stud_lift"] / DEFAULTS["capped_stud_lift"] * min(0.05, gap / 6)
        lower_gap = gap + extra_lift if use_cap else gap
        for s in sp:
            s.kind = kind
            if s.region == "studs" and (has_next or s.idx <= last_tower):
                s.spacer = True
                s.spacer_z = s.z + lower_gap
        spacer_layers = [s for s in sp if s.spacer]
        if spacer_layers and has_next:
            last = spacer_layers[-1]
            last.spacer_top = True
            last.spacer_last = True
            last.spacer_cap = use_cap
            if lower_gap >= last.t - 1e-6:
                # Bring the straight runs closer to the studs as the grid rises.
                width = settings["line_width"]
                inner, outer = spacer_clearance_limits(settings, use_cap)
                if outer > 0:
                    for remaining, s in enumerate(reversed(spacer_layers)):
                        s.spacer_stud_clearance = min(outer, inner + remaining * width / 3)
        if spacer_layers:
            spacer_layers[0].spacer_top = True
            spacer_layers[0].spacer_first = True
        return kind, end, sp

    def next_base(sp):
        # Leave room for the cap and the gaps around the spacer.
        last = sp[-1]
        if last.spacer_cap:
            return last.spacer_z + under_gap + last.t
        return last.z + 2 * gap

    if layer_cost is None:
        choices = []
        i, base = 0, 0.0
        while i <= last_tower:
            kind, end, sp = prepare(*legacy_choice(i, base))
            if not sp:
                break
            choices.append((kind, end, sp))
            if end is None or end > last_tower:
                break
            i, base = end, next_base(sp)
    else:
        heights = [("brick", BRICK_H, stud_height)]
        if settings["allow_medium_bricks"]:
            heights.append(("medium brick", MEDIUM_BRICK_H, stud_height))
        if allow_plates:
            heights.append(("plate", PLATE_H, stud_height))
            if settings["allow_tiles"]:
                heights.append(("tile", PLATE_H, 0.0))

        # Keep a few promising heights in play. Each choice shifts the next joint.
        pending = {0: {0.0: ((0.0, 0.0, 0, 0), None)}}
        best = None
        for i in range(last_tower + 1):
            states = pending.pop(i, {})
            for base, (score, prefix) in sorted(states.items(), key=lambda item: item[1][0])[:3]:
                for kind, height, studs in heights:
                    end, sp = simulate(i, base, height, studs)
                    has_next = end is not None and end <= last_tower
                    if not sp or (kind == "tile" and (has_next or end is None)):
                        continue
                    if kind == "plate" and has_next and not plates_between_levels:
                        continue
                    if require_top_plate and not has_next and (kind != "plate" or end is None or sp[-1].idx > max_layer):
                        continue
                    choice = prepare(kind, end, sp)
                    overload, material = map(sum, zip(*(layer_cost(s) for s in sp)))
                    next_score = (score[0] + overload, score[1] + material,
                                  score[2] + sum(s.idx > last_tower for s in sp), score[3] + 1)
                    node = (choice, prefix)
                    if not has_next:
                        rank = (next_score[0], end is None, *next_score[1:])
                        if best is None or rank < best[0]:
                            best = (rank, node)
                    else:
                        candidates = pending.setdefault(end, {})
                        base_above = next_base(sp)
                        if base_above not in candidates or next_score < candidates[base_above][0]:
                            candidates[base_above] = (next_score, node)
        choices = []
        node = best[1] if best else None
        while node is not None:
            choice, node = node
            choices.append(choice)
        choices.reverse()

    for e_idx, (kind, end, sp) in enumerate(choices):
        if sp[-1].idx > max_layer:
            sp = sp[:max_layer - sp[0].idx + 1]
            end = None
        elements.append({"kind": kind, "start": sp[0].idx, "end": end, "complete": end is not None})
        for s in sp:
            s.elem = e_idx
            specs[s.idx] = s
        if end is None:
            if max_layer == len(layers) - 1:
                why = "reached the printer's height limit" if sp[-1].idx < max_layer else "print ended"
            elif settings.get("_stop_at_last_purge"):
                why = "stopped at the last purge layer"
            elif settings["finish_top_block"]:
                why = "no suitable travel for another tower visit"
            else:
                why = "prime tower ended"
            notes.append(f"top {kind} is unfinished ({why})")
    return specs, elements, notes


def layer_paths(spec: LayerSpec, bricks: list[Brick], st: dict, spacer_d=1.0, scaffold=()) -> list[Path]:
    w = st["line_width"]
    c = st["stud_clearance"]
    stud_r = st["stud_diameter"] / 2
    socket_depth = st["socket_depth"]
    z, t = spec.z, spec.t
    paths: list[Path] = []
    bridge_socket = spec.socket_roof

    # Start the purge on throwaway scaffold when there is room for it.
    if scaffold and not spec.spacer and spec.region != "studs":
        paths += scaffold_paths(scaffold, z, t, st["scaffold_density"], w, spec.idx % 2 == 0)

    def _piece(b):
        paths = []
        if b.shape == "round":
            paths += _round_piece(b, spec, w, c, stud_r, z, t, socket_depth)
            return paths
        x0, y0, x1, y1 = b.outer
        front_edge, front_sides = None, 1
        if b.shape == "slope":
            lip = BRICK_H - (PITCH - EDGE)
            shift = min(max(0.0, spec.v - lip), PITCH - EDGE - w)
            if shift > 0:
                front_edge = 3 if b.axis == "x" else 0
            if b.axis == "y":
                y0 += shift
            else:
                x0 += shift
        elif b.shape == "corner":
            lip = BRICK_H - (PITCH - EDGE)
            shift = min(max(0.0, spec.v - lip), PITCH - EDGE - w)
            low_x, low_y = b.axis
            if shift > 0:
                front_edge, front_sides = {"ws": 3, "es": 0, "en": 1, "wn": 2}[b.axis], 2
            x0, x1 = (x0 + shift, x1) if low_x == "w" else (x0, x1 - shift)
            y0, y1 = (y0 + shift, y1) if low_y == "s" else (y0, y1 - shift)
        if spec.region == "cavity" or (bridge_socket and spec.region == "deck"):
            wall = (PITCH / 2 - stud_r - c) - EDGE
            hr = stud_r + c
            if spec.first:
                # Open the bed-side lip while leaving at least one line of wall.
                relief = min(st.get("_socket_mouth_relief", 0.0) + st["socket_mouth_relief"], max(0.0, wall - w))
                hr += relief
                wall -= relief
            if spec.v < socket_depth and not bridge_socket and not spec.socket_entry and wall - w >= w * 0.65:
                # Stop the walls at the outside of the socket ring so the two never overlap.
                wall -= w
            n = max(1, int(round(wall / w)))
            lw = wall / n
            for k in reversed(range(n)):
                d = lw * (k + 0.5)
                paths.append(Path(rect_loop(x0 + d, y0 + d, x1 - d, y1 - d), z, lw, t, "wall",
                                  front_edge=front_edge if k == 0 else None, front_sides=front_sides,
                                  surface="wall" if k == 0 else None))
            ix0, iy0, ix1, iy1 = x0 + wall + w * 0.25, y0 + wall + w * 0.25, x1 - wall - w * 0.25, y1 - wall - w * 0.25
            along = spec.idx % 2 == 0
            if spec.v < socket_depth or bridge_socket:
                # Leave room for the studs under the solid body.
                studs_in = [(sx, sy) for (sx, sy) in b.studs() if x0 < sx < x1 and y0 < sy < y1]
                if spec.socket_entry:
                    paths += socket_entry_paths(ix0, iy0, ix1, iy1, studs_in, hr, w, z, t)
                    return paths
                if bridge_socket:
                    # Each straight span lands on both sides of the ring below.
                    openings = []
                    for sx, sy in studs_in:
                        radius = min(hr + w * 0.75, sx - x0 - w / 2, x1 - sx - w / 2,
                                     sy - y0 - w / 2, y1 - sy - w / 2)
                        openings.append((sx, sy, max(hr, radius)))
                        if radius > hr:
                            paths += _disc_lines(sx, sy, radius, w, along, [], z, t, "socket_bridge", w)
                    paths += clipped_lines(ix0, iy0, ix1, iy1, w, along, openings, z, t, "fill", bead_w=w)
                    return paths
                for (sx, sy) in studs_in:
                    paths += ring_paths(sx, sy, hr, hr + w, w, z, t, "hole")
                holes = [(sx, sy, hr + w * 1.25) for (sx, sy) in studs_in]
                paths += clipped_lines(ix0, iy0, ix1, iy1, w, along, holes, z, t, "socket", bead_w=w)
                return paths
            paths += clipped_lines(ix0, iy0, ix1, iy1, w / spec.fill_density, along, [], z, t, "fill", bead_w=w)
        elif spec.region == "deck":
            d = w / 2
            paths.append(Path(rect_loop(x0 + d, y0 + d, x1 - d, y1 - d), z, w, t, "deck_edge",
                              front_edge=front_edge, front_sides=front_sides, surface="wall"))
            # Run the first top layer along the short side so it has less to bridge.
            short_is_y = (x1 - x0) >= (y1 - y0)
            along_y = short_is_y if spec.deck_n % 2 == 0 else not short_is_y
            paths += zigzag(x0 + w, y0 + w, x1 - w, y1 - w, w, along_y, z, t, "deck")
        else:
            for (sx, sy) in b.top_studs():
                paths += ring_paths(sx, sy, 0, stud_r - spec.stud_tip_inset, w, z, t, "stud")
        return paths

    for bi, b in enumerate(bricks):
        pp = _piece(b)
        pp.sort(key=lambda q: 1 if q.kind in ("wall", "deck_edge") else 0)
        for q in pp:
            q.grp = bi + 1
        paths += pp

    n_brim = st.get("_brim_n", st["brim_loops"])
    footing = list(bricks) + list(scaffold)
    if spec.first and n_brim > 0 and footing:
        ux0 = min(b.outer[0] for b in footing)
        uy0 = min(b.outer[1] for b in footing)
        ux1 = max(b.outer[2] for b in footing)
        uy1 = max(b.outer[3] for b in footing)
        for k in range(n_brim):
            d = w * (k + 0.5)
            paths.append(Path(rect_loop(ux0 - d, uy0 - d, ux1 + d, uy1 + d), z, w, t, "brim", -1))

    if spec.spacer and (bricks or scaffold):
        sz = spec.spacer_z
        d = w / 2
        sd = min(1.0, max(spacer_d, 0.05))
        studs = [(sx, sy) for b in bricks for (sx, sy) in b.top_studs()]
        spacer_edges, spacer_ties, sp_paths = [], [], []
        # Stop each line half a bead short of the clearance around the stud.
        hole_r = spacer_hole_radius(spec, st)
        holes = [(sx, sy, hole_r) for sx, sy in studs]
        along_y = spec.idx % 2 == 0
        cap_paths = []
        cap_rims = []
        cap_z = sz + t
        scaffold_t = t
        tabs = [p for p in scaffold if p.tab]
        seats = [p for p in scaffold if not p.tab]
        if scaffold and spec.spacer_first:
            # Only bricks need a gap here. Build the scaffold straight up into its spacer.
            scaffold_t = (sz - z + t) / 2
            lifts = [(sz - scaffold_t, scaffold_t, seats)]
            if tabs and sz - z > 0.04:
                # The square spacer over a round rests on these corners.
                lifts.append((sz - t, sz - z, tabs))
            for lift_z, lift_t, cells in sorted(lifts, key=lambda lift: lift[0]):
                paths += scaffold_paths(cells, lift_z, lift_t, st["scaffold_density"], w, not along_y)
        for piece in [*bricks, *seats]:
            t = spec.t if isinstance(piece, Brick) else scaffold_t
            rx0, ry0, rx1, ry1 = piece.outer
            x0, y0, x1, y1 = rx0 + w, ry0 + w, rx1 - w, ry1 - w
            ties, gaps = spacer_cross_ties(x0, y0, x1, y1, holes, w, along_y, sz, t)
            if isinstance(piece, Brick) and piece.shape == "round" and not piece.framed:
                cx, cy = (rx0 + rx1) / 2, (ry0 + ry1) / 2
                r = PITCH * piece.nx / 2 - EDGE - 0.1
                if piece.nx == 4:
                    spacer_edges += ring_paths(cx, cy, r - w, r, w, sz, t, "spacer")
                else:
                    spacer_edges += _round_spacer_rim(cx, cy, r - d, holes, w, sz, t)
                for tie in ties:
                    pos = tie.pts[0][1 if along_y else 0]
                    offset = pos - (cy if along_y else cx)
                    if abs(offset) >= r - d:
                        continue
                    span = math.sqrt((r - d) ** 2 - offset ** 2)
                    tie.pts = ([(cx - span, pos), (cx + span, pos)] if along_y
                               else [(pos, cy - span), (pos, cy + span)])
                    spacer_ties.append(tie)
                sp_paths += _disc_lines(cx, cy, r - d, w / sd, along_y, holes, sz, t, "spacer", w, gaps)
                if spec.spacer_cap and piece.nx < 4:
                    # Bridge across the grid, then finish the rim on the new fill.
                    cap_paths += _disc_lines(cx, cy, r - d, w, not along_y, [], cap_z, t, "spacer_cap", w)
                    cap_rims += ring_paths(cx, cy, r - w, r, w, cap_z, t, "spacer_cap")
                continue
            spacer_edges.append(Path(rect_loop(rx0 + d, ry0 + d, rx1 - d, ry1 - d), sz, w, t, "spacer"))
            spacer_ties.extend(ties)
            sp_paths += clipped_lines(x0, y0, x1, y1, w / sd, along_y, holes, sz, t, "spacer", bead_w=w, gaps=gaps)
            if spec.spacer_cap:
                cap_paths.append(Path(rect_loop(rx0 + d, ry0 + d, rx1 - d, ry1 - d),
                                      cap_z, w, spec.t, "spacer_cap"))
                # Cross the grid underneath so the cap has support along each line.
                cap_paths += zigzag(x0, y0, x1, y1, w, not along_y, cap_z, spec.t, "spacer_cap")
        # Print the edges and ties first so the short runs have a place to land.
        for group, group_paths in ((-2, spacer_edges), (-4, spacer_ties), (-5, sp_paths),
                                   (-3, cap_paths), (-6, cap_rims)):
            for path in group_paths:
                path.grp = group
            paths.extend(group_paths)
    return paths


def _round_spacer_rim(cx, cy, r, holes, w, z, t):
    if r <= 0:
        return []
    # A 2×2's outer studs reach into the rim. Leave those arcs open.
    segments = circle_segments(r)
    sag = r * (1 - math.cos(math.pi / segments))
    cuts = []
    for hx, hy, hole_r in holes:
        dx, dy = hx - cx, hy - cy
        dist = math.hypot(dx, dy)
        padded = hole_r + sag  # Keep the straight chords clear as well.
        if dist + r <= padded:
            return []
        if abs(dist - r) >= padded:
            continue
        angle = math.atan2(dy, dx) % math.tau
        cosine = (dist * dist + r * r - padded * padded) / (2 * dist * r)
        half = math.acos(max(-1.0, min(1.0, cosine)))
        cuts.extend((angle - half + wrap, angle + half + wrap) for wrap in (-math.tau, 0, math.tau))
    runs = _subtract(0.0, math.tau, cuts)
    if len(runs) > 1 and runs[0][0] == 0.0 and runs[-1][1] == math.tau:
        runs = runs[1:-1] + [(runs[-1][0], math.tau + runs[0][1])]
    paths = []
    for a, b in runs:
        if r * (b - a) < w * 0.8:
            continue
        count = math.ceil((b - a) * segments / math.tau)
        angles = [a + (b - a) * i / count for i in range(count + 1)]
        points = [(cx + r * math.cos(phi), cy + r * math.sin(phi)) for phi in angles]
        if b - a == math.tau:
            points[-1] = points[0]
        paths.append(Path(points, z, w, t, "spacer"))
    return paths


def _disc_lines(cx, cy, R, spacing, along_y, holes, z, t, kind, bead_w, gaps=()):
    paths = []
    if R <= bead_w * 0.5:
        return paths
    n = max(1, int(round(2 * R / spacing)))
    sp = 2 * R / n
    for k in range(n):
        off = -R + sp * (k + 0.5)
        h = math.sqrt(max(R * R - off * off, 0.0))
        p = (cx + off) if along_y else (cy + off)
        cuts = list(gaps)
        for (hx, hy, r) in holes:
            d = abs(p - (hx if along_y else hy))
            if d < r:
                q = math.sqrt(r * r - d * d)
                c0 = hy if along_y else hx
                cuts.append((c0 - q, c0 + q))
        base = cy if along_y else cx
        segs = _subtract(base - h, base + h, cuts)
        if k % 2:
            segs = [(b, a) for (a, b) in reversed(segs)]
        for a, b in segs:
            if abs(b - a) >= bead_w * 0.8:
                pts = [(p, a), (p, b)] if along_y else [(a, p), (b, p)]
                paths.append(Path(pts, z, bead_w, t, kind))
    return paths


def _round_piece(p, spec, w, c, stud_r, z, t, socket_depth):
    paths = []
    n = p.nx
    cx, cy = p.x + PITCH * n / 2, p.y + PITCH * n / 2
    R = PITCH * n / 2 - EDGE - 0.1
    wall = (PITCH / 2 - stud_r - c) - EDGE
    along = spec.idx % 2 == 0
    hr = stud_r + c
    if n == 4 and spec.socket_roof:
        openings = []
        for sx, sy in p.studs():
            radius = hr + w * 0.75
            openings.append((sx, sy, radius))
            paths += _disc_lines(sx, sy, radius, w, along, [], z, t, "socket_bridge", w)
        paths += _disc_lines(cx, cy, R - w, w, along, openings, z, t, "fill", w)
        paths += ring_paths(cx, cy, R - w, R, w, z, t, "deck_edge")
        return paths
    if spec.socket_roof:
        # The rim closes first, so the straight lines over each socket have an edge to land on.
        reach = R - w
        radius = min(hr + w * 0.75, reach)
        for sx, sy in p.studs():
            for q in _disc_lines(sx, sy, radius, w, along, [], z, t, "socket_bridge", w):
                (x0, y0), (x1, y1) = q.pts
                offset = x0 - cx if along else y0 - cy
                if abs(offset) >= reach:
                    continue
                half = math.sqrt(reach * reach - offset * offset)
                lo, hi = (cy - half, cy + half) if along else (cx - half, cx + half)
                a, b = (min(max(v, lo), hi) for v in ((y0, y1) if along else (x0, x1)))
                if abs(b - a) >= w * 0.8:
                    q.pts = [(x0, a), (x0, b)] if along else [(a, y0), (b, y0)]
                    paths.append(q)
        if n == 1:
            paths += ring_paths(cx, cy, radius, reach, w, z, t, "fill")
        else:
            openings = [(sx, sy, radius) for sx, sy in p.studs()]
            paths += _disc_lines(cx, cy, reach, w, along, openings, z, t, "fill", w)
        paths += ring_paths(cx, cy, reach, R, w, z, t, "deck_edge")
        return paths
    if spec.region == "cavity":
        if spec.v < socket_depth:
            if n == 1:
                paths = ring_paths(cx, cy, hr, R, w, z, t, "hole")
                if len(paths) > 1:
                    paths[-1].surface = "wall"
            else:
                # Stop each line half a bead early so its edge lands on the socket wall.
                holes = [(sx, sy, hr + w / 2) for (sx, sy) in p.studs()]
                kind = "socket"
                if n == 4:
                    paths += ring_paths(cx, cy, R - w, R, w, z, t, "wall")
                    kind = "socket_entry_fill" if spec.socket_entry else "socket"
                paths += _disc_lines(cx, cy, R - w * 0.5, w, along, holes, z, t, kind, w)
            return paths
        if n == 1:
            paths = ring_paths(cx, cy, 0, R, w, z, t, "fill")
            paths[-1].kind = "wall"
            paths[-1].surface = "wall"
        else:
            paths += ring_paths(cx, cy, R - wall, R, w, z, t, "wall")
            paths += _disc_lines(cx, cy, R - wall - w * 0.25, w / spec.fill_density, along, [], z, t, "fill", w)
    elif spec.region == "deck":
        paths += _disc_lines(cx, cy, R - w, w, spec.deck_n % 2 == 0, [], z, t, "deck", w)
        paths += ring_paths(cx, cy, R - w, R, w, z, t, "deck_edge")
    else:
        for (sx, sy) in p.top_studs():
            paths += ring_paths(sx, sy, 0, stud_r - spec.stud_tip_inset, w, z, t, "stud")
    return paths


def bead_area(w, t):
    if w <= t:
        return math.pi * (w / 2) ** 2
    return t * (w - t) + math.pi * (t / 2) ** 2


class LayerJob:

    def __init__(self, paths, fil_area, k=1.0, *, z_offset=0.0):
        # Keep a queue of paths so each purge move can use the next bit of a path.
        self.segs = []
        self.meta = [(p.kind, p.grp, p.after_purge) for p in paths]
        self.visible = {pid for pid, p in enumerate(paths) if p.surface}
        self.last_pid = None
        for pid, p in enumerate(paths):
            epm = bead_area(p.w, p.t) / fil_area * (k if p.kind in INTERNAL_KINDS else 1.0)
            z = p.z + z_offset
            for (a, b) in zip(p.pts, p.pts[1:]):
                L = math.hypot(b[0] - a[0], b[1] - a[1])
                if L > 1e-6:
                    self.segs.append((pid, a[0], a[1], b[0], b[1], L, epm, z))
        self.si = 0
        self.frac = 0.0

    def capacity(self):
        return sum(s[5] * s[6] for s in self.segs)

    def done(self):
        return self.si >= len(self.segs)

    def current_epm(self):
        return self.segs[self.si][6] if not self.done() else 1.0

    def pour(self, em, E, feed):
        while E > 1e-7 and not self.done():
            pid, x0, y0, x1, y1, L, epm, z = self.segs[self.si]
            kind, _, after_purge = self.meta[pid]
            if after_purge and math.isfinite(E):
                if E > 1e-4:
                    raise Skip("The printer needs more room to purge filament before finishing the brick surfaces",
                               title="The tower needs more room",
                               next_step="Try a larger prime tower, then slice and export again.",
                               needs_room=True)
                return E
            px, py = x0 + (x1 - x0) * self.frac, y0 + (y1 - y0) * self.frac
            soft = False
            if self.last_pid is not None and self.last_pid != pid:
                (ka, ga, _), (kb, gb, _) = self.meta[self.last_pid], self.meta[pid]
                soft = ga == gb and ka not in NO_LINK and kb not in NO_LINK
            if after_purge and (abs(px - em.x) > 1e-4 or abs(py - em.y) > 1e-4):
                # Lift over the nearby lines before starting a finishing pass.
                em.need_entry = True
            em.goto_start(px, py, z, soft)
            slow = kind in ("spacer_cap", "socket_bridge", "socket_entry", "socket_entry_fill")
            path_feed = min(feed, em.bridge_f) if slow else feed
            self.last_pid = pid
            rem_len = L * (1 - self.frac)
            rem_e = rem_len * epm
            if E >= rem_e - 1e-9:
                em.extrude(x1, y1, rem_e, path_feed)
                E -= rem_e
                self.si += 1
                self.frac = 0.0
            else:
                l = E / epm
                self.frac += l / L
                em.extrude(x0 + (x1 - x0) * self.frac, y0 + (y1 - y0) * self.frac, E, path_feed)
                E = 0.0
        return E

    def finish(self, em, feed):
        self.pour(em, float("inf"), feed)

    def prime_starts(self):
        # Points where the rest of the layer can start without printing anything out of turn.
        if self.done():
            return
        z = self.segs[self.si][7]
        grp = self.meta[self.segs[self.si][0]][1]
        last_pid = self.segs[self.si][0]
        for i in range(self.si, len(self.segs)):
            pid, x0, y0, x1, y1, L, _, seg_z = self.segs[i]
            if seg_z != z:
                break
            kind, g, after_purge = self.meta[pid]
            first, last_pid = pid != last_pid, pid
            if (after_purge or kind not in PRIME_KINDS or pid in self.visible
                    or (kind == "spacer" and g != grp)):
                continue
            if kind == "stud":
                # Start on an inner ring, so the blob stays off the part that has to fit.
                if first:
                    yield i, 0.0, x0, y0, kind
                continue
            at = L * self.frac if i == self.si else 0.0
            while at <= L - PRIME_RUN:
                yield i, at / L, x0 + (x1 - x0) * at / L, y0 + (y1 - y0) * at / L, kind
                at += 0.5

    def start_at(self, i, frac):
        def part(seg, a, b):
            pid, x0, y0, x1, y1, L, epm, z = seg
            return (pid, x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, x0 + (x1 - x0) * b, y0 + (y1 - y0) * b,
                    L * (b - a), epm, z)

        if i == self.si and abs(frac - self.frac) < 1e-9:
            return
        rest = self.segs[self.si:]
        i -= self.si
        if self.frac > 0:
            rest[0] = part(rest[0], self.frac, 1.0)
            if i == 0:
                frac = (frac - self.frac) / (1.0 - self.frac)
        pid = rest[i][0]
        first, last = i, i + 1
        while first > 0 and rest[first - 1][0] == pid:
            first -= 1
        while last < len(rest) and rest[last][0] == pid:
            last += 1
        # Print on from here to the end of the path, then go back for the part before it.
        run = [part(rest[i], frac, 1.0)] + rest[i + 1:last] + rest[first:i]
        if frac > 0:
            run.append(part(rest[i], 0.0, frac))
        self.segs[self.si:] = run + rest[:first] + rest[last:]
        self.frac = 0.0
        self.last_pid = None


class Emitter:
    def __init__(self, out, st):
        self.out = out
        self.st = st
        self.x = self.y = self.z = 0.0
        self.new_e = 0.0
        self.abs_e = False
        self.switched_abs = False
        self.need_entry = True
        self.tower_top = 0.0
        self.rel_xyz = False
        self.travel_f = st.get("_travel_f") or st["travel_speed"] * 60
        self.bridge_f = (st["bridge_speed"] or st["first_layer_speed"]) * 60
        self.xy_known = True
        self.wipe_path = []
        self.tool = 0
        self.retracted = False
        self.stream_ret = False
        self.min_hop = 0.0

    def w(self, s):
        self.out.append(s + "\n")

    def begin(self, orig: Tracker):
        self.x, self.y, self.z = orig.x, orig.y, orig.z
        self.abs_e = orig.abs_e
        self.new_e = orig.e
        self.need_entry = True
        self.xy_known = True
        self.wipe_path.clear()
        self.rel_xyz = not orig.abs_xyz
        self.switched_abs = False
        self.tool = orig.tool
        self.retracted = False
        self.stream_ret = orig.retract < -1e-6 or orig.fw_retracted

    def _r(self, key, default):
        arr = self.st.get("_ret", {}).get(key) or [default]
        return arr[self.tool] if 0 <= self.tool < len(arr) else arr[0]

    def settle(self):
        if self.retracted:
            speed = self._r("despeed", 0) or self._r("speed", 30)
            self._e(self._r("len", 0.8), speed * 60)
            self.retracted = False

    def ensure_abs(self):
        if self.rel_xyz and not self.switched_abs:
            self.w("G90")
            self.switched_abs = True

    def restore_rel(self):
        if self.switched_abs:
            self.w("G91")
            self.switched_abs = False

    def goto_start(self, x, y, z, soft=False):
        same_xy = self.xy_known and abs(x - self.x) < 1e-4 and abs(y - self.y) < 1e-4
        if same_xy and abs(z - self.z) < 1e-5 and not self.need_entry:
            return
        self.ensure_abs()
        self.wipe_path.clear()
        if self.need_entry:
            # Get above the stack before moving over to the first path.
            if (not same_xy and not self.retracted and not self.stream_ret and self._r("len", 0.8) > 0
                    and (not self.xy_known
                         or math.hypot(x - self.x, y - self.y) > self._r("min_travel", 1.0))):
                self._e(-self._r("len", 0.8), self._r("speed", 30) * 60)
                self.retracted = True
            safe = max(self.z, z, self.tower_top + self.st["z_lift"])
            self.w(f"G1 Z{safe:.3f} F{self.travel_f:.0f}")
            self.z = safe
            if not same_xy:
                self.w(f"G1 X{x:.3f} Y{y:.3f} F{self.travel_f:.0f}")
            self.w(f"G1 Z{z:.3f} F{self.travel_f:.0f}")
            self.need_entry = False
        else:
            dist = math.hypot(x - self.x, y - self.y)
            long_travel = dist > self._r("min_travel", 1.0) and not (soft and dist <= LINK_MAX)
            if long_travel and not self.retracted and not self.stream_ret and self._r("len", 0.8) > 0:
                self._e(-self._r("len", 0.8), self._r("speed", 30) * 60)
                self.retracted = True
            hop = max(self._r("zhop", 0.0) if long_travel else 0.0, self.min_hop)
            top = max(self.z, z) + hop
            if not same_xy and top < self.tower_top - 1e-5:
                top = self.tower_top + max(hop, 0.15)
            if top > self.z + 1e-5:
                self.w(f"G1 Z{top:.3f} F{self.travel_f:.0f}")
            if not same_xy:
                self.w(f"G1 X{x:.3f} Y{y:.3f} F{self.travel_f:.0f}")
            if abs(top - z) > 1e-5:
                self.w(f"G1 Z{z:.3f} F{self.travel_f:.0f}")
        self.x, self.y, self.z = x, y, z
        self.xy_known = True

    def wipe(self, length, de, feed):
        if length <= 1e-6:
            self._e(de, feed)
            return
        distance_left, e_left = length, de
        # Follow the printed path back so a corner doesn't cut the wipe short.
        while distance_left > 1e-6 and len(self.wipe_path) >= 2:
            px, py = self.wipe_path[-2]
            dx, dy = px - self.x, py - self.y
            segment = math.hypot(dx, dy)
            if segment <= 1e-6:
                self.wipe_path.pop()
                continue
            step = min(distance_left, segment)
            ratio = step / segment
            self.x += dx * ratio
            self.y += dy * ratio
            distance_left -= step
            part_e = e_left if distance_left <= 1e-6 else max(e_left, round(de * step / length, 5))
            e_left -= part_e
            if step >= segment:
                self.wipe_path.pop()
            else:
                self.wipe_path[-1] = (self.x, self.y)
            self.ensure_abs()
            if self.abs_e:
                self.new_e += part_e
            e = self.new_e if self.abs_e else part_e
            self.w(f"G1 X{self.x:.3f} Y{self.y:.3f} E{e:.5f} F{feed:.0f}")
        if e_left < -1e-6:
            # Keep the slicer's filament withdrawal rate if we run out of path.
            self._e(e_left, min(max(abs(de) * feed / length, 60.0), 9000.0))

    def extrude(self, x, y, de, feed):
        self.settle()
        self.ensure_abs()
        if self.abs_e:
            self.new_e += de
            e = self.new_e
        else:
            e = de
        self.w(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f} F{feed:.0f}")
        if not self.wipe_path:
            self.wipe_path.append((self.x, self.y))
        if len(self.wipe_path) >= 2:
            px, py = self.wipe_path[-2]
            ax, ay = self.x - px, self.y - py
            bx, by = x - self.x, y - self.y
            # Purge can split a straight line into several moves.
            if ax * bx + ay * by > 0 and abs(ax * by - ay * bx) <= 1e-7 * math.hypot(ax, ay) * math.hypot(bx, by):
                self.wipe_path.pop()
        self.wipe_path.append((x, y))
        self.x, self.y = x, y
        self.tower_top = max(self.tower_top, self.z)

    def rub(self, spot, steps):
        # Follow the slicer's nozzle wipe around the spot where this tool was primed.
        x, y, z = self.x, self.y, self.z
        self.ensure_abs()
        far = math.hypot(x - spot[0], y - spot[1]) > 2 * PRIME_RUN
        safe = max(z, self.tower_top) + 0.15 + max(self._r("zhop", 0.0), self.min_hop)
        if far:
            self.w(f"G1 Z{safe:.3f} F{self.travel_f:.0f}")
            self.w(f"G1 X{spot[0]:.3f} Y{spot[1]:.3f} F{self.travel_f:.0f}")
            self.w(f"G1 Z{z:.3f} F{self.travel_f:.0f}")
            self.x, self.y = spot
        for nx, ny, feed in steps:
            if math.hypot(nx - self.x, ny - self.y) > 1e-3:
                self.w(f"G1 X{nx:.3f} Y{ny:.3f} F{feed:.0f}")
                self.x, self.y = nx, ny
        if far:
            self.w(f"G1 Z{safe:.3f} F{self.travel_f:.0f}")
        if math.hypot(x - self.x, y - self.y) > 1e-4:
            self.w(f"G1 X{x:.3f} Y{y:.3f} F{self.travel_f if far else steps[-1][2]:.0f}")
        if far:
            self.w(f"G1 Z{z:.3f} F{self.travel_f:.0f}")
        self.x, self.y = x, y

    def e_only(self, de, feed):
        self.settle()
        self._e(de, feed)

    def _e(self, de, feed):
        if self.abs_e:
            self.new_e += de
            self.w(f"G1 E{self.new_e:.5f} F{feed:.0f}")
        else:
            self.w(f"G1 E{de:.5f} F{feed:.0f}")

    def sync_e(self, orig_e):
        if self.abs_e and abs(self.new_e - orig_e) > 1e-6:
            self.w(f"G92 E{orig_e:.5f}")
        self.new_e = orig_e


def material_family(t: str) -> str:
    u = re.sub(r"[^A-Z0-9]", "", (t or "").upper())
    rules = [("PLA", "PLA"), ("PETG", "PETG"), ("PCTG", "PETG"), ("PET", "PETG"), ("ABS", "ABS/ASA"),
             ("ASA", "ABS/ASA"), ("TPU", "TPU"), ("TPE", "TPU"), ("FLEX", "TPU"), ("PVA", "SOLUBLE"),
             ("BVOH", "SOLUBLE"), ("HIPS", "HIPS"), ("PPA", "PA"), ("PA", "PA"), ("NYLON", "PA"),
             ("PC", "PC"), ("PP", "PP"), ("PE", "PE")]
    for prefix, fam in rules:
        if u.startswith(prefix):
            return fam
    return u or "UNKNOWN"


@dataclass
class Block:
    start: int
    end: int
    layer: int
    e_in: float = 0.0
    last_extrusion: int = -1
    last_print: int = -1
    empty: bool = False
    pre: bool = False


def in_rect(r, x, y):
    return r[0] <= x <= r[2] and r[1] <= y <= r[3]


def grow_rect(r, d):
    return r[0] - d, r[1] - d, r[2] + d, r[3] + d


def parse_areas(value):
    """Read slicer areas such as 0x0,270x0,270x270,0x270."""
    areas = []
    for part in re.split(r"[;#]", value or ""):
        points = [(float(x), float(y)) for x, y in re.findall(r"(-?\d+(?:\.\d+)?)x(-?\d+(?:\.\d+)?)", part)]
        if len(points) >= 3:
            areas.append(points)
    return areas


def rect_in_area(r, points):
    """Check all four corners against a convex bed outline."""
    sides = []
    for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
        sides += [(bx - ax) * (y - ay) - (by - ay) * (x - ax) for x in (r[0], r[2]) for y in (r[1], r[3])]
    return all(s >= -1e-6 for s in sides) or all(s <= 1e-6 for s in sides)


def seg_hits_rect(r, x0, y0, x1, y1):
    if in_rect(r, x0, y0) or in_rect(r, x1, y1):
        return True
    t0, t1 = 0.0, 1.0
    dx, dy = x1 - x0, y1 - y0
    for p, q in ((-dx, x0 - r[0]), (dx, r[2] - x0), (-dy, y0 - r[1]), (dy, r[3] - y0)):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            tt = q / p
            if p < 0:
                t0 = max(t0, tt)
            else:
                t1 = min(t1, tt)
            if t0 > t1:
                return False
    return True


def slope_face(path):
    """Return the sloped part of an outline and the rest of it."""
    ring = path.pts[:-1]
    ring = ring[path.front_edge:] + ring[:path.front_edge]
    return ring[:path.front_sides + 1], ring[path.front_sides:] + ring[:1]


def defer_slope_faces(paths):
    for path in paths:
        if path.front_edge is None:
            yield path
            continue
        # Keep the upright sides in one path and finish the sloped ones in a single stroke.
        face, sides = slope_face(path)
        yield replace(path, pts=sides, front_edge=None)
        yield Path(face, path.z, path.w, path.t, "slope_face", path.grp,
                   surface="wall", after_purge=True)


@dataclass(frozen=True)
class SupportPatch:
    outer: tuple[float, float, float, float]
    tab: bool = False  # Holds up one corner of the square spacer above a round.


def rotate_level(cells, bounds):
    x0, y0, x1, y1 = bounds
    # Keep the level centred over the space it already uses.
    boxes = [b.outer for b in cells]
    cx = (min(r[0] for r in boxes) + max(r[2] for r in boxes)) / 2
    cy = (min(r[1] for r in boxes) + max(r[3] for r in boxes)) / 2
    turned = [replace(b, x=cx + cy - b.y - PITCH * b.ny, y=cy + b.x - cx, nx=b.ny, ny=b.nx)
              for b in cells]
    boxes = [b.outer for b in turned]
    dx_min, dx_max = x0 - min(r[0] for r in boxes), x1 - max(r[2] for r in boxes)
    dy_min, dy_max = y0 - min(r[1] for r in boxes), y1 - max(r[3] for r in boxes)
    if dx_min > dx_max + 1e-6 or dy_min > dy_max + 1e-6:
        return cells
    dx = max(dx_min, min(0.0, dx_max))
    dy = max(dy_min, min(0.0, dy_max))
    return [replace(b, x=b.x + dx, y=b.y + dy) for b in turned]


def flip_level(cells):
    x0, y0 = min(b.outer[0] for b in cells), min(b.outer[1] for b in cells)
    x1, y1 = max(b.outer[2] for b in cells), max(b.outer[3] for b in cells)
    return [[replace(b, x=x0 + x1 - b.x - PITCH * b.nx if flip_x else b.x,
                     y=y0 + y1 - b.y - PITCH * b.ny if flip_y else b.y) for b in cells]
            for flip_x, flip_y in ((False, True), (True, False), (True, True))]


def subtract_rect(rect, cut):
    x0, y0, x1, y1 = rect
    left, bottom = max(x0, cut[0]), max(y0, cut[1])
    right, top = min(x1, cut[2]), min(y1, cut[3])
    if right <= left + 1e-6 or top <= bottom + 1e-6:
        return [rect]
    pieces = [(x0, y0, left, y1), (right, y0, x1, y1),
              (left, y0, right, bottom), (left, top, right, y1)]
    return [r for r in pieces if r[2] - r[0] > 1e-6 and r[3] - r[1] > 1e-6]


def uncovered_support(lower, upper, min_span, side_clearance=0.0):
    occupied = [(x0 - side_clearance, y0 - side_clearance, x1 + side_clearance, y1 + side_clearance)
                for x0, y0, x1, y1 in (b.outer for b in lower)]
    patches = []
    for b in upper:
        remaining = [b.outer]
        for cut in occupied:
            remaining = [fragment for rect in remaining for fragment in subtract_rect(rect, cut)]
            if not remaining:
                break
        for r in remaining:
            if min(r[2] - r[0], r[3] - r[1]) >= min_span:
                patches.append(SupportPatch(r))
                occupied.append(r)
    return patches


def support_below(lower, upper, min_span, along_y):
    """Cover what the level above needs with strips that run along one axis."""
    if not upper:
        return []

    def snapped(values, pick):
        # Nearly matching edges shouldn't split the support into slivers.
        out, group = {}, []
        for v in sorted(set(values)):
            if group and v - group[-1] > BRIDGE_GAP:
                out.update(dict.fromkeys(group, pick(group)))
                group = []
            group.append(v)
        out.update(dict.fromkeys(group, pick(group)))
        return out

    raw = [b.outer for b in upper]
    edges = [snapped([r[k] for r in raw], min if k < 2 else max) for k in range(4)]
    need = [tuple(edges[k][r[k]] for k in range(4)) for r in raw]
    held = [b.outer for b in lower]
    if along_y:
        need, held = ([(y0, x0, y1, x1) for x0, y0, x1, y1 in rects] for rects in (need, held))
    xs = sorted({v for r in need + held for v in (r[0], r[2])})
    ys = sorted({v for r in need + held for v in (r[1], r[3])})
    nx, ny = len(xs) - 1, len(ys) - 1

    def mark(rects):
        return [[any(r[0] <= xs[i] + 1e-6 and xs[i + 1] <= r[2] + 1e-6
                     and r[1] <= ys[j] + 1e-6 and ys[j + 1] <= r[3] + 1e-6 for r in rects)
                 for i in range(nx)] for j in range(ny)]

    def close(grid):
        # Short gaps can be bridged, so one strip can tie both sides together.
        for flip, at in ((False, xs), (True, ys)):
            rows = [list(c) for c in zip(*grid)] if flip else grid
            for row in rows:
                last = None
                for i, on in enumerate(row):
                    if not on:
                        continue
                    if last is not None and i - last > 1 and at[i] - at[last + 1] <= BRIDGE_GAP + 1e-6:
                        row[last + 1:i] = [True] * (i - last - 1)
                    last = i
            grid = [list(c) for c in zip(*rows)] if flip else rows
        return grid

    wanted, covered = close(mark(need)), close(mark(held))
    strips = {}
    patches = []
    for j in range(ny):
        runs, i = set(), 0
        while i < nx:
            if wanted[j][i] and not covered[j][i]:
                k = i
                while k < nx and wanted[j][k] and not covered[j][k]:
                    k += 1
                runs.add((xs[i], xs[k]))
                i = k
            else:
                i += 1
        for run in [run for run in strips if run not in runs]:
            patches.append((run[0], strips.pop(run), run[1], ys[j]))
        for run in runs:
            strips.setdefault(run, ys[j])
    patches += [(a, y0, b, ys[-1]) for (a, b), y0 in strips.items()]
    if along_y:
        patches = [(x0, y0, x1, y1) for y0, x0, y1, x1 in patches]
    return [SupportPatch(r) for r in sorted(patches) if min(r[2] - r[0], r[3] - r[1]) >= min_span]


def stacked_scaffold(cells, min_span, turned):
    support = [[] for _ in cells]
    for i in range(len(cells) - 2, -1, -1):
        above = cells[i + 1] + support[i + 1]
        support[i] = support_below(cells[i], above, min_span, not turned[i])
        if any(turned) and len(cells[i]) + len(support[i]) > 1:
            # Cut the support the other way if that ties it to the level above.
            other = support_below(cells[i], above, min_span, bool(turned[i]))
            if level_groups(cells[i] + other, above) < level_groups(cells[i] + support[i], above):
                support[i] = other
    return support


def level_groups(*levels):
    """Count the separate columns left when these levels are stacked."""
    nodes = [(n, b.outer) for n, level in enumerate(levels) for b in level]
    left, groups = set(range(len(nodes))), 0
    while left:
        groups += 1
        todo = [left.pop()]
        while todo:
            n, a = nodes[todo.pop()]
            for k in list(left):
                m, b = nodes[k]
                if m != n and min(a[2], b[2]) - max(a[0], b[0]) > 2 and min(a[3], b[3]) - max(a[1], b[1]) > 2:
                    left.discard(k)
                    todo.append(k)
    return groups


def corner_tabs(piece, scaffold, st):
    """Fill the corners around a round from the scaffold beside it, or return None if one can't be reached."""
    clearance = st["scaffold_side_clearance"]
    min_span = 2 * st["line_width"] + 0.9  # Narrower supports are a single line, too weak to hold a tab.
    box = piece.outer
    centre = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    inner = (PITCH * piece.nx / 2 - EDGE - 0.1 + clearance) / math.sqrt(2)
    sides = [p.outer for p in scaffold if min(p.outer[2] - p.outer[0], p.outer[3] - p.outer[1]) >= min_span]
    tabs = []
    for high_x, high_y in ((0, 0), (1, 0), (0, 1), (1, 1)):
        # Each range runs from the round out to the edge of its square.
        spans = [(c + inner, box[k + 2]) if high else (box[k], c - inner)
                 for k, (c, high) in enumerate(zip(centre, (high_x, high_y)))]
        tab = None
        for k, high in enumerate((high_x, high_y)):
            other = spans[1 - k]
            for side in sides:
                gap = side[k] - box[k + 2] if high else box[k] - side[k + 2]
                if not -1e-6 <= gap <= clearance + SMALL_OVERHANG:
                    continue
                if side[1 - k] > other[0] + SMALL_OVERHANG or side[3 - k] < other[1] - SMALL_OVERHANG:
                    continue
                reach = [list(span) for span in spans]
                reach[k][high] += (gap + TAB_OVERLAP) * (1 if high else -1)
                tab = SupportPatch((reach[0][0], reach[1][0], reach[0][1], reach[1][1]), tab=True)
                break
            if tab is not None:
                break
        if tab is None:
            return None
        tabs.append(tab)
    return tabs


def scaffold_with_clearance(scaffold, bricks, st):
    trimmed = trim_scaffold(scaffold, bricks, st)
    tabs = [tab for b in bricks if b.framed for tab in corner_tabs(b, trimmed, st) or ()]
    return trimmed + tabs if tabs else trimmed


def trim_scaffold(scaffold, bricks, st):
    clearance = st["scaffold_side_clearance"]
    if not scaffold or not bricks or clearance <= 0:
        return scaffold
    # Trim the printed support beside the bricks, including its breakaway cap.
    min_span = 0.6 + 0.65 * st["line_width"]
    result = []
    for patch in scaffold:
        trimmed = uncovered_support(bricks, [patch], min_span - 1e-6, clearance)
        if not trimmed:
            # Keep room for at least one scaffold line on narrow supports.
            x0, y0, x1, y1 = patch.outer
            spare_span = min(x1 - x0, y1 - y0) - min_span
            smaller_gap = min(clearance, max(0.0, spare_span / 2))
            trimmed = uncovered_support(bricks, [patch], min_span - 1e-6, smaller_gap)
        result.extend(trimmed)
    return result


def place_in_patch(patch, nx, ny, min_span, far):
    """Seat a brick in a support patch, at the far end on turned levels."""
    x0, y0, x1, y1 = patch.outer
    spots = []
    for start, end, n in ((x0, x1, nx), (y0, y1, ny)):
        rest = end - start - (PITCH * n - 2 * EDGE)
        if abs(rest) <= 1e-6:
            spots.append(start)
        elif 0 < rest <= 2 * SMALL_OVERHANG + 1e-6:
            # Share a small overhang between both sides.
            spots.append(start + rest / 2)
        elif rest >= min_span:
            spots.append(start + rest if far else start)
        else:
            return None
    return Brick(spots[0] - EDGE, spots[1] - EDGE, nx, ny)


def scaffold_brick_candidates(support, sizes, min_span, ends=(False, True)):
    for nx, ny in sizes:
        for patch in support:
            spots = [place_in_patch(patch, nx, ny, min_span, far) for far in ends]
            if spots[-1] == spots[0]:
                spots = spots[:1]
            yield from (brick for brick in spots if brick is not None)


def add_small_bricks(cells, scaffold, st, turned):
    # A small brick can replace part of a support column if it fits under the level above.
    cells = [list(level) for level in cells]
    seeded = []
    min_span = 0.6 + 0.65 * st["line_width"]
    if (2, 2) in parse_sizes(st["brick_sizes"]):
        for i, (level, support) in enumerate(zip(cells, scaffold)):
            if level:
                continue
            brick = next(scaffold_brick_candidates(support, [(2, 2)], min_span, (bool(turned[i]),)), None)
            if brick is not None:
                cells[i] = [brick]
                seeded.append(i + 1)
    if not seeded:
        return None
    return cells, stacked_scaffold(cells, min_span, turned), seeded


def choose_brick_count(layouts, turned, specs, by_layer, last_tower, st, fil_area, budget, tower_limit, tight=1.0):
    sample = {}

    def key_of(s):
        return ("socket" if s.region == "cavity" and s.v < st["socket_depth"] else s.region, s.spacer, s.spacer_top,
                s.first, s.spacer_last, s.spacer_stud_clearance, s.spacer_cap, s.socket_roof, bool(s.socket_entry),
                round(s.stud_tip_inset, 5), lightest_body(s, st))

    for li in sorted(specs):
        s = specs[li]
        sample.setdefault(key_of(s), s)

    def measure(s, cells):
        base = layer_paths(replace(s, fill_density=lightest_body(s, st)), cells, st,
                           st["spacer_interface_density"] if s.spacer_top else st["spacer_density"])
        full = layer_paths(s, cells, st)
        c_lo = LayerJob(base, fil_area).capacity() / max(s.t, 1e-6)
        c_hi = LayerJob(full, fil_area, st["max_hidden_flow"]).capacity() / max(s.t, 1e-6)
        return c_lo, max(c_hi, c_lo)

    # Reuse the measurements for bricks of the same size and layer type.
    table = {}

    def piece_caps(nx, ny, key):
        k = (nx, ny, key)
        if k not in table:
            table[k] = measure(sample[key], [Brick(0.0, 0.0, nx, ny)])
        return table[k]

    def caps(cells):
        lo, hi = {}, {}
        for key, s in sample.items():
            if s.first:
                lo[key], hi[key] = measure(s, cells)
            else:
                lo[key] = sum(piece_caps(b.nx, b.ny, key)[0] for b in cells)
                hi[key] = sum(piece_caps(b.nx, b.ny, key)[1] for b in cells)
        return lo, hi

    opts = sorted({o for (a, b) in parse_sizes(st["brick_sizes"]) for o in ((a, b), (b, a))})
    size_order = 1 if st["prefer_smaller_bricks"] else -1
    ref = next((k for k in sample if k[0] == "socket" and not k[3]), None) or \
        next((k for k in sample if not k[3]), None) or next(iter(sample))

    def shrinking_sets(bricks, far):
        # Shrink or drop one piece at a time. Turned levels keep the far end of each slot.
        state = [(b.nx, b.ny) for b in bricks]
        seq = [list(state)]
        while any(state):
            best = None
            for i, cur in enumerate(state):
                if cur is None:
                    continue
                c0 = piece_caps(cur[0], cur[1], ref)[0]
                smaller = [o for o in opts if o[0] <= cur[0] and o[1] <= cur[1] and o[0] * o[1] < cur[0] * cur[1]]
                for o in smaller + [None]:
                    loss = c0 - (piece_caps(o[0], o[1], ref)[0] if o else 0.0)
                    rank = (loss, size_order * (o[0] * o[1] if o else 0), i)
                    if best is None or rank < best[0]:
                        best = (rank, i, o)
            state[best[1]] = best[2]
            seq.append(list(state))
        seq.reverse()
        return [[Brick(b.x + far * PITCH * (b.nx - size[0]), b.y + far * PITCH * (b.ny - size[1]), *size)
                 for b, size in zip(bricks, sizes) if size] for sizes in seq]

    n_el = max(s.elem for s in specs.values()) + 1
    set_of = [shrinking_sets(bricks, far) for far, bricks in enumerate(layouts)]
    cap_of = [[None] + [caps(cells) for cells in sets[1:]] for sets in set_of]
    steps = [len(set_of[turned[e]]) - 1 for e in range(n_el)]
    N = max(steps)
    min_span = 0.6 + 0.65 * st["line_width"]
    by_elem = {}
    for li, s in specs.items():
        by_elem.setdefault(s.elem, []).append(li)

    def cells_for(counts):
        return [set_of[turned[e]][c] for e, c in enumerate(counts)]

    def elem_cost(e, n):
        if n == 0:
            return True, 0.0, 0.0
        lo, hi = cap_of[turned[e]][n]
        est = finish = 0.0
        for li in by_elem.get(e, []):
            s = specs[li]
            need = sum(b.e_in for b in by_layer.get(li, []))
            k = key_of(s)
            if need > hi[k] * s.t + 1e-6:
                return False, 0.0, 0.0
            use = max(need, lo[k] * s.t)
            est += use
            if li > last_tower:
                finish += use
        return True, est, finish

    need_n = []
    for e in range(n_el):
        m = next((n for n in range(1, steps[e] + 1) if elem_cost(e, n)[0]), steps[e])
        need_n.append(m)

    w = st["line_width"]
    t_ref = min(s.t for s in specs.values())

    rates = {}

    def scaf_rate(cells, density, k=1.0):
        key = tuple(b.outer for b in cells), density, k
        if key not in rates:
            rates[key] = LayerJob(scaffold_paths(cells, 0.0, t_ref, density, w, True),
                                  fil_area, k).capacity() / t_ref if cells else 0.0
        return rates[key]

    def plan_cost(counts):
        est = finish = 0.0
        cells = cells_for(counts)
        for e, support in enumerate(stacked_scaffold(cells, min_span, turned)):
            _, a, f = elem_cost(e, counts[e])
            if support:
                extra = scaf_rate(scaffold_with_clearance(support, cells[e], st), st["scaffold_density"])
                a += extra * sum(specs[li].t for li in by_elem.get(e, []))
            est += a
            finish += f
        return est, finish

    def scaffold_holds(e, counts):
        support = stacked_scaffold(cells_for(counts), min_span, turned)[e]
        if not support:
            return False
        # The scaffold can close its grid on layers with a larger purge.
        rate = scaf_rate(support, 1.0, st["max_hidden_flow"])
        return all(sum(b.e_in for b in by_layer.get(li, [])) <= rate * specs[li].t
                   for li in by_elem.get(e, []))

    def within(counts):
        est, finish = plan_cost(counts)
        counted = est - finish if st["finish_top_block"] else est
        return est <= (budget + finish) * tight and counted <= tower_limit * tight

    chosen = None
    for n in range(N, 0, -1):
        counts = [max(m, math.ceil(n * top / N)) for m, top in zip(need_n, steps)]
        if within(counts):
            chosen = counts
            break
    if chosen is None:
        # Try swapping the lowest-purge levels for scaffold to save filament.
        chosen = list(need_n)
        purge_of = {e: sum(sum(b.e_in for b in by_layer.get(li, [])) for li in by_elem.get(e, []))
                    for e in range(n_el)}
        for e in sorted(range(n_el - 1), key=lambda q: purge_of[q]):
            if within(chosen):
                break
            trial = chosen[:]
            trial[e] = 0
            if scaffold_holds(e, trial):
                chosen = trial
    if os.environ.get("BRICKTOWER_DEBUG"):
        print(f"budget {budget:.0f} mm, bricks available {N}", file=sys.stderr)
        for e in range(n_el):
            purge = sum(sum(b.e_in for b in by_layer.get(li, [])) for li in by_elem.get(e, []))
            worst = max(by_elem.get(e, [0]), key=lambda li: sum(b.e_in for b in by_layer.get(li, [])))
            row = " ".join(f"n{n}:{'ok' if elem_cost(e, n)[0] else '--'}/{elem_cost(e, n)[1]:.0f}"
                           for n in range(1, steps[e] + 1))
            print(f"  level {e}: purge {purge:.0f} mm, peak layer {sum(b.e_in for b in by_layer.get(worst, [])):.1f} mm "
                  f"({key_of(specs[worst])[0]}), needs {need_n[e]}, uses {chosen[e]} | {row}", file=sys.stderr)
    elem_cells = [list(level) for level in cells_for(chosen)]
    return elem_cells, stacked_scaffold(elem_cells, min_span, turned)


def elem_label(e):
    if e.get("pieces", 1) == 0:
        return "scaffold"
    theme = e.get("theme", "rect")
    if theme == "slope":
        return "slope"
    if theme == "corner":
        return "corner slope"
    if theme in ("round", "round_4x4"):
        return "round " + e["kind"]
    return e["kind"]


def _describe(level_cells, elements):
    layouts = [Counter(f"{min(b.nx, b.ny)}x{max(b.nx, b.ny)}" for b in cells) for cells in level_cells if cells]
    if layouts and all(layout == layouts[0] for layout in layouts):
        kinds = layouts[0]
        brick_desc = ", ".join(f"{n} x {k}" for k, n in kinds.most_common()) + " per level"
    else:
        brick_desc = "mixed sizes across levels" if layouts else "scaffold only"
    stack = []
    for e in elements:
        if e["pieces"] == 0:
            stack.append("scaffold only")
        else:
            state = "" if e["complete"] else ", unfinished"
            stack.append(f"{elem_label(e)} (socket plate{state})")
    elem_desc = ", ".join(stack)
    return brick_desc, elem_desc


def describe_piece_levels(elements, elem_cells):
    levels = []
    totals = Counter()
    for level, (element, cells) in enumerate(zip(elements, elem_cells), 1):
        counts = Counter()
        for piece in theme_pieces(cells, element["theme"]):
            kind = element["kind"]
            if piece.shape == "slope":
                kind = "45° slope"
            elif piece.shape == "corner":
                kind = "45° corner slope"
            elif piece.shape == "round":
                kind = "round " + kind
            width, length = sorted((piece.nx, piece.ny))
            counts[f"{width}×{length} {kind}"] += 1
        totals.update(counts)
        if counts:
            unfinished = " (unfinished)" if not element["complete"] else ""
            levels.append((level, [f"{count} × {label}{unfinished}" for label, count in counts.items()]))
        else:
            levels.append((level, ["Scaffold only"]))
    return levels, totals


class TowerPlan(NamedTuple):
    jobs: dict[int, tuple[list[Path], float]]
    bricks: list[list[Brick]]
    worst: tuple[float, int]
    total: float
    allowed: float
    scaffold: list[list[Brick | SupportPatch]]
    counted: float
    turned: list[int]


def process_gcode(text: str, raw_settings: dict | None = None, config_lookup=None):
    room = []
    try:
        return _process_gcode(text, raw_settings, config_lookup, room=room)
    except Skip as e:
        if not e.needs_room or not room:
            raise
        # Keep the slicer's tower size unless the bricks don't fit in it.
        steps, why = room[0]()
        for step in steps:
            try:
                return _process_gcode(text, raw_settings, config_lookup, auto_grow=step)
            except Skip as retry:
                if retry.needs_room:
                    why = f"Growing the tower by {step:.2f} mm per side still didn't make enough room."
                else:
                    why = f"Growing the tower by {step:.2f} mm per side makes room, but it was skipped: {retry}."
                    if retry.next_step:
                        why += f" {retry.next_step}"
        e.details = f"{e.details} {why}".strip()
        raise


def _process_gcode(text, raw_settings, config_lookup, *, auto_grow=0.0, room=None):
    st = load_settings(raw_settings)
    if not st["enabled"]:
        raise Skip("OrcaBricks is turned off for this export",
                   next_step="Turn on Build bricks from the prime tower in OrcaBricks settings.")
    lines = text.splitlines(keepends=True)
    if MARK in text:
        raise Skip("file was already processed")

    # Read the original G-code before deciding what to replace.
    cfg = {}
    for ln in lines:
        if ln.startswith(";") and "=" in ln:
            m = CONFIG_RE.match(ln)
            if m:
                cfg.setdefault(m.group(1), m.group(2))
    def conf(key, default=None):
        if key in cfg:
            return cfg[key]
        if config_lookup:
            try:
                v = config_lookup(key)
                if v is not None:
                    return str(v)
            except Exception:
                pass
        return default

    per_tool = str(conf("single_extruder_multi_material", "1")).strip() == "0"
    extend_top = st["finish_top_block"]
    use_stock_finish = not st.get("_stop_at_last_purge", False)

    def flist(key, default):
        try:
            vals = [float(x) for x in re.split(r"[;,]", conf(key, "") or "") if x.strip()]
        except ValueError:
            vals = []
        return vals or [default]
    st["_ret"] = {"len": flist("retraction_length", 0.8), "speed": flist("retraction_speed", 30.0),
                  "despeed": flist("deretraction_speed", 0.0), "min_travel": flist("retraction_minimum_travel", 1.0),
                  "zhop": flist("z_hop", 0.0)}
    try:
        tv = float(re.split(r"[;,]", conf("travel_speed", "") or "")[0])
        st["_travel_f"] = tv * 60 if tv > 0 else None
    except ValueError:
        st["_travel_f"] = None
    try:
        slicer_brim = float(str(conf("prime_tower_brim_width", "0")).split(",")[0])
    except ValueError:
        slicer_brim = 0.0
    try:
        compensation = float(conf("elefant_foot_compensation", "0"))
        compensation_layers = int(conf("elefant_foot_compensation_layers", "1"))
        st["_socket_mouth_relief"] = max(0.0, compensation) if compensation_layers > 0 else 0.0
    except ValueError:
        st["_socket_mouth_relief"] = 0.0
    if st["brim_loops"] > 0:
        st["_brim_n"] = max(st["brim_loops"], int(round(max(slicer_brim, 0.0) / st["line_width"])))
    else:
        st["_brim_n"] = 0

    # The end G-code starts at the last custom block after the final layer.
    post_at = None
    if extend_top and use_stock_finish:
        last_layer_tag = max((k for k, ln in enumerate(lines) if LAYER_TAG_RE.match(ln.strip())), default=None)
        if last_layer_tag is not None:
            for k in range(len(lines) - 1, last_layer_tag, -1):
                m = FEATURE_RE.match(lines[k].strip())
                if m and m.group(2).strip().lower() == "custom":
                    post_at = k
                    break
    post_abs_xyz = False
    last_model_extrusion = -1
    fan_on = fan_now = None

    orig = Tracker(per_tool)
    feature = ""
    feature_tag = ""
    in_wipe = False
    finish_fw_retracted = False
    wipe_steps = []
    finish_entries = {}
    tag_tower = False
    tag_brim = False
    in_custom = False
    layer = -1
    layers: list[list] = []
    blocks: list[Block] = []
    cur_block: Block | None = None
    tools_used = set()
    last_tool_change = {}
    tool_change_lines = set()
    tower_pts = []
    brim_lines = set()
    block_moves = {}
    custom_lines = set()
    cp_lines = set()
    in_cp = False
    kinds = bytearray(len(lines))

    for idx, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith(";"):
            if LAYER_TAG_RE.match(s):
                layer += 1
                layers.append([None, None])
                feature = ""
            elif layer >= 0 and (m := Z_TAG_RE.match(s)) and layers[layer][0] is None:
                layers[layer][0] = float(m.group(1))
            elif layer >= 0 and (m := H_TAG_RE.match(s)) and layers[layer][1] is None:
                layers[layer][1] = float(m.group(1))
            elif (m := FEATURE_RE.match(s)):
                feature = m.group(2).strip().lower()
                feature_tag = s
            elif WT_START_RE.match(s):
                tag_tower = True
            elif WT_BRIM_START_RE.match(s):
                tag_brim = True
            elif WT_BRIM_END_RE.match(s):
                tag_brim = False
            elif CP_START_RE.match(s):
                in_cp = True
            elif CP_END_RE.match(s):
                in_cp = False
            elif extend_top and s.lstrip("; ") in ("WIPE_START", "WIPE_END"):
                in_wipe = s.endswith("START")
        if CUSTOM_START_RE.match(s):
            in_custom = True
        cmd = parse_cmd(s)
        if cmd and cmd.letter == "T":
            tools_used.add(cmd.num)
            tool_change_lines.add(idx)
            if layer >= 0:
                last_tool_change[layer] = idx
        tower_region = tag_tower or tag_brim or feature in TOWER_FEATURES
        if WT_END_RE.match(s):
            tower_region = True
        if idx == post_at:
            post_abs_xyz = orig.abs_xyz
        elif (post_at is not None and idx < post_at and cmd and cmd.letter == "M"
              and cmd.num in (106, 107) and not cmd.words.get("P", 0)):
            # Remember the part fan so layers printed after the model can use it too.
            fan_now = s.split(";", 1)[0].strip()
            if cmd.num == 106 and cmd.words.get("S", 0) > 0:
                fan_on = fan_now
        mv = orig.feed(cmd)
        if mv and mv["de"] > 0 and mv["has_xy"] and (post_at is None or idx < post_at):
            last_model_extrusion = idx
        if extend_top:
            # Borrow the slicer's completed withdrawal before an ordinary model travel.
            if in_custom or (cmd and cmd.letter == "T"):
                finish_fw_retracted = False
                wipe_steps.clear()
            elif cmd and cmd.letter == "G" and cmd.num in (10, 11):
                finish_fw_retracted = cmd.num == 10 and not cmd.words
                wipe_steps.clear()
            elif mv and mv["de"] > 1e-9:
                wipe_steps.clear()
            elif mv and (mv["de"] < -1e-9 or (in_wipe and mv["has_xy"] and mv["len"] > 1e-6)):
                wipe_steps.append((mv["len"], mv["de"], mv["f"]))
            elif (mv and layer >= 0 and layer not in finish_entries and not tower_region and not in_wipe
                  and orig.abs_xyz and cmd.num in (0, 1) and {"X", "Y"} <= cmd.words.keys()
                  and not mv["has_e"] and mv["ez"] >= mv["sz"] - 1e-6 and mv["len"] > 1e-6):
                if orig.fw_retracted:
                    safe_retract = finish_fw_retracted and abs(orig.retract) < 1e-6
                else:
                    safe_retract = orig.retract < -1e-6 and abs(sum(e for _, e, _ in wipe_steps) - orig.retract) < 1e-6
                if safe_retract:
                    finish_entries[layer] = (idx, mv, feature_tag, tuple(wipe_steps))
        if in_custom:
            pass
        elif not s or (s.startswith(";") and not LAYER_TAG_RE.match(s)):
            kinds[idx] = 1
        elif mv is not None:
            if mv["de"] == 0:
                kinds[idx] = 4 if mv["has_xy"] else (3 if mv["has_z"] else 1)
            elif mv["de"] > 0 and not mv["has_xy"] and not mv["has_z"]:
                kinds[idx] = 2
        elif cmd is not None and cmd.letter == "M" and cmd.num == 73:
            kinds[idx] = 1
        if layer >= 0 and tower_region:
            if cur_block is None or cur_block.layer != layer:
                cur_block = Block(idx, idx + 1, layer)
                blocks.append(cur_block)
            cur_block.end = idx + 1
            if tag_brim:
                brim_lines.add(idx)
            if in_cp:
                cp_lines.add(idx)
            if mv:
                mv["custom"] = in_custom
                mv["brim"] = tag_brim
                mv["cp"] = in_cp
                block_moves[idx] = mv
                if mv["has_xy"] and mv["de"] > 0 and not in_custom and not tag_brim and layer >= 1:
                    tower_pts.append((mv["ex"], mv["ey"]))
            if in_custom:
                custom_lines.add(idx)
        else:
            cur_block = None
        if in_custom:
            custom_lines.add(idx)
        if CUSTOM_END_RE.match(s):
            in_custom = False
        if WT_END_RE.match(s):
            tag_tower = False
            cur_block = cur_block

    if not blocks:
        raise Skip("OrcaBricks couldn't find a prime tower in this file",
                   title="Prime tower missing",
                   next_step="Turn on the prime tower in your slicer. Then slice and export the print again.")

    zs = []
    prev = 0.0
    for L in layers:
        if L[0] is None:
            L[0] = prev + (L[1] or 0.2)
        if L[1] is None:
            L[1] = L[0] - prev if L[0] > prev else 0.2
        zs.append((L[0], L[1]))
        prev = L[0]

    ftypes = [x.strip() for x in re.split(r"[;,]", conf("filament_type", "") or "") if x.strip()]
    used = sorted(tools_used) or [0]
    fams = sorted({material_family(ftypes[t]) for t in used if t < len(ftypes)})
    if not st["allow_mixed_materials"] and len(fams) > 1:
        raise Skip("The print uses different types of filament that may not stick together",
                   title="Mixed filament types",
                   next_step="Use the same type of filament for each colour, then slice and export again.",
                   details="Filament types: " + ", ".join(fams))

    rot = conf("wipe_tower_rotation_angle", "0") or "0"
    try:
        if abs(float(rot.split(",")[0])) > 1e-3:
            raise Skip("OrcaBricks needs the prime tower to be straight on the build plate",
                       title="The prime tower is rotated",
                       next_step="Set the prime tower rotation to 0° in your slicer. Then slice and export again.")
    except ValueError:
        pass

    try:
        fil_d = [float(x) for x in re.split(r"[;,]", conf("filament_diameter", "1.75")) if x.strip()]
    except ValueError:
        fil_d = [1.75]
    fil_area = math.pi * (fil_d[0] / 2) ** 2
    try:
        density = float(re.split(r"[;,]", conf("filament_density", "1.24") or "1.24")[0])
    except ValueError:
        density = 1.24
    if not math.isfinite(density) or density <= 0:
        density = 1.24
    to_g = fil_area * density / 1000.0

    # Measure the tower from its extrusion moves so the bricks use the same area.
    if not tower_pts:
        tower_pts = [(block_moves[i]["ex"], block_moves[i]["ey"]) for i in block_moves
                     if block_moves[i]["de"] > 0 and block_moves[i]["has_xy"] and not block_moves[i]["custom"]
                     and not block_moves[i]["brim"]]
    if not tower_pts:
        raise Skip("The file marks a prime tower, but OrcaBricks couldn't find the lines that print it",
                   next_step="Slice the print with the prime tower enabled and export the G-code again.")
    xs = sorted(p[0] for p in tower_pts)
    ys = sorted(p[1] for p in tower_pts)
    g = st["footprint_grow"] + auto_grow
    foot = (xs[0] - g, ys[0] - g, xs[-1] + g, ys[-1] + g)
    fw, fh = foot[2] - foot[0], foot[3] - foot[1]
    sizes = parse_sizes(st["brick_sizes"])
    prefer_smaller = st["prefer_smaller_bricks"]
    packing = fw + 2 * EDGE, fh + 2 * EDGE, sizes, st["brick_gap"]
    cells = pack_bricks(*packing, prefer_smaller=prefer_smaller)
    brim = st["_brim_n"] * st["line_width"]

    def growth_steps():
        # Only try sizes that make room for more studs, then the full allowance.
        limit = MAX_AUTO_GROW - max(0.0, g)
        studs = sum(nx * ny for _, _, nx, ny in cells)
        steps = []
        for k in range(1, int(limit / AUTO_GROW_STEP + 1e-6) + 1):
            step = k * AUTO_GROW_STEP
            trial = pack_bricks(fw + 2 * (EDGE + step), fh + 2 * (EDGE + step), sizes, st["brick_gap"])
            count = sum(nx * ny for _, _, nx, ny in trial)
            if count > studs:
                studs = count
                steps.append(step)
        if not steps:
            return [], f"Growing the tower by up to {MAX_AUTO_GROW:g} mm per side wouldn't fit more studs."
        if limit > steps[-1] + 1e-6:
            steps.append(limit)

        beds = [p for key in ("printable_area", "bed_shape", "extruder_printable_area")
                for p in parse_areas(conf(key, ""))]
        if not beds:
            return [], "The tower couldn't grow because the file doesn't give the bed size."
        blocked = [p for key in ("bed_exclude_area", "wrapping_exclude_area") for p in parse_areas(conf(key, ""))]

        def on_bed(step):
            r = grow_rect(foot, step + brim)
            return (all(rect_in_area(r, p) for p in beds)
                    and not any(min(x for x, _ in p) < r[2] and max(x for x, _ in p) > r[0]
                                and min(y for _, y in p) < r[3] and max(y for _, y in p) > r[1] for p in blocked))

        on_plate = [step for step in steps if on_bed(step)]
        if not on_plate:
            return [], "The tower couldn't grow because it's too close to the edge of the bed."

        # The tower brim only matters on the first layer.
        def reach(layer_no, step):
            return step + AUTO_GROW_CLEARANCE + (brim if layer_no <= 0 else 0.0)

        nearby = []
        tracker = Tracker(per_tool)
        layer_no = -1
        for idx, ln in enumerate(lines):
            if ln.startswith(";"):
                if LAYER_TAG_RE.match(ln.strip()):
                    layer_no += 1
                continue
            mv = tracker.feed(parse_cmd(ln.strip()))
            if not mv or mv["de"] <= 0 or not mv["has_xy"] or idx in block_moves or idx in custom_lines:
                continue
            # No point on an arc is further than half its length from the nearer end.
            spare = mv["len"] / 2 if mv["arc"] else 0.0
            line = mv["sx"], mv["sy"], mv["ex"], mv["ey"]
            if seg_hits_rect(grow_rect(foot, reach(layer_no, on_plate[-1]) + spare), *line):
                nearby.append((layer_no, spare, line))
        steps = [step for step in on_plate
                 if not any(seg_hits_rect(grow_rect(foot, reach(n, step) + spare), *line) for n, spare, line in nearby)]
        return steps, "" if steps else "The tower couldn't grow because the model is too close to it."

    if room is not None:
        room.append(growth_steps)
    if not cells:
        enabled_sizes = ", ".join(f"{nx}×{ny}" for nx, ny in sizes)
        next_step = "Make the prime tower wider. Then slice and export again."
        if (1, 1) not in sizes:
            next_step = "Enable a smaller brick size or make the prime tower wider. Then slice and export again."
        raise Skip("There isn't enough room for any of the brick sizes you enabled",
                   title="Prime tower is too small",
                   next_step=next_step,
                   details=f"Tower area: {fw:.1f} × {fh:.1f} mm. Enabled brick sizes: {enabled_sizes}.",
                   needs_room=True)

    def place_bricks(layout):
        px1 = max(x + PITCH * nx for (x, y, nx, ny) in layout)
        py1 = max(y + PITCH * ny for (x, y, nx, ny) in layout)
        ox = foot[0] - EDGE + (fw + 2 * EDGE - px1) / 2
        oy = foot[1] - EDGE + (fh + 2 * EDGE - py1) / 2
        placed = [Brick(ox + x, oy + y, nx, ny) for (x, y, nx, ny) in layout]
        bounds = (min(b.outer[0] for b in placed) - brim - 1.0, min(b.outer[1] for b in placed) - brim - 1.0,
                  max(b.outer[2] for b in placed) + brim + 1.0, max(b.outer[3] for b in placed) + brim + 1.0)
        return placed, bounds

    bricks, guard = place_bricks(cells)
    standard_cells = pack_bricks(*packing) if prefer_smaller else cells
    backup_layout = place_bricks(standard_cells) if standard_cells != cells else None
    backup_guard = backup_layout[1] if backup_layout else guard
    claim = (min(foot[0], guard[0], backup_guard[0]) - 2.0, min(foot[1], guard[1], backup_guard[1]) - 2.0,
             max(foot[2], guard[2], backup_guard[2]) + 2.0, max(foot[3], guard[3], backup_guard[3]) + 2.0)

    has_cp = bool(cp_lines)

    def classify(mv):
        # Keep printer commands and recover the purge separately from tower fill.
        if mv["custom"]:
            return "keep"
        if mv["has_xy"]:
            if mv["brim"] or in_rect(claim, mv["ex"], mv["ey"]):
                if mv["de"] < 0:
                    return "retract"
                if mv["de"] == 0:
                    return "drop"
                required = not mv["brim"] and (mv["cp"] or not has_cp)
                return "pour" if required else "filler"
            return "keep"
        if mv["has_e"] and not mv["has_z"]:
            return "keep"
        if mv["has_z"]:
            if mv["ez"] > mv["sz"] + 1e-6:
                return "keep"
            return "zdrop" if in_rect(claim, mv["sx"], mv["sy"]) else "keep"
        return "keep"

    tag_end_re = re.compile(r"^;\s*(WIPE_TOWER_END|WIPE_TOWER_BRIM_END|CP .* END)\b")
    for b in blocks:
        last_rel = None
        for i in range(b.start, b.end):
            mv = block_moves.get(i)
            if mv and classify(mv) == "pour" and mv["eff"] > 0:
                b.e_in += mv["eff"]
                b.last_extrusion = i
            if mv and mv["has_xy"] and mv["de"] > 0 and classify(mv) in ("pour", "filler"):
                b.last_print = i
            if (mv and classify(mv) != "keep") or tag_end_re.match(lines[i].strip()):
                last_rel = i
        if last_rel is not None:
            b.end = last_rel + 1
        b.empty = last_rel is None
    blocks = [b for b in blocks if not b.empty]
    # Some slicers put the move to the tower just before its start tag.
    prev_end = 0
    for b in sorted(blocks, key=lambda q: q.start):
        k, first, n = b.start - 1, b.start, 0
        while k >= prev_end and n < 400 and kinds[k] in (1, 2, 3, 4):
            if kinds[k] != 1:
                first = k
            k -= 1
            n += 1
        if first < b.start:
            b.start = first
            b.pre = True
        prev_end = b.end

    # OrcaSlicer 2.6 unloads the last tool at the end of the print, even when the tower stopped
    # lower down. That short line isn't a tower layer and would string in the air above the bricks.
    unload = max(blocks, key=lambda q: q.start, default=None)
    if (unload is not None and unload.last_extrusion >= 0 and unload.last_extrusion in cp_lines
            and last_model_extrusion <= unload.last_extrusion
            and not any(unload.start <= i < unload.end for i in tool_change_lines)
            and unload.layer > max((b.layer for b in blocks if b is not unload and b.last_print >= 0), default=unload.layer) + 1):
        for i in range(unload.start, unload.end):
            cp_lines.discard(i)
            if i in block_moves:
                block_moves[i]["cp"] = False
        unload.e_in = 0.0
        unload.last_extrusion = unload.last_print = -1

    last_tower = max((b.layer for b in blocks if b.e_in > 0), default=0)
    stock_layers = {b.layer for b in blocks if b.last_print >= 0}
    for li in range(last_tower + 1):
        if li not in stock_layers:
            raise Skip("The prime tower needs to print on each layer to support the bricks above it",
                       title="The prime tower skips layers",
                       next_step="Set the prime tower to print on every layer, then slice and export again.",
                       details=f"First missing tower layer: {li + 1}.")
    by_layer = {}
    for b in blocks:
        by_layer.setdefault(b.layer, []).append(b)

    try:
        profile_z_offset = float(conf("z_offset", "0"))
    except (TypeError, ValueError):
        profile_z_offset = 0.0
    z_offset = 0.0
    if profile_z_offset and math.isfinite(profile_z_offset):
        # Some exports keep nominal Z in the layer comments and shift the actual moves.
        stock_z_lengths = Counter()
        for block in by_layer.get(0, ()):
            for idx in range(block.start, block.end):
                mv = block_moves.get(idx)
                if (mv and mv["eff"] > 1e-9 and mv["len"] > 1e-6 and abs(mv["sz"] - mv["ez"]) < 1e-6
                        and classify(mv) in ("pour", "filler")):
                    stock_z_lengths[round(mv["ez"], 4)] += mv["len"]
        if stock_z_lengths:
            stock_z = stock_z_lengths.most_common(1)[0][0]
            observed_offset = stock_z - zs[0][0]
            offset_error = abs(observed_offset - profile_z_offset)
            if offset_error <= 0.0006 and offset_error < abs(observed_offset):
                z_offset = profile_z_offset

    manual_z_offset = st["tower_z_offset"]
    first_layer_z = zs[0][0]
    eased_z_offset = manual_z_offset < 0 and 0 < first_layer_z < Z_OFFSET_LAYER - 1e-6
    if eased_z_offset:
        # A thin first layer has less room to squash.
        manual_z_offset *= first_layer_z / Z_OFFSET_LAYER
    tower_z_offset = z_offset + manual_z_offset
    if manual_z_offset < 0:
        stock_first_z = first_layer_z + z_offset
        if (round(first_layer_z + manual_z_offset, 3) <= 0
                or (stock_first_z > 0 and round(first_layer_z + tower_z_offset, 3) <= 0)):
            raise Skip("This adjustment puts the tower's first layer too close to the bed",
                       title="Tower Z offset is too low",
                       next_step="Move Tower Z offset closer to 0 mm, then export again.")

    finish_entries = {
        li: (idx, feature_tag, steps)
        for li, (idx, mv, feature_tag, steps) in finish_entries.items()
        if li > last_tower and li not in stock_layers
        and not seg_hits_rect(claim, mv["sx"], mv["sy"], mv["ex"], mv["ey"])
        and not any(b.start <= idx < b.end for b in by_layer.get(li, ()))
    }
    max_layer = last_tower
    if use_stock_finish:
        while max_layer + 1 in stock_layers or max_layer + 1 in finish_entries:
            max_layer += 1
    min_t = min(t for (_, t) in zs[: last_tower + 1]) if zs else 0.2
    min_layer_height = max(flist("min_layer_height", 0.08))
    # OrcaSlicer uses three quarters of the nozzle when the printer leaves this at zero.
    max_layer_height = min(h if h > 0 else 0.75 * min(flist("nozzle_diameter", 0.4))
                           for h in flist("max_layer_height", 0.0))
    # Scale down the breakaway gaps on finer layers. The flat underside of a brick
    # snaps off more easily than a spacer wrapped around studs, so it has its own gap.
    gap = max(0.0, min(st["breakaway_gap"], 1.5 * min_t))
    under_gap = min(st["underside_gap"], 1.5 * min_t)

    # When the tower reaches the last model layer, finish the top piece after the model is done.
    post_first = len(zs)
    def cools_after_model():
        # Don't print after the model if the nozzle has already started to cool down.
        for k in range(last_model_extrusion, post_at):
            c = parse_cmd(lines[k].strip())
            if c is not None and c.letter == "M" and c.num in (104, 109):
                return True
        return False

    if (post_at is not None and post_abs_xyz and last_model_extrusion >= 0 and not cools_after_model()
            and zs and max_layer == len(zs) - 1):
        try:
            t_post = float(conf("layer_height", "") or zs[-1][1])
        except ValueError:
            t_post = zs[-1][1]
        if not 0.04 <= t_post <= 1.0:
            t_post = min(max(zs[-1][1], 0.04), 1.0)
        n_post = math.ceil((BRICK_H + st["stud_height"] + 2 * max(gap, under_gap) + 1.0) / t_post)
        z_top = zs[-1][0]
        heights = (flist(key, 0.0)[0] for key in ("printable_height", "max_print_height"))
        max_height = next((h for h in heights if math.isfinite(h) and h > 0), None)
        if max_height is not None:
            # Leave room for the nozzle to lift above the finished tower.
            st["_post_first"] = post_first
            st["_post_max_z"] = max_height - tower_z_offset - max(st["z_lift"], 0.15, *st["_ret"]["zhop"])
        zs.extend((z_top + t_post * (k + 1), t_post) for k in range(n_post))
        max_layer = len(zs) - 1

    late_tool_changes = set()
    for li, change_at in last_tool_change.items():
        group = by_layer.get(li)
        if group and change_at >= max(group[-1].last_extrusion, group[-1].start):
            late_tool_changes.add(li)
    budget_e = sum(mv["eff"] for mv in block_moves.values() if mv["has_xy"] and not mv["custom"])
    extra_percent = st["extra_filament_percent"]
    retained_e = 0.0
    tower_limit = math.inf
    if extra_percent is not None:
        # Stock motions we keep also count against the user's tower limit.
        retained_e = sum(mv["eff"] for mv in block_moves.values()
                         if mv["has_xy"] and not mv["custom"] and classify(mv) == "keep")
        tower_limit = budget_e * (1 + extra_percent / 100) - retained_e

    def cap_overrun(counted):
        return max(0.0, counted - tower_limit - 1e-6) if extra_percent is not None else 0.0

    socket_depth = st["socket_depth"]
    spacer_density = st["spacer_density"]
    interface_density = st["spacer_interface_density"]
    purge_by_layer = {li: sum(b.e_in for b in group) for li, group in by_layer.items()}

    def need_of(li):
        return purge_by_layer.get(li, 0.0)

    def cap_of(paths, k=1.0):
        return LayerJob(paths, fil_area, k).capacity()

    capacities = {}

    def height_layer_cost(spec):
        socket_layer = spec.region == "cavity" and spec.v < socket_depth
        key = (spec.region, socket_layer, round(spec.t, 6), spec.idx % 2, spec.deck_n % 2,
               spec.first, spec.spacer, spec.spacer_top, spec.spacer_last, spec.spacer_stud_clearance,
               spec.spacer_cap, spec.socket_roof, bool(spec.socket_entry), round(spec.stud_tip_inset, 5),
               spec.spacer_z - spec.z >= spec.t - 1e-6, lightest_body(spec, st))
        if key not in capacities:
            min_paths = layer_paths(replace(spec, fill_density=lightest_body(spec, st)), bricks, st,
                                    interface_density if spec.spacer_top else spacer_density)
            max_paths = layer_paths(spec, bricks, st)
            capacities[key] = cap_of(min_paths), cap_of(max_paths, st["max_hidden_flow"])
        low, high = capacities[key]
        need = need_of(spec.idx)
        return max(0.0, need - high), max(need, low)

    def fit_height(li, socket, t):
        # Find the layer height these bricks need to take the purge.
        key = "height", socket, li % 2, round(t, 6)
        if key not in capacities:
            v = socket_depth / 2 if socket else socket_depth + 3 * t
            paths = layer_paths(LayerSpec(li, t, t, "cavity", 0, False, False, False, 0.0, 0, "", v), bricks, st)
            room = cap_of(paths)
            if socket:
                flow = min(SOCKET_FLOW_TARGET, st["max_hidden_flow"])
                room += cap_of([p for p in paths if p.kind in INTERNAL_KINDS]) * (flow - 1.0)
            capacities[key] = room
        room = capacities[key]
        lowest = min(0.9 * t, max(MIN_LAYER_SCALE * t, min_layer_height))
        highest = max(t, min(MAX_LAYER_SCALE * t, max_layer_height)) if socket else t
        return min(highest, max(lowest, t * need_of(li) / room)) if room > 0 else t

    def fit_density(need, lightest, paths_at):
        # Use the lightest fill that can take this layer's purge.
        p_lo = paths_at(lightest)
        c_lo = cap_of(p_lo)
        if need <= c_lo + 1e-9:
            return p_lo
        p_hi = paths_at(1.0)
        c_hi = cap_of(p_hi)
        if c_hi <= c_lo + 1e-9:
            return p_hi
        d = lightest + (1.0 - lightest) * (need - c_lo) / (c_hi - c_lo)
        if d >= 0.97:
            return p_hi
        return paths_at(min(1.0, max(lightest, d * 1.03)))

    def reserve_surfaces(paths, need, flow, z, *, keep_backing):
        if not paths:
            return paths
        # Count only paths at the brick's height. Spacers print above it.
        base = [(i, p) for i, p in enumerate(paths) if p.z == z and not p.after_purge]
        spare = cap_of([p for _, p in base], flow) - need
        if spare <= 1e-9:
            return paths
        priority = {"socket": 0, "stud": 0, "wall": 1}
        candidates = [(i, p) for i, p in base if p.surface]
        if keep_backing:
            # Socket entrances still need their inner walls before the strips.
            backing = {p.grp for _, p in base if p.kind == "wall" and p.surface is None}
            candidates = [(i, p) for i, p in candidates if p.surface == "wall" and p.grp in backing]
        candidates.sort(key=lambda item: priority[item[1].surface])
        for i, path in candidates:
            cost = cap_of([path], flow)
            if cost <= spare + 1e-9:
                paths[i] = replace(path, after_purge=True)
                spare -= cost
        return paths

    def plan_element(specs, e_layers, pieces, scaffold):
        scaffold = scaffold_with_clearance(scaffold, pieces, st)
        out = {}
        k_worst = (1.0, e_layers[0])
        for li in e_layers:
            spec = specs[li]
            base_spacer = interface_density if spec.spacer_top else spacer_density
            need = need_of(li)
            body = lightest_body(spec, st)

            def draw(spec=spec, spacer_d=base_spacer, settings=st):
                return layer_paths(spec, pieces, settings, spacer_d, scaffold)

            if spec.spacer:
                paths = fit_density(need, base_spacer, lambda d: draw(spacer_d=d))
            elif body < 1.0:
                paths = fit_density(need, body, lambda d: draw(replace(spec, fill_density=d)))
            else:
                paths = draw()
            if scaffold and not spec.spacer and need > cap_of(paths):
                paths = fit_density(need, st["scaffold_density"], lambda d: draw(settings=st | {"scaffold_density": d}))
            cap = cap_of(paths)
            face_e = sum(math.dist(a, b) * bead_area(p.w, p.t) / fil_area for p in paths if p.front_edge is not None
                         for face in [slope_face(p)[0]] for a, b in zip(face, face[1:]))
            ci = cap_of([p for p in paths if p.kind in INTERNAL_KINDS]) if need > cap - face_e + 1e-9 else 0.0
            # Keep the face for one pass if the rest of the layer can take the purge.
            if face_e and li not in late_tool_changes and need <= cap - face_e + ci * (st["max_hidden_flow"] - 1.0):
                cap -= face_e
                paths = list(defer_slope_faces(paths))
            k = 1.0
            if need > cap + 1e-9:
                k = 1.0 + (need - cap) / ci if ci > 0 else float("inf")
            if li not in late_tool_changes and not (spec.first or spec.socket_roof):
                paths = reserve_surfaces(paths, need, k, spec.z, keep_backing=spec.elem_first or bool(spec.socket_entry))
            out[li] = (paths, k)
            if k > k_worst[0]:
                k_worst = (k, li)
        return out, k_worst

    def material_cost(specs, jobs):
        used = {li: cap_of(paths, k) for li, (paths, k) in jobs.items()}
        finish = sum(c for li, c in used.items() if li > last_tower)
        extra = finish
        # Leave room for the socket foundations and bridges.
        for li, (paths, _) in jobs.items():
            spec = specs[li]
            if li > last_tower or not (spec.socket_roof or spec.socket_entry):
                continue
            kinds = {"socket_bridge"} if spec.socket_roof else {"socket_entry", "socket_entry_fill", "socket", "hole"}
            support_e = cap_of([p for p in paths if p.kind in kinds])
            extra += min(support_e, max(0.0, used[li] - need_of(li)))
        total = sum(used.values())
        counted = total - finish if extend_top else total
        return total, extra, counted

    def layout_guard(cells, supports):
        occupied = [b.outer for stack in (cells, supports) for level in stack for b in level]
        return (min(guard[0], min(r[0] for r in occupied) - brim - 1.0),
                min(guard[1], min(r[1] for r in occupied) - brim - 1.0),
                max(guard[2], max(r[2] for r in occupied) + brim + 1.0),
                max(guard[3], max(r[3] for r in occupied) + brim + 1.0))

    def crossed_layout(level):
        """Find a layout whose pieces run across the gaps in this one."""
        if len(level) < 2:
            return level
        limit = max(b.nx * b.ny for b in level)
        allowed = [(a, b) for a, b in sizes if a * b <= limit]

        # A mirrored layout keeps every piece and can be enough to break up the gaps.
        options = [rotate_level(level, foot), *flip_level(level)]
        for axis in "xy":
            key = tuple(allowed), axis
            if key not in packs:
                packs[key] = pack_bricks(*packing[:2], allowed, st["brick_gap"], prefer_smaller=prefer_smaller, long_axis=axis)
            packed = packs[key]
            if packed:
                options.append(place_bricks(packed)[0])
        if prefer_smaller:
            # Small pieces can line up in a corner, so try more layouts, turned and flipped.
            if "mixes" not in packs:
                packs["mixes"] = [place_bricks(items)[0] for items in mix_bricks(*packing)]
            for layout in [level, *packs["mixes"]]:
                if max(b.nx * b.ny for b in layout) <= limit:
                    options += [flipped for turn in (layout, rotate_level(layout, foot)) for flipped in flip_level(turn)]
        # Prefer the fewest separate columns, then the most studs and the fewest pieces.
        return min([level, *options],
                   key=lambda o: (level_groups(level, o), -sum(b.nx * b.ny for b in o), len(o)))

    crossings, packs = {}, {}

    def level_layouts():
        key = tuple((b.x, b.y, b.nx, b.ny) for b in bricks)
        if key not in crossings:
            crossings[key] = crossed_layout(bricks)
        return [bricks, crossings[key]]

    def turned_levels(specs, n_el):
        # A level can only turn if the joint below it has a solid cap.
        capped = {spec.elem for spec in specs.values() if spec.spacer_cap}
        out = [0]
        for e in range(1, n_el):
            out.append(1 - out[-1] if e - 1 in capped else out[-1])
        return out

    def build_plan(schedule, layout=None, **options):
        if layout is not None or not st["alternate_levels"]:
            return plan_stack(schedule, layout, **options)
        specs, elements, notes = schedule
        turned = turned_levels(specs, len(elements))
        if not any(turned):
            return plan_stack(schedule, **options)
        crossed = plan_stack(schedule, turned=turned, **options)
        if not any(constraint_rank(crossed)):
            return crossed
        straight = plan_stack((specs, [dict(e) for e in elements], notes), **options)
        if constraint_rank(straight) < constraint_rank(crossed):
            return plan_stack(schedule, **options)
        return crossed

    def plan_stack(schedule, layout=None, *, top_theme=None, turned=None):
        specs, elements, _ = schedule
        n_el = len(elements)
        turned = turned or [0] * n_el
        if layout is not None:
            elem_cells, scaf_cells = layout

        top_e = n_el - 1
        top_spacer = any(s.spacer for s in specs.values() if s.elem == top_e)
        allow_top_slope = n_el > 1 and elements[-1]["kind"] == "brick" and st["allow_slopes"] and not top_spacer
        first_round = max(1, n_el - max(1, n_el // 3))

        def choose_shape(e_idx, rounds_above):
            cells = elem_cells[e_idx]
            e_layers = sorted(li for li, s in specs.items() if s.elem == e_idx)
            scaf = scaf_cells[e_idx]
            if e_idx == top_e and top_theme is not None:
                pieces = theme_pieces(cells, top_theme)
                return top_theme, pieces, plan_element(specs, e_layers, pieces, scaf), set()
            if e_idx == top_e and allow_top_slope and any(b.nx == 2 or b.ny == 2 for b in cells):
                pieces = theme_pieces(cells, "slope")
                plan = plan_element(specs, e_layers, pieces, scaf)
                if plan[1][0] <= st["max_hidden_flow"]:
                    return "slope", pieces, plan, set()
            lower_round = (e_idx > 0 and e_idx == first_round - 1
                           and any(specs[li].spacer_cap for li in e_layers))
            if (st["allow_round"] and cells and (e_idx >= first_round or lower_round)
                    and (e_idx == top_e or rounds_above)):
                pieces = theme_pieces(cells, "round")
                footprints = {(b.x, b.y, b.nx, b.ny) for b in pieces}
                # Keep the rim around a 1×1 or a clear tie between 2×2 studs.
                limit = (PITCH - st["line_width"]) / 2
                if any(b.nx == 1 for b in pieces):
                    rim = limit - EDGE - 0.1
                    limit = rim * math.cos(math.pi / circle_segments(rim))
                spacer_fits = all(spacer_hole_radius(specs[li], st) < limit for li in e_layers if specs[li].spacer)
                # Keep round pieces above matching footprints so they have support.
                if spacer_fits and rounds_above <= footprints and (not lower_round or rounds_above == footprints):
                    plan = plan_element(specs, e_layers, pieces, scaf)
                    if plan[1][0] <= st["max_hidden_flow"]:
                        return "round", pieces, plan, footprints
            pieces = theme_pieces(cells, "rect")
            return "rect", pieces, plan_element(specs, e_layers, pieces, scaf), set()

        tight = 1.0
        for _ in range((3 if extra_percent is None else 6) if layout is None else 1):
            if layout is None:
                elem_cells, scaf_cells = choose_brick_count(level_layouts(), turned, specs, by_layer, last_tower, st,
                                                            fil_area, budget_e, tower_limit, tight)
            chosen = []
            rounds_above = set()
            # Plan from the top down so round pieces can sit above matching footprints.
            for e_idx in reversed(range(n_el)):
                theme, pieces, planned, rounds_above = choose_shape(e_idx, rounds_above)
                chosen.append((theme, len(pieces), planned))
            jobs = {}
            worst = (1.0, -1)
            for e_idx, (theme, piece_count, (out, k_e)) in enumerate(reversed(chosen)):
                jobs.update(out)
                elements[e_idx]["theme"] = theme
                elements[e_idx]["pieces"] = piece_count
                if k_e[0] > worst[0]:
                    worst = k_e
            # Check the actual filament use and try a tighter layout if needed.
            total, extra, counted = material_cost(specs, jobs)
            allowed = budget_e + extra
            if total <= allowed * 1.01 and not cap_overrun(counted):
                break
            cap_ratio = tower_limit / counted if counted > 0 else math.inf
            tight *= min(allowed / total, cap_ratio) if total > 0 else 1.0
        return TowerPlan(jobs, elem_cells, worst, total, allowed, scaf_cells, counted, turned)

    def refine_plan(selected, result):
        seeds = None if prefer_smaller else add_small_bricks(result.bricks, result.scaffold, st, result.turned)
        if seeds is not None:
            cells, supports, seeded = seeds
            trial_schedule = (selected[0], [dict(e) for e in selected[1]], list(selected[2]))
            trial = build_plan(trial_schedule, (cells, supports), turned=result.turned)
            if extra_percent is None:
                fits_budget = trial.total <= max(result.total, trial.allowed * 1.01) + 1e-6
            else:
                fits_budget = not cap_overrun(trial.counted)
            if trial.worst[0] <= st["max_hidden_flow"] and fits_budget:
                selected, result = trial_schedule, trial
                selected[2].append("added 2x2 bricks on levels " + ", ".join(map(str, seeded)))
        specs, elements, notes = selected
        jobs, elem_cells, worst, total, allowed, scaf_cells, counted, turned = result
        if worst[0] <= st["max_hidden_flow"] and any(not level for level in elem_cells):
            decked = {spec.elem for spec in specs.values() if spec.region == "deck"}
            e_layers = [[] for _ in elements]
            for li in sorted(specs):
                e_layers[specs[li].elem].append(li)
            capped = {specs[li].elem for li, (paths, _) in jobs.items() if any(p.kind == "spacer_cap" for p in paths)}
            levels = [i for i, cells in enumerate(elem_cells)
                      if not cells and elements[i]["complete"] and i in decked
                      and i in capped and (i == 0 or i - 1 in capped)]
            used = size_counts((b.nx, b.ny) for cells in elem_cells for b in cells)

            def size_rank(nx, ny):
                # Prefer smaller bricks starts with the sizes this tower has used least.
                return (used[min(nx, ny), max(nx, ny)], nx * ny) if prefer_smaller else (0, -nx * ny)

            min_span = 0.6 + 0.65 * st["line_width"]
            extra_limit = st["scaffold_brick_extra_g"] / to_g
            original_total = total
            replaced = []
            # Start with the shorter tiers so the allowance can recover more bricks.
            for i in sorted(levels, key=lambda i: (len(e_layers[i]), i)):
                support = scaf_cells[i]
                old_cost, old_extra, old_counted = material_cost(specs, {li: jobs[li] for li in e_layers[i]})
                sizes = sorted({size for a, b in parse_sizes(st["brick_sizes"]) for size in ((a, b), (b, a))},
                               key=lambda size: (size_rank(*size), size))
                best = None
                beside = [elem_cells[j] + scaf_cells[j] for j in (i - 1, i + 1) if 0 <= j < len(elements)]
                # A straight stack needs this too, or the new bricks can line up into separate columns.
                cross = any(turned) or st["alternate_levels"]
                ends = (False, True) if cross else (False,)
                cuts = (not turned[i], bool(turned[i])) if cross else (True,)
                tied = sum(level_groups(support, level) for level in beside)
                for brick, cut in ((b, c) for b in scaffold_brick_candidates(support, sizes, min_span, ends) for c in cuts):
                    area_rank = size_rank(brick.nx, brick.ny)
                    # Once a size works, only compare shapes and positions with the same rank.
                    if best is not None and area_rank > best[0][0]:
                        break
                    remaining = support_below([brick], support, min_span, cut)
                    # Between equal sizes, pick the spot that ties into the levels around it.
                    columns = sum(level_groups([brick, *remaining], level) for level in beside) if cross else 0
                    if columns > tied:
                        continue
                    trial_jobs, (peak, _) = plan_element(specs, e_layers[i], [brick], remaining)
                    if peak > st["max_hidden_flow"]:
                        continue
                    new_cost, new_extra, new_counted = material_cost(specs, trial_jobs)
                    trial_total = total + new_cost - old_cost
                    trial_allowed = allowed + new_extra - old_extra
                    trial_counted = counted + new_counted - old_counted
                    if extra_percent is None:
                        fits_budget = trial_total <= max(original_total, trial_allowed * 1.01) + extra_limit + 1e-6
                    else:
                        fits_budget = not cap_overrun(trial_counted)
                    if not fits_budget:
                        continue
                    rank = (area_rank, columns, trial_total, peak)
                    if best is None or rank < best[0]:
                        best = rank, brick, remaining, trial_jobs, trial_total, trial_allowed, trial_counted
                if best is None:
                    continue
                # The footprint already has support underneath, so only redo this level.
                _, brick, remaining, trial_jobs, total, allowed, counted = best
                jobs.update(trial_jobs)
                elem_cells[i], scaf_cells[i] = [brick], remaining
                used[min(brick.nx, brick.ny), max(brick.nx, brick.ny)] += 1
                elements[i].update(theme="rect", pieces=1)
                replaced.append(i + 1)
            if replaced:
                worst = max(((k, li) for li, (_, k) in jobs.items()), key=lambda item: item[0])
                notes.append("used scaffold space for bricks on levels " + ", ".join(map(str, sorted(replaced))))
        result = TowerPlan(jobs, elem_cells, worst, total, allowed, scaf_cells, counted, turned)
        return selected, result, layout_guard(elem_cells, scaf_cells)

    def constraint_rank(plan):
        return max(0.0, plan.worst[0] - st["max_hidden_flow"]), cap_overrun(plan.counted)

    def loose_joints(plan):
        # Count the gaps that run straight through two levels.
        if not st["alternate_levels"]:
            return 0
        # Small layouts can leave scaffold slivers that are too thin to count as a column.
        thin = 2.0 if prefer_smaller else 0.0
        levels = [cells + [b for b in support if min(b.outer[2] - b.outer[0], b.outer[3] - b.outer[1]) > thin]
                  for cells, support in zip(plan.bricks, plan.scaffold)]
        return sum(level_groups(lower, upper) - 1 for lower, upper in zip(levels, levels[1:]))

    def material_rank(schedule, plan):
        peak, _ = plan.worst
        unfinished = not schedule[1][-1]["complete"]
        excess = max(0.0, plan.total + retained_e - budget_e)
        preference = (unfinished, excess) if extend_top else (excess, unfinished)
        return *constraint_rank(plan), loose_joints(plan), *preference, plan.total, peak

    def waste_rank(schedule, plan):
        specs, elements, _ = schedule
        total = plan.total
        scrap_kinds = {"scaffold", "spacer", "spacer_cap", "brim"}
        scrap = 0.0
        for li, (paths, k) in plan.jobs.items():
            if elements[specs[li].elem]["complete"]:
                paths = [path for path in paths if path.kind in scrap_kinds]
            scrap += cap_of(paths, k)
        # Extra filament should buy at least as much reduction in throwaway material.
        cost = max(0.0, total + retained_e - budget_e) + scrap
        unfinished = not elements[-1]["complete"]
        preference = (unfinished, cost) if extend_top else (cost, unfinished)
        return *constraint_rank(plan), loose_joints(plan), *preference, total

    def special_top(schedule, plan):
        """Name a top level that only works as one shape, so later passes leave it alone."""
        theme, cells = schedule[1][-1]["theme"], plan.bricks[-1]
        wide = len(cells) == 1 and cells[0].nx == cells[0].ny == 4
        return theme if wide or theme == "corner" else None

    def level_options():
        if "options" not in packs:
            packs["options"] = [turn for items in mix_bricks(*packing, fewest=not prefer_smaller)
                                for layout in [place_bricks(items)[0]]
                                for half in (layout, rotate_level(layout, foot)) for turn in (half, *flip_level(half))]
        return packs["options"]

    def try_corner_top(schedule, plan, plan_guard):
        """Cap a 4x4 tower with four corner slopes."""
        specs, elements, notes = schedule
        top = len(elements) - 1
        caps = {spec.elem for spec in specs.values() if spec.spacer_cap}
        across = 4 * PITCH + st["brick_gap"]
        if (top < 1 or elements[top]["kind"] != "brick" or not elements[top]["complete"] or top - 1 not in caps
                or any(s.spacer for s in specs.values() if s.elem == top)
                or (2, 2) not in sizes or min(packing[:2]) < across - 1e-6
                or sum(b.nx * b.ny for b in plan.bricks[top]) > 16):
            return schedule, plan, plan_guard
        step = 2 * PITCH + st["brick_gap"]
        corners = place_bricks([(x, y, 2, 2) for x in (0.0, step) for y in (0.0, step)])[0]
        min_span = 0.6 + 0.65 * st["line_width"]
        below = plan.bricks[top - 1]
        options = [below]
        if below and elements[top - 1]["complete"] and elements[top - 1]["theme"] == "rect" and (top < 2 or top - 2 in caps):
            # Four separate corners can line up with the gaps below, so try other layouts there too.
            covered = sum(b.nx * b.ny for b in below)
            options += [layout for layout in level_options() if sum(b.nx * b.ny for b in layout) >= covered]
        under = [plan.bricks[top - 2] + plan.scaffold[top - 2]] if top > 1 else []
        best = {}
        for n, option in enumerate(options):
            mix = n > 0, tuple(sorted(size_counts((b.nx, b.ny) for b in option).items()))
            score = sum(level_groups(option, level) for level in [corners, *under]), n > 0, len(option)
            if mix not in best or score < best[mix][0]:
                best[mix] = score, option
        for _, option in sorted(best.values(), key=lambda item: item[0])[:4]:
            cells = [*plan.bricks[:top - 1], option, corners]
            supports = stacked_scaffold(cells, min_span, plan.turned)
            trial_schedule = specs, [dict(e) for e in elements], list(notes)
            trial = build_plan(trial_schedule, (cells, supports), top_theme="corner", turned=plan.turned)
            if any(old["theme"] != new["theme"] for old, new in zip(elements[:-1], trial_schedule[1])):
                continue
            if any(constraint_rank(trial)) or loose_joints(trial) > loose_joints(plan):
                continue
            if extra_percent is None and trial.total > max(plan.total, trial.allowed) * 1.01 + 1e-6:
                continue
            return trial_schedule, trial, layout_guard(cells, supports)
        return schedule, plan, plan_guard

    def mix_levels(schedule, plan, plan_guard):
        """Swap the pieces on single levels where it gives the tower a better mix of sizes."""
        specs = schedule[0]
        caps = {spec.elem for spec in specs.values() if spec.spacer_cap}
        min_span = 0.6 + 0.65 * st["line_width"]
        baseline_total = plan.total
        changed = []
        top = len(schedule[1]) - 1
        top_theme = special_top(schedule, plan)
        mixes = {}

        def mix_rank(cells):
            counts = size_counts((b.nx, b.ny) for level in cells for b in level)
            return size_repeats(counts), -sum(counts.values())

        for i in range(len(plan.bricks)):
            element = schedule[1][i]
            current = plan.bricks[i]
            if not current or not element["complete"] or element["theme"] != "rect" or (i == top and top_theme):
                continue
            if (i > 0 and i - 1 not in caps) or (i < top and i not in caps):
                continue
            turn = plan.turned[i]
            if turn not in mixes:
                layouts = [place_bricks(items)[0] for items in mix_bricks(*packing)]
                mixes[turn] = [crossed_layout(layout) for layout in layouts] if turn else layouts
            covered = sum(b.nx * b.ny for b in current)
            trials = []
            for layout in mixes[turn]:
                if sum(b.nx * b.ny for b in layout) >= covered:
                    cells = list(plan.bricks)
                    cells[i] = layout
                    trials.append((mix_rank(cells), cells))
            for rank, cells in sorted(trials, key=lambda trial: trial[0])[:4]:
                if rank >= mix_rank(plan.bricks):
                    break
                supports = stacked_scaffold(cells, min_span, plan.turned)
                trial_schedule = specs, [dict(e) for e in schedule[1]], list(schedule[2])
                trial = build_plan(trial_schedule, (cells, supports), top_theme=top_theme, turned=plan.turned)
                if any(old["theme"] != new["theme"] for old, new in zip(schedule[1], trial_schedule[1])):
                    continue
                if any(constraint_rank(trial)) or loose_joints(trial) > loose_joints(plan):
                    continue
                if extra_percent is None and trial.total > max(baseline_total, trial.allowed) * 1.01 + 1e-6:
                    continue
                schedule, plan, plan_guard = trial_schedule, trial, layout_guard(cells, supports)
                changed.append(i + 1)
                break
        if changed:
            schedule[2].append("mixed the piece sizes on levels " + ", ".join(map(str, changed)))
        return schedule, plan, plan_guard

    def limit_repeats(schedule, plan, plan_guard):
        """Swap pieces on some levels when too many of the pieces are one size."""
        specs, elements, _ = schedule
        percent = st["same_size_percent"]
        caps = {spec.elem for spec in specs.values() if spec.spacer_cap}
        min_span = 0.6 + 0.65 * st["line_width"]
        baseline_total = plan.total
        top = len(elements) - 1
        top_theme = special_top(schedule, plan)
        small = sorted({size for a, b in sizes for size in ((a, b), (b, a))})

        def piece_counts(cells):
            return size_counts((b.nx, b.ny) for level in cells for b in level)

        def excess(cells):
            return same_size_excess(piece_counts(cells), percent)

        if not excess(plan.bricks):
            return schedule, plan, plan_guard
        layouts = level_options()
        changed = set()
        # Keep the big pieces at the bottom, where the tower needs to hold on to the bed.
        for i in [*range(top, -1, -1)] * 2:
            over = excess(plan.bricks)
            if not over:
                break
            current = plan.bricks[i]
            if not current or not elements[i]["complete"] or elements[i]["theme"] != "rect" or (i == top and top_theme):
                continue
            if (i > 0 and i - 1 not in caps) or (i < top and i not in caps):
                continue
            covered = sum(b.nx * b.ny for b in current)
            options = [layout for layout in layouts if sum(b.nx * b.ny for b in layout) >= covered]
            # A level with scaffold may only have room to swap a single piece for a smaller one.
            for k, b in enumerate(current):
                options += [[*current[:k], replace(b, x=b.x + far * PITCH * (b.nx - nx), y=b.y + far * PITCH * (b.ny - ny),
                                                   nx=nx, ny=ny), *current[k + 1:]]
                            for nx, ny in small if nx <= b.nx and ny <= b.ny and nx * ny < b.nx * b.ny for far in (0, 1)]
            beside = [plan.bricks[j] + plan.scaffold[j] for j in (i - 1, i + 1) if 0 <= j <= top]
            best = {}
            for option in options:
                cells = [*plan.bricks[:i], option, *plan.bricks[i + 1:]]
                if excess(cells) >= over:
                    continue
                area = {(nx, ny): n * nx * ny for (nx, ny), n in piece_counts(cells).items()}
                # Lose the fewest studs, then spread the area over more sizes without adding tiny pieces for little gain.
                rank = (max(0, covered - sum(b.nx * b.ny for b in option)), round(size_repeats(area), 2), len(option))
                score = rank, sum(level_groups(option, level) for level in beside)
                mix = tuple(sorted(size_counts((b.nx, b.ny) for b in option).items()))
                if mix not in best or score < best[mix][0]:
                    best[mix] = score, cells
            for _, cells in sorted(best.values(), key=lambda item: item[0])[:6]:
                supports = stacked_scaffold(cells, min_span, plan.turned)
                trial_schedule = specs, [dict(e) for e in elements], list(schedule[2])
                trial = build_plan(trial_schedule, (cells, supports), top_theme=top_theme, turned=plan.turned)
                if any(old["theme"] != new["theme"] for old, new in zip(elements, trial_schedule[1])):
                    continue
                if any(constraint_rank(trial)) or loose_joints(trial) > loose_joints(plan):
                    continue
                if extra_percent is None and trial.total > max(baseline_total, trial.allowed) * 1.01 + 1e-6:
                    continue
                schedule, plan, plan_guard = trial_schedule, trial, layout_guard(cells, supports)
                elements = schedule[1]
                changed.add(i + 1)
                break
        if changed:
            schedule[2].append("limited repeats of one size on levels " + ", ".join(map(str, sorted(changed))))
        return schedule, plan, plan_guard

    def add_rounds(schedule, plan, plan_guard):
        """Turn some 2x2 and 1x1 bricks into rounds where scaffold can hold up the corners above them."""
        specs, elements, notes = schedule
        jobs, total, allowed, counted = dict(plan.jobs), plan.total, plan.allowed, plan.counted
        cells, supports = [list(level) for level in plan.bricks], list(plan.scaffold)
        caps = {spec.elem for spec in specs.values() if spec.spacer_cap}
        decked = {spec.elem for spec in specs.values() if spec.region == "deck"}
        e_layers = [[] for _ in elements]
        for li in sorted(specs):
            e_layers[specs[li].elem].append(li)
        min_span = 0.6 + 0.65 * st["line_width"]
        cross = any(plan.turned) or st["alternate_levels"]
        # Leave the bed level alone, and start where the purge is lightest.
        levels = [i for i in range(1, len(elements) - 1)
                  if cells[i] and elements[i]["complete"] and elements[i]["theme"] == "rect"
                  and i in decked and i in caps and i - 1 in caps]
        levels.sort(key=lambda i: (max(need_of(li) / specs[li].t for li in e_layers[i]), i))
        changed = set()

        def spots(piece, space):
            # Try the current spot first, then the ends and the middle of each free area.
            found = [(piece.x, piece.y)]
            size = piece.outer[2] - piece.outer[0]
            for patch in space:
                x0, y0, x1, y1 = patch.outer
                if min(x1 - x0, y1 - y0) >= size - 1e-6:
                    found += [(x - EDGE, y - EDGE) for x in (x0, (x0 + x1 - size) / 2, x1 - size)
                              for y in (y0, (y0 + y1 - size) / 2, y1 - size)]
            return list(dict.fromkeys((round(x, 4), round(y, 4)) for x, y in found))

        for n in (2, 1):
            # Keep about half of them square.
            left = math.ceil(sum(b.nx == b.ny == n and b.shape == "rect" for level in cells for b in level) / 2)
            for i in levels:
                for piece in [b for b in cells[i] if b.nx == b.ny == n and not b.framed]:
                    if left <= 0:
                        break
                    others = [b for b in cells[i] if b is not piece]
                    above = cells[i + 1] + supports[i + 1]
                    beside = [cells[j] + supports[j] for j in (i - 1, i + 1)]
                    tied = sum(level_groups(cells[i] + supports[i], level) for level in beside)
                    old_cost, old_extra, old_counted = material_cost(specs, {li: jobs[li] for li in e_layers[i]})
                    best = None
                    for cut in (not plan.turned[i], bool(plan.turned[i])) if cross else (True,):
                        for x, y in spots(piece, support_below(others, above, min_span, cut)):
                            trial = replace(piece, x=x, y=y, shape="round", framed=True)
                            level = [*others, trial]
                            remaining = support_below(level, above, min_span, cut)
                            if corner_tabs(trial, trim_scaffold(remaining, level, st), st) is None:
                                continue
                            columns = sum(level_groups(level + remaining, other) for other in beside)
                            if columns > tied:
                                continue
                            trial_jobs, (peak, _) = plan_element(specs, e_layers[i], level, remaining)
                            if peak > max(1.0, plan.worst[0]):
                                continue
                            new_cost, new_extra, new_counted = material_cost(specs, trial_jobs)
                            trial_total = total + new_cost - old_cost
                            trial_allowed = allowed + new_extra - old_extra
                            trial_counted = counted + new_counted - old_counted
                            if extra_percent is None:
                                fits_budget = trial_total <= max(plan.total, trial_allowed * 1.01) + 1e-6
                            else:
                                fits_budget = not cap_overrun(trial_counted)
                            rank = columns, trial_total, peak
                            if fits_budget and (best is None or rank < best[0]):
                                best = rank, level, remaining, trial_jobs, trial_total, trial_allowed, trial_counted
                    if best is None:
                        continue
                    _, cells[i], supports[i], trial_jobs, total, allowed, counted = best
                    jobs.update(trial_jobs)
                    changed.add(i)
                    left -= 1
        if not changed:
            return schedule, plan, plan_guard
        elements = [dict(e) for e in elements]
        for i in changed:
            if all(b.framed for b in cells[i]):
                elements[i]["theme"] = "round"
        notes = [*notes, "made rounds on levels " + ", ".join(str(i + 1) for i in sorted(changed))]
        worst = max(((k, li) for li, (_, k) in jobs.items()), key=lambda item: item[0])
        plan = TowerPlan(jobs, cells, worst, total, allowed, supports, counted, plan.turned)
        return (specs, elements, notes), plan, layout_guard(cells, supports)

    large_plate_themes = []
    if st["allow_plates"] and min(fw, fh) >= PITCH * 4 - 2 * EDGE:
        if st["allow_round_4x4_plates"]:
            large_plate_themes.append("round_4x4")
        if st["allow_4x4_plates"]:
            large_plate_themes.append("rect")

    def try_large_top_plate(schedule, base_layout, reference):
        specs, elements, notes = schedule
        top = len(elements) - 1
        if elements[top]["kind"] != "plate" or not elements[top]["complete"]:
            return None
        if not any(s.elem == top and s.region == "deck" for s in specs.values()):
            return None
        if top and not any(s.elem == top - 1 and s.spacer_cap for s in specs.values()):
            return None

        plate = Brick((foot[0] + foot[2]) / 2 - PITCH * 2, (foot[1] + foot[3]) / 2 - PITCH * 2, 4, 4)
        cells = list(base_layout.bricks)
        cells[top] = [plate]
        min_span = 0.6 + 0.65 * st["line_width"]
        # Support the whole plate footprint from the layer below down to the bed.
        supports = stacked_scaffold(cells, min_span, base_layout.turned)

        line_width = st["line_width"]
        socket_r = st["stud_diameter"] / 2 + st["stud_clearance"]
        round_fits = math.hypot(1.5 * PITCH, 0.5 * PITCH) + socket_r + line_width <= ROUND_4X4_RADIUS
        for theme in large_plate_themes:
            if theme == "round_4x4" and not round_fits:
                continue
            trial_schedule = specs, [dict(e) for e in elements], list(notes)
            trial = build_plan(trial_schedule, (cells, supports), top_theme=theme, turned=base_layout.turned)
            if any(constraint_rank(trial)):
                continue
            if extra_percent is None and trial.total > max(reference.total, trial.allowed * 1.01) + 1e-6:
                continue
            return trial_schedule, trial, layout_guard(cells, supports)
        return None

    def select_plan(end_layer, planning_limit, settings):
        selected = plan_layers(zs, last_tower, end_layer, settings, gap, under_gap, fit_height, planning_limit=planning_limit)
        if not selected[0]:
            raise Skip("OrcaBricks couldn't find enough layers to make a brick stack")
        alternate = None
        if st["allow_medium_bricks"]:
            alternate = plan_layers(zs, last_tower, end_layer, settings, gap, under_gap, fit_height, height_layer_cost, planning_limit)
        compare = alternate is not None and alternate[0] and alternate[1] != selected[1]
        result = build_plan(selected)
        if compare:
            trial = build_plan(alternate)
            if material_rank(alternate, trial) < material_rank(selected, result):
                selected, result = alternate, trial

        selected, result, selected_guard = refine_plan(selected, result)
        # Give full and medium bricks another look when the planner stacks several plates.
        plates = sum(e["kind"] == "plate" for e in selected[1][:-1])
        if st["allow_medium_bricks"] and (plates > 1 or (plates and cap_overrun(result.counted))):
            taller = plan_layers(zs, last_tower, end_layer, settings, gap, under_gap, fit_height, height_layer_cost, planning_limit,
                                 plates_between_levels=False)
            if taller[0]:
                trial_schedule, trial, trial_guard = refine_plan(taller, build_plan(taller))
                if waste_rank(trial_schedule, trial) < waste_rank(selected, result):
                    selected, result, selected_guard = trial_schedule, trial, trial_guard
        if large_plate_themes:
            large = try_large_top_plate(selected, result, result)
            if large is None:
                top_plate = plan_layers(zs, last_tower, end_layer, settings, gap, under_gap, fit_height, height_layer_cost, planning_limit,
                                        plates_between_levels=False, require_top_plate=True)
                if top_plate[0]:
                    top_plate, layout, _ = refine_plan(top_plate, build_plan(top_plate))
                    large = try_large_top_plate(top_plate, layout, result)
            if large is not None:
                selected, result, selected_guard = large
        return selected, result, selected_guard

    planning_limit = len(zs) - 1 if use_stock_finish else max_layer

    def plan_with_cutoff():
        selected, result, selected_guard = select_plan(max_layer, planning_limit, st)
        if extra_percent is not None and any(constraint_rank(result)) and planning_limit > last_tower:
            # Try using only stock purge layers before giving up on the cap.
            trial_schedule, trial, trial_guard = select_plan(last_tower, last_tower, st | {"_stop_at_last_purge": True})
            if waste_rank(trial_schedule, trial) < waste_rank(selected, result):
                selected, result, selected_guard = trial_schedule, trial, trial_guard
                selected[2].append("used only stock purge layers to fit the selected limits")
        return selected, result, selected_guard

    selected, result, selected_guard = plan_with_cutoff()
    if backup_layout and (any(constraint_rank(result)) or loose_joints(result)):
        # A larger layout can work when the preferred sizes reach a print limit or leave separate columns.
        bricks, guard = backup_layout
        capacities.clear()
        trial_schedule, trial, trial_guard = plan_with_cutoff()
        if (constraint_rank(trial), loose_joints(trial)) < (constraint_rank(result), loose_joints(result)):
            selected, result, selected_guard = trial_schedule, trial, trial_guard
            selected[2].append("used a larger starting layout to fit the selected limits")
    if st["allow_corner_slopes"] and not any(constraint_rank(result)):
        selected, result, selected_guard = try_corner_top(selected, result, selected_guard)
    if prefer_smaller and not any(constraint_rank(result)):
        selected, result, selected_guard = mix_levels(selected, result, selected_guard)
    if not any(constraint_rank(result)):
        selected, result, selected_guard = limit_repeats(selected, result, selected_guard)
    if st["allow_round"] and not any(constraint_rank(result)):
        selected, result, selected_guard = add_rounds(selected, result, selected_guard)
    guard = selected_guard
    specs, elements, notes = selected
    if any(result.turned):
        notes.append("alternated the levels")
    if auto_grow:
        notes.append(f"grew the tower {auto_grow:.2f} mm per side to make room")
    if eased_z_offset:
        notes.append(f"eased the tower Z offset to {manual_z_offset:.3f} mm for the thin first layer")
    jobs, elem_cells, worst = result.jobs, result.bricks, result.worst
    decked = {spec.elem for spec in specs.values() if spec.region == "deck"}
    if any(spec.region == "studs" and spec.elem not in decked and elem_cells[spec.elem] for spec in specs.values()):
        raise Skip("These settings leave no printable top underneath the studs",
                   title="The brick top would be too thin",
                   next_step="Try a smaller socket depth or a finer print layer height.")

    def purge_layer_report(li, capacity):
        spec = specs[li]
        phase = {"cavity": "brick body", "deck": "top deck", "studs": "studs"}[spec.region]
        if spec.region == "cavity" and spec.v < socket_depth:
            phase = "stud socket"
        if spec.spacer:
            phase += " and spacer"
        return (f"slicer Z={zs[li][0]:.2f} mm ({phase}) needs {need_of(li) * fil_area:.1f} mm^3. "
                f"The planned paths can hold {capacity * fil_area:.1f} mm^3 "
                f"at the {st['max_hidden_flow']:.0%} hidden-line flow limit.")

    if os.environ.get("BRICKTOWER_DEBUG"):
        for e_idx, el in enumerate(elements):
            ls = sorted(li for li, s in specs.items() if s.elem == e_idx)
            ks = [(li, jobs[li][1]) for li in ls]
            kmax = max(ks, key=lambda q: q[1])
            print(f"elem {e_idx} {el['kind']}/{el.get('theme')} layers {ls[0]}-{ls[-1]} "
                  f"Z {zs[ls[0]][0]:.2f}-{zs[ls[-1]][0]:.2f} worst k {kmax[1]:.2f} "
                  f"at Z {zs[kmax[0]][0]:.2f} ({specs[kmax[0]].region}, v={specs[kmax[0]].v:.2f}, "
                  f"need {sum(b.e_in for b in by_layer.get(kmax[0], [])):.1f} mm)", file=sys.stderr)
    if worst[0] > st["max_hidden_flow"]:
        li = worst[1]
        if li not in jobs:
            raise Skip("Max flow on hidden lines is set too low",
                       next_step="Set Max flow on hidden lines to at least 1.0 in OrcaBricks settings.")
        capacity = cap_of(jobs[li][0], st["max_hidden_flow"])
        raise Skip("On one layer, the printer needs to purge more filament than the bricks can hold",
                   title="The prime tower needs more room",
                   next_step="Try a larger prime tower, then slice and export again.",
                   details=purge_layer_report(li, capacity), needs_room=True)
    if cap_overrun(result.counted):
        raise Skip("The tower would use more filament than your Extra tower filament setting allows",
                   title="Extra tower filament limit is too low",
                   next_step="Raise Extra tower filament or set it to Auto, then export again.",
                   details=f"Filament counted toward the limit: {(result.counted + retained_e) * to_g:.2f} g. "
                           f"Limit ({extra_percent}% extra): {(tower_limit + retained_e) * to_g:.2f} g. "
                           f"Stock prime tower: {budget_e * to_g:.2f} g.")

    unmapped = [b.layer for b in blocks if b.e_in > 0 and b.layer not in specs]
    if unmapped:
        raise Skip("OrcaBricks couldn't build a stack that covers all the layers where the printer needs the tower",
                   details=f"Tower layers outside the brick plan: {unmapped[:5]}.")

    last_block_of_layer = {}
    for b in blocks:
        if b.layer in specs and b.last_print >= 0:
            last_block_of_layer[b.layer] = b
    finish_at = {idx: (li, tag, steps) for li, (idx, tag, steps) in finish_entries.items()
                 if li in jobs and jobs[li][0]}

    # Swap the tower moves for brick paths and keep the slicer's tool changes.
    out: list[str] = []
    em = Emitter(out, st)
    orig = Tracker(per_tool)
    block_at = {b.start: b for b in blocks}
    brick_f = st["brick_speed"] * 60
    first_f = st["first_layer_speed"] * 60
    max_purge_f = st["max_purge_speed"] * 60
    live_jobs = {}

    def purge_starts(li):
        starts = []
        used = 0.0
        for b in by_layer.get(li, ()):
            entering = True
            for i in range(b.start, b.end):
                if i in tool_change_lines:
                    entering = True
                mv = block_moves.get(i)
                if mv and mv["eff"] > 1e-9 and classify(mv) == "pour":
                    if entering:
                        starts.append(used)
                        entering = False
                    used += mv["eff"]
        return starts

    def stud_rim_starts(job, paths, starts):
        index = hits = 0
        used = 0.0
        for pid, _, _, _, _, length, epm, _ in job.segs:
            used += length * epm
            while index < len(starts) and starts[index] < used - 1e-9:
                hits += paths[pid].surface == "stud"
                index += 1
        return hits

    def get_job(li):
        sp_ = specs[li]
        em.min_hop = (max(0.0, sp_.spacer_z - sp_.z - sp_.t) + 0.15) if sp_.spacer else 0.0
        if li not in live_jobs:
            paths, k = jobs[li]
            ordered = order_paths(paths)
            job = LayerJob(ordered, fil_area, k, z_offset=tower_z_offset)
            if sp_.region == "studs" and any(p.surface == "stud" and not p.after_purge for p in paths):
                # If purge has to cross the rims, choose the order with fewer starts on them.
                starts = purge_starts(li)
                hits = stud_rim_starts(job, ordered, starts)
                if hits:
                    ordered = order_paths(paths, stud_rims_last=True)
                    trial = LayerJob(ordered, fil_area, k, z_offset=tower_z_offset)
                    if stud_rim_starts(trial, ordered, starts) < hits:
                        job = trial
            live_jobs[li] = job
        return live_jobs[li]

    def stream_retracted():
        return orig.retract < -1e-6 or orig.fw_retracted

    # Where each new tool was primed, so the next layers can use another spot.
    prime_spots = []
    fresh_tool = False
    prime = None
    printed_cells = {}
    cell = 0.4

    def cells_below(li):
        if li not in printed_cells:
            found = set()
            for _, x0, y0, x1, y1, L, _, _ in (live_jobs[li].segs if li in live_jobs else ()):
                n = max(1, math.ceil(L / (cell / 2)))
                found |= {(math.floor((x0 + (x1 - x0) * k / n) / cell), math.floor((y0 + (y1 - y0) * k / n) / cell))
                          for k in range(n + 1)}
            printed_cells[li] = found
        return printed_cells[li]

    def job_bounds(job):
        return (min(min(s[1], s[3]) for s in job.segs), min(min(s[2], s[4]) for s in job.segs),
                max(max(s[1], s[3]) for s in job.segs), max(max(s[2], s[4]) for s in job.segs))

    def choose_prime_spot(job, li):
        # A blob grows when each layer primes in the same place. Move on to plastic away from the recent spots.
        pid, x0, y0, x1, y1, L, _, z = job.segs[job.si]
        prime_spots[:] = [s for s in prime_spots if s[0] > z - PRIME_MEMORY]
        below = cells_below(li - 1)
        bx0, by0, bx1, by1 = job_bounds(job)
        here_x, here_y = x0 + (x1 - x0) * job.frac, y0 + (y1 - y0) * job.frac

        def score(x, y, kind, run):
            recent = min((math.hypot(x - sx, y - sy) for _, sx, sy in prime_spots), default=99.0)
            edge = min(x - bx0, bx1 - x, y - by0, by1 - y)
            bad = (8 * (bool(below) and (math.floor(x / cell), math.floor(y / cell)) not in below)
                   + 4 * (recent < PRIME_SPACING) + 2 * (edge < PRIME_SPACING)
                   + 2 * (kind not in PRIME_KINDS or run < PRIME_RUN) + (kind in ("deck", "wall", "stud")))
            return bad, -min(recent, 2 * PRIME_SPACING), math.hypot(x - here_x, y - here_y)

        best = score(here_x, here_y, None if pid in job.visible else job.meta[pid][0], L * (1 - job.frac))
        spot = None
        if best[0]:
            for i, frac, x, y, kind in job.prime_starts():
                trial = score(x, y, kind, PRIME_RUN)
                if trial < best:
                    best, spot = trial, (i, frac)
        if spot:
            job.start_at(*spot)

    def rub_steps(job, moves):
        # Turn the slicer's wipe to match our line, and keep it over the plastic on this layer.
        (x, y), (ux, uy), (sx, sy, vx, vy) = prime["spot"], prime["line"], prime["stock"]
        bx0, by0, bx1, by1 = job_bounds(job)
        # Stay on the fresh line when something nearby is already taller.
        taller = em.tower_top > em.z + 0.02
        reach = max(0.0, (em.x - x) * ux + (em.y - y) * uy)
        steps = []
        for mx, my, feed in moves:
            along = ((mx - sx) * vx + (my - sy) * vy) * prime["size"]
            across = ((my - sy) * vx - (mx - sx) * vy) * prime["size"]
            if taller:
                along, across = min(max(along, 0.0), reach), 0.0
            steps.append((min(max(x + along * ux - across * uy, bx0), bx1),
                          min(max(y + along * uy + across * ux, by0), by1), feed))
        return steps

    def at_brick(job, li):
        nonlocal fresh_tool, prime
        if job is None or job.done() or not em.need_entry:
            return
        if fresh_tool:
            fresh_tool = False
            choose_prime_spot(job, li)
            _, x0, y0, x1, y1, L, _, z = job.segs[job.si]
            spot = x0 + (x1 - x0) * job.frac, y0 + (y1 - y0) * job.frac
            prime_spots.append((z, *spot))
            # A stud has no room for the full wipe.
            size = 0.6 if job.meta[job.segs[job.si][0]][0] == "stud" else 1.0
            prime = {"spot": spot, "size": size, "line": ((x1 - x0) / L, (y1 - y0) / L), "stock": None}
        # Send the nozzle to the new tower before it primes.
        _, x0, y0, x1, y1, _, _, z = job.segs[job.si]
        em.goto_start(x0 + (x1 - x0) * job.frac, y0 + (y1 - y0) * job.frac, z)

    def next_abs_travel(idx):
        if not orig.abs_xyz:
            return None
        for k in range(idx, min(idx + 400, N)):
            c = parse_cmd(lines[k].strip())
            if c is None:
                continue
            if c.letter == "G" and c.num in (0, 1):
                w = c.words
                if "X" in w and "Y" in w:
                    return None if "E" in w else (w["X"], w["Y"])
                if "X" in w or "Y" in w:
                    return None
                continue
            if c.letter == "G" and c.num in (2, 3, 91, 92, 28):
                return None
        return None

    def end_block(next_idx, slope_len=0.0, slope_f=0.0, min_z=0.0):
        em.restore_rel()
        safe = max(min_z, em.z, em.tower_top + st["z_lift"])
        dest = next_abs_travel(next_idx)
        if dest is not None:
            em.settle()
            dist = math.hypot(dest[0] - em.x, dest[1] - em.y)
            if (slope_len > 0.5 and em.xy_known and dist > slope_len + 1.0 and orig.z > em.z + 1e-6
                    and em.z >= em.tower_top - 1e-6 and orig.z >= em.tower_top + 0.25 - 1e-6):
                k = slope_len / dist
                em.x, em.y, em.z = em.x + (dest[0] - em.x) * k, em.y + (dest[1] - em.y) * k, orig.z
                em.w(f"G1 X{em.x:.3f} Y{em.y:.3f} Z{em.z:.3f} F{slope_f or em.travel_f:.0f}")
            else:
                em.w(f"G1 Z{safe:.3f} F{em.travel_f:.0f}")
                em.z = safe
        else:
            dest_out = not in_rect(guard, orig.x, orig.y)
            far = math.hypot(orig.x - em.x, orig.y - em.y) > em._r("min_travel", 1.0)
            if dest_out and far and not stream_retracted() and not em.retracted and em._r("len", 0.8) > 0:
                em._e(-em._r("len", 0.8), em._r("speed", 30) * 60)
                em.retracted = True
            elif not dest_out:
                em.settle()
            em.w(f"G1 Z{safe:.3f} F{em.travel_f:.0f}")
            em.z = safe
            if orig.abs_xyz:
                em.w(f"G1 X{orig.x:.3f} Y{orig.y:.3f} F{em.travel_f:.0f}")
            else:
                em.w("G90")
                em.w(f"G1 X{orig.x:.3f} Y{orig.y:.3f} F{em.travel_f:.0f}")
                em.w("G91")
            if dest_out and orig.abs_xyz:
                em.w(f"G1 Z{orig.z:.3f} F{em.travel_f:.0f}")
                em.z = orig.z
            em.settle()
        em.sync_e(orig.e)
        em.w(f"G1 F{orig.f:.0f}")
        em.w(f"{MARK} END z_restore={orig.z:.4f} top={em.tower_top:.4f}")

    E_ONLY_RE = re.compile(r"^\s*G1\s+E(-?\d*\.?\d+)\s*(F[\d.]+)?\s*(;.*)?$")

    def tidy_block(start, job):
        if em.abs_e:
            return
        seg = out[start:]
        code = [k for k, ln in enumerate(seg) if ln.strip() and
                (not ln.lstrip().startswith(";") or "WIPE_TOWER" in ln or "; CP " in ln)]
        drop = set()
        for a, b2 in zip(code, code[1:]):
            if a in drop:
                continue
            ma, mb = E_ONLY_RE.match(seg[a].strip()), E_ONLY_RE.match(seg[b2].strip())
            if ma and mb and float(ma.group(1)) < 0 and abs(float(ma.group(1)) + float(mb.group(1))) < 1e-6:
                drop |= {a, b2}
        if job is None:
            rest = [k for k in code if k not in drop]
            eo = [(k, E_ONLY_RE.match(seg[k].strip())) for k in rest]
            moves = any(re.match(r"^\s*G[0-3]\s+.*[XY]", seg[k]) for k in rest)
            if not moves and abs(sum(float(m.group(1)) for _, m in eo if m)) < 1e-6:
                drop |= {k for k, m in eo if m}
        if drop:
            out[start:] = [ln for k, ln in enumerate(seg) if k not in drop]

    def complete(li, retract_level, fw_retracted, wipe_steps=(), feed=None):
        job = get_job(li)
        if job.done():
            return
        em.stream_ret = fw_retracted or retract_level < -1e-6
        at_brick(job, li)
        em.stream_ret = False
        if fw_retracted:
            em.w("G11")
        elif retract_level < -1e-6:
            prime_f = (em._r("despeed", 0) or em._r("speed", 30)) * 60 if wipe_steps else 2400
            em.e_only(-retract_level, prime_f)
        job.finish(em, feed or (first_f if (li == 0 or specs[li].elem_first) else brick_f))
        if fw_retracted:
            em.w("G10")
        if wipe_steps:
            for length, de, feed in wipe_steps:
                em.wipe(length, de, feed)
        elif not fw_retracted and retract_level < -1e-6:
            em.e_only(retract_level, 2400)
        em.stream_ret = fw_retracted or retract_level < -1e-6

    post_jobs = [li for li in range(post_first, len(zs)) if li in jobs and jobs[li][0]]
    slow_time = flist("slow_down_layer_time", 0.0)
    slow_min = flist("slow_down_min_speed", 10.0)

    def post_feed(job):
        # With nothing else to print, slow down so each tower layer can cool.
        def pick(values):
            return values[orig.tool] if 0 <= orig.tool < len(values) else values[0]
        length = sum(seg[5] for seg in job.segs[job.si:])
        min_time = pick(slow_time)
        if min_time <= 0 or length <= 0:
            return brick_f
        return min(brick_f, max(length / min_time * 60, pick(slow_min) * 60, 60.0))

    def print_after_model():
        em.begin(orig)
        em.w(f"{MARK} BEGIN post-print layers={post_jobs[0]}-{post_jobs[-1]}")
        em.w(";TYPE:Prime tower")
        if fan_on and fan_on != fan_now:
            em.w(fan_on)
        for li in post_jobs:
            em.need_entry = True
            complete(li, orig.retract, orig.fw_retracted, feed=post_feed(get_job(li)))
        if fan_on and fan_on != fan_now:
            em.w(fan_now or "M106 S0")
        # Leave the head above the taller tower, back over the model, for the end G-code.
        em.settle()
        safe = max(em.z, em.tower_top + st["z_lift"])
        em.w(f"G1 Z{safe:.3f} F{em.travel_f:.0f}")
        em.w(f"G1 X{orig.x:.3f} Y{orig.y:.3f} F{em.travel_f:.0f}")
        em.x, em.y, em.z = orig.x, orig.y, safe
        em.sync_e(orig.e)
        em.w(f"G1 F{orig.f:.0f}")
        em.w(f"{MARK} END z_restore={safe:.4f} top={em.tower_top:.4f}")

    i = 0
    N = len(lines)
    while i < N:
        if i == post_at and post_jobs:
            print_after_model()
        if i in finish_at:
            li, feature_tag, steps = finish_at[i]
            em.begin(orig)
            em.w(f"{MARK} BEGIN injected layer={li}")
            em.w("; FEATURE: Prime tower" if feature_tag.upper().startswith("; FEATURE") else ";TYPE:Prime tower")
            complete(li, orig.retract, orig.fw_retracted, steps)
            if feature_tag:
                em.w(feature_tag)
            end_block(i, min_z=orig.z)
        if i in block_at:
            b = block_at[i]
            job = get_job(b.layer) if b.layer in specs else None
            em.begin(orig)
            em.w(f"{MARK} BEGIN layer={b.layer}")
            out_start = len(out)
            is_last = last_block_of_layer.get(b.layer) is b
            has_t = any(lines[j].lstrip()[:1] in "Tt" and parse_cmd(lines[j].strip()) is not None
                        and parse_cmd(lines[j].strip()).letter == "T" for j in range(b.start, b.end))
            approach = job is not None and (not has_t or b.pre)
            print_now = False
            slope_len, slope_f = 0.0, 0.0
            fresh_tool, prime, rub_moves = False, None, []
            for j in range(b.start, b.end):
                ln = lines[j]
                s = ln.strip()
                cmd = parse_cmd(s)
                e_before = orig.e
                was_ret = stream_retracted()
                mv = orig.feed(cmd)
                if mv is not None:
                    mv["custom"] = j in custom_lines
                    mv["brim"] = j in brim_lines
                    mv["cp"] = j in cp_lines
                    action = classify(mv)
                    if action == "pour" and job is None:
                        action = "filler"
                    if (action == "drop" and mv["has_xy"] and was_ret and prime and prime["stock"] and j in cp_lines
                            and not em.need_entry and not orig.fw_retracted):
                        rub_moves.append((mv["ex"], mv["ey"], mv["f"]))
                        continue
                    if rub_moves:
                        em.rub(prime["spot"], rub_steps(job, rub_moves))
                        rub_moves = []
                        prime = None
                    em.stream_ret = was_ret
                    if action == "keep" and not mv["custom"] and job is not None and not job.done():
                        if approach and mv["de"] == 0 and (mv["has_xy"] or (mv["has_z"] and mv["ez"] < mv["sz"])):
                            # Keep the slicer's approach while it is clear of the tower.
                            follows_stock = (mv["has_xy"] and em.xy_known
                                             and abs(em.x - mv["sx"]) < 1e-4 and abs(em.y - mv["sy"]) < 1e-4
                                             and abs(em.z - mv["sz"]) < 1e-5
                                             and not seg_hits_rect(claim, mv["sx"], mv["sy"], mv["ex"], mv["ey"]))
                            if not follows_stock:
                                em.need_entry = True
                                continue
                        if not mv["has_xy"] and not mv["has_z"] and mv["de"] > 0:
                            at_brick(job, b.layer)
                            approach = False
                            if is_last and b.last_extrusion < 0 and not stream_retracted():
                                print_now = True
                    if action in ("pour", "filler") and mv["refill"] > 1e-9:
                        at_brick(job, b.layer)
                    if action == "pour":
                        approach = False
                        if prime:
                            # The slicer wipes after one short line. A second line means there is no wipe to follow.
                            if prime["stock"] is None and mv["len"] > 0:
                                prime["stock"] = (mv["sx"], mv["sy"], (mv["ex"] - mv["sx"]) / mv["len"],
                                                  (mv["ey"] - mv["sy"]) / mv["len"])
                            else:
                                prime = None
                    if (action == "keep" and mv["has_z"] and not mv["has_xy"] and orig.abs_xyz
                            and mv["ez"] < em.tower_top + 0.05 and in_rect(guard, em.x, em.y)):
                        em.need_entry = True
                        em.stream_ret = stream_retracted()
                        continue
                    if action == "keep":
                        em.settle()
                        em.restore_rel()
                        em.sync_e(e_before)
                        out.append(ln)
                        em.new_e = orig.e
                        if orig.abs_xyz:
                            if mv["has_xy"]:
                                em.x, em.y = mv["ex"], mv["ey"]
                            if mv["has_z"]:
                                em.z = mv["ez"]
                        else:
                            em.x += mv["ex"] - mv["sx"]
                            em.y += mv["ey"] - mv["sy"]
                            em.z += mv["ez"] - mv["sz"]
                        if mv["has_xy"] or mv["has_z"]:
                            em.need_entry = True
                        if mv["has_xy"] and orig.abs_xyz and "X" in cmd.words and "Y" in cmd.words:
                            em.xy_known = True
                        if print_now:
                            print_now = False
                            complete(b.layer, 0.0, False)
                    elif action == "filler":
                        if mv["refill"] > 1e-9:
                            em.e_only(mv["refill"], 1800)
                        if is_last and j == b.last_print and b.last_extrusion < 0 and job is not None:
                            complete(b.layer, orig.retract, orig.fw_retracted)
                    elif action == "pour":
                        # Use the slicer's purge rate to work out the speed along the brick paths.
                        t_min = mv["len"] / max(mv["f"], 1.0)
                        rate = mv["de"] / t_min if t_min > 0 else 2400.0
                        if mv["refill"] > 1e-9:
                            em.e_only(mv["refill"], min(max(rate, 60.0), 9000.0))
                        em.stream_ret = False
                        if mv["eff"] > 1e-9:
                            feed = min(max(rate / job.current_epm(), 300.0), max_purge_f)
                            if b.layer == 0 or specs[b.layer].elem_first:
                                feed = min(feed, first_f)
                            left = job.pour(em, mv["eff"], feed)
                            if left > 1e-4:
                                em.e_only(left, 1200)
                        if is_last and j == b.last_extrusion:
                            complete(b.layer, 0.0, False)
                    elif action == "retract":
                        t_min = mv["len"] / max(mv["f"], 1.0)
                        rate = abs(mv["de"]) / t_min if t_min > 0 else mv["f"]
                        if (mv["has_xy"] and b.last_print >= 0 and j > b.last_print and job is not None
                                and not em.need_entry and not em.retracted):
                            em.wipe(mv["len"], mv["de"], mv["f"])
                        else:
                            em.e_only(mv["de"], min(max(rate, 60.0), 9000.0))
                    elif (action == "drop" and mv["has_z"] and mv["ez"] > mv["sz"] + 1e-6
                          and b.last_print >= 0 and j > b.last_print):
                        slope_len += mv["len"]
                        slope_f = mv["f"]
                    em.stream_ret = stream_retracted()
                    continue
                if s and not s.startswith(";"):
                    em.settle()
                if cmd and cmd.letter == "G" and cmd.num == 92 and "E" in cmd.words:
                    out.append(ln)
                    em.new_e = orig.e
                    continue
                if cmd and cmd.letter == "T":
                    # The tool change can move the head. Lift clear and find our position again after it.
                    em.tool = cmd.num
                    safe = em.tower_top + st["z_lift"]
                    if em.z < safe - 1e-6:
                        em.ensure_abs()
                        em.w(f"G1 Z{safe:.3f} F{em.travel_f:.0f}")
                        em.z = safe
                    em.restore_rel()
                    em.need_entry = True
                    em.xy_known = False
                    fresh_tool = True
                    approach = job is not None and not job.done()
                out.append(ln)
            if is_last and b.last_extrusion < 0 and job is not None:
                complete(b.layer, orig.retract, orig.fw_retracted)
            tidy_block(out_start, job)
            end_block(b.end, slope_len, slope_f)
            i = b.end
            continue
        ln = lines[i]
        orig.feed(parse_cmd(ln.strip()))
        out.append(ln)
        i += 1

    final = guard_pass(out, guard, st)

    brick_desc, elem_desc = _describe(elem_cells, elements)
    tower_g = budget_e * to_g
    total_e = finish_e = 0.0
    limiting = (0.0, None, 0.0)
    limit_k = st["max_hidden_flow"]
    for li, (paths, k) in jobs.items():
        job = LayerJob(paths, fil_area)
        base = job.capacity()
        hidden = sum(length * epm for pid, _, _, _, _, length, epm, _ in job.segs
                     if job.meta[pid][0] in INTERNAL_KINDS)
        used = base + hidden * (k - 1.0)
        total_e += used
        if li > last_tower:
            finish_e += used
        need = need_of(li)
        if need > 0:
            finish_z = next((p.z for p in paths if p.after_purge), None)
            if finish_z is None:
                available = base + hidden * (limit_k - 1.0)
            else:
                available = cap_of([p for p in paths if p.z <= finish_z and not p.after_purge], limit_k)
            utilization = need / available if available > 0 else float("inf")
            if utilization > limiting[0]:
                limiting = (utilization, li, available)
    brick_g, finish_g = (total_e + retained_e) * to_g, finish_e * to_g
    capped_joints = sum(any(p.kind == "spacer_cap" for p in paths) for paths, _ in jobs.values())
    cap_report = (f"Solid spacer cap at {capped_joints} {'joint' if capped_joints == 1 else 'joints'}."
                  if capped_joints else "")
    _, limiting_li, available = limiting
    purge_report = ("The tightest purge layer at " + purge_layer_report(limiting_li, available)
                    if limiting_li is not None else "No purge was required by the brick layers.")
    finish_report = f"The top piece used {finish_g:.2f} g after the final purge layer."
    if auto_grow:
        purge_report += f" The tower grew {auto_grow:.2f} mm per side because the bricks didn't fit in the stock size."
    finishing_outside_limit = extra_percent is not None and extend_top and finish_g >= 0.005
    if finishing_outside_limit:
        finish_report += " This finishing filament is outside the Extra tower filament limit."
    extra_report = (f" Used {len(finish_at)} extra tower {'visit' if len(finish_at) == 1 else 'visits'} for the top block."
                    if finish_at else "")
    if post_jobs:
        finish_report += (f" {len(post_jobs)} {'layer' if len(post_jobs) == 1 else 'layers'}"
                          " printed after the model finished.")
    grams = (f"filament: bricks {brick_g:.1f} g vs normal tower {tower_g:.1f} g"
             + (f" ({finish_g:.1f} g of it finishes the top piece)" if finish_g >= 0.1 else ""))
    msg = (f"Brick tower: {brick_desc}; stack = {elem_desc}. {grams}"
           + (f"; worst layer over-extruded {worst[0]*100-100:.0f}%" if worst[0] > 1.0 else "")
           + ("; " + "; ".join(notes) if notes else "")
           + f". {purge_report} {finish_report}{extra_report}"
           + (f" {cap_report}" if cap_report else ""))
    header = (f"{MARK} v{PLUGIN_VERSION}: {msg}\n"
              f"{MARK} footprint X{foot[0]:.2f}..{foot[2]:.2f} Y{foot[1]:.2f}..{foot[3]:.2f}\n")
    insert_at = 0
    for k, ln in enumerate(final[:200]):
        if "HEADER_BLOCK_END" in ln:
            insert_at = k + 1
            break
    else:
        for k, ln in enumerate(final[:5000]):
            if ln.strip() and not ln.lstrip().startswith(";"):
                insert_at = k
                break
    final.insert(insert_at, header)
    levels, counts = describe_piece_levels(elements, elem_cells)
    pieces = counts.total()
    unfinished = sum(e.get("pieces", 0) for e in elements if not e["complete"])
    extra_g = round(brick_g - tower_g, 2)
    piece_count = f"{pieces} {'piece' if pieces == 1 else 'pieces'}"
    if unfinished:
        piece_count += f" ({unfinished} unfinished)"
    material_summary = f"{abs(extra_g):.2f} g {'less' if extra_g < 0 else 'extra'} vs stock tower"
    if finishing_outside_limit:
        material_summary += f" (top finish uses {finish_g:.2f} g outside the limit)"
    overview = (
        piece_count,
        f"{len(levels)} tower {'level' if len(levels) == 1 else 'levels'}",
        material_summary,
    )
    piece_totals = [f"{n} × {label}" for label, n in counts.items()]
    short = " · ".join(overview) + "."
    if piece_totals:
        short += " " + ", ".join(piece_totals) + "."
    banner = ("; ==================== BRICK PRIME TOWER ====================\n"
              f"; {short}\n"
              f"; {purge_report}\n"
              f"; {finish_report}\n"
              f"; Stack, bottom to top: {elem_desc}\n"
              "; ===========================================================\n")
    end_at = None
    last_layer = max((k for k, ln in enumerate(final) if LAYER_TAG_RE.match(ln.strip())), default=None)
    if last_layer is not None:
        for k in range(len(final) - 1, last_layer, -1):
            m = FEATURE_RE.match(final[k].strip())
            if m and m.group(2).strip().lower() == "custom":
                end_at = k
                break
    if end_at is None:
        end_at = next((k for k, ln in enumerate(final) if CONFIG_START_RE.match(ln.strip())), len(final))
    final.insert(end_at, banner)
    info = {"short": short,
            "preview_levels": levels,
            "preview_html": build_preview(levels, overview, piece_totals)}
    return "".join(final), msg, info


def build_preview(levels, overview, piece_totals):
    if not levels:
        return ""
    overview_items = "".join(f"<li>{escape(item)}</li>" for item in overview)
    totals = ""
    if piece_totals:
        items = "".join(f"<li>{escape(item)}</li>" for item in piece_totals)
        totals = f'<section><h2>Piece totals</h2><ul class="piece-mix">{items}</ul></section>'

    rows = []
    for level, pieces in reversed(levels):
        items = "".join(f"<li>{escape(piece)}</li>" for piece in pieces)
        row_class = ' class="scaffold"' if pieces == ["Scaffold only"] else ""
        rows.append(f'<tr{row_class}><th scope="row">Level {level}</th><td><ul>{items}</ul></td></tr>')

    return preview_page("Brick tower", f"""
<ul class="overview" aria-label="Tower summary">{overview_items}</ul>
{totals}
<table>
<caption>Tower levels <span>Top to bottom</span></caption>
<tbody>{''.join(rows)}</tbody>
</table>""")


def attempt_report(title, reason, source, *, next_step="", details=""):
    reason = reason.strip()
    reason = reason[:1].upper() + reason[1:]
    if not reason.endswith((".", "!", "?")):
        reason += "."
    kept = "The input G-code was left unchanged."
    advice = f'<section><h2>What to try</h2><p>{escape(next_step)}</p></section>' if next_step else ""
    technical = f'<details><summary>Technical details</summary><p>{escape(details)}</p></details>' if details else ""
    content = f"""
<p class="source">{escape(os.path.basename(source))}</p>
<p>{escape(reason)}</p>
{advice}
<p>{kept}</p>
{technical}"""
    return {"short": f"{title}. {reason} {kept}", "preview_html": preview_page(title, content)}


def error_report(error, source):
    reason = "Something went wrong while OrcaBricks was preparing the brick tower"
    next_step = ""
    if isinstance(error, json.JSONDecodeError):
        reason = "OrcaBricks couldn't read the settings file"
        next_step = "Check the settings file for a missing comma, bracket, or quote."
    elif isinstance(error, FileNotFoundError):
        reason = "OrcaBricks couldn't find a file or folder it needs"
        next_step = "Check the paths in your post-processing command."
    elif isinstance(error, PermissionError):
        reason = "OrcaBricks couldn't access a file or folder it needs"
        next_step = "Check that the files and output folder are readable and writable."
    return attempt_report("Brick tower failed", reason, source, next_step=next_step,
                          details=f"{type(error).__name__}: {error}")


def preview_page(title, content):
    title = escape(title)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root{{color-scheme:light dark;--bg:#fff;--fg:#1f2328;--muted:#59636d;--line:#d8dee4}}
@media (prefers-color-scheme:dark){{
  :root{{--bg:#2b2b2b;--fg:#e2e2e2;--muted:#ababab;--line:#46474c}}
}}
body{{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,sans-serif}}
main{{max-width:680px;margin-inline:auto;padding:20px}}
h1{{margin:0 0 8px;font-size:22px;line-height:1.2}}
h2,caption{{margin:0 0 6px;font-size:15px;font-weight:650}}
section,table{{margin-top:20px}}
ul{{margin:0;padding:0;list-style:none}}
.overview,.piece-mix{{display:flex;flex-wrap:wrap;gap:4px 18px}}
.overview{{font-weight:600}}
.overview li,.piece-mix li,th{{font-variant-numeric:tabular-nums}}
table{{width:100%;border-collapse:collapse}}
caption,th,td{{text-align:left}}
caption span{{margin-inline-start:8px;color:var(--muted);font-size:13px;font-weight:400}}
th,td{{border-top:1px solid var(--line);padding:8px 0;vertical-align:top}}
th{{width:1%;padding-inline-end:20px;white-space:nowrap;font-weight:600}}
td li+li{{margin-top:2px}}
.scaffold td{{color:var(--muted)}}
.source{{color:var(--muted)}}
p{{overflow-wrap:anywhere}}
details{{margin-top:20px;border-top:1px solid var(--line);padding-top:12px}}
summary{{cursor:pointer}}
details p{{white-space:pre-wrap;color:var(--muted)}}
</style></head>
<body><main>
<h1>{title}</h1>
{content}
</main></body></html>"""


def guard_pass(out_lines, rect, st):
    # Track the actual Z and the slicer's Z separately while crossing the tower.
    res = []
    trk = Tracker()
    phys_z = 0.0
    lifted = False
    virt_z = 0.0
    in_gen = False
    tower_top = None
    lift = st["z_lift"]
    trigger = 0.25
    tf = st.get("_travel_f") or st["travel_speed"] * 60

    def abs_z(z, f_after):
        if trk.abs_xyz:
            res.append(f"G1 Z{z:.3f} F{tf:.0f}\n")
        else:
            res.append(f"G90\nG1 Z{z:.3f} F{tf:.0f}\nG91\n")
        if abs(f_after - tf) > 0.5:
            res.append(f"G1 F{f_after:.0f}\n")

    for ln in out_lines:
        s = ln.strip()
        if s.startswith(MARK):
            if " BEGIN" in s:
                in_gen = True
                lifted = False
            elif " END" in s:
                in_gen = False
                m = re.search(r"z_restore=([-\d.]+)", s)
                t = re.search(r"top=([-\d.]+)", s)
                if t:
                    tower_top = max(tower_top or 0.0, float(t.group(1)))
                virt_z = float(m.group(1)) if m else phys_z
                lifted = abs(virt_z - phys_z) > 1e-6
                trk.z = phys_z
            res.append(ln)
            continue
        cmd = parse_cmd(s)
        if in_gen:
            mv = trk.feed(cmd)
            if mv:
                phys_z = trk.z
            res.append(ln)
            continue
        if cmd is None or not cmd.is_move:
            trk.feed(cmd)
            res.append(ln)
            continue
        sx, sy = trk.x, trk.y
        f_prev = trk.f
        trk.z = virt_z if lifted else phys_z
        mv = trk.feed(cmd)
        tx, ty, tz = mv["ex"], mv["ey"], mv["ez"]
        printing = mv["de"] > 0 and mv["has_xy"]
        if tower_top is None:
            res.append(ln)
            phys_z = virt_z = tz
            continue
        if printing:
            if lifted:
                abs_z(virt_z, f_prev)
                lifted = False
            res.append(ln)
            phys_z = virt_z = tz
            continue
        hits = seg_hits_rect(rect, sx, sy, tx, ty)
        need = tower_top + trigger
        cur_z = phys_z
        if hits and min(cur_z, tz) < need:
            safe = max(tower_top + lift, tz)
            if cur_z < safe - 1e-6:
                abs_z(safe, f_prev)
                phys_z = safe
            if mv["has_z"]:
                code = ln.split(";", 1)[0]
                code = re.sub(r"\s*Z\s*[-+]?(?:\d+\.?\d*|\.\d+)", "", code, flags=re.I)
                if not re.fullmatch(r"\s*G[0-3]\s*(F[-+\d.]+)?\s*", code, flags=re.I):
                    res.append(code.rstrip() + "\n")
            else:
                res.append(ln)
            virt_z = tz
            lifted = abs(virt_z - phys_z) > 1e-6
            if lifted and not in_rect(rect, tx, ty):
                abs_z(virt_z, trk.f)
                phys_z = virt_z
                lifted = False
            trk.z = phys_z
            continue
        if lifted and in_rect(rect, sx, sy) and not mv["has_xy"]:
            res.append(ln)
            if mv["has_z"]:
                phys_z = virt_z = tz
                lifted = False
            trk.z = phys_z
            continue
        if lifted:
            # An absolute move with its own Z can leave from the safe height.
            if not (trk.abs_xyz and mv["has_z"]):
                abs_z(virt_z, f_prev)
            lifted = False
        res.append(ln)
        phys_z = virt_z = tz
        trk.z = phys_z
    return res


CONFIG_HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>OrcaBricks settings</title><style>
:root {
  color-scheme: light;
  --surface: #ffffff;
  --text: #363636;
  --muted: #565656;
  --border: #dedede;
  --raised: #f4f4f4;
  --field: #ffffff;
  --bg: var(--orca-bg, var(--surface));
  --fg: var(--orca-fg, var(--text));
  --line: var(--orca-border, var(--border));
  --dim: var(--orca-muted, var(--muted));
  --accent: #009688;
  --action: #00675b;
  --radius: 4px;
}
:root[data-orca-theme="dark"] {
  color-scheme: dark;
  --surface: #2b2b2b;
  --text: #fafafa;
  --muted: #b2b3b5;
  --border: #4a4a51;
  --raised: #333337;
  --field: #333337;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-orca-theme]) {
    color-scheme: dark;
    --surface: #2b2b2b;
    --text: #fafafa;
    --muted: #b2b3b5;
    --border: #4a4a51;
    --raised: #333337;
    --field: #333337;
  }
}
*, *::before, *::after { box-sizing: border-box; }
[hidden] { display: none !important; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--fg);
  font: 13px/1.4 var(--orca-font, system-ui, sans-serif);
}
h1, h2, h3, p { margin: 0; }
h1 { font-size: 18px; }
h2 { font-size: 15px; margin-bottom: 8px; }
h3 { font-size: 13px; }
.hint { color: var(--dim); font-size: 12px; }
button, input[type=number] {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  font: inherit;
  color: var(--fg);
}
button { min-height: 29px; padding: 4px 10px; background: var(--raised); cursor: pointer; }
button:hover:not(:disabled) { filter: brightness(0.92); }
button:disabled { opacity: .55; cursor: default; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
input[type=checkbox], input[type=range] { accent-color: var(--accent); }
#settings-form {
  min-width: 0;
  height: 100vh;
  height: 100dvh;
  display: flex;
  flex-direction: column;
}
.settings-header { display: none; }
.settings-tabs {
  display: flex;
  flex: none;
  padding-inline: 8px;
  border-bottom: 1px solid var(--line);
}
.settings-tabs button {
  min-height: 34px;
  padding: 5px 11px;
  color: var(--dim);
  background: transparent;
  border: 0;
  border-bottom: 2px solid transparent;
  border-radius: 0;
}
.settings-tabs button[aria-selected=true] {
  color: var(--fg);
  border-bottom-color: var(--accent);
  font-weight: 650;
}
#settings-scope { flex: none; padding: 5px 12px; overflow-wrap: anywhere; }
#settings-fields {
  flex: 1;
  min-width: 0;
  min-height: 0;
  margin: 0;
  padding: 9px 12px 12px;
  border: 0;
  overflow: auto;
  scrollbar-gutter: stable;
}
.settings-footer {
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 12px;
  border-top: 1px solid var(--line);
}
#restore-defaults, #save {
  flex: none;
  min-height: 31px;
}
#save {
  margin-left: auto;
  color: #ffffff;
  background: var(--action);
  border-color: var(--action);
  font-weight: 650;
}
#s { min-width: 0; color: var(--dim); font-size: 12px; overflow-wrap: anywhere; }
.tower-title { display: flex; align-items: center; justify-content: space-between; gap: 6px; margin-bottom: 7px; }
.tower-title h2 { margin: 0; }
.preview-controls { flex: none; }
#last-preview { min-height: 27px; padding: 3px 8px; font-size: 12px; }
#preview-source { margin: 0 0 4px; color: var(--dim); font-size: 12px; overflow-wrap: anywhere; }
#preview-pieces { margin: 0 0 7px; padding: 0; list-style: none; border-bottom: 1px solid var(--line); }
#preview-pieces li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 8px;
  padding: 5px 0;
  border-top: 1px solid var(--line);
}
#preview-pieces li span:first-child { color: var(--dim); font-variant-numeric: tabular-nums; }
.tower-layout { margin-top: 2px; }
.tower-layout h3, .field-group { padding: 7px 0 4px; }
.tower-settings .row {
  display: flex;
  gap: 6px;
  align-items: center;
  min-height: 29px;
  padding: 3px 0;
  border-bottom: 1px solid var(--line);
}
.tower-settings .row input[type=checkbox] { order: 1; width: 14px; height: 14px; margin: 0 0 0 auto; }
.filament-limit { margin-top: 10px; }
.filament-limit .row { justify-content: space-between; border-bottom: 0; font-weight: 650; }
.filament-limit input { display: block; width: 100%; margin: 0; }
.filament-limit output { min-width: 34px; text-align: right; font-variant-numeric: tabular-nums; }
.sub, .tuning-field small, #extra-filament-hint, #same-size-hint { display: none; }
.setting-tooltip {
  position: fixed;
  z-index: 10;
  width: max-content;
  max-width: min(320px, calc(100vw - 16px));
  padding: 7px 9px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--raised);
  color: var(--fg);
  box-shadow: 0 2px 7px #0004;
  overflow-wrap: anywhere;
}
.piece-options { display: grid; grid-template-columns: minmax(0, 1.18fr) minmax(0, 1fr); gap: 12px; }
.piece-options h3 { margin-bottom: 3px; }
.piece-options .hint { margin-bottom: 8px; }
.piece-list, .size-list { border-top: 1px solid var(--line); }
.size-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.wide-plates { margin-top: 12px; }
.piece, .size {
  display: grid;
  align-items: center;
  gap: 5px;
  min-width: 0;
  min-height: 35px;
  padding: 3px 4px;
  border-bottom: 1px solid var(--line);
}
.piece { grid-template-columns: 37px minmax(0, 1fr) 16px; }
.piece--fixed { grid-template-columns: 37px minmax(0, 1fr) auto; }
.size { grid-template-columns: 37px minmax(0, 1fr) 16px; }
label.piece, .size { cursor: pointer; }
label.piece:hover, .size:hover { background: var(--raised); }
.piece:focus-within, .size:focus-within { outline: 2px solid var(--accent); outline-offset: -2px; }
.piece input, .piece-fixed, .size input { grid-column: 3; grid-row: 1; justify-self: end; }
.piece input, .size input { width: 16px; height: 16px; margin: 0; cursor: pointer; }
.piece svg { grid-column: 1; grid-row: 1; width: 37px; height: 31px; color: var(--accent); fill: currentColor; }
.piece input:not(:checked) ~ svg { color: var(--dim); }
.piece svg .top { opacity: .34; }
.piece svg .front { opacity: .72; }
.plate-profile {
  grid-column: 1;
  grid-row: 1;
  justify-self: center;
  width: 25px;
  height: 25px;
  border: 1px solid currentColor;
  color: var(--dim);
  background: var(--raised);
}
.plate-profile.round { border-radius: 50%; }
.piece input:checked ~ .plate-profile { color: var(--accent); }
.piece-copy { grid-column: 2; grid-row: 1; overflow-wrap: anywhere; }
.piece-copy small:not(:has(strong)), .wide-plates .piece-copy small { display: none; }
.piece-copy small:has(strong) { display: block; font-size: 0; }
.piece-copy small strong, .piece-fixed { color: var(--dim); font-size: 12px; }
.piece-fixed { text-align: right; }
.size-name { grid-column: 2; grid-row: 1; font-weight: 600; font-variant-numeric: tabular-nums; }
.footprint {
  --stud-pitch: min(10px, calc(37px / var(--stud-cols)), calc(24px / var(--stud-rows)));
  grid-column: 1;
  grid-row: 1;
  justify-self: center;
  display: grid;
  grid-template-columns: repeat(var(--stud-cols), var(--stud-pitch));
  grid-auto-rows: var(--stud-pitch);
  place-items: center;
  color: var(--dim);
  background: var(--raised);
  outline: 1px solid currentColor;
  outline-offset: -1px;
}
.footprint i { width: calc(var(--stud-pitch) * .62); aspect-ratio: 1; border-radius: 50%; background: currentColor; }
.size input:checked ~ .footprint { color: var(--accent); }
.tuning details { border-top: 1px solid var(--line); }
.tuning summary { min-height: 32px; padding: 6px 4px; cursor: pointer; font-weight: 650; }
.tuning-grid { padding-bottom: 5px; }
.tuning-field {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 90px;
  align-items: center;
  gap: 10px;
  padding: 5px 0;
  border-bottom: 1px solid var(--line);
}
input[type=number] {
  width: 100%;
  min-width: 0;
  min-height: 27px;
  padding: 3px 7px;
  background: var(--field);
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.standalone {
  --editor-padding: clamp(14px, 2.6vw, 30px);
  font-size: 15px;
}
.standalone #settings-form {
  max-width: 1180px;
  margin-inline: auto;
  background: var(--bg);
}
.standalone .settings-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px var(--editor-padding) 8px;
}
.standalone h1 { font-size: clamp(21px, 3vw, 27px); }
.standalone h2 { font-size: 18px; margin-bottom: 12px; }
.standalone .tower-title h2 { margin-bottom: 0; }
.standalone h3 { font-size: 15px; }
.standalone :is(.hint, #s) { font-size: 13px; }
.standalone :is(#settings-scope, .settings-tabs, #settings-fields, .settings-footer) { padding-inline: var(--editor-padding); }
.standalone .settings-tabs button { min-height: 42px; }
.standalone #settings-fields { padding-block: 16px 20px; }
.standalone .settings-footer { padding-block: 10px; }
.standalone :is(#file-actions button, #save) { min-height: 36px; padding-inline: 14px; }
.standalone :is(.tower-settings .row, .piece, .size, .tuning summary) { min-height: 41px; }
.standalone .tower-settings input[type=checkbox] { width: 16px; height: 16px; }
.standalone .tuning-field { grid-template-columns: minmax(0, 1fr) 100px; }
.standalone input[type=number] { min-height: 35px; font-size: 16px; }
#file-actions:not([hidden]) { display: flex; flex-wrap: wrap; gap: 6px; }
.standalone .preview-controls { display: none; }
@media (min-width: 680px) and (min-height: 480px) {
  .standalone {
    --editor-margin: clamp(16px, 4vh, 40px);
    padding: var(--editor-margin) var(--editor-padding);
    background: var(--raised);
  }
  .standalone #settings-form {
    height: auto;
    max-height: calc(100vh - 2 * var(--editor-margin));
    max-height: calc(100dvh - 2 * var(--editor-margin));
    border: 1px solid var(--line);
    border-radius: 8px;
  }
}
@media (min-width: 860px) {
  .standalone :is(.tower-settings, #settings-print > .tuning-grid, #settings-fit .tuning-grid) {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: var(--editor-padding);
    align-items: start;
  }
  .standalone .tower-layout { margin-top: 0; }
  .standalone .tower-layout h3 { margin-bottom: 7px; padding: 0; font-size: 18px; }
  .standalone .piece-options { gap: var(--editor-padding); }
}
@media (max-width: 465px) {
  body:not(.standalone) .settings-footer { flex-wrap: wrap; row-gap: 4px; }
  body:not(.standalone) #s { order: 1; flex-basis: 100%; }
  body:not(.standalone) #s:empty { display: none; }
  .settings-tabs { padding-inline: 2px; }
  .settings-tabs button { flex: 1; padding-inline: 3px; }
  .piece-options { gap: 9px; }
  .piece { grid-template-columns: 23px minmax(0, 1fr) 14px; padding-inline: 2px; }
  .piece--fixed { grid-template-columns: 23px minmax(0, 1fr) auto; }
  .piece svg { width: 23px; }
  .plate-profile { width: 18px; height: 18px; }
  .size { grid-template-columns: 20px minmax(0, 1fr) 13px; gap: 2px; padding-inline: 2px; }
  .size input { width: 13px; height: 13px; }
  .size-name { font-size: 12px; }
  .footprint { --stud-pitch: min(5px, calc(20px / var(--stud-cols))); }
  .standalone .settings-tabs { padding-inline: 4px; }
  .standalone .settings-tabs button { font-size: 13px; }
  .standalone .piece-options { grid-template-columns: minmax(0, 1fr); gap: 16px; }
  .standalone .size-list { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .standalone .tuning-field { grid-template-columns: minmax(0, 1fr) 82px; }
}
@media (max-width: 330px) {
  .size-list { grid-template-columns: minmax(0, 1fr); }
  .settings-tabs button { font-size: 12px; }
  .tuning-field { grid-template-columns: minmax(0, 1fr) 72px; }
}
@media (max-height: 320px) {
  .standalone #settings-form { height: auto; min-height: 100dvh; }
  .standalone #settings-fields { overflow: visible; }
  .standalone .settings-footer { position: sticky; bottom: 0; z-index: 1; background: var(--bg); }
}
@media (max-height: 220px) {
  body:not(.standalone) #settings-scope:not([data-read-only]) { display: none; }
}
</style></head><body class="__PAGE_CLASS__">
<form id="settings-form" novalidate>
<header class="settings-header">
<h1>OrcaBricks settings</h1>
<div id="file-actions" hidden>
  <button type="button" id="open-config">Open JSON</button>
  <button type="button" id="reset-settings" title="Restore defaults">Reset</button>
</div>
</header>
<p id="settings-scope" class="hint" hidden></p>
<nav class="settings-tabs" role="tablist" aria-label="OrcaBricks settings sections">
  <button type="button" role="tab" id="tab-tower" aria-controls="settings-tower" aria-selected="true">Tower</button>
  <button type="button" role="tab" id="tab-pieces" aria-controls="settings-pieces" aria-selected="false" tabindex="-1">Pieces</button>
  <button type="button" role="tab" id="tab-fit" aria-controls="settings-fit" aria-selected="false" tabindex="-1">Fit &amp; support</button>
  <button type="button" role="tab" id="tab-print" aria-controls="settings-print" aria-selected="false" tabindex="-1">Print &amp; travel</button>
</nav>
<fieldset id="settings-fields" aria-label="Brick tower options">
<section class="settings-panel" id="settings-tower" role="tabpanel" aria-labelledby="tab-tower">
<div class="tower-settings">
<div>
<div class="tower-title">
  <h2>Tower setup</h2>
  <span class="preview-controls" title="Export or send G-code to generate a brick preview.">
    <button type="button" id="last-preview" aria-controls="preview-pieces" aria-describedby="preview-source" aria-expanded="false" disabled>Last brick preview</button>
  </span>
</div>
<p class="hint" id="preview-source" hidden>Export or send G-code with OrcaBricks enabled to see a preview here.</p>
<ul id="preview-pieces" aria-label="Brick pieces by level, bottom to top" hidden></ul>
<label class="row"><input type="checkbox" id="enabled"> <b>Build bricks from the prime tower</b></label>
<label class="row"><input type="checkbox" id="allow_mixed_materials"> Allow mixed materials</label>
<p class="sub">When this is off, OrcaBricks keeps the stock tower for mixed materials such as PLA and PETG or soluble supports.</p>
</div>

<div class="tower-layout">
<h3>Tower layout</h3>
<label class="row"><input type="checkbox" id="prefer_smaller_bricks" aria-describedby="size-order-hint"> Prefer smaller bricks</label>
<p class="sub" id="size-order-hint">Use smaller pieces in a mix of sizes where they can cover the same area and handle the purge. Choose which sizes it can use under Pieces.</p>
<label class="row"><input type="checkbox" id="finish_top_block" aria-describedby="finish-hint"> Finish the top block</label>
<p class="sub" id="finish-hint">Use extra filament to finish the top layer. This setting ignores the Extra tower filament limit.</p>
<label class="row"><input type="checkbox" id="alternate_levels"> Alternate the direction of each level</label>
<p class="sub">Rotation needs a gap between levels. Auto allows extra filament for support. A percentage limit includes this support.</p>
<div class="filament-limit" id="same-size-row">
  <div class="row"><label for="same_size_percent">Same-size limit</label><output for="same_size_percent" id="same-size-value">50%</output></div>
  <input type="range" id="same_size_percent" min="20" max="100" step="1" value="50" aria-valuetext="50%" aria-describedby="same-size-hint">
  <p class="hint" id="same-size-hint">The most pieces in the tower that can share a size, such as 2×4. Once it’s reached, some levels get other sizes where they can handle the purge. 100% turns the limit off.</p>
</div>
<div class="filament-limit" id="extra-filament-row">
  <div class="row"><label for="extra_filament_percent">Extra tower filament</label><output for="extra_filament_percent" id="extra-filament-value">Auto</output></div>
  <input type="range" id="extra_filament_percent" min="-1" max="100" step="1" value="-1" aria-valuetext="Auto" aria-describedby="extra-filament-hint">
  <p class="hint" id="extra-filament-hint">Allows extra filament across the whole tower within the same allowed footprint. The percentage is based on how much filament the stock prime tower uses. Auto uses OrcaBricks’ default planning rules.</p>
</div>
</div>
</div>
</section>

<section class="settings-panel" id="settings-pieces" role="tabpanel" aria-labelledby="tab-pieces" hidden>
<h2>Piece catalogue</h2>
<div class="piece-options">
<div>
<h3 id="piece-types">Piece types</h3>
<p class="hint" id="piece-hint">Choose which pieces the tower can use.</p>
<div class="piece-list" role="group" aria-labelledby="piece-types" aria-describedby="piece-hint">
 <div class="piece piece--fixed">
  <svg viewBox="0 0 78 42" aria-hidden="true" focusable="false">
   <path class="front" d="M9 18H55V36H9Z"/><path d="M55 18L69 10V28L55 36Z"/>
   <path class="top" d="M9 18L23 10H69L55 18Z"/>
   <path d="M23 11H35V14A6 2.5 0 0 1 23 14Z M45 11H57V14A6 2.5 0 0 1 45 14Z"/>
   <ellipse class="front" cx="29" cy="11" rx="6" ry="2.5"/><ellipse class="front" cx="51" cy="11" rx="6" ry="2.5"/>
  </svg>
  <div class="piece-copy"><b>Brick</b><small>Full-height fallback.</small></div>
  <span class="piece-fixed">Always on</span>
 </div>
 <label class="piece">
  <input type="checkbox" id="allow_medium_bricks" aria-labelledby="medium-name" aria-describedby="medium-desc">
  <svg viewBox="0 0 78 42" aria-hidden="true" focusable="false">
   <path class="front" d="M9 24H55V36H9Z"/><path d="M55 24L69 16V28L55 36Z"/>
   <path class="top" d="M9 24L23 16H69L55 24Z"/>
   <path d="M23 17H35V20A6 2.5 0 0 1 23 20Z M45 17H57V20A6 2.5 0 0 1 45 20Z"/>
   <ellipse class="front" cx="29" cy="17" rx="6" ry="2.5"/><ellipse class="front" cx="51" cy="17" rx="6" ry="2.5"/>
  </svg>
  <span class="piece-copy"><b id="medium-name">Medium brick</b><small id="medium-desc">Two plates tall.</small></span>
 </label>
 <label class="piece">
  <input type="checkbox" id="allow_plates" aria-labelledby="plate-name" aria-describedby="plate-desc">
  <svg viewBox="0 0 78 42" aria-hidden="true" focusable="false">
   <path class="front" d="M9 30H55V36H9Z"/><path d="M55 30L69 22V28L55 36Z"/>
   <path class="top" d="M9 30L23 22H69L55 30Z"/>
   <path d="M23 23H35V26A6 2.5 0 0 1 23 26Z M45 23H57V26A6 2.5 0 0 1 45 26Z"/>
   <ellipse class="front" cx="29" cy="23" rx="6" ry="2.5"/><ellipse class="front" cx="51" cy="23" rx="6" ry="2.5"/>
  </svg>
  <span class="piece-copy"><b id="plate-name">Plate</b><small id="plate-desc">Thin and studded.</small></span>
 </label>
 <label class="piece">
  <input type="checkbox" id="allow_tiles" aria-labelledby="tile-name" aria-describedby="tile-desc">
  <svg viewBox="0 0 78 42" aria-hidden="true" focusable="false">
   <path class="front" d="M9 30H55V36H9Z"/><path d="M55 30L69 22V28L55 36Z"/>
   <path class="top" d="M9 30L23 22H69L55 30Z"/>
  </svg>
  <span class="piece-copy"><b id="tile-name">Tile</b><small id="tile-desc"><strong>Top level only.</strong> Requires plates.</small></span>
 </label>
 <label class="piece">
  <input type="checkbox" id="allow_slopes" aria-labelledby="slope-name" aria-describedby="slope-desc">
  <svg viewBox="0 0 78 42" aria-hidden="true" focusable="false">
   <path class="front" d="M9 36V32L23 18H55V36Z"/><path d="M55 18L69 10V28L55 36Z"/>
   <path opacity=".48" d="M9 32L23 24L37 10L23 18Z"/><path class="top" d="M23 18L37 10H69L55 18Z"/>
   <path d="M45 11H57V14A6 2.5 0 0 1 45 14Z"/><ellipse class="front" cx="51" cy="11" rx="6" ry="2.5"/>
  </svg>
  <span class="piece-copy"><b id="slope-name">45&deg; slope</b><small id="slope-desc"><strong>Top level only.</strong></small></span>
 </label>
 <label class="piece">
  <input type="checkbox" id="allow_corner_slopes" aria-labelledby="corner-name" aria-describedby="corner-desc">
  <svg viewBox="0 0 78 42" aria-hidden="true" focusable="false">
   <path class="front" d="M9 36V32L37 18H51L55 32V36Z"/><path class="front" d="M55 32L69 24V28L55 36Z"/>
   <path d="M55 32L51 18L65 10L69 24Z"/><path class="top" d="M37 18L51 10H65L51 18Z"/>
   <path d="M45 11H57V14A6 2.5 0 0 1 45 14Z"/><ellipse class="front" cx="51" cy="11" rx="6" ry="2.5"/>
  </svg>
  <span class="piece-copy"><b id="corner-name">45&deg; corner slope</b><small id="corner-desc"><strong>Top level only.</strong> Caps a 4×4 stud tower with four 2×2 corners. Requires the 2×2 size.</small></span>
 </label>
 <label class="piece">
  <input type="checkbox" id="allow_round" aria-labelledby="round-name" aria-describedby="round-desc">
  <svg viewBox="0 0 78 42" aria-hidden="true" focusable="false">
   <path class="front" d="M19 11A20 7 0 0 0 59 11V29A20 7 0 0 1 19 29Z"/>
   <ellipse class="top" cx="39" cy="11" rx="20" ry="7"/>
   <path d="M33 6H45V9A6 2.5 0 0 1 33 9Z"/><ellipse class="front" cx="39" cy="6" rx="6" ry="2.5"/>
  </svg>
  <span class="piece-copy"><b id="round-name">Round</b><small id="round-desc">Turns up to half of the 2×2 and 1×1 bricks into rounds where scaffold can support their corners.</small></span>
 </label>
</div>
</div>

<div>
<h3 id="size-title">Piece sizes</h3>
<p class="hint" id="size-hint">Choose at least one size.</p>
<div class="size-list" id="sizes" role="group" aria-labelledby="size-title" aria-describedby="size-hint"></div>
<div class="wide-plates">
<h3 id="wide-plates-title">Top-level plates</h3>
<div class="piece-list" role="group" aria-labelledby="wide-plates-title">
 <label class="piece">
  <input type="checkbox" id="allow_4x4_plates" aria-labelledby="large-plate-name" aria-describedby="large-plate-desc">
  <span class="plate-profile" aria-hidden="true"></span>
  <span class="piece-copy"><b id="large-plate-name">4×4 plate</b><small id="large-plate-desc"><strong>Top level only.</strong> Requires plates.</small></span>
 </label>
 <label class="piece">
  <input type="checkbox" id="allow_round_4x4_plates" aria-labelledby="large-round-name" aria-describedby="large-round-desc">
  <span class="plate-profile round" aria-hidden="true"></span>
  <span class="piece-copy"><b id="large-round-name">Round 4×4 plate</b><small id="large-round-desc"><strong>Top level only.</strong> Requires plates. 12 studs.</small></span>
 </label>
</div>
</div>
</div>
</div>
</section>

<section class="settings-panel" id="settings-fit" role="tabpanel" aria-labelledby="tab-fit" hidden>
<h2>Fit and support</h2>
<div class="tuning">
  <details open>
    <summary>Breakaway</summary>
    <div class="tuning-grid">
      <label class="tuning-field">Gap on top of bricks (mm)<input type="number" step="0.01" id="breakaway_gap" required></label>
      <label class="tuning-field">Gap under bricks (mm)<input type="number" min="0" step="0.01" id="underside_gap" required></label>
      <label class="tuning-field">Extra clearance around studs (mm)<input type="number" min="0" step="0.01" id="spacer_stud_relief" required><small>Added per side to help the spacer release.</small></label>
      <label class="tuning-field">Base spacer clearance (mm)<input type="number" min="0" step="0.01" id="spacer_clearance" required></label>
      <label class="tuning-field">Extra gap below capped spacer (mm)<input type="number" min="0" step="0.01" id="capped_stud_lift" required><small>Scales down when the breakaway gap is below 0.30 mm.</small></label>
      <label class="tuning-field">Spacer density<input type="number" min="0.05" max="1" step="0.01" id="spacer_density" required><small>0.25 = 25%. Purge can raise the density.</small></label>
      <label class="tuning-field">Spacer contact density<input type="number" min="0.05" max="1" step="0.01" id="spacer_interface_density" required><small>Density at the first and last spacer layers.</small></label>
    </div>
  </details>
  <details>
    <summary>Studs and sockets</summary>
    <div class="tuning-grid">
      <label class="tuning-field">Stud diameter (mm)<input type="number" step="0.01" id="stud_diameter" required></label>
      <label class="tuning-field">Stud height (mm)<input type="number" min="0.2" max="3" step="0.01" id="stud_height" required></label>
      <label class="tuning-field">Stud tip radius (mm)<input type="number" min="0" max="1" step="0.01" id="stud_tip_radius" required></label>
      <label class="tuning-field">Stud fit clearance (mm)<input type="number" step="0.01" id="stud_clearance" required></label>
      <label class="tuning-field">Socket depth (mm)<input type="number" min="0.1" max="3" step="0.01" id="socket_depth" required></label>
      <label class="tuning-field">Socket entrance layers<input type="number" min="0" step="1" id="socket_entry_layers" required><small>0 turns off the dedicated entrance layers.</small></label>
      <label class="tuning-field">Extra bottom socket opening (mm)<input type="number" min="0" step="0.01" id="socket_mouth_relief" required><small>Added to the profile's elephant foot compensation.</small></label>
      <label class="tuning-field">Top deck thickness (mm)<input type="number" min="0.1" max="3" step="0.01" id="deck_thickness" required></label>
    </div>
  </details>
  <details>
    <summary>Fill and support</summary>
    <div class="tuning-grid">
      <label class="tuning-field">Brick density<input type="number" min="0.1" max="1" step="0.01" id="brick_density" required><small>Lowest fill inside the bricks. 0.4 = 40%. Purge can raise it.</small></label>
      <label class="tuning-field">Scaffold density<input type="number" min="0.05" max="1" step="0.01" id="scaffold_density" required><small>Fill inside the support around the bricks.</small></label>
      <label class="tuning-field">Scaffold side clearance (mm)<input type="number" min="0" max="1" step="0.01" id="scaffold_side_clearance" required><small>Extra horizontal gap where scaffold meets a brick. Narrow supports may use less.</small></label>
      <label class="tuning-field">Extra filament for replacing scaffold (g)<input type="number" min="0" step="0.01" id="scaffold_brick_extra_g" required><small>Extra grams available to replace scaffold with bricks in Auto. A percentage limit applies instead.</small></label>
      <label class="tuning-field">Max flow on hidden lines<input type="number" step="0.01" id="max_hidden_flow" required><small>1.5 = 150%.</small></label>
    </div>
  </details>
</div>
</section>

<section class="settings-panel" id="settings-print" role="tabpanel" aria-labelledby="tab-print" hidden>
<h2>Print and travel</h2>
<div class="tuning-grid">
<div>
  <h3 class="field-group">First layer</h3>
  <label class="tuning-field">Minimum brim loops<input type="number" step="1" id="brim_loops" required></label>
  <label class="tuning-field">First layer speed (mm/s)<input type="number" step="0.1" id="first_layer_speed" required></label>
  <label class="tuning-field">Tower Z offset (mm)<input type="number" step="0.01" id="tower_z_offset" required></label>
  <h3 class="field-group">Extrusion</h3>
  <label class="tuning-field">Line width (mm)<input type="number" step="0.01" id="line_width" required></label>
  <label class="tuning-field">Brick speed (mm/s)<input type="number" step="0.1" id="brick_speed" required></label>
  <label class="tuning-field">Bridge and cap speed (mm/s)<input type="number" min="0" step="0.1" id="bridge_speed" required><small>Also caps socket entrance speed. 0 uses first layer speed.</small></label>
  <label class="tuning-field">Max purge speed (mm/s)<input type="number" min="1" step="0.1" id="max_purge_speed" required></label>
</div>
<div>
  <h3 class="field-group">Travel and footprint</h3>
  <label class="tuning-field">Fallback travel speed (mm/s)<input type="number" min="1" step="0.1" id="travel_speed" required><small>Used when the sliced file gives no travel speed.</small></label>
  <label class="tuning-field">Lift above printed bricks (mm)<input type="number" min="0.01" step="0.01" id="z_lift" required></label>
  <label class="tuning-field">Gap between bricks (mm)<input type="number" min="0" step="0.01" id="brick_gap" required></label>
  <label class="tuning-field">Grow tower footprint (mm)<input type="number" step="0.01" id="footprint_grow" required><small>If the bricks don't fit, the tower grows up to 1 mm per side on its own.</small></label>
</div>
</div>
</section>
</fieldset>
<footer class="settings-footer">
  <button type="button" id="restore-defaults" hidden disabled>Restore defaults</button>
  <span id="s" role="status"></span>
  <button type="button" id="save" disabled>Save defaults</button>
</footer>
</form>
<div class="setting-tooltip" id="orca-setting-help" aria-hidden="true" hidden></div>
<script>
const D = __DEFAULTS__;
const lastPreview = __LAST_PREVIEW__;
if (lastPreview) {
  const [filename, levels] = lastPreview;
  const button = document.getElementById('last-preview');
  const list = document.getElementById('preview-pieces');
  const source = document.getElementById('preview-source');
  source.textContent = filename || 'Last successful brick plan';
  button.closest('.preview-controls').removeAttribute('title');
  for (const [level, pieces] of levels) {
    const row = document.createElement('li');
    const number = document.createElement('span');
    const names = document.createElement('span');
    number.textContent = `Level ${level}`;
    names.textContent = pieces.join(', ');
    row.append(number, names);
    list.appendChild(row);
  }
  button.disabled = false;
  button.addEventListener('click', () => {
    list.hidden = !list.hidden;
    source.hidden = list.hidden;
    button.setAttribute('aria-expanded', String(!list.hidden));
  });
}
const SIZES = ["2x4","2x3","2x2","1x4","1x3","1x2","1x1"];
const ids = Object.keys(D);
const host = window.orca;
const standalone = document.body.classList.contains('standalone');
const form = document.getElementById('settings-form');
const fields = document.getElementById('settings-fields');
const restore = document.getElementById('restore-defaults');
const save = document.getElementById('save');
const status = document.getElementById('s');
const scopeNote = document.getElementById('settings-scope');
const box = document.getElementById('sizes');
const extraFilament = document.getElementById('extra_filament_percent');
const extraFilamentValue = document.getElementById('extra-filament-value');
const sameSize = document.getElementById('same_size_percent');
const sameSizeValue = document.getElementById('same-size-value');
let saved = {};
let savedSizes = [];
let loaded = false;
let pendingSave = null;
let saveTimer;

const tabs = [...form.querySelectorAll('[role=tab]')];
const tooltip = document.getElementById('orca-setting-help');
const footer = form.querySelector('.settings-footer');
let activeHelp = null;
let helpPinned = false;
let helpTimer;

function selectTab(selected) {
  closeHelp();
  for (const tab of tabs) {
    const active = tab === selected;
    tab.setAttribute('aria-selected', String(active));
    tab.tabIndex = active ? 0 : -1;
    document.getElementById(tab.getAttribute('aria-controls')).hidden = !active;
  }
  fields.scrollTop = 0;
}

for (const [index, tab] of tabs.entries()) {
  tab.addEventListener('click', () => selectTab(tab));
  tab.addEventListener('keydown', event => {
    const next = {
      ArrowLeft: (index + tabs.length - 1) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    selectTab(tabs[next]);
    tabs[next].focus();
  });
}

function closeHelp() {
  clearTimeout(helpTimer);
  activeHelp = null;
  helpPinned = false;
  tooltip.hidden = true;
}

function positionHelp() {
  if (!activeHelp) return;
  const trigger = activeHelp.row.getBoundingClientRect();
  const region = fields.getBoundingClientRect();
  const pane = form.getBoundingClientRect();
  const left = Math.max(6, pane.left + 6);
  const right = Math.min(innerWidth - 6, pane.right - 6);
  const top = Math.max(6, pane.top + 6);
  const bottom = Math.min(innerHeight - 6, footer.getBoundingClientRect().top - 6);
  if (trigger.bottom <= Math.max(top, region.top) || trigger.top >= Math.min(bottom, region.bottom) || bottom <= top) {
    closeHelp();
    return;
  }
  tooltip.style.maxWidth = `${Math.min(300, right - left)}px`;
  const box = tooltip.getBoundingClientRect();
  const below = trigger.bottom + 5;
  const above = trigger.top - box.height - 5;
  const fitsBelow = below + box.height <= bottom;
  tooltip.style.pointerEvents = fitsBelow || above >= top ? '' : 'none';
  tooltip.style.left = `${Math.max(left, Math.min(trigger.left, right - box.width))}px`;
  tooltip.style.top = `${fitsBelow ? below : Math.max(top, above)}px`;
}

function openHelp(entry, pin = false) {
  clearTimeout(helpTimer);
  if (activeHelp === entry && helpPinned && !pin) return;
  activeHelp = entry;
  helpPinned = pin;
  tooltip.textContent = entry.description;
  tooltip.hidden = false;
  positionHelp();
}

function scheduleHelpClose() {
  clearTimeout(helpTimer);
  helpTimer = setTimeout(() => {
    if (activeHelp && !helpPinned && !activeHelp.row.matches(':hover')
        && !activeHelp.control.matches(':focus-visible') && !tooltip.matches(':hover')) closeHelp();
  }, 150);
}

function addSettingHelp(control, row, description) {
  if (!control.hasAttribute('aria-describedby')) {
    const note = document.createElement('span');
    note.id = `setting-note-${control.id}`;
    note.textContent = description;
    note.hidden = true;
    row.after(note);
    control.setAttribute('aria-describedby', note.id);
  }
  const entry = {control, row, description};
  row.addEventListener('pointerenter', event => {
    if (event.pointerType !== 'touch') openHelp(entry);
  });
  row.addEventListener('pointerleave', scheduleHelpClose);
  row.addEventListener('pointerup', event => {
    if (event.pointerType === 'touch') openHelp(entry, true);
  });
  control.addEventListener('focus', () => {
    if (control.matches(':focus-visible')) openHelp(entry);
  });
  control.addEventListener('blur', scheduleHelpClose);
}

const fieldHelp = {
  breakaway_gap: 'Clearance between the top of a brick and the spacer around its studs. A smaller gap holds tighter. The most it can be is 1.5 times the layer height.',
  underside_gap: 'Clearance under the whole next level, bricks and scaffold alike. A smaller gap holds tighter. The most it can be is 1.5 times the layer height.',
  spacer_clearance: 'Base side clearance for the breakaway spacer around the studs.',
  stud_diameter: 'Diameter of the top studs. The socket size also uses this dimension.',
  stud_height: 'Height of each stud above the piece.',
  stud_tip_radius: 'Rounds the top edge of a stud so it can slide into its socket.',
  stud_clearance: 'Extra space per side around each stud inside its socket.',
  socket_depth: 'Depth of the recesses on the underside of each piece.',
  deck_thickness: 'Thickness of the top surface beneath the studs.',
  line_width: 'Extrusion width used for most brick and spacer paths.',
  brim_loops: 'Minimum number of loops around the tower on the bed.',
  brick_speed: 'Target speed for printing the brick between purge moves.',
  first_layer_speed: 'Speed limit for the first layer of each piece, including the layer on the bed.',
  tower_z_offset: 'Adds to the slicer’s Z offset for the whole tower. A negative value brings it closer to the bed. It’s reduced on first layers thinner than 0.2 mm.',
  max_purge_speed: 'Upper speed limit while dispensing purge material onto the tower.',
  z_lift: 'How far the nozzle lifts to travel above the printed tower.',
  brick_gap: 'Horizontal gap between neighbouring pieces on the same level.',
};

for (const control of form.querySelectorAll('.tower-settings input[type=checkbox]')) {
  const label = control.closest('label');
  const description = label.nextElementSibling?.matches('.sub') ? label.nextElementSibling.textContent :
    'Uses the prime tower to print bricks when you export or send G-code.';
  addSettingHelp(control, label, description);
}
addSettingHelp(extraFilament, document.getElementById('extra-filament-row'),
  document.getElementById('extra-filament-hint').textContent);
addSettingHelp(sameSize, document.getElementById('same-size-row'),
  document.getElementById('same-size-hint').textContent);
for (const control of form.querySelectorAll('.tuning-field input')) {
  const label = control.closest('label');
  const description = fieldHelp[control.id] ?? label.querySelector('small')?.textContent;
  if (description) addSettingHelp(control, label, description);
}
for (const control of form.querySelectorAll('.piece input')) {
  const label = control.closest('label');
  addSettingHelp(control, label, label.querySelector('.piece-copy small').textContent);
}
tooltip.addEventListener('pointerenter', () => clearTimeout(helpTimer));
tooltip.addEventListener('pointerleave', scheduleHelpClose);
document.addEventListener('pointerdown', event => {
  if (activeHelp && !activeHelp.row.contains(event.target) && !tooltip.contains(event.target)) closeHelp();
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && activeHelp) {
    closeHelp();
    event.preventDefault();
  }
});
document.addEventListener('scroll', positionHelp, {capture: true});
window.addEventListener('resize', positionHelp);

function parseConfig(config) {
  const value = typeof config === 'string' ? JSON.parse(config || '{}') : config;
  return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
}

function parseSizeList(value) {
  const sizes = new Set();
  for (const entry of String(value).replace(/\s*([xX*])\s*/g, 'x').split(/[,;\s]+/)) {
    const match = /^(\d+)x(\d+)$/.exec(entry);
    if (!match) continue;
    const a = Number(match[1]), b = Number(match[2]);
    const rows = Math.min(a, b), columns = Math.max(a, b);
    const size = `${rows}x${columns}`;
    if (size === '1x6' || size === '2x6') continue;
    if (rows >= 1 && rows <= 8 && columns <= 16) sizes.add(size);
  }
  return [...sizes];
}

function fillSizes() {
  box.replaceChildren();
  for (const size of new Set([...SIZES, ...savedSizes])) {
    const [rows, columns] = size.split('x').map(Number);
    const label = document.createElement('label');
    label.className = 'size';
    label.innerHTML = `<input type="checkbox" data-size="${size}">
      <span class="footprint" aria-hidden="true" style="--stud-cols:${columns};--stud-rows:${rows}">${'<i></i>'.repeat(rows * columns)}</span>
      <span class="size-name">${rows}&times;${columns}</span>`;
    label.firstElementChild.checked = savedSizes.includes(size);
    box.appendChild(label);
  }
}
box.addEventListener('change', e => {
  if (!box.querySelector(':checked')) e.target.checked = true;
});

function settingEnabled(value) {
  return /^(1|true|yes|on)$/i.test(String(value).trim());
}

function legacyFinishEnabled(config) {
  return !Object.hasOwn(config, 'finish_last_brick') || settingEnabled(config.finish_last_brick);
}

function validNumber(input) {
  const validity = input.validity;
  // The arrow increment still allows finer values to be entered or loaded.
  return Number.isFinite(input.valueAsNumber) && !validity.rangeUnderflow && !validity.rangeOverflow
    && (input.step !== '1' || !validity.stepMismatch);
}

function showExtraFilament() {
  const value = extraFilament.valueAsNumber;
  const text = value < 0 ? 'Auto' : `${value}%`;
  extraFilamentValue.value = text;
  extraFilament.setAttribute('aria-valuetext', text);
}
extraFilament.addEventListener('input', showExtraFilament);

function showSameSize() {
  const value = sameSize.valueAsNumber;
  const text = value >= 100 ? 'No limit' : `${value}%`;
  sameSizeValue.value = text;
  sameSize.setAttribute('aria-valuetext', text);
}
sameSize.addEventListener('input', showSameSize);

function fill(config) {
  saved = config;
  const hasLegacyFinish = Object.hasOwn(config, 'finish_last_brick') || Object.hasOwn(config, 'extra_finish_visits');
  for (const key of ids) {
    const el = document.getElementById(key);
    if (!el) continue;
    const value = Object.hasOwn(config, key) ? config[key]
      : key === 'finish_top_block' && hasLegacyFinish
        ? legacyFinishEnabled(config) && settingEnabled(config.extra_finish_visits)
        : D[key];
    if (el === extraFilament) {
      const percent = typeof value === 'string' && value.trim() ? Number(value) : value;
      el.value = Number.isInteger(percent) && percent >= 0 && percent <= 100 ? percent : -1;
      showExtraFilament();
    } else if (el === sameSize) {
      const percent = typeof value === 'string' && value.trim() ? Number(value) : value;
      el.value = Number.isInteger(percent) && percent >= 20 && percent <= 100 ? percent : D[key];
      showSameSize();
    } else if (el.type === 'checkbox') {
      el.checked = settingEnabled(value);
    } else {
      el.value = value;
      if (el.type === 'number' && !validNumber(el)) el.value = D[key];
    }
  }
  savedSizes = parseSizeList(config.brick_sizes ?? D.brick_sizes);
  if (!savedSizes.length) savedSizes = ['2x4'];
  fillSizes();
}

function read() {
  const config = {...saved};
  for (const key of ids) {
    const el = document.getElementById(key);
    if (!el) continue;
    if (el === extraFilament) config[key] = el.valueAsNumber < 0 ? null : el.valueAsNumber;
    else if (el.type === 'checkbox') config[key] = el.checked;
    else if (el.type === 'number' || el === sameSize) config[key] = el.valueAsNumber;
    else config[key] = el.value;
  }
  // Keep an old explicit last-purge cutoff when the user leaves finishing off.
  if (!config.finish_top_block && !Object.hasOwn(saved, 'finish_top_block') && !legacyFinishEnabled(saved))
    delete config.finish_top_block;
  else
    delete config.finish_last_brick;
  delete config.extra_finish_visits;
  delete config.solid_spacer_cap;
  delete config.brick_style;
  delete config.minimum_inner_fill;
  delete config.socket_fill_density;
  const selected = new Set([...box.querySelectorAll(':checked')].map(el => el.dataset.size));
  config.brick_sizes = [...new Set([...savedSizes, ...selected])].filter(size => selected.has(size)).join(',');
  return config;
}

function updatePluginActions() {
  const context = host?.getContext?.() ?? {};
  const preset = context.scope === 'preset';
  save.disabled = !loaded || pendingSave !== null || context.readOnly === true;
  save.textContent = preset ? 'Apply to preset' : 'Save defaults';
  const useGlobal = preset && typeof host?.restoreDefaults === 'function';
  restore.hidden = false;
  restore.disabled = save.disabled || (useGlobal && context.hasPresetOverride === false);
  restore.textContent = useGlobal ? 'Use global defaults' : 'Restore defaults';
  restore.title = useGlobal ? 'Remove this preset’s OrcaBricks settings and follow the global defaults.'
    : 'Restore the built-in OrcaBricks settings on all tabs.';
  if (context.readOnly) {
    scopeNote.textContent = 'This preset is read-only. Use an editable Process preset or set defaults under Plugins.';
  } else if (preset) {
    scopeNote.textContent = 'Apply changes here, then save the Process preset in OrcaSlicer to keep them after a restart.';
  } else if (context.scope === 'global') {
    scopeNote.textContent = 'Settings saved here become OrcaBricks defaults.';
  } else {
    scopeNote.textContent = '';
  }
  scopeNote.hidden = !scopeNote.textContent;
  scopeNote.toggleAttribute('data-read-only', context.readOnly === true);
}

function sameSettings(a, b) {
  return ids.every(key => a[key] === b[key]);
}

function finishSaving(message) {
  clearTimeout(saveTimer);
  pendingSave = null;
  updatePluginActions();
  status.textContent = message;
}

function receiveConfig(raw) {
  let config;
  try {
    config = parseConfig(raw);
  } catch {
    if (!loaded) status.textContent = 'Could not load saved settings.';
    return;
  }
  if (pendingSave === null) {
    fill(config);
    loaded = true;
    status.textContent = '';
    updatePluginActions();
    return;
  }
  // The host echoes the configuration after it accepts it.
  if (!sameSettings(config, pendingSave)) return;
  const latestEditsIncluded = sameSettings(read(), pendingSave);
  saved = config;
  savedSizes = parseSizeList(config.brick_sizes);
  const preset = host.getContext?.()?.scope === 'preset';
  finishSaving(latestEditsIncluded ? (preset ? 'Applied to preset' : 'Saved') : 'Apply your latest edits when ready.');
}

function checkedConfig() {
  const invalid = [...form.querySelectorAll('input[type=number]')].find(el => !validNumber(el));
  if (!invalid) return read();
  const panel = invalid.closest('.settings-panel');
  selectTab(document.getElementById(panel.getAttribute('aria-labelledby')));
  const section = invalid.closest('details');
  if (section) section.open = true;
  status.textContent = 'Check the highlighted value.';
  invalid.reportValidity();
  return null;
}

function useConfigFiles() {
  const actions = document.getElementById('file-actions');
  const open = document.getElementById('open-config');
  const reset = document.getElementById('reset-settings');
  const localEditor = document.body.classList.contains('local-editor');
  const supported = localEditor || typeof window.showOpenFilePicker === 'function';
  let selected = null;

  function setBusy(busy) {
    open.disabled = busy || !supported;
    fields.disabled = reset.disabled = save.disabled = busy || selected === null;
  }

  function showFile(file) {
    const config = JSON.parse(file.source);
    if (!config || typeof config !== 'object' || Array.isArray(config)) throw new Error();
    fill(config);
    selected = file;
    scopeNote.textContent = `Editing ${file.name}. Save changes to update this file.`;
    status.textContent = '';
  }

  async function loadLocalFile() {
    setBusy(true);
    status.textContent = 'Loading settings…';
    try {
      const response = await fetch('settings');
      if (!response.ok) throw new Error();
      showFile({source: await response.text(), etag: response.headers.get('ETag'),
        name: decodeURIComponent(response.headers.get('X-OrcaBricks-Config-Name'))});
    } catch {
      status.textContent = 'Could not open settings. Check the JSON file and reload.';
    } finally {
      setBusy(false);
    }
  }

  actions.hidden = false;
  save.textContent = 'Save changes';
  if (!localEditor) {
    scopeNote.textContent = supported ? 'Open the JSON file your post-processing command uses with --config.'
      : 'Open this page in Chrome or Edge to edit a local settings file.';
  }
  scopeNote.hidden = false;
  fill({});
  setBusy(false);

  async function pickFile() {
    setBusy(true);
    try {
      const [handle] = await window.showOpenFilePicker({
        id: 'orcabricks-settings',
        types: [{description: 'JSON settings', accept: {'application/json': ['.json']}}],
      });
      showFile({handle, source: await (await handle.getFile()).text(), name: handle.name});
    } catch (error) {
      if (error.name === 'SecurityError') {
        status.textContent = 'This browser blocked file access. Try opening the page directly in Chrome or Edge.';
      } else if (error.name !== 'AbortError') {
        status.textContent = 'Could not open this file. Choose an OrcaBricks settings JSON file.';
      }
    } finally {
      setBusy(false);
    }
  }

  open.addEventListener('click', localEditor ? loadLocalFile : pickFile);
  if (localEditor) {
    open.textContent = 'Reload JSON';
    loadLocalFile();
  }

  reset.addEventListener('click', () => {
    fill({});
    status.textContent = 'Defaults restored. Save changes to update the file.';
  });

  save.addEventListener('click', async () => {
    const config = checkedConfig();
    if (!config) return;
    const {handle, source, etag, name} = selected;
    const json = JSON.stringify(config, null, 2) + '\n';
    setBusy(true);
    status.textContent = 'Saving…';
    let stream;
    try {
      if (localEditor) {
        const response = await fetch('settings', {method: 'PUT', body: json,
          headers: {'Content-Type': 'application/json', 'If-Match': etag}});
        if (response.status === 409) {
          status.textContent = 'The file changed on disk. Reload it before saving.';
          return;
        }
        if (!response.ok) throw new Error();
        selected.etag = response.headers.get('ETag');
      } else {
        stream = await handle.createWritable({mode: 'exclusive'});
        // Keep edits made outside this page since the file was opened.
        if (await (await handle.getFile()).text() !== source) {
          await stream.abort();
          status.textContent = 'The file changed on disk. Open it again before saving.';
          return;
        }
        await stream.write(json);
        await stream.close();
      }
      selected.source = json;
      saved = config;
      savedSizes = parseSizeList(config.brick_sizes);
      status.textContent = `Saved ${name}.`;
    } catch (error) {
      if (stream) await stream.abort().catch(() => {});
      status.textContent = error.name === 'NotAllowedError'
        ? 'Could not save. Allow file changes when the browser asks, then try again.'
        : 'Could not save the settings file. Check that it is accessible and try again.';
    } finally {
      setBusy(false);
    }
  });

}

if (standalone) {
  useConfigFiles();
} else if (typeof host?.onConfig === 'function') {
  host.onConfig(receiveConfig);
} else if (typeof host?.getConfig === 'function') {
  Promise.resolve().then(() => host.getConfig()).then(receiveConfig)
    .catch(() => { status.textContent = 'Could not load saved settings.'; });
} else {
  status.textContent = 'OrcaSlicer settings are unavailable.';
}

form.addEventListener('input', () => { status.textContent = ''; });
restore.addEventListener('click', () => {
  if (restore.disabled) return;
  closeHelp();
  status.textContent = '';
  if (typeof host.restoreDefaults === 'function') {
    // Orca confirms the reset and sends the effective settings back through onConfig.
    try {
      host.restoreDefaults();
    } catch {
      status.textContent = 'Could not restore defaults.';
    }
  } else {
    // Older hosts can still load the built-in values for review before saving.
    fill({...saved, ...D});
    status.textContent = 'Defaults loaded. Changes are unsaved.';
  }
});

// OrcaSlicer's configuration iframe allows scripts but blocks form submission.
if (!standalone) save.addEventListener('click', () => {
  if (save.disabled) return;
  const config = checkedConfig();
  if (!config) return;
  pendingSave = config;
  updatePluginActions();
  status.textContent = 'Saving…';
  saveTimer = setTimeout(() => finishSaving('OrcaSlicer did not confirm the save. Check the dialog for errors.'), 5000);
  try {
    host.saveConfig(config);
    if (typeof host.onConfig !== 'function')
      finishSaving('Save requested. Reopen the settings to verify.');
  } catch {
    finishSaving('Could not save settings.');
  }
});
</script></body></html>"""


def render_config_page(*, standalone=False, local_editor=False, last_preview=None):
    preview = json.dumps(last_preview).replace("<", r"\u003c")
    page_class = "standalone" if standalone else ""
    if local_editor:
        page_class = "standalone local-editor"
    return (CONFIG_HTML.replace("__PAGE_CLASS__", page_class)
            .replace("__DEFAULTS__", json.dumps(DEFAULTS)).replace("__LAST_PREVIEW__", preview))


def _write_atomic(path, text, *, errors="surrogateescape"):
    tmp = None
    try:
        directory = os.path.dirname(os.path.abspath(path))
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".orcabricks-", suffix=".tmp", mode="w",
                                         encoding="utf-8", errors=errors, newline="", delete=False) as f:
            tmp = f.name
            f.write(text)
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            os.unlink(tmp)


def _run_on_file(path: str, raw_cfg: dict | None, config_lookup=None, *, output_path=None, display_name=None):
    with open(path, "r", encoding="utf-8", errors="surrogateescape", newline="") as f:
        text = f.read()
    try:
        new_text, msg, info = process_gcode(text, raw_cfg, config_lookup)
    except Skip as e:
        already_processed = MARK in text
        source = display_name or path
        if already_processed:
            info = attempt_report("Brick tower already present", "This file was already processed by OrcaBricks", source)
            return True, info["short"], info
        info = attempt_report(e.title, str(e), source, next_step=e.next_step, details=e.details)
        msg = info["short"] if e.title == "Brick tower skipped" else "Brick tower skipped. " + info["short"]
        return False, msg, info
    # Replace the export once the full rewrite is ready.
    _write_atomic(output_path or path, new_text)
    return True, msg, info


def _notify(built: bool, info: dict):
    text, html = info["short"], info["preview_html"]
    try:
        ui = orca.host.ui
        L = ui.NotificationLevel
        level = L.RegularNotificationLevel if built else L.WarningNotificationLevel
        if html:
            def show():
                try:
                    try:
                        ui.create_window(html=html, title="Brick Prime Tower", width=600, height=660)
                    except TypeError:
                        ui.create_window(html=html, title="Brick Prime Tower")
                except Exception:
                    pass
                return True
            action = "Show bricks" if info.get("preview_levels") else "Show details"
            ui.push_notification(level, text, hyper_text=action, on_click=show)
        else:
            ui.push_notification(level, text)
        print("[Brick Prime Tower] notification shown: " + text, file=sys.stderr)
    except Exception as e:
        print(f"[Brick Prime Tower] could not show notification: {e!r}", file=sys.stderr)


try:
    import orca
except ImportError:
    orca = None

if orca is not None:
    # The settings window can reopen the last preview during this OrcaSlicer session.
    _last_brick_preview: tuple[str, list[tuple[int, list[str]]]] | None = None

    class BrickPrimeTower(orca.slicing.SlicingPipelineCapabilityBase):
        def get_name(self):
            return "Brick Prime Tower"

        def get_default_config(self):
            return dict(DEFAULTS)

        def has_config_ui(self):
            return True

        def get_config_ui(self):
            return render_config_page(last_preview=_last_brick_preview)

        def _config(self):
            try:
                return json.loads(self.get_config() or "{}")
            except Exception:
                return {}

        def execute(self, ctx):
            global _last_brick_preview
            if ctx.step != orca.slicing.Step.psGCodePostProcess or not ctx.gcode_path:
                return orca.ExecutionResult.success()
            lookup = getattr(ctx, "config_value", None)
            filename = os.path.basename(getattr(ctx, "output_name", "") or "")
            try:
                built, msg, info = _run_on_file(ctx.gcode_path, self._config(), lookup, display_name=filename)
            except Exception as e:
                built = False
                info = error_report(e, filename or ctx.gcode_path)
                msg = info["short"]
            levels = info.get("preview_levels")
            if built and levels:
                _last_brick_preview = (filename, levels)
            _notify(built, info)
            return orca.ExecutionResult.success(msg)

    @orca.plugin
    class BrickPrimeTowerPlugin(orca.base):
        def register_capabilities(self):
            orca.register_capability(BrickPrimeTower)


def _same_file(a, b):
    if os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b)):
        return True
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _edit_config(config_path):
    import hashlib
    import secrets
    import threading
    import webbrowser
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import quote

    filename = quote(os.path.basename(config_path), safe="")
    config_path = os.path.realpath(config_path)
    size_limit = 1024 * 1024
    page_path = "/" + secrets.token_urlsafe(24) + "/"
    settings_path = page_path + "settings"
    save_lock = threading.Lock()

    def read_config():
        with open(config_path, "rb") as f:
            data = f.read(size_limit + 1)
        if len(data) > size_limit:
            raise ValueError("The settings file is too large.")
        return data

    def parse_config(text):
        def invalid_constant(_):
            raise ValueError("Settings must contain valid JSON.")

        if not isinstance(json.loads(text, parse_constant=invalid_constant), dict):
            raise ValueError("The settings file must contain a JSON object.")

    def etag(data):
        return '"' + hashlib.sha256(data).hexdigest() + '"'

    try:
        read_config()
    except FileNotFoundError:
        print(f"Settings file not found at {config_path}. Save OrcaBricks-settings.json there or use --config.", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"Could not open the settings file. {error}", file=sys.stderr)
        return 1

    class EditorHandler(BaseHTTPRequestHandler):
        timeout = 15

        def log_message(self, *args):
            pass

        def reply(self, status, body=b"", *, mime="text/plain; charset=utf-8", version=None, settings=False):
            self.send_response(status)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            if status != 204:
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(body)))
            if version is not None:
                self.send_header("ETag", version)
            if settings:
                self.send_header("X-OrcaBricks-Config-Name", filename)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def check_path(self, paths):
            if self.headers.get_all("Host") != [host]:
                self.reply(403, b"Invalid settings editor host.")
            elif self.path not in paths:
                self.reply(404, b"Settings editor page not found.")
            else:
                return True
            return False

        def do_GET(self):
            if not self.check_path((page_path, settings_path)):
                return
            if self.path == page_path:
                page = render_config_page(standalone=True, local_editor=True)
                self.reply(200, page.encode("utf-8"), mime="text/html; charset=utf-8")
                return
            try:
                data = read_config()
                parse_config(data.decode("utf-8-sig"))
            except FileNotFoundError:
                self.reply(404, b"The settings file is missing. Restore it and reload the page.")
            except (OSError, ValueError, RecursionError):
                self.reply(400, b"Could not read the settings file. Check that it contains a JSON object.")
            else:
                self.reply(200, data, mime="application/json", version=etag(data), settings=True)

        def do_PUT(self):
            if not self.check_path((settings_path,)):
                return
            if self.headers.get_all("Origin") != [origin]:
                self.reply(403, b"Save settings from the local editor page.")
                return
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get("Transfer-Encoding") or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
                self.reply(400, b"Invalid settings request length.")
                return
            length = int(lengths[0])
            if length > size_limit:
                self.reply(413, b"The settings file is too large.")
                return
            try:
                data = self.rfile.read(length)
                if len(data) != length:
                    raise ValueError("Incomplete settings request.")
                text = data.decode("utf-8")
                parse_config(text)
            except (OSError, ValueError, RecursionError):
                self.reply(400, b"Could not save settings. Send a valid JSON object.")
                return

            with save_lock:
                try:
                    current = read_config()
                except FileNotFoundError:
                    self.reply(409, b"The settings file was removed. Restore it and reload the page.")
                    return
                except (OSError, ValueError):
                    self.reply(409, b"The settings file cannot be read. Check the file and reload the page.")
                    return
                if self.headers.get_all("If-Match") != [etag(current)]:
                    self.reply(409, b"The settings file changed on disk. Reload the page before saving.")
                    return
                try:
                    _write_atomic(config_path, text)
                except OSError:
                    self.reply(500, b"Could not save the settings file. Check that it is writable.")
                    return
            self.reply(204, version=etag(data))

    try:
        with ThreadingHTTPServer(("127.0.0.1", 0), EditorHandler) as server:
            host = f"127.0.0.1:{server.server_port}"
            origin = "http://" + host
            url = origin + page_path
            print(f"Open {url} to edit OrcaBricks settings. Press Ctrl+C to close the editor.", flush=True)
            try:
                webbrowser.open(url)
            except webbrowser.Error:
                pass
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as error:
        print(f"Could not start the settings editor. {error}", file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Rewrite an OrcaSlicer prime tower into stackable bricks.")
    ap.add_argument("gcode", nargs="?", help="G-code file (edited in place unless -o is given)")
    ap.add_argument("-o", "--output", help="write here instead of editing in place")
    ap.add_argument("--config", help="JSON file with settings")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="override one setting")
    ap.add_argument("--preview", metavar="HTML", help="write a brick preview or failure report here")
    ap.add_argument("--edit-config", action="store_true", help="edit the settings JSON in a local browser page")
    a = ap.parse_args(argv)
    if a.edit_config:
        if a.gcode or a.output or a.set or a.preview:
            ap.error("--edit-config can only be combined with --config")
        config = a.config or os.path.join(os.path.dirname(os.path.abspath(__file__)), "OrcaBricks-settings.json")
        return _edit_config(config)
    if not a.gcode:
        ap.error("a G-code file is required unless --edit-config is used")
    if a.preview and any(_same_file(a.preview, path) for path in (a.gcode, a.output, a.config) if path):
        ap.error("--preview needs a separate path from the G-code and settings files")

    status = 0
    try:
        raw = {}
        if a.config:
            with open(a.config, encoding="utf-8") as f:
                raw.update(json.load(f))
        for kv in a.set:
            k, _, v = kv.partition("=")
            raw[k.strip()] = v.strip()
        _, msg, info = _run_on_file(a.gcode, raw, output_path=a.output)
    except Exception as e:
        status = 1
        info = error_report(e, a.gcode)
        print(info["short"], file=sys.stderr)
    else:
        print(msg)
    if a.preview:
        try:
            _write_atomic(a.preview, info["preview_html"], errors="replace")
        except OSError as e:
            print(f"Could not write the OrcaBricks HTML report: {e}", file=sys.stderr)
            return 1
    return status


if __name__ == "__main__" and orca is None:
    sys.exit(main())

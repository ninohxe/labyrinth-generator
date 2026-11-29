#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Backrooms-Labyrinth-Generator
=============================

Erzeugt einen schematischen Grundriss (Draufsicht) auf einem Voxel-Raster
und speichert ihn als SVG im Blaupausen-Stil.

Nur Python-Standardbibliothek – keine Installation nötig.

Beispiel:
    python labyrinth.py --width 81 --length 61 --wide 30 --rooms 6 --entrance sued

Alle Optionen:
    python labyrinth.py --help
"""

from __future__ import annotations

import argparse
import html
import random
import sys
from dataclasses import dataclass

WALL = 1
FLOOR = 0

SIDE_ALIASES = {
    "n": "N", "nord": "N", "norden": "N", "north": "N", "oben": "N", "top": "N",
    "s": "S", "sued": "S", "süd": "S", "sueden": "S", "süden": "S", "south": "S",
    "unten": "S", "bottom": "S",
    "o": "E", "e": "E", "ost": "E", "osten": "E", "east": "E", "rechts": "E", "right": "E",
    "w": "W", "west": "W", "westen": "W", "links": "W", "left": "W",
    "zufall": "?", "random": "?", "?": "?",
}
SIDE_NAMES = {"N": "NORD", "S": "SÜD", "E": "OST", "W": "WEST"}

STYLES = {
    # Klassische Blaupause: eine Grundfarbe, eine Tinte.
    "blueprint": {"bg": "#123f7a", "ink": "#e9f1ff"},
    # Rein schematisch: schwarz auf weiß.
    "mono": {"bg": "#ffffff", "ink": "#111111"},
}

FONT = "'DejaVu Sans Mono','Consolas','Courier New',monospace"


# --------------------------------------------------------------------------- #
#  Datenstrukturen
# --------------------------------------------------------------------------- #

@dataclass
class Room:
    id: int
    i: int          # Rasterspalte (grob)
    j: int          # Rasterzeile (grob)
    cw: int         # Breite in Rasterzellen
    ch: int         # Länge in Rasterzellen
    x: int = 0      # Voxel-Koordinaten
    y: int = 0
    w: int = 0
    h: int = 0
    pillars: bool = False

    def contains(self, node: tuple[int, int]) -> bool:
        i, j = node
        return self.i <= i < self.i + self.cw and self.j <= j < self.j + self.ch


@dataclass
class Opening:
    kind: str       # "EINGANG" / "AUSGANG"
    side: str       # N / S / E / W
    pos: float      # Prozent entlang der Seite (0 … 100)
    start: int      # erster offener Voxel entlang der Seite
    width: int      # Breite der Öffnung in Voxeln


# --------------------------------------------------------------------------- #
#  Generator
# --------------------------------------------------------------------------- #

class BackroomsGenerator:
    """
    Aufbau:
      1. Die Fläche wird in ein grobes Raster geteilt (Rasterweite = breite
         Gangbreite + 1 Wand-Voxel).
      2. Räume werden als Rechtecke auf dieses Raster gelegt.
      3. Ein zufälliger Irrgarten (Growing-Tree) verbindet alle Rasterpunkte,
         dazu kommen Querverbindungen (Schleifen) – typisch Backrooms.
      4. Gerade Gangstücke werden als "breit" oder "schmal" markiert, bis der
         gewünschte Anteil erreicht ist.
      5. Alles wird ins Voxel-Raster geschnitten, Räume bekommen optional
         Stützen, dann werden Ein-/Ausgang durch die Außenwand gebrochen.
    """

    def __init__(
        self,
        width: int,
        length: int,
        wide_share: float = 0.3,
        rooms: int = 5,
        entrance: tuple[str, float | None] = ("S", 50.0),
        exit_: tuple[str, float | None] | None = None,
        loops: float = 0.2,
        pillar_chance: float = 0.4,
        wide_width: int = 3,
        narrow_width: int = 1,
        room_size: tuple[int, int] | None = None,
        seed: int | None = None,
    ):
        if wide_width % 2 == 0:
            wide_width += 1
        if narrow_width % 2 == 0:
            narrow_width += 1
        narrow_width = max(1, min(narrow_width, wide_width))

        self.W = width
        self.L = length
        self.ww = wide_width
        self.nw = narrow_width
        self.P = wide_width + 1                      # Rasterweite
        self.cols = (width - 1) // self.P
        self.rows = (length - 1) // self.P
        if self.cols < 2 or self.rows < 2:
            m = 2 * self.P + 1
            raise ValueError(
                f"Fläche zu klein: mindestens {m} × {m} Voxel bei breiter Gangbreite {wide_width}."
            )
        # Rest-Voxel gleichmäßig auf die Außenwände verteilen
        self.offx = ((width - 1) - self.cols * self.P) // 2
        self.offy = ((length - 1) - self.rows * self.P) // 2

        self.wide_share = max(0.0, min(1.0, wide_share))
        self.n_rooms = max(0, rooms)
        self.entrance = entrance
        self.exit = exit_
        self.loops = max(0.0, min(1.0, loops))
        self.pillar_chance = max(0.0, min(1.0, pillar_chance))
        self.room_size = room_size

        self.seed = seed if seed is not None else random.randrange(1_000_000)
        self.rng = random.Random(self.seed)

        self.grid = [[WALL] * width for _ in range(length)]
        self.rooms: list[Room] = []
        self.openings: list[Opening] = []
        self.node_width: dict[tuple[int, int], int] = {}
        self.stats: dict[str, float] = {}

    # ---- Raster-Hilfen ---------------------------------------------------- #

    def origin(self, i: int, j: int) -> tuple[int, int]:
        """Linke obere Voxel-Ecke des Rasterblocks (i, j)."""
        return self.offx + 1 + i * self.P, self.offy + 1 + j * self.P

    def center(self, i: int, j: int) -> tuple[int, int]:
        ox, oy = self.origin(i, j)
        return ox + self.ww // 2, oy + self.ww // 2

    def neighbours(self, node):
        i, j = node
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ni, nj = i + di, j + dj
            if 0 <= ni < self.cols and 0 <= nj < self.rows:
                yield ni, nj

    @staticmethod
    def edge(a, b):
        return (a, b) if a <= b else (b, a)

    def fill(self, x0, y0, x1, y1, value):
        """Rechteck inklusive beider Ecken setzen (auf die Fläche begrenzt)."""
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(self.W - 1, x1), min(self.L - 1, y1)
        for y in range(y0, y1 + 1):
            row = self.grid[y]
            for x in range(x0, x1 + 1):
                row[x] = value

    # ---- Schritte --------------------------------------------------------- #

    def place_rooms(self):
        if self.room_size:
            lo, hi = self.room_size
            cmin = max(1, round((lo + 1) / self.P))
            cmax = max(cmin, round((hi + 1) / self.P))
        else:
            cmin = 2
            cmax = max(2, min(self.cols, self.rows) // 3)
        cmax_x = min(cmax, self.cols)
        cmax_y = min(cmax, self.rows)
        cmin_x = min(cmin, cmax_x)
        cmin_y = min(cmin, cmax_y)

        attempts = 300 * max(1, self.n_rooms)
        while len(self.rooms) < self.n_rooms and attempts > 0:
            attempts -= 1
            cw = self.rng.randint(cmin_x, cmax_x)
            ch = self.rng.randint(cmin_y, cmax_y)
            i = self.rng.randint(0, self.cols - cw)
            j = self.rng.randint(0, self.rows - ch)
            # mindestens eine Rasterzelle Abstand zu anderen Räumen
            clash = any(
                i - 1 < r.i + r.cw and r.i - 1 < i + cw and
                j - 1 < r.j + r.ch and r.j - 1 < j + ch
                for r in self.rooms
            )
            if clash:
                continue
            room = Room(len(self.rooms) + 1, i, j, cw, ch)
            room.x, room.y = self.origin(i, j)
            ex, ey = self.origin(i + cw - 1, j + ch - 1)
            room.w = ex + self.ww - room.x
            room.h = ey + self.ww - room.y
            room.pillars = (cw > 1 and ch > 1) and self.rng.random() < self.pillar_chance
            self.rooms.append(room)

    def build_maze(self) -> set:
        nodes = [(i, j) for j in range(self.rows) for i in range(self.cols)]
        start = self.rng.choice(nodes)
        visited = {start}
        active = [start]
        edges = set()
        while active:
            # Mischung aus "neuester" (lange Gänge) und "zufälliger" (Verzweigungen)
            idx = len(active) - 1 if self.rng.random() < 0.6 else self.rng.randrange(len(active))
            cur = active[idx]
            free = [n for n in self.neighbours(cur) if n not in visited]
            if free:
                nxt = self.rng.choice(free)
                edges.add(self.edge(cur, nxt))
                visited.add(nxt)
                active.append(nxt)
            else:
                active.pop(idx)

        # Schleifen / Querverbindungen
        for n in nodes:
            for m in self.neighbours(n):
                e = self.edge(n, m)
                if e not in edges and self.rng.random() < self.loops / 2:
                    edges.add(e)
        return edges

    def assign_widths(self, edges: set) -> dict:
        """Gerade Gangstücke bilden und als breit/schmal markieren."""
        horiz, vert = {}, {}
        for a, b in edges:
            if a[1] == b[1]:
                horiz.setdefault(a[1], []).append(min(a[0], b[0]))
            else:
                vert.setdefault(a[0], []).append(min(a[1], b[1]))

        runs = []

        def collect(lines, make_edge):
            for k, starts in lines.items():
                starts.sort()
                cur = [starts[0]]
                for s in starts[1:]:
                    if s == cur[-1] + 1:
                        cur.append(s)
                    else:
                        runs.extend(self._split(cur, k, make_edge))
                        cur = [s]
                runs.extend(self._split(cur, k, make_edge))

        collect(horiz, lambda s, k: ((s, k), (s + 1, k)))
        collect(vert, lambda s, k: ((k, s), (k, s + 1)))

        total = sum(len(r) for r in runs)
        target = round(total * self.wide_share)
        self.rng.shuffle(runs)
        widths = {}
        count = 0
        for run in runs:
            take = abs(target - (count + len(run))) < abs(target - count)
            for e in run:
                widths[e] = self.ww if take else self.nw
            if take:
                count += len(run)
        self.stats["corridor_segments"] = total
        self.stats["wide_share"] = (count / total) if total else 0.0
        return widths

    def _split(self, starts, k, make_edge):
        """Lange gerade Strecken in zufällig lange Stücke teilen."""
        out, idx = [], 0
        while idx < len(starts):
            n = self.rng.randint(1, 5)
            out.append([make_edge(s, k) for s in starts[idx:idx + n]])
            idx += n
        return out

    def carve_corridors(self, widths: dict):
        for (a, b), w in widths.items():
            ax, ay = self.center(*a)
            bx, by = self.center(*b)
            h = (w - 1) // 2
            self.fill(min(ax, bx) - h, min(ay, by) - h, max(ax, bx) + h, max(ay, by) + h, FLOOR)
            for n in (a, b):
                self.node_width[n] = max(self.node_width.get(n, 0), w)

    def carve_rooms(self):
        for r in self.rooms:
            self.fill(r.x, r.y, r.x + r.w - 1, r.y + r.h - 1, FLOOR)
            for i in range(r.i, r.i + r.cw):
                for j in range(r.j, r.j + r.ch):
                    self.node_width[(i, j)] = self.ww
            if r.pillars:
                for a in range(r.cw - 1):
                    for b in range(r.ch - 1):
                        ox, oy = self.origin(r.i + a, r.j + b)
                        self.grid[oy + self.ww][ox + self.ww] = WALL

    def carve_opening(self, kind: str, side: str, pos: float | None, avoid: set):
        if side == "?":
            side = self.rng.choice([s for s in "NSEW" if s not in avoid] or list("NSEW"))
        if pos is None:
            pos = self.rng.uniform(0, 100)
        pos = max(0.0, min(100.0, pos))
        n = self.cols if side in "NS" else self.rows
        k = round(pos / 100 * (n - 1))
        node = {
            "N": (k, 0), "S": (k, self.rows - 1),
            "W": (0, k), "E": (self.cols - 1, k),
        }[side]
        cx, cy = self.center(*node)
        w = self.node_width.get(node, self.nw)
        h = (w - 1) // 2
        if side == "N":
            self.fill(cx - h, 0, cx + h, cy, FLOOR)
            start = cx - h
        elif side == "S":
            self.fill(cx - h, cy, cx + h, self.L - 1, FLOOR)
            start = cx - h
        elif side == "W":
            self.fill(0, cy - h, cx, cy + h, FLOOR)
            start = cy - h
        else:
            self.fill(cx, cy - h, self.W - 1, cy + h, FLOOR)
            start = cy - h
        self.openings.append(Opening(kind, side, pos, start, w))
        return side

    # ---- Hauptablauf ------------------------------------------------------ #

    def generate(self):
        self.place_rooms()
        edges = self.build_maze()
        # Verbindungen, die komplett in einem Raum liegen, übernimmt der Raum
        edges = {
            e for e in edges
            if not any(r.contains(e[0]) and r.contains(e[1]) for r in self.rooms)
        }
        widths = self.assign_widths(edges)
        self.carve_corridors(widths)
        self.carve_rooms()

        used = set()
        side, pos = self.entrance
        used.add(self.carve_opening("EINGANG", side, pos, used))
        if self.exit:
            side, pos = self.exit
            self.carve_opening("AUSGANG", side, pos, used)

        floor = sum(row.count(FLOOR) for row in self.grid)
        self.stats["floor_share"] = floor / (self.W * self.L)
        return self

    # ---- Ausgabe ---------------------------------------------------------- #

    def to_ascii(self, wall="█", floor=" ") -> str:
        return "\n".join("".join(wall if c == WALL else floor for c in row) for row in self.grid)


# --------------------------------------------------------------------------- #
#  SVG-Blaupause
# --------------------------------------------------------------------------- #

def render_svg(gen: BackroomsGenerator, cell: float = 8, style: str = "blueprint",
               labels: bool = True, title: str = "BACKROOMS – GRUNDRISS") -> str:
    col = STYLES[style]
    bg, ink = col["bg"], col["ink"]
    W, L = gen.W, gen.L
    Wpx, Lpx = W * cell, L * cell
    pad = 72
    tb_h = 64
    total_w = max(Wpx + 2 * pad, 640)
    total_h = pad + Lpx + pad + tb_h + 14
    x0 = (total_w - Wpx) / 2
    y0 = pad

    def f(v):
        return f"{v:.2f}".rstrip("0").rstrip(".")

    out = []
    a = out.append
    a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{f(total_w)}" height="{f(total_h)}" '
      f'viewBox="0 0 {f(total_w)} {f(total_h)}" font-family="{FONT}">')
    hatch = max(3.0, cell * 0.6)
    a("<defs>"
      f'<pattern id="hatch" patternUnits="userSpaceOnUse" width="{f(hatch)}" height="{f(hatch)}" '
      f'patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="{f(hatch)}" '
      f'stroke="{ink}" stroke-width="0.7" stroke-opacity="0.45"/></pattern>'
      "</defs>")
    a(f'<rect width="100%" height="100%" fill="{bg}"/>')

    # Blattrahmen
    a(f'<rect x="10" y="10" width="{f(total_w - 20)}" height="{f(total_h - 20)}" fill="none" '
      f'stroke="{ink}" stroke-width="1.6"/>')
    a(f'<rect x="14" y="14" width="{f(total_w - 28)}" height="{f(total_h - 28)}" fill="none" '
      f'stroke="{ink}" stroke-width="0.5" stroke-opacity="0.7"/>')

    # Voxel-Raster
    if cell >= 3:
        minor, major = [], []
        for x in range(W + 1):
            (major if x % 10 == 0 else minor).append(f"M{f(x0 + x * cell)} {f(y0)}v{f(Lpx)}")
        for y in range(L + 1):
            (major if y % 10 == 0 else minor).append(f"M{f(x0)} {f(y0 + y * cell)}h{f(Wpx)}")
        a(f'<path d="{"".join(minor)}" stroke="{ink}" stroke-width="0.35" stroke-opacity="0.18" fill="none"/>')
        a(f'<path d="{"".join(major)}" stroke="{ink}" stroke-width="0.6" stroke-opacity="0.35" fill="none"/>')

    # Wandmasse (schraffiert, je Zeile zusammengefasst)
    d = []
    for y, row in enumerate(gen.grid):
        x = 0
        while x < W:
            if row[x] == WALL:
                s = x
                while x < W and row[x] == WALL:
                    x += 1
                d.append(f"M{f(x0 + s * cell)} {f(y0 + y * cell)}h{f((x - s) * cell)}v{f(cell)}h{f(-(x - s) * cell)}z")
            else:
                x += 1
    wall_d = "".join(d)
    a(f'<path d="{wall_d}" fill="{ink}" fill-opacity="0.07"/>')
    a(f'<path d="{wall_d}" fill="url(#hatch)"/>')

    # Wandkanten (nur Übergänge Wand/Boden + Außenkante)
    hs, vs = {}, {}
    g = gen.grid
    for y in range(L):
        for x in range(W):
            if g[y][x] != WALL:
                continue
            if y == 0 or g[y - 1][x] == FLOOR:
                hs.setdefault(y, []).append(x)
            if y == L - 1 or g[y + 1][x] == FLOOR:
                hs.setdefault(y + 1, []).append(x)
            if x == 0 or g[y][x - 1] == FLOOR:
                vs.setdefault(x, []).append(y)
            if x == W - 1 or g[y][x + 1] == FLOOR:
                vs.setdefault(x + 1, []).append(y)

    def runs(values):
        values = sorted(set(values))
        s = p = values[0]
        for v in values[1:]:
            if v != p + 1:
                yield s, p + 1
                s = v
            p = v
        yield s, p + 1

    d = []
    for yl, xs in hs.items():
        for s, e in runs(xs):
            d.append(f"M{f(x0 + s * cell)} {f(y0 + yl * cell)}H{f(x0 + e * cell)}")
    for xl, ys in vs.items():
        for s, e in runs(ys):
            d.append(f"M{f(x0 + xl * cell)} {f(y0 + s * cell)}V{f(y0 + e * cell)}")
    sw = max(1.1, cell * 0.2)
    a(f'<path d="{"".join(d)}" stroke="{ink}" stroke-width="{f(sw)}" stroke-linecap="square" fill="none"/>')

    # Raumbeschriftung
    # (oben links im Raum – dort stehen nie Stützen)
    if labels:
        fs = max(6.5, min(11.0, cell * 1.05))
        for r in gen.rooms:
            lx = x0 + r.x * cell + max(2.0, cell * 0.35)
            ly = y0 + r.y * cell + max(fs + 1, cell * 1.6)
            a(f'<text x="{f(lx)}" y="{f(ly)}" fill="{ink}" font-size="{f(fs)}" letter-spacing="0.5">'
              f'<tspan font-weight="bold">R{r.id}</tspan>'
              f'<tspan fill-opacity="0.75" font-size="{f(fs * 0.75)}"> {r.w}×{r.h}</tspan></text>')

    # Bemaßung – bevorzugt auf Seiten ohne Öffnung, sonst nicht auf der Eingangsseite
    sides = {o.side for o in gen.openings}
    ent_side = gen.openings[0].side
    top = True if "N" not in sides else (False if "S" not in sides else ent_side != "N")
    left = True if "W" not in sides else (False if "E" not in sides else ent_side != "W")
    dim = f'stroke="{ink}" stroke-width="0.7"'
    tick_lbl = cell * 10 >= 22
    dd = 42  # Abstand Maßlinie – Zeichnung

    def label_at(side, length_vox):
        """Maßzahl von einer Öffnung auf derselben Seite wegschieben."""
        for o in gen.openings:
            if o.side == side:
                rel = (o.start + o.width / 2) / length_vox
                if 0.3 < rel < 0.7:
                    return 0.2 if rel >= 0.5 else 0.8
        return 0.5

    dy = y0 - dd if top else y0 + Lpx + dd
    ext = y0 - 4 if top else y0 + Lpx + 4
    a(f'<line x1="{f(x0)}" y1="{f(dy)}" x2="{f(x0 + Wpx)}" y2="{f(dy)}" {dim}/>')
    for xx in (x0, x0 + Wpx):
        a(f'<line x1="{f(xx)}" y1="{f(ext)}" x2="{f(xx)}" y2="{f(dy + (-5 if top else 5))}" {dim}/>')
        a(f'<line x1="{f(xx - 4)}" y1="{f(dy + 4)}" x2="{f(xx + 4)}" y2="{f(dy - 4)}" stroke="{ink}" stroke-width="1.2"/>')
    lbl = f"{W} VOXEL"
    lxx = x0 + Wpx * label_at("N" if top else "S", W)
    a(f'<rect x="{f(lxx - len(lbl) * 3.4 - 4)}" y="{f(dy - 7)}" width="{f(len(lbl) * 6.8 + 8)}" height="14" fill="{bg}"/>')
    a(f'<text x="{f(lxx)}" y="{f(dy + 3.5)}" fill="{ink}" font-size="10" text-anchor="middle" letter-spacing="1">{lbl}</text>')
    if tick_lbl:
        ty = y0 - 7 if top else y0 + Lpx + 14
        for x in range(10, W, 10):
            a(f'<text x="{f(x0 + x * cell)}" y="{f(ty)}" fill="{ink}" fill-opacity="0.7" font-size="7" text-anchor="middle">{x}</text>')

    dx = x0 - dd if left else x0 + Wpx + dd
    ext = x0 - 4 if left else x0 + Wpx + 4
    a(f'<line x1="{f(dx)}" y1="{f(y0)}" x2="{f(dx)}" y2="{f(y0 + Lpx)}" {dim}/>')
    for yy in (y0, y0 + Lpx):
        a(f'<line x1="{f(ext)}" y1="{f(yy)}" x2="{f(dx + (-5 if left else 5))}" y2="{f(yy)}" {dim}/>')
        a(f'<line x1="{f(dx - 4)}" y1="{f(yy + 4)}" x2="{f(dx + 4)}" y2="{f(yy - 4)}" stroke="{ink}" stroke-width="1.2"/>')
    lbl = f"{L} VOXEL"
    cyy = y0 + Lpx * label_at("W" if left else "E", L)
    a(f'<g transform="translate({f(dx)} {f(cyy)}) rotate(-90)">'
      f'<rect x="{f(-len(lbl) * 3.4 - 4)}" y="-7" width="{f(len(lbl) * 6.8 + 8)}" height="14" fill="{bg}"/>'
      f'<text x="0" y="3.5" fill="{ink}" font-size="10" text-anchor="middle" letter-spacing="1">{lbl}</text></g>')
    if tick_lbl:
        tx = x0 - 6 if left else x0 + Wpx + 6
        anchor = "end" if left else "start"
        for y in range(10, L, 10):
            a(f'<text x="{f(tx)}" y="{f(y0 + y * cell + 2.5)}" fill="{ink}" fill-opacity="0.7" font-size="7" text-anchor="{anchor}">{y}</text>')

    # Ein-/Ausgang (nach der Bemaßung, damit die Beschriftung oben liegt)
    def plate(x, y, text, anchor="start"):
        w = len(text) * 6.9 + 6
        rx = x - 3 if anchor == "start" else (x - w + 3 if anchor == "end" else x - w / 2)
        a(f'<rect x="{f(rx)}" y="{f(y - 9)}" width="{f(w)}" height="12" fill="{bg}"/>')
        a(f'<text x="{f(x)}" y="{f(y)}" fill="{ink}" font-size="9" text-anchor="{anchor}" '
          f'letter-spacing="1.5">{text}</text>')

    for op in gen.openings:
        mid = op.start + op.width / 2
        inward = op.kind == "EINGANG"
        if op.side in "NS":
            px = x0 + mid * cell
            edge_y = y0 if op.side == "N" else y0 + Lpx
            sgn = -1 if op.side == "N" else 1
            far, near = edge_y + sgn * 40, edge_y + sgn * 5
            p1, p2 = (far, near) if inward else (near, far)
            a(f'<line x1="{f(px)}" y1="{f(p1)}" x2="{f(px)}" y2="{f(p2)}" stroke="{ink}" stroke-width="1.4"/>')
            hd = -sgn if inward else sgn
            a(f'<path d="M{f(px)} {f(p2)}l-4 {f(-hd * 8)}h8z" fill="{ink}"/>')
            plate(px + 8, edge_y + sgn * 24 + 3, op.kind)
        else:
            py = y0 + mid * cell
            edge_x = x0 if op.side == "W" else x0 + Wpx
            sgn = -1 if op.side == "W" else 1
            far, near = edge_x + sgn * 34, edge_x + sgn * 5
            p1, p2 = (far, near) if inward else (near, far)
            a(f'<line x1="{f(p1)}" y1="{f(py)}" x2="{f(p2)}" y2="{f(py)}" stroke="{ink}" stroke-width="1.4"/>')
            hd = -sgn if inward else sgn
            a(f'<path d="M{f(p2)} {f(py)}l{f(-hd * 8)} -4v8z" fill="{ink}"/>')
            plate(edge_x + sgn * 6, py - 7, op.kind, "end" if op.side == "W" else "start")

    # Nordpfeil
    nx, ny = total_w - 34, 26
    a(f'<text x="{f(nx)}" y="{f(ny)}" fill="{ink}" font-size="9" text-anchor="middle" font-weight="bold">N</text>')
    a(f'<path d="M{f(nx)} {f(ny + 4)}l5 16l-5 -4l-5 4z" fill="{ink}"/>')

    # Schriftfeld
    tx, ty = 14, total_h - 14 - tb_h
    tw = total_w - 28
    a(f'<rect x="{f(tx)}" y="{f(ty)}" width="{f(tw)}" height="{f(tb_h)}" fill="none" stroke="{ink}" stroke-width="1"/>')
    title_w = 262
    a(f'<line x1="{f(tx + title_w)}" y1="{f(ty)}" x2="{f(tx + title_w)}" y2="{f(ty + tb_h)}" stroke="{ink}" stroke-width="0.8"/>')
    a(f'<text x="{f(tx + 12)}" y="{f(ty + 28)}" fill="{ink}" font-size="14" font-weight="bold" letter-spacing="1.5">{html.escape(title.upper())}</text>')
    a(f'<text x="{f(tx + 12)}" y="{f(ty + 46)}" fill="{ink}" fill-opacity="0.75" font-size="8" letter-spacing="1.2">SCHEMATISCHE DRAUFSICHT · VOXELRASTER</text>')

    ent = gen.openings[0]
    ws = gen.stats.get("wide_share", 0) * 100
    ent_txt = f"{SIDE_NAMES[ent.side]} @ {ent.pos:.0f} %"
    if len(gen.openings) > 1:
        ex = gen.openings[1]
        ent_txt += f" / AUS {SIDE_NAMES[ex.side]} @ {ex.pos:.0f} %"
    fields = [
        ("MASSE", f"{W} × {L} VOXEL"),
        ("RÄUME", f"{len(gen.rooms)}"),
        ("GÄNGE", f"BREIT {ws:.0f} % · SCHMAL {100 - ws:.0f} %"),
        ("EINGANG", ent_txt),
        ("SEED", f"{gen.seed}"),
        ("MASSSTAB", "1 KÄSTCHEN = 1 VOXEL"),
    ]
    fw = (tw - title_w) / 3
    for n, (k, v) in enumerate(fields):
        cx = tx + title_w + (n % 3) * fw
        cy = ty + (n // 3) * (tb_h / 2)
        if n % 3:
            a(f'<line x1="{f(cx)}" y1="{f(cy)}" x2="{f(cx)}" y2="{f(cy + tb_h / 2)}" stroke="{ink}" stroke-width="0.5"/>')
        if n // 3 == 1 and n % 3 == 0:
            a(f'<line x1="{f(cx)}" y1="{f(cy)}" x2="{f(tx + tw)}" y2="{f(cy)}" stroke="{ink}" stroke-width="0.5"/>')
        a(f'<text x="{f(cx + 7)}" y="{f(cy + 11)}" fill="{ink}" fill-opacity="0.65" font-size="7" letter-spacing="1">{k}</text>')
        size = 10 if len(v) * 6.1 < fw - 12 else max(6.0, (fw - 12) / len(v) / 0.61)
        a(f'<text x="{f(cx + 7)}" y="{f(cy + 26)}" fill="{ink}" font-size="{f(size)}">{html.escape(v)}</text>')

    a("</svg>")
    return "\n".join(out)


# --------------------------------------------------------------------------- #
#  Kommandozeile
# --------------------------------------------------------------------------- #

def parse_side(value: str) -> str:
    s = SIDE_ALIASES.get(value.strip().lower())
    if not s:
        raise argparse.ArgumentTypeError(
            f"Unbekannte Seite '{value}'. Erlaubt: nord/sued/ost/west, oben/unten/links/rechts, n/s/o/w, zufall"
        )
    return s


def parse_pos(value: str) -> float | None:
    if value.strip().lower() in ("zufall", "random", "?"):
        return None
    try:
        v = float(value.strip().rstrip("%"))
    except ValueError:
        raise argparse.ArgumentTypeError("Position als Prozent 0–100 angeben oder 'zufall'.")
    if not 0 <= v <= 100:
        raise argparse.ArgumentTypeError("Position muss zwischen 0 und 100 liegen.")
    return v


def parse_range(value: str) -> tuple[int, int]:
    try:
        if "-" in value:
            lo, hi = (int(p) for p in value.split("-", 1))
        else:
            lo = hi = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Raumgröße als MIN-MAX angeben, z. B. 7-15.")
    if lo < 1 or hi < lo:
        raise argparse.ArgumentTypeError("Raumgröße: MIN ≥ 1 und MAX ≥ MIN.")
    return lo, hi


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="labyrinth.py",
        description="Backrooms-Labyrinth-Generator – erzeugt einen Grundriss im Voxel-Raster als SVG-Blaupause.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    g = p.add_argument_group("Fläche")
    g.add_argument("-W", "--width", type=int, default=81, help="Breite in Voxeln (x)")
    g.add_argument("-L", "--length", type=int, default=61, help="Länge in Voxeln (y)")

    g = p.add_argument_group("Gänge")
    g.add_argument("--wide", type=float, default=None,
                   help="Anteil breiter Gänge in Prozent (Standard 30)")
    g.add_argument("--narrow", type=float, default=None,
                   help="Anteil schmaler Gänge in Prozent (Rest, wenn nicht angegeben)")
    g.add_argument("--wide-width", type=int, default=3, help="Breite eines breiten Gangs in Voxeln (ungerade)")
    g.add_argument("--narrow-width", type=int, default=1, help="Breite eines schmalen Gangs in Voxeln (ungerade)")
    g.add_argument("--loops", type=float, default=20,
                   help="Querverbindungen in Prozent – 0 = echter Irrgarten, hoch = offene Backrooms")

    g = p.add_argument_group("Räume")
    g.add_argument("-r", "--rooms", type=int, default=5, help="Anzahl Räume")
    g.add_argument("--room-size", type=parse_range, default=None, metavar="MIN-MAX",
                   help="Kantenlänge der Räume in Voxeln, z. B. 7-15 (Standard: automatisch)")
    g.add_argument("--pillars", type=float, default=40,
                   help="Wahrscheinlichkeit in Prozent, dass ein Raum Stützen bekommt")

    g = p.add_argument_group("Ein- und Ausgang")
    g.add_argument("-e", "--entrance", type=parse_side, default="S",
                   help="Seite des Eingangs: nord/sued/ost/west (oder oben/unten/links/rechts, zufall)")
    g.add_argument("--entrance-pos", type=parse_pos, default=50.0,
                   help="Position entlang der Seite in Prozent (0 = links/oben, 100 = rechts/unten) oder 'zufall'")
    g.add_argument("--exit", type=parse_side, default=None,
                   help="Optionaler Ausgang, gleiche Angaben wie --entrance")
    g.add_argument("--exit-pos", type=parse_pos, default=50.0, help="Position des Ausgangs in Prozent")

    g = p.add_argument_group("Ausgabe")
    g.add_argument("-o", "--out", default="labyrinth.svg", help="Ziel-Datei (SVG)")
    g.add_argument("--cell", type=float, default=8, help="Pixel pro Voxel in der SVG")
    g.add_argument("--style", choices=sorted(STYLES), default="blueprint",
                   help="blueprint = weiß auf Blau, mono = schwarz auf weiß")
    g.add_argument("--title", default="Backrooms – Grundriss", help="Titel im Schriftfeld")
    g.add_argument("--no-labels", action="store_true", help="Raumbeschriftung weglassen")
    g.add_argument("--txt", default=None, metavar="DATEI",
                   help="Raster zusätzlich als Textdatei speichern (# = Wand, . = Boden)")
    g.add_argument("--ascii", action="store_true", help="Grundriss im Terminal ausgeben")
    g.add_argument("-s", "--seed", type=int, default=None, help="Zufalls-Seed für reproduzierbare Ergebnisse")
    return p


def main(argv=None) -> int:
    # Windows-Konsolen mit alter Codepage nicht an Sonderzeichen scheitern lassen
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)

    wide, narrow = args.wide, args.narrow
    if wide is None and narrow is None:
        wide, narrow = 30.0, 70.0
    elif wide is None:
        wide = max(0.0, 100.0 - narrow)
    elif narrow is None:
        narrow = max(0.0, 100.0 - wide)
    if wide < 0 or narrow < 0 or wide + narrow <= 0:
        print("Fehler: --wide/--narrow müssen ≥ 0 sein und zusammen > 0.", file=sys.stderr)
        return 2
    wide_share = wide / (wide + narrow)

    try:
        gen = BackroomsGenerator(
            width=args.width,
            length=args.length,
            wide_share=wide_share,
            rooms=args.rooms,
            entrance=(args.entrance, args.entrance_pos),
            exit_=(args.exit, args.exit_pos) if args.exit else None,
            loops=args.loops / 100,
            pillar_chance=args.pillars / 100,
            wide_width=args.wide_width,
            narrow_width=args.narrow_width,
            room_size=args.room_size,
            seed=args.seed,
        ).generate()
    except ValueError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2

    svg = render_svg(gen, cell=args.cell, style=args.style,
                     labels=not args.no_labels, title=args.title)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(svg)
    if args.txt:
        with open(args.txt, "w", encoding="utf-8") as fh:
            fh.write(gen.to_ascii("#", ".") + "\n")
    if args.ascii:
        print(gen.to_ascii())

    ent = gen.openings[0]
    print(f"✔ {args.out} geschrieben  ({gen.W} × {gen.L} Voxel, Seed {gen.seed})")
    print(f"  Räume:    {len(gen.rooms)} von {args.rooms} gewünscht"
          + ("  – nicht genug Platz für mehr" if len(gen.rooms) < args.rooms else ""))
    print(f"  Gänge:    breit {gen.stats['wide_share'] * 100:.0f} % / schmal "
          f"{100 - gen.stats['wide_share'] * 100:.0f} %  (gewünscht {wide_share * 100:.0f} / {100 - wide_share * 100:.0f})")
    print(f"  Eingang:  {SIDE_NAMES[ent.side]} bei {ent.pos:.0f} %")
    if len(gen.openings) > 1:
        ex = gen.openings[1]
        print(f"  Ausgang:  {SIDE_NAMES[ex.side]} bei {ex.pos:.0f} %")
    print(f"  Bodenfläche: {gen.stats['floor_share'] * 100:.0f} %")
    return 0


if __name__ == "__main__":
    sys.exit(main())

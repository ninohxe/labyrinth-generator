#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Startfenster für den Backrooms-Labyrinth-Generator.

Unter Windows per Doppelklick öffnen, sonst:
    python start.pyw

Alle Einstellungen aus labyrinth.py lassen sich hier per Maus setzen.
Die Vorschau zeigt das Ergebnis sofort, "Speichern" schreibt die SVG.
"""

from __future__ import annotations

import os
import random
import sys
import traceback
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:  # pragma: no cover
    print("Tkinter fehlt in dieser Python-Installation.\n"
          "Windows/macOS: Python von python.org installieren (Tkinter ist dabei).\n"
          "Linux: z. B. 'sudo apt install python3-tk'.")
    sys.exit(1)

import labyrinth as lab

SIDES = [("Süd (unten)", "S"), ("Nord (oben)", "N"), ("West (links)", "W"),
         ("Ost (rechts)", "E"), ("Zufall", "?")]
SIDE_BY_LABEL = dict(SIDES)
CLI_SIDE = {"S": "sued", "N": "nord", "W": "west", "E": "ost", "?": "zufall"}

PREVIEW = {
    "blueprint": {"bg": "#123f7a", "wall": "#3f6aa6", "edge": "#e9f1ff", "grid": "#1d4c8a", "text": "#e9f1ff"},
    "mono": {"bg": "#ffffff", "wall": "#c9c9c9", "edge": "#111111", "grid": "#e6e6e6", "text": "#111111"},
}


class StartWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Backrooms-Labyrinth-Generator")
        self.geometry("1180x760")
        self.minsize(900, 600)
        self.gen: lab.BackroomsGenerator | None = None
        self.last_saved: Path | None = None
        self._after_id = None

        style = ttk.Style(self)
        if "clam" in style.theme_names() and sys.platform.startswith("linux"):
            style.theme_use("clam")
        style.configure("Head.TLabel", font=("Segoe UI", 15, "bold"))
        style.configure("Sub.TLabel", foreground="#666")
        style.configure("Big.TButton", font=("Segoe UI", 11, "bold"), padding=8)

        self._make_vars()
        self._build()
        self.generate(new_seed=True)

    # ------------------------------------------------------------------ #
    #  Variablen
    # ------------------------------------------------------------------ #

    def _make_vars(self):
        V = tk.IntVar
        self.v_width = V(value=81)
        self.v_length = V(value=61)
        self.v_wide = tk.DoubleVar(value=30)
        self.v_wide_w = V(value=3)
        self.v_narrow_w = V(value=1)
        self.v_loops = tk.DoubleVar(value=20)
        self.v_rooms = V(value=5)
        self.v_room_auto = tk.BooleanVar(value=True)
        self.v_room_min = V(value=7)
        self.v_room_max = V(value=19)
        self.v_pillars = tk.DoubleVar(value=40)
        self.v_ent_side = tk.StringVar(value=SIDES[0][0])
        self.v_ent_pos = tk.DoubleVar(value=50)
        self.v_ent_rand = tk.BooleanVar(value=False)
        self.v_exit_on = tk.BooleanVar(value=False)
        self.v_exit_side = tk.StringVar(value=SIDES[1][0])
        self.v_exit_pos = tk.DoubleVar(value=50)
        self.v_exit_rand = tk.BooleanVar(value=False)
        self.v_style = tk.StringVar(value="blueprint")
        self.v_cell = V(value=8)
        self.v_title = tk.StringVar(value="Backrooms – Grundriss")
        self.v_labels = tk.BooleanVar(value=True)
        self.v_txt = tk.BooleanVar(value=False)
        self.v_seed = tk.StringVar(value="")
        self.v_seed_lock = tk.BooleanVar(value=False)
        self.v_live = tk.BooleanVar(value=True)
        self.v_out = tk.StringVar(value=str(HERE / "labyrinth.svg"))
        self.v_status = tk.StringVar(value="")
        self.v_cmd = tk.StringVar(value="")

        # Live-Vorschau: bei jeder Änderung neu erzeugen (gleicher Seed)
        for v in (self.v_width, self.v_length, self.v_wide, self.v_wide_w, self.v_narrow_w,
                  self.v_loops, self.v_rooms, self.v_room_auto, self.v_room_min, self.v_room_max,
                  self.v_pillars, self.v_ent_side, self.v_ent_pos, self.v_ent_rand,
                  self.v_exit_on, self.v_exit_side, self.v_exit_pos, self.v_exit_rand,
                  self.v_style, self.v_labels):
            v.trace_add("write", lambda *_: self._schedule())

    # ------------------------------------------------------------------ #
    #  Aufbau
    # ------------------------------------------------------------------ #

    def _build(self):
        root = ttk.Frame(self, padding=10)
        root.pack(fill="both", expand=True)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)

        # --- linke Spalte: scrollbare Einstellungen -------------------- #
        left_outer = ttk.Frame(root)
        left_outer.grid(row=0, column=0, sticky="ns")
        canvas = tk.Canvas(left_outer, width=370, highlightthickness=0)
        sb = ttk.Scrollbar(left_outer, orient="vertical", command=canvas.yview)
        left = ttk.Frame(canvas)
        left.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=left, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="y", expand=True)
        sb.pack(side="right", fill="y")

        def wheel(e):
            delta = -1 if (e.num == 4 or e.delta > 0) else 1
            canvas.yview_scroll(delta, "units")
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            left.bind_all(seq, lambda e: wheel(e) if self._over(e, left_outer) else None)

        ttk.Label(left, text="Labyrinth einstellen", style="Head.TLabel").pack(anchor="w")
        ttk.Label(left, text="Backrooms-Grundriss als Blaupause", style="Sub.TLabel").pack(anchor="w", pady=(0, 8))

        # Fläche
        f = self._group(left, "Fläche")
        self._spin(f, "Breite (Voxel)", self.v_width, 9, 501, 0)
        self._spin(f, "Länge (Voxel)", self.v_length, 9, 501, 1)

        # Gänge
        f = self._group(left, "Gänge")
        self.l_wide = ttk.Label(f)
        self._slider(f, "Breite Gänge", self.v_wide, 0, 100, 0, self.l_wide,
                     lambda v: f"{v:.0f} % breit · {100 - v:.0f} % schmal")
        self._spin(f, "Breite eines breiten Gangs", self.v_wide_w, 3, 15, 2, inc=2)
        self._spin(f, "Breite eines schmalen Gangs", self.v_narrow_w, 1, 13, 3, inc=2)
        self.l_loops = ttk.Label(f)
        self._slider(f, "Querverbindungen", self.v_loops, 0, 100, 4, self.l_loops,
                     lambda v: f"{v:.0f} %  ({'Irrgarten' if v < 5 else 'offen' if v > 50 else 'gemischt'})")

        # Räume
        f = self._group(left, "Räume")
        self._spin(f, "Anzahl Räume", self.v_rooms, 0, 60, 0)
        ttk.Checkbutton(f, text="Raumgröße automatisch", variable=self.v_room_auto,
                        command=self._toggle_rooms).grid(row=1, column=0, columnspan=2, sticky="w", pady=2)
        self.s_rmin = self._spin(f, "  Kante min (Voxel)", self.v_room_min, 3, 200, 2)
        self.s_rmax = self._spin(f, "  Kante max (Voxel)", self.v_room_max, 3, 200, 3)
        self.l_pillars = ttk.Label(f)
        self._slider(f, "Räume mit Stützen", self.v_pillars, 0, 100, 4, self.l_pillars,
                     lambda v: f"{v:.0f} %")

        # Eingang / Ausgang
        f = self._group(left, "Eingang")
        self._combo(f, "Seite", self.v_ent_side, 0)
        self.l_ent = ttk.Label(f)
        self.sc_ent = self._slider(f, "Position", self.v_ent_pos, 0, 100, 1, self.l_ent,
                                   lambda v: f"{v:.0f} %  (0 = links/oben, 100 = rechts/unten)")
        ttk.Checkbutton(f, text="Position zufällig", variable=self.v_ent_rand,
                        command=self._toggle_pos).grid(row=3, column=0, columnspan=2, sticky="w")

        f = self._group(left, "Ausgang")
        ttk.Checkbutton(f, text="Ausgang anlegen", variable=self.v_exit_on,
                        command=self._toggle_pos).grid(row=0, column=0, columnspan=2, sticky="w")
        self.cb_exit = self._combo(f, "Seite", self.v_exit_side, 1)
        self.l_exit = ttk.Label(f)
        self.sc_exit = self._slider(f, "Position", self.v_exit_pos, 0, 100, 2, self.l_exit,
                                    lambda v: f"{v:.0f} %")
        self.ck_exit_rand = ttk.Checkbutton(f, text="Position zufällig", variable=self.v_exit_rand,
                                            command=self._toggle_pos)
        self.ck_exit_rand.grid(row=4, column=0, columnspan=2, sticky="w")

        # Darstellung
        f = self._group(left, "Darstellung")
        ttk.Radiobutton(f, text="Blaupause (weiß auf Blau)", value="blueprint",
                        variable=self.v_style).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(f, text="Mono (schwarz auf weiß)", value="mono",
                        variable=self.v_style).grid(row=1, column=0, columnspan=2, sticky="w")
        self._spin(f, "Pixel pro Voxel (SVG)", self.v_cell, 2, 40, 2)
        ttk.Label(f, text="Titel").grid(row=3, column=0, sticky="w", pady=2)
        ttk.Entry(f, textvariable=self.v_title, width=22).grid(row=3, column=1, sticky="ew", pady=2)
        ttk.Checkbutton(f, text="Räume beschriften (R1, R2 …)",
                        variable=self.v_labels).grid(row=4, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(f, text="Zusätzlich als Text-Raster (.txt)",
                        variable=self.v_txt).grid(row=5, column=0, columnspan=2, sticky="w")

        # Seed
        f = self._group(left, "Zufall")
        ttk.Label(f, text="Seed").grid(row=0, column=0, sticky="w")
        e = ttk.Entry(f, textvariable=self.v_seed, width=12)
        e.grid(row=0, column=1, sticky="w")
        e.bind("<Return>", lambda _e: self.generate(new_seed=False))
        ttk.Checkbutton(f, text="Seed festhalten", variable=self.v_seed_lock).grid(
            row=1, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(f, text="Vorschau bei jeder Änderung", variable=self.v_live).grid(
            row=2, column=0, columnspan=2, sticky="w")

        self._toggle_rooms()
        self._toggle_pos()

        # --- rechte Spalte: Vorschau + Aktionen ------------------------ #
        right = ttk.Frame(root, padding=(12, 0, 0, 0))
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)

        self.preview = tk.Canvas(right, highlightthickness=1, highlightbackground="#999")
        self.preview.grid(row=0, column=0, sticky="nsew")
        self.preview.bind("<Configure>", lambda e: self.draw_preview())

        bar = ttk.Frame(right, padding=(0, 8, 0, 0))
        bar.grid(row=1, column=0, sticky="ew")
        ttk.Button(bar, text="Neu erzeugen  (F5)", style="Big.TButton",
                   command=lambda: self.generate(new_seed=True)).pack(side="left")
        ttk.Button(bar, text="SVG speichern  (Strg+S)", style="Big.TButton",
                   command=self.save).pack(side="left", padx=6)
        ttk.Button(bar, text="Speichern unter …", command=self.save_as).pack(side="left")
        ttk.Button(bar, text="Im Browser öffnen", command=self.open_browser).pack(side="left", padx=6)

        ttk.Label(right, textvariable=self.v_status, style="Sub.TLabel").grid(row=2, column=0, sticky="w", pady=(6, 0))
        cmd = ttk.Frame(right)
        cmd.grid(row=3, column=0, sticky="ew", pady=(4, 0))
        cmd.columnconfigure(1, weight=1)
        ttk.Label(cmd, text="Befehl:").grid(row=0, column=0, sticky="w")
        ttk.Entry(cmd, textvariable=self.v_cmd, state="readonly").grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(cmd, text="Kopieren", command=self.copy_cmd).grid(row=0, column=2)

        self.bind("<F5>", lambda _e: self.generate(new_seed=True))
        self.bind("<Control-s>", lambda _e: self.save())

    # ---- Bausteine ------------------------------------------------------- #

    @staticmethod
    def _over(event, widget):
        x, y = event.x_root, event.y_root
        wx, wy = widget.winfo_rootx(), widget.winfo_rooty()
        return wx <= x < wx + widget.winfo_width() and wy <= y < wy + widget.winfo_height()

    def _group(self, parent, title):
        f = ttk.LabelFrame(parent, text=title, padding=(10, 6))
        f.pack(fill="x", pady=4)
        f.columnconfigure(1, weight=1)
        return f

    def _spin(self, parent, text, var, lo, hi, row, inc=1):
        ttk.Label(parent, text=text).grid(row=row, column=0, sticky="w", pady=2)
        s = ttk.Spinbox(parent, from_=lo, to=hi, increment=inc, textvariable=var, width=8)
        s.grid(row=row, column=1, sticky="w", pady=2)
        return s

    def _combo(self, parent, text, var, row):
        ttk.Label(parent, text=text).grid(row=row, column=0, sticky="w", pady=2)
        c = ttk.Combobox(parent, textvariable=var, values=[s[0] for s in SIDES],
                         state="readonly", width=16)
        c.grid(row=row, column=1, sticky="w", pady=2)
        return c

    def _slider(self, parent, text, var, lo, hi, row, label, fmt):
        ttk.Label(parent, text=text).grid(row=row, column=0, sticky="w", pady=(4, 0))
        label.grid(row=row, column=1, sticky="w", pady=(4, 0))
        sc = ttk.Scale(parent, from_=lo, to=hi, variable=var, orient="horizontal")
        sc.grid(row=row + 1, column=0, columnspan=2, sticky="ew")

        def upd(*_):
            try:
                label.configure(text=fmt(float(var.get())))
            except (tk.TclError, ValueError):
                pass
        var.trace_add("write", upd)
        upd()
        return sc

    def _toggle_rooms(self):
        st = "disabled" if self.v_room_auto.get() else "normal"
        self.s_rmin.configure(state=st)
        self.s_rmax.configure(state=st)

    def _toggle_pos(self):
        self.sc_ent.state(["disabled"] if self.v_ent_rand.get() else ["!disabled"])
        on = self.v_exit_on.get()
        self.cb_exit.configure(state="readonly" if on else "disabled")
        self.ck_exit_rand.state(["!disabled"] if on else ["disabled"])
        self.sc_exit.state(["!disabled"] if on and not self.v_exit_rand.get() else ["disabled"])

    # ------------------------------------------------------------------ #
    #  Logik
    # ------------------------------------------------------------------ #

    def _schedule(self):
        if not self.v_live.get():
            return
        if self._after_id:
            self.after_cancel(self._after_id)
        self._after_id = self.after(250, lambda: self.generate(new_seed=False))

    def _read(self):
        """Werte aus dem Fenster lesen und prüfen."""
        def i(v, name):
            try:
                return int(float(v.get()))
            except (tk.TclError, ValueError):
                raise ValueError(f"'{name}' ist keine Zahl.")

        p = {
            "width": i(self.v_width, "Breite"),
            "length": i(self.v_length, "Länge"),
            "wide": round(float(self.v_wide.get())),
            "wide_width": i(self.v_wide_w, "Breiter Gang"),
            "narrow_width": i(self.v_narrow_w, "Schmaler Gang"),
            "loops": round(float(self.v_loops.get())),
            "rooms": i(self.v_rooms, "Anzahl Räume"),
            "pillars": round(float(self.v_pillars.get())),
            "room_size": None,
            "entrance": SIDE_BY_LABEL[self.v_ent_side.get()],
            "entrance_pos": None if self.v_ent_rand.get() else round(float(self.v_ent_pos.get())),
            "exit": SIDE_BY_LABEL[self.v_exit_side.get()] if self.v_exit_on.get() else None,
            "exit_pos": None if self.v_exit_rand.get() else round(float(self.v_exit_pos.get())),
        }
        if not self.v_room_auto.get():
            lo, hi = i(self.v_room_min, "Kante min"), i(self.v_room_max, "Kante max")
            p["room_size"] = (min(lo, hi), max(lo, hi))
        if p["width"] > 1001 or p["length"] > 1001:
            raise ValueError("Maximal 1001 × 1001 Voxel.")
        return p

    def generate(self, new_seed: bool):
        self._after_id = None
        try:
            p = self._read()
        except ValueError as exc:
            self.v_status.set(f"⚠ {exc}")
            return

        seed_txt = self.v_seed.get().strip()
        if new_seed and not self.v_seed_lock.get() or not seed_txt.lstrip("-").isdigit():
            seed = random.randrange(1_000_000)
            self.v_seed.set(str(seed))
        else:
            seed = int(seed_txt)

        try:
            self.gen = lab.BackroomsGenerator(
                width=p["width"], length=p["length"],
                wide_share=p["wide"] / 100,
                rooms=p["rooms"],
                entrance=(p["entrance"], p["entrance_pos"]),
                exit_=(p["exit"], p["exit_pos"]) if p["exit"] else None,
                loops=p["loops"] / 100,
                pillar_chance=p["pillars"] / 100,
                wide_width=p["wide_width"],
                narrow_width=p["narrow_width"],
                room_size=p["room_size"],
                seed=seed,
            ).generate()
        except ValueError as exc:
            self.v_status.set(f"⚠ {exc}")
            return

        self.params = p
        g = self.gen
        ws = g.stats["wide_share"] * 100
        msg = (f"{g.W} × {g.L} Voxel · {len(g.rooms)}/{p['rooms']} Räume · "
               f"breit {ws:.0f} % / schmal {100 - ws:.0f} % · Boden {g.stats['floor_share'] * 100:.0f} % · "
               f"Eingang {lab.SIDE_NAMES[g.openings[0].side]} {g.openings[0].pos:.0f} % · Seed {g.seed}")
        if len(g.rooms) < p["rooms"]:
            msg += "  –  zu wenig Platz für alle Räume"
        self.v_status.set(msg)
        self.v_cmd.set(self._command())
        self.draw_preview()

    def _command(self) -> str:
        p, g = self.params, self.gen
        parts = ["python labyrinth.py", f"-W {p['width']}", f"-L {p['length']}",
                 f"--wide {p['wide']}", f"--rooms {p['rooms']}", f"--loops {p['loops']}",
                 f"--pillars {p['pillars']}"]
        if p["wide_width"] != 3:
            parts.append(f"--wide-width {p['wide_width']}")
        if p["narrow_width"] != 1:
            parts.append(f"--narrow-width {p['narrow_width']}")
        if p["room_size"]:
            parts.append(f"--room-size {p['room_size'][0]}-{p['room_size'][1]}")
        parts.append(f"-e {CLI_SIDE[p['entrance']]}")
        parts.append(f"--entrance-pos {'zufall' if p['entrance_pos'] is None else p['entrance_pos']}")
        if p["exit"]:
            parts.append(f"--exit {CLI_SIDE[p['exit']]}")
            parts.append(f"--exit-pos {'zufall' if p['exit_pos'] is None else p['exit_pos']}")
        if self.v_style.get() != "blueprint":
            parts.append(f"--style {self.v_style.get()}")
        if not self.v_labels.get():
            parts.append("--no-labels")
        parts.append(f"-s {g.seed}")
        return " ".join(parts)

    # ---- Vorschau -------------------------------------------------------- #

    def draw_preview(self):
        c = self.preview
        c.delete("all")
        col = PREVIEW[self.v_style.get()]
        c.configure(background=col["bg"])
        g = self.gen
        if not g:
            return
        cw, ch = c.winfo_width(), c.winfo_height()
        if cw < 20 or ch < 20:
            return
        pad = 70
        s = min((cw - 2 * pad) / g.W, (ch - 2 * pad) / g.L)
        if s <= 0:
            return
        ox = (cw - g.W * s) / 2
        oy = (ch - g.L * s) / 2

        # Raster
        if s >= 4:
            for x in range(g.W + 1):
                c.create_line(ox + x * s, oy, ox + x * s, oy + g.L * s,
                              fill=col["edge"] if x % 10 == 0 else col["grid"],
                              stipple="gray25" if x % 10 == 0 else "")
            for y in range(g.L + 1):
                c.create_line(ox, oy + y * s, ox + g.W * s, oy + y * s,
                              fill=col["edge"] if y % 10 == 0 else col["grid"],
                              stipple="gray25" if y % 10 == 0 else "")

        # Wände (je Zeile zusammengefasst)
        for y, row in enumerate(g.grid):
            x = 0
            while x < g.W:
                if row[x] == lab.WALL:
                    st = x
                    while x < g.W and row[x] == lab.WALL:
                        x += 1
                    c.create_rectangle(ox + st * s, oy + y * s, ox + x * s, oy + (y + 1) * s,
                                       fill=col["wall"], outline="")
                else:
                    x += 1

        # Wandkanten
        lw = max(1, round(s * 0.18))
        hs, vs = {}, {}
        G = g.grid
        for y in range(g.L):
            for x in range(g.W):
                if G[y][x] != lab.WALL:
                    continue
                if y == 0 or G[y - 1][x] == lab.FLOOR:
                    hs.setdefault(y, []).append(x)
                if y == g.L - 1 or G[y + 1][x] == lab.FLOOR:
                    hs.setdefault(y + 1, []).append(x)
                if x == 0 or G[y][x - 1] == lab.FLOOR:
                    vs.setdefault(x, []).append(y)
                if x == g.W - 1 or G[y][x + 1] == lab.FLOOR:
                    vs.setdefault(x + 1, []).append(y)

        def runs(vals):
            vals = sorted(set(vals))
            st = p = vals[0]
            for v in vals[1:]:
                if v != p + 1:
                    yield st, p + 1
                    st = v
                p = v
            yield st, p + 1

        for yl, xs in hs.items():
            for a, b in runs(xs):
                c.create_line(ox + a * s, oy + yl * s, ox + b * s, oy + yl * s,
                              fill=col["edge"], width=lw, capstyle="projecting")
        for xl, ys in vs.items():
            for a, b in runs(ys):
                c.create_line(ox + xl * s, oy + a * s, ox + xl * s, oy + b * s,
                              fill=col["edge"], width=lw, capstyle="projecting")

        # Räume
        if self.v_labels.get() and s >= 3:
            fs = max(7, min(12, int(s * 1.1)))
            for r in g.rooms:
                c.create_text(ox + r.x * s + 3, oy + r.y * s + 2, anchor="nw",
                              text=f"R{r.id}", fill=col["text"], font=("Consolas", fs, "bold"))

        # Ein-/Ausgang
        for op in g.openings:
            mid = op.start + op.width / 2
            inward = op.kind == "EINGANG"
            if op.side in "NS":
                px = ox + mid * s
                edge = oy if op.side == "N" else oy + g.L * s
                sg = -1 if op.side == "N" else 1
                a, b = (edge + sg * 28, edge + sg * 3) if inward else (edge + sg * 3, edge + sg * 28)
                c.create_line(px, a, px, b, fill=col["text"], width=2, arrow="last")
                c.create_text(px + 6, edge + sg * 18, anchor="w", text=op.kind,
                              fill=col["text"], font=("Consolas", 9))
            else:
                py = oy + mid * s
                edge = ox if op.side == "W" else ox + g.W * s
                sg = -1 if op.side == "W" else 1
                a, b = (edge + sg * 28, edge + sg * 3) if inward else (edge + sg * 3, edge + sg * 28)
                c.create_line(a, py, b, py, fill=col["text"], width=2, arrow="last")
                c.create_text(edge + sg * 4, py - 10, anchor="e" if sg < 0 else "w", text=op.kind,
                              fill=col["text"], font=("Consolas", 9))

    # ---- Speichern ------------------------------------------------------- #

    def _write(self, path: Path):
        if not self.gen:
            return
        try:
            cell = max(1.0, float(self.v_cell.get()))
        except (tk.TclError, ValueError):
            cell = 8.0
        svg = lab.render_svg(self.gen, cell=cell, style=self.v_style.get(),
                             labels=self.v_labels.get(), title=self.v_title.get() or "Backrooms")
        path.write_text(svg, encoding="utf-8")
        extra = ""
        if self.v_txt.get():
            txt = path.with_suffix(".txt")
            txt.write_text(self.gen.to_ascii("#", ".") + "\n", encoding="utf-8")
            extra = f" + {txt.name}"
        self.last_saved = path
        self.v_status.set(f"✔ Gespeichert: {path}{extra}")

    def save(self):
        try:
            self._write(Path(self.v_out.get()))
        except OSError as exc:
            messagebox.showerror("Speichern fehlgeschlagen", str(exc))

    def save_as(self):
        cur = Path(self.v_out.get())
        name = filedialog.asksaveasfilename(
            title="SVG speichern", defaultextension=".svg",
            initialdir=str(cur.parent), initialfile=cur.name,
            filetypes=[("SVG-Grafik", "*.svg"), ("Alle Dateien", "*.*")])
        if name:
            self.v_out.set(name)
            self.save()

    def open_browser(self):
        if not self.last_saved or not self.last_saved.exists():
            self.save()
        if self.last_saved:
            webbrowser.open(self.last_saved.resolve().as_uri())

    def copy_cmd(self):
        self.clipboard_clear()
        self.clipboard_append(self.v_cmd.get())
        self.v_status.set("Befehl in die Zwischenablage kopiert.")


def main():
    if sys.platform == "win32":
        try:  # scharfe Schrift auf hochauflösenden Bildschirmen
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    try:
        app = StartWindow()
    except tk.TclError as exc:
        print(f"Fenster konnte nicht geöffnet werden: {exc}")
        return 1

    def report(exc, val, tb):
        messagebox.showerror("Fehler", "".join(traceback.format_exception(exc, val, tb))[-1500:])
    app.report_callback_exception = report
    app.mainloop()
    return 0


if __name__ == "__main__":
    os.chdir(HERE)
    sys.exit(main())

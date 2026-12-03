#!/usr/bin/env python3
"""Generates slides.excalidraw: the TripNest × Kong deck, one Excalidraw frame per slide.

    python3 slides/build.py            # write slides/slides.excalidraw
    python3 slides/build.py --force    # overwrite even if the file was edited in Excalidraw since the last build

The output is a normal Excalidraw scene: open it on excalidraw.com to tweak anything by hand. presenter.html plays it.
Two pieces of customData drive the presenter (Excalidraw keeps both when you edit):
    element.customData.step   build-up step on which the element appears (0 or missing = with the slide)
    frame.customData.notes    speaker notes for that slide

Only the standard library is used.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "slides.excalidraw"
STAMP = HERE / ".slides.build-hash"  # detects hand edits made in Excalidraw after the last build

W, H = 1920, 1080  # every slide
GAP = 240  # space between frames on the canvas
COLUMNS = 4

# ---- Design tokens --------------------------------------------------------------------
BG = "#0f1117"
INK = "#ece8df"  # warm off-white
MUTED = "#8a8f9c"
FAINT = "#3a3f4b"
CARD = "#171a22"
CARD_2 = "#1d212b"

SKY = "#60a5fa"  # act 1: routing, gateway as code
LIME = "#a3e635"  # act 2: traffic
VIOLET = "#a78bfa"  # act 3: identity
AMBER = "#fbbf24"  # act 4: AI
CORAL = "#fb7185"  # act 5: risk + cost
EMERALD = "#34d399"  # act 6: getting paid
CYAN = "#22d3ee"  # act 7: agents
ACT_COLORS = [SKY, LIME, VIOLET, AMBER, CORAL, EMERALD, CYAN]
ACT_NAMES = ["Launch day", "We went viral", "Identity & partners", "We added AI", "AI goes wrong", "Getting paid",
             "Agents"]

EXCALIFONT, NUNITO, CASCADIA = 5, 6, 3  # Excalidraw font family ids
CHAR_W = {EXCALIFONT: 0.52, NUNITO: 0.5, CASCADIA: 0.6}  # rough average glyph width, in em
LINE_HEIGHT = 1.25

_rng = random.Random(20261201)


def _rand() -> int:
    return _rng.randint(1, 2**31 - 1)


def _id() -> str:
    return "".join(_rng.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(20))


@dataclass
class Slide:
    """Draws one frame. Coordinates are relative to the slide's top-left corner (0..1920, 0..1080)."""

    number: int
    name: str
    notes: str
    ox: float
    oy: float
    elements: list[dict] = field(default_factory=list)
    frame_id: str = field(default_factory=_id)

    # -- primitives ----------------------------------------------------------------------
    def _el(self, kind: str, x: float, y: float, w: float, h: float, *, stroke=INK, bg="transparent", fill="solid",
            sw=2, style="solid", rough=1, opacity=100, rounded: int | None = None, step=0, group=None,
            until=None, pulse=None, flow=None, delay=None, **extra):
        """until: hidden from that step on (problem → fix swaps). pulse: {"color", "from", "until"} glow while
        overloaded. flow: animated request dots along a line/arrow (see presenter.html, "Animations")."""
        el = {
            "id": _id(), "type": kind, "x": self.ox + x, "y": self.oy + y, "width": w, "height": h, "angle": 0,
            "strokeColor": stroke, "backgroundColor": bg, "fillStyle": fill, "strokeWidth": sw,
            "strokeStyle": style, "roughness": rough, "opacity": opacity, "groupIds": [group] if group else [],
            "frameId": self.frame_id, "roundness": {"type": 3, "value": rounded} if rounded else None,
            "seed": _rand(), "version": 1, "versionNonce": _rand(), "isDeleted": False, "boundElements": None,
            "updated": 1, "link": None, "locked": False,
        }
        custom = {k: v for k, v in {"step": step or None, "until": until, "pulse": pulse, "flow": flow,
                                     "delay": delay}.items()
                  if v is not None}
        if custom:
            el["customData"] = custom
        el.update(extra)
        self.elements.append(el)
        return el

    def box(self, x, y, w, h, *, stroke=INK, bg="transparent", fill="solid", rounded=20, **kw):
        return self._el("rectangle", x, y, w, h, stroke=stroke, bg=bg, fill=fill, rounded=rounded, **kw)

    def ellipse(self, x, y, w, h, **kw):
        return self._el("ellipse", x, y, w, h, **kw)

    def text(self, x, y, text, *, size=32, font=NUNITO, color=INK, align="left", step=0, opacity=100, group=None,
             until=None, delay=None):
        lines = text.split("\n")
        w = max(len(line) for line in lines) * size * CHAR_W[font]
        h = len(lines) * size * LINE_HEIGHT
        if align == "center":
            x -= w / 2
        elif align == "right":
            x -= w
        return self._el(
            "text", x, y, w, h, stroke=color, sw=1, rough=0, step=step, opacity=opacity, group=group, until=until,
            delay=delay, text=text, originalText=text, fontSize=size, fontFamily=font, textAlign=align, verticalAlign="top",
            containerId=None, autoResize=True, lineHeight=LINE_HEIGHT,
        )

    def _path(self, kind, points, *, color=INK, sw=2, style="solid", start=None, end=None, step=0, rough=1,
              opacity=100, group=None, until=None, flow=None, curved=True, delay=None):
        x0, y0 = points[0]
        rel = [[px - x0, py - y0] for px, py in points]
        xs, ys = [p[0] for p in rel], [p[1] for p in rel]
        return self._el(
            kind, x0, y0, max(xs) - min(xs), max(ys) - min(ys), stroke=color, sw=sw, style=style, step=step,
            rough=rough, opacity=opacity, group=group, until=until, flow=flow, delay=delay, points=rel, lastCommittedPoint=None, startBinding=None,
            endBinding=None, startArrowhead=start, endArrowhead=end, elbowed=False,
            **({"roundness": {"type": 2}} if len(points) > 2 and curved else {}),
        )

    def arrow(self, *points, color=INK, both=False, **kw):
        return self._path("arrow", list(points), color=color, start="arrow" if both else None, end="arrow", **kw)

    def line(self, *points, color=INK, **kw):
        return self._path("line", list(points), color=color, **kw)

    # -- building blocks -----------------------------------------------------------------
    def heading(self, title, kicker=None, kicker_color=MUTED):
        if kicker:
            self.text(120, 96, kicker.upper(), size=26, font=CASCADIA, color=kicker_color)
        self.text(120, 140, title, size=84, font=EXCALIFONT)

    def chip(self, x, y, label, color, *, step=0, size=24):
        w = len(label) * size * CHAR_W[CASCADIA] + 44
        g = _id()
        self.box(x, y, w, size * 1.9, stroke=color, bg=CARD_2, rounded=14, sw=2, rough=0, step=step, group=g)
        self.text(x + 22, y + size * 0.42, label, size=size, font=CASCADIA, color=color, step=step, group=g)
        return w

    def chips(self, x, y, labels, color, *, step=0, max_x=1800, size=24):
        cx, cy = x, y
        for label in labels:
            w = len(label) * size * CHAR_W[CASCADIA] + 44
            if cx + w > max_x:
                cx, cy = x, cy + size * 1.9 + 16
            self.chip(cx, cy, label, color, step=step, size=size)
            cx += w + 16

    def slack(self, x, y, w, *, name, role, initials, color, message, step=0, time="9:41 AM"):
        """A hand-drawn chat message: the stakeholder trigger for an act."""
        lines = message.count("\n") + 1
        h = 120 + lines * 34 * LINE_HEIGHT
        g = _id()
        self.box(x, y, w, h, stroke=FAINT, bg=CARD, rounded=24, sw=2, step=step, group=g)
        self.ellipse(x + 32, y + 30, 64, 64, stroke=color, bg=CARD_2, sw=2, step=step, group=g)
        self.text(x + 64, y + 46, initials, size=26, font=EXCALIFONT, color=color, align="center", step=step,
                  group=g)
        self.text(x + 120, y + 30, name, size=30, font=NUNITO, color=INK, step=step, group=g)
        self.text(x + 120 + len(name) * 30 * 0.62 + 18, y + 36, f"{role} · {time}", size=22,
                  font=NUNITO, color=MUTED, step=step, group=g)
        self.text(x + 120, y + 78, message, size=34, font=NUNITO, color=INK, step=step, group=g)
        return h

    def bullet(self, x, y, title, detail, color, *, step=0):
        g = _id()
        self.line((x, y + 26), (x + 12, y + 40), (x + 34, y + 10), color=color, sw=3, step=step, group=g)
        self.text(x + 56, y, title, size=38, font=EXCALIFONT, color=INK, step=step, group=g)
        if detail:
            self.text(x + 56, y + 52, detail, size=26, font=CASCADIA, color=color, step=step, group=g)

    def footer(self, total, act=None):
        self.text(120, 1000, "TripNest × Kong", size=22, font=CASCADIA, color=MUTED)
        self.text(1800, 1000, f"{self.number:02d} / {total:02d}", size=22, font=CASCADIA, color=MUTED,
                  align="right")
        if act:  # the journey so far: one dot per act
            for i, c in enumerate(ACT_COLORS):
                cx = 960 - (len(ACT_COLORS) - 1) * 30 / 2 + i * 30
                done = i + 1 <= act
                self.ellipse(cx - 7, 1004, 14, 14, stroke=c if done else FAINT, bg=c if i + 1 == act else
                             "transparent", sw=2, rough=0)

    def frame(self) -> dict:
        return {
            "id": self.frame_id, "type": "frame", "x": self.ox, "y": self.oy, "width": W, "height": H, "angle": 0,
            "strokeColor": "#bbb", "backgroundColor": "transparent", "fillStyle": "solid", "strokeWidth": 2,
            "strokeStyle": "solid", "roughness": 0, "opacity": 100, "groupIds": [], "frameId": None,
            "roundness": None, "seed": _rand(), "version": 1, "versionNonce": _rand(), "isDeleted": False,
            "boundElements": None, "updated": 1, "link": None, "locked": False,
            "name": f"{self.number:02d} {self.name}", "customData": {"notes": _reflow(self.notes)},
        }


def _reflow(notes: str) -> str:
    """Joins wrapped source lines; each "(click)" cue and "Demo:" starts its own paragraph."""
    text = " ".join(line.strip() for line in notes.strip().splitlines())
    text = re.sub(r"\s*\((click[^)]*)\)\s*", r"\n\n(\1) ", text)
    text = re.sub(r"\s*Demo:", "\n\nDemo:", text)
    return text.replace("(click)\n\nDemo:", "(click) Demo:").strip()


# ---------------------------------------------------------------------------------------
# The deck
# ---------------------------------------------------------------------------------------

SLIDES: list = []


def slide(name: str, notes: str):
    def register(fn):
        SLIDES.append((name, notes, fn))
        return fn
    return register


def act_card(s: Slide, act: int, title_lines: str):
    c = ACT_COLORS[act - 1]
    s.text(120, 104, f"ACT {act}", size=28, font=CASCADIA, color=c)
    s.line((120, 150), (220, 150), color=c, sw=3, rough=0)
    s.text(120, 176, title_lines, size=96, font=EXCALIFONT)


def plugin_table(s: Slide, act: int, title: str, rows):
    """One row per click: (name, where it runs, how TripNest uses it). A leading "*" on the name marks a Kong feature
    that isn't a plugin: drawn in white instead of the act's color."""
    c = ACT_COLORS[act - 1]
    s.heading(title, f"Act {act} · plugins", c)
    s.text(1800, 100, "white = built into Kong, not a plugin", size=22, font=CASCADIA, color=MUTED, align="right")
    name_x, where_x, how_x, top = 120, 600, 980, 340
    for x, label in ((name_x, "plugin"), (where_x, "runs on"), (how_x, "how we use it")):
        s.text(x, top - 58, label, size=24, font=CASCADIA, color=MUTED)
    rh = min(126, 630 / len(rows))
    for i, (name, where, how) in enumerate(rows):
        y, st = top + i * rh, i + 1
        s.line((name_x, y - 12), (1800, y - 12), color=FAINT, sw=1, rough=0, step=st)
        s.text(name_x, y + 2, name.lstrip("*"), size=30, font=CASCADIA, color=INK if name.startswith("*") else c,
               step=st)
        s.text(where_x, y + 5, where, size=26, font=CASCADIA, color=MUTED, step=st)
        s.text(how_x, y, how, size=32, font=NUNITO, color=INK, step=st)


def flight_path(s: Slide, y_base: float, *, step=0, landing=False):
    """Dashed route across the slide with one stop per act, the deck's recurring motif."""
    pts = [(1060, y_base + 260), (1240, y_base + 60), (1480, y_base - 40), (1700, y_base - 160)]
    s.line(*pts, color=FAINT, sw=3, style="dashed", step=step)
    stops = [(1060, y_base + 260), (1128, y_base + 168), (1210, y_base + 92), (1310, y_base + 28),
             (1410, y_base - 18), (1510, y_base - 58), (1615, y_base - 108)]
    for (x, y), c in zip(stops, ACT_COLORS):
        s.ellipse(x - 13, y - 13, 26, 26, stroke=c, bg=c, fill="solid", sw=2, step=step)
    nose = (1740, y_base - 182) if not landing else (1790, y_base - 170)
    paper_plane(s, nose, angle=-0.48, step=step)


def paper_plane(s: Slide, nose, *, angle, step=0, size=1.0):
    """Two folded wings pointing along `angle` (radians, 0 = right, negative = up)."""
    import math
    ca, sa = math.cos(angle), math.sin(angle)

    def at(dx, dy):
        dx, dy = dx * size, dy * size
        return (nose[0] + dx * ca - dy * sa, nose[1] + dx * sa + dy * ca)

    tip, wing, fold, tail = at(0, 0), at(-86, -34), at(-54, 6), at(-68, 34)
    s.line(tip, wing, fold, tip, color=INK, sw=3, step=step)  # upper wing
    s.line(tip, fold, tail, tip, color=INK, sw=3, step=step)  # lower wing
    s.line(fold, at(-62, 14), color=MUTED, sw=2, step=step)  # crease


@slide("Title", """
Welcome. Today is a story, not a feature tour.
TripNest is a travel booking SaaS we built for this demo: real FastAPI services, real Postgres, real Keycloak.
Over 35 minutes it grows up, act by act, and every time it grows, something breaks. Kong fixes each problem
without touching application code. Watch the dots: one per act.
""")
def s_title(s: Slide):
    s.text(120, 300, "A KONG GATEWAY STORY", size=28, font=CASCADIA, color=MUTED)
    s.text(112, 340, "TripNest", size=200, font=EXCALIFONT)
    s.text(120, 600, "One gateway, from APIs to agents", size=54, font=NUNITO, color=INK, opacity=85)
    s.text(120, 700, "Kong API Gateway  ·  AI Gateway  ·  MCP", size=30, font=CASCADIA, color=MUTED)
    flight_path(s, 520)


@slide("Meet TripNest", """
TripNest sells flights and hotels, and books them in one payment.
Four kinds of callers knock on the door: travelers on the web app, partner agencies on the API, partner
developers reading docs, and lately AI agents. Plus the fifth kind nobody invites: bots and abusers.
(click) These are the people whose problems we'll solve today.
""")
def s_meet(s: Slide):
    s.heading("Meet TripNest", "The product")
    cards = [
        ("Flights", "190k flights · real airports", SKY),
        ("Hotels", "306 hotels · 51 cities", LIME),
        ("Bookings", "flight + hotel, one payment", VIOLET),
        ("Nest", "AI travel assistant", AMBER),
    ]
    for i, (name, detail, c) in enumerate(cards):
        x = 120 + i * 430
        s.box(x, 320, 390, 200, stroke=c, bg=CARD, rounded=28)
        s.text(x + 36, 356, name, size=56, font=EXCALIFONT, color=c)
        s.text(x + 36, 440, detail, size=26, font=NUNITO, color=MUTED)

    s.text(120, 610, "Who knocks on the door", size=40, font=EXCALIFONT, step=1)
    people = [
        ("Travelers", "web app", INK, "solid"),
        ("Partner agencies", "API · Free / Premium", INK, "solid"),
        ("Developers", "API docs", INK, "solid"),
        ("AI agents", "MCP", CYAN, "solid"),
        ("Bad actors", "bots · abusers", CORAL, "dashed"),
    ]
    for i, (who, how, c, style) in enumerate(people):
        x = 120 + i * 344
        s.ellipse(x, 690, 90, 90, stroke=c, style=style, step=1)
        s.text(x + 45, 714, who[0], size=40, font=EXCALIFONT, color=c, align="center", step=1)
        s.text(x, 800, who, size=32, font=NUNITO, color=c, step=1)
        s.text(x, 846, how, size=24, font=CASCADIA, color=MUTED, step=1)


@slide("Before Kong", """
This is how most platforms start. Every team wires every client to every service, and every service
re-implements the same plumbing: auth, rate limits, API keys, logging, retries.
(click) Three copies of the same code means three different sets of bugs, and nobody sees the whole picture.
""")
def s_before(s: Slide):
    s.heading("Every team builds the plumbing", "Before", CORAL)
    clients = [("Web app", INK), ("Partners", INK), ("Agents", CYAN), ("Bots", CORAL)]
    services = ["flights", "hotels", "bookings"]
    for i, (c, col) in enumerate(clients):
        y = 340 + i * 140
        s.box(120, y, 260, 90, stroke=col, bg=CARD, rounded=18, style="dashed" if c == "Bots" else "solid")
        s.text(250, y + 26, c, size=32, font=NUNITO, color=col, align="center")
    for j, svc in enumerate(services):
        y = 300 + j * 200
        s.box(1180, y, 620, 160, stroke=INK, bg=CARD, rounded=22)
        s.text(1214, y + 22, svc, size=42, font=EXCALIFONT)
        s.text(1214, y + 88, "auth · limits · keys · logs · retries", size=24, font=CASCADIA, color=CORAL)
    for i in range(4):  # the tangle
        for j in range(3):
            y1 = 385 + i * 140
            y2 = 380 + j * 200 + (i - 1.5) * 14
            s.arrow((390, y1), (780, (y1 + y2) / 2 + (j - i) * 30), (1170, y2), color=FAINT, sw=2)
    s.text(960, 900, "Same code three times. Different bugs three times.", size=44, font=EXCALIFONT,
           color=CORAL, align="center", step=1)


@slide("One front door", """
Now put Kong in front. Clients talk to one front door; services only receive clean, authenticated,
rate-limited traffic. Every color you see on Kong is one act of today's story.
(click) This is the sentence to remember: the services keep only business logic. Everything else is Kong.
""")
def s_after(s: Slide):
    s.heading("One front door", "After", LIME)
    clients = [("Web app", INK), ("Partners", INK), ("Agents", CYAN), ("Bots", CORAL)]
    for i, (c, col) in enumerate(clients):
        y = 320 + i * 140
        s.box(120, y, 260, 90, stroke=col, bg=CARD, rounded=18, style="dashed" if c == "Bots" else "solid")
        s.text(250, y + 26, c, size=32, font=NUNITO, color=col, align="center")
        s.arrow((392, y + 45), (690, 580 + (i - 1.5) * 60), color=MUTED if c != "Bots" else CORAL, sw=2)
    s.box(700, 290, 520, 600, stroke=INK, bg=CARD, rounded=36, sw=3)
    s.text(960, 320, "Kong Gateway", size=56, font=EXCALIFONT, align="center")
    layers = [("routing · as code", SKY), ("traffic", LIME), ("identity", VIOLET), ("AI", AMBER),
              ("risk · cost", CORAL), ("billing", EMERALD), ("agents", CYAN)]
    for k, (label, c) in enumerate(layers):
        y = 400 + k * 68
        s.box(760, y, 400, 54, stroke=c, bg=CARD_2, rounded=14, rough=0)
        s.text(960, y + 11, label, size=28, font=CASCADIA, color=c, align="center")
    for j, svc in enumerate(["flights", "hotels", "bookings"]):
        y = 340 + j * 180
        s.arrow((1232, 590), (1478, y + 60), color=MUTED, sw=2)
        s.box(1490, y, 310, 120, stroke=INK, bg=CARD, rounded=22)
        s.text(1645, y + 18, svc, size=38, font=EXCALIFONT, align="center")
        s.text(1645, y + 72, "business logic", size=22, font=CASCADIA, color=LIME, align="center")
    s.text(960, 920, "Services keep only business logic.", size=48, font=EXCALIFONT, align="center", step=1)


@slide("Act 1 · Launch day", """
Act 1. Three teams, three services, and our dev lead is tired of rebuilding plumbing.
(click) Each team already publishes an OpenAPI spec. We feed it through decK's openapi2kong, turn the result into
Terraform with kong2tf, and apply it. One route per operation, reviewed in a pull request.
(click) Demo: show a spec, run make kong-generate, show the generated routes, then make act N=1.
Metrics and tracing are on from day one.
""")
def s_act1(s: Slide):
    act_card(s, 1, "Launch day")
    s.slack(120, 420, 760, name="Priya", role="Dev lead", initials="P", color=SKY,
            message="Every team just rebuilt auth, logging\nand rate limits. Again.\nCan we stop?")
    steps = [("FastAPI app", "teams own the code"), ("OpenAPI spec", "teams own the contract"),
             ("deck file openapi2kong", "1 route per operation"), ("deck file kong2tf", "decK to Terraform"),
             ("terraform apply", "reviewed in a PR"), ("Konnect → Kong", "cloud control, local data plane")]
    for i, (label, detail) in enumerate(steps):
        y = 150 + i * 132
        last = i == len(steps) - 1
        s.box(1040, y, 470, 92, stroke=SKY if last else INK, bg=CARD, rounded=18, step=1, sw=3 if last else 2)
        s.text(1070, y + 26, label, size=30, font=CASCADIA, color=SKY if last else INK, step=1)
        s.text(1540, y + 30, detail, size=26, font=NUNITO, color=MUTED, step=1)
        if not last:
            s.arrow((1275, y + 96), (1275, y + 128), color=SKY, sw=2, step=1)
    s.chips(120, 820, ["openapi2kong", "kong2tf", "terraform", "vault", "prometheus", "opentelemetry"], SKY,
            step=2, max_x=900)


@slide("Act 1 · In motion", """
Before: every client talks to every service, and every service guards its own door with its own auth, its own
limits, its own logging. Watch the tangle.
(click) Now the teams' OpenAPI specs go through the pipeline: openapi2kong turns each operation into a route,
kong2tf turns that into Terraform, terraform apply ships it. Watch the routes appear one by one.
(click) And now all traffic comes through one front door. The services keep only business logic.
Demo: make kong-generate, show openapi.generated.tf, then make act N=1 and open Konnect's Gateway Manager:
the routes are there, and the data plane on this laptop is already serving them.
""")
def s_act1_motion(s: Slide):
    scene_titles(s, 1, [(0, "Every team guards its own door", CORAL), (1, "Specs become routes", INK),
                        (2, "One front door", INK)])
    clients = [("web app", "travelers", 330), ("partners", "agencies", 480)]
    for title, sub, y in clients:
        actor(s, 110, y, title, sub)
    services = [("flights", 300), ("hotels", 470), ("bookings", 640)]
    for name, y in services:
        target(s, 1480, y, 320, 140, name, [("own auth · own limits", CORAL, 0, 2, 0), ("business logic", LIME, 2, None, 0)],
               size=36)
    # before: everyone wires to everyone
    for _, _, cy in clients:
        for _, sy in services:
            track(s, (412, cy + 46), (1470, sy + 70), until=1,
                  flows=[{"color": INK, "every": 1500, "speed": 360, "size": 6, "until": 1}])
    # the pipeline
    s.box(750, 290, 420, 470, stroke=SKY, bg=CARD, rounded=28, sw=3, step=1)
    s.text(960, 304, "Kong", size=40, font=EXCALIFONT, color=SKY, align="center", step=1)
    routes = ["GET  /api/flights", "GET  /api/flights/{id}", "GET  /api/airports", "GET  /api/hotels",
              "GET  /api/hotels/cities", "GET  /api/hotels/{id}", "POST /api/bookings", "GET  /api/bookings",
              "GET  /api/bookings/{ref}", "POST /api/bookings/{ref}/cancel"]
    for i, r in enumerate(routes):
        s.text(776, 368 + i * 37, r, size=19, font=CASCADIA, color=INK, step=1, delay=500 + i * 220)
    specs = [("flights.json", ["search_flights", "get_flight", "search_airports"], 120),
             ("hotels.json", ["search_hotels", "get_hotel", "list_cities"], 330),
             ("bookings.json", ["create_booking", "list_bookings", "cancel_booking"], 540)]
    for i, (name, ops, _) in enumerate(specs):
        y = 650 + i * 84
        s.box(110, y, 240, 60, stroke=SKY, bg=CARD, rounded=14, style="dashed", step=1)
        s.text(230, y + 16, name, size=20, font=CASCADIA, color=SKY, align="center", step=1)
        track(s, (356, y + 30), (742, 560 + i * 80), step=1, until=2,
              flows=[{"color": SKY, "every": 1500, "speed": 210, "size": 5, "labels": ops, "labelSide": "left",
                      "from": 1, "until": 2}])
    s.text(1200, 838, "openapi2kong · kong2tf · terraform apply", size=20, font=CASCADIA, color=MUTED, step=1)
    # after: one door
    for _, _, cy in clients:
        track(s, (412, cy + 46), (742, 525), step=2,
              flows=[{"color": INK, "every": 700, "speed": 420, "size": 6, "from": 2}])
    for _, sy in services:
        track(s, (1178, 525), (1470, sy + 70), step=2,
              flows=[{"color": SKY, "every": 900, "speed": 380, "size": 6, "from": 2}])


@slide("Act 1 · Plugins", """
What Kong runs in act 1. Only two plugins, and both just watch: nothing is blocked yet. (click through the rows)
Prometheus feeds Grafana. OpenTelemetry sends each request's trace to Jaeger and its access log to Loki, with the same
trace ID. The rest is Kong itself: routes generated from the specs, the flights upstream, and the vault for secrets.
Demo: book a trip, then open its trace in Jaeger.
""")
def s_act1_plugins(s: Slide):
    plugin_table(s, 1, "Everything is visible from day one", [
        ("prometheus", "every route",
         "Requests, latency and upstream health,\nshown live in Grafana"),
        ("opentelemetry", "every route",
         "A trace per request in Jaeger, and an access\nlog with the same trace ID in Loki"),
        ("*services + routes", "all 3 APIs",
         "Generated from each team's OpenAPI spec:\none route per operation"),
        ("*upstream", "flights",
         "Two replicas behind one name, round-robin"),
        ("*vault", "both gateways",
         "Secrets come from Kong's environment,\nnever from Terraform state"),
    ])


@slide("Act 2 · We went viral", """
Act 2. TripNest is a hit, and so is our flight search with a price-scraping bot.
Real travelers are waiting four seconds for results.
(click) Demo: run the scraper against act 1 (everything is 200, latency climbs), make act N=2, run it again.
The bot gets 403 by User-Agent, the disguised bot gets 429, repeats come from the cache,
and we kill a flights replica live with zero errors. Then v2 gets 10% of traffic.
""")
def s_act2(s: Slide):
    act_card(s, 2, "We went viral")
    s.slack(120, 420, 760, name="Sam", role="SRE", initials="S", color=LIME,
            message="A price-scraping bot is hammering\nflight search. p95 is 4 seconds and\nflights-svc is melting.")
    fixes = [("Block the scraper", "bot-detection"), ("Slow down everyone else, fairly", "rate-limiting-advanced"),
             ("Answer repeats from cache", "proxy-cache-advanced"), ("Survive a dead replica", "health checks"),
             ("Ship v2 to 10% first", "canary")]
    for i, (t, d) in enumerate(fixes):
        s.bullet(1020, 180 + i * 150, t, d, LIME, step=1)


# ---- building blocks for the "In motion" scenes ----------------------------------------
GATE_X, GATE_W = 900, 92  # Kong's gate in every scene; dots stop at GATE_X - 4


def scene_titles(s: Slide, act: int, titles):
    """Kicker plus one title per state: [(step, text, color)]. Each title gives way to the next one."""
    s.text(120, 96, f"ACT {act} · IN MOTION", size=26, font=CASCADIA, color=ACT_COLORS[act - 1])
    for i, (step, text, color) in enumerate(titles):
        until = titles[i + 1][0] if i + 1 < len(titles) else None
        s.text(120, 140, text, size=76, font=EXCALIFONT, color=color, step=step, until=until)


def gate(s: Slide, color, *, step=1, label="Kong", y=290, h=570):
    s.box(GATE_X, y, GATE_W, h, stroke=color, bg=CARD_2, rounded=30, sw=3, step=step)
    s.text(GATE_X + GATE_W / 2, y + h + 14, label, size=44, font=EXCALIFONT, color=color, align="center", step=step)


def actor(s: Slide, x, y, title, sub, color=INK, *, dashed=False, step=0, w=300, h=92):
    s.box(x, y, w, h, stroke=color, bg=CARD, rounded=18, style="dashed" if dashed else "solid", step=step)
    s.text(x + w / 2, y + 16, title, size=24, font=CASCADIA, color=color, align="center", step=step)
    s.text(x + w / 2, y + 52, sub, size=21, font=NUNITO, color=MUTED, align="center", step=step)


def target(s: Slide, x, y, w, h, name, lines=(), *, step=0, pulse=None, size=38):
    """A service or provider box. lines: [(text, color, from_step, until_step[, row])]; lines that swap between
    states share a row."""
    s.box(x, y, w, h, stroke=INK, bg=CARD, rounded=24, sw=3, step=step, pulse=pulse)
    s.text(x + w / 2, y + 18, name, size=size, font=EXCALIFONT, align="center", step=step)
    for i, (text, color, frm, until, *row) in enumerate(lines):
        r = row[0] if row else i
        s.text(x + w / 2, y + 20 + size * 1.35 + r * 34, text, size=22, font=CASCADIA, color=color, align="center",
               step=frm or step, until=until)


def track(s: Slide, *points, flows, step=0, until=None):
    """A faint dashed rail with request dots running on it."""
    s.line(*points, color=FAINT, sw=1, style="dashed", rough=0, step=step, until=until, flow=flows, curved=False)


STOP = GATE_X - 4  # where blocked dots die


def person(s: Slide, cx, cy, color=INK, *, step=0, until=None):
    """A tiny hand-drawn traveler: head and shoulders."""
    s.ellipse(cx - 17, cy - 40, 34, 34, stroke=color, sw=2, step=step, until=until)
    s.line((cx - 30, cy + 26), (cx, cy), (cx + 30, cy + 26), color=color, sw=2, step=step, until=until)


@slide("Act 2 · In motion", """
Let's watch it. White dots are travelers searching for flights; coral dots are PriceGrabber, the scraper.
The bot sends twenty times more requests than everyone else together, flights-svc is glowing,
and our travelers' requests crawl. p95 is over four seconds.
(click) Kong steps in front. The bot is stopped at the edge: 403 for its User-Agent, 429 once it disguises
itself. Travelers fly straight through, and flights-svc calms down. This is make act N=2.
Demo: now show it for real with the scraper script and Grafana.
""")
def s_act2_motion(s: Slide):
    s.text(120, 96, "ACT 2 · IN MOTION", size=26, font=CASCADIA, color=LIME)
    s.text(120, 140, "The bot eats our capacity", size=76, font=EXCALIFONT, color=CORAL, until=1)
    s.text(120, 140, "Travelers fly, the bot bounces", size=76, font=EXCALIFONT, color=INK, step=1)

    # who is calling
    traveler_y = [360, 500, 640]
    for y in traveler_y:
        person(s, 190, y)
    s.text(190, 700, "travelers", size=24, font=CASCADIA, color=MUTED, align="center")
    s.box(110, 780, 300, 96, stroke=CORAL, bg=CARD, rounded=18, style="dashed")
    s.text(260, 800, "PriceGrabber/2.1", size=24, font=CASCADIA, color=CORAL, align="center")
    s.text(260, 836, "scraper bot", size=22, font=NUNITO, color=MUTED, align="center")

    # flights-svc, overloaded until the fix
    s.box(1440, 380, 340, 330, stroke=INK, bg=CARD, rounded=28, sw=3,
          pulse={"color": CORAL, "from": 0, "until": 1})
    s.text(1610, 410, "flights-svc", size=44, font=EXCALIFONT, align="center")
    s.text(1610, 500, "CPU 97%", size=40, font=CASCADIA, color=CORAL, align="center", until=1)
    s.text(1610, 570, "p95 4.2 s", size=34, font=CASCADIA, color=CORAL, align="center", until=1)
    s.text(1610, 500, "CPU 23%", size=40, font=CASCADIA, color=LIME, align="center", step=1)
    s.text(1610, 570, "p95 180 ms", size=34, font=CASCADIA, color=LIME, align="center", step=1)
    s.text(1610, 640, "flight search", size=24, font=NUNITO, color=MUTED, align="center")

    # tracks + request flows. Travelers crawl while the bot floods, then fly once Kong is in front.
    for i, y in enumerate(traveler_y):
        s.line((240, y - 10), (1430, 450 + i * 80), color=FAINT, sw=1, style="dashed", rough=0, flow=[
            {"color": INK, "every": 1300, "speed": 110, "size": 7, "until": 1},  # stuck behind the bot
            {"color": INK, "every": 1100, "speed": 620, "size": 7, "from": 1},  # fast again
        ])
    s.line((420, 828), (1430, 690), color=FAINT, sw=1, style="dashed", rough=0, flow=[
        {"color": CORAL, "every": 55, "speed": 720, "size": 5, "until": 1},  # the flood
        {"color": CORAL, "every": 55, "speed": 720, "size": 5, "from": 1, "blockX": 896,
         "badges": ["403", "429"], "badgeEvery": 5},  # stopped at Kong
    ])

    # the fix: Kong at the edge
    s.box(900, 300, 92, 560, stroke=LIME, bg=CARD_2, rounded=30, sw=3, step=1)
    s.text(946, 874, "Kong", size=44, font=EXCALIFONT, color=LIME, align="center", step=1)


@slide("Act 2 · Plugins", """
What act 2 adds, in the order a search meets it. (click through the rows)
Bot detection reads the User-Agent, so it stops the bots that say who they are. The rate limit catches the ones that
lie: it counts per IP, in Redis, and blocked attempts count too, so a scraper that keeps hammering stays blocked.
The cache answers repeated flight searches from Kong's memory; signed-in callers bypass it. Canary sends a tenth of
flight traffic to v2.
Demo: Grafana's rows "Bots and rate limits" and "Flight search cache", then a blocked bot and a cache hit in Jaeger.
""")
def s_act2_plugins(s: Slide):
    plugin_table(s, 2, "Four plugins calm the flood", [
        ("bot-detection", "flights + hotels",
         "Known scrapers get a 403 by User-Agent,\nbefore any other work is done"),
        ("rate-limiting-advanced", "flights + hotels",
         "20 searches a minute per IP, counted in\nRedis, then 429"),
        ("proxy-cache-advanced", "flights",
         "The same search is answered from memory\nfor 60 seconds (signed-out visitors)"),
        ("canary", "flights",
         "10% of the traffic tries flights v2,\nand falls back to v1 if v2 is down"),
        ("*health checks", "flights",
         "Kong probes every 2 seconds and takes a\ndead replica out of rotation"),
    ])


@slide("Act 3 · Identity & partners", """
Act 3. Two messages at once. The CISO found that bookings trust an X-User-Id header, so anyone can read anyone's
trips. And BizDev signed two agencies: one on a Free plan, one Premium.
(click) First identity: who is calling? (click) Then partners: what may they do? One make act N=3 turns on both, but we
take them one at a time, because the second is built on the first.
""")
def s_act3(s: Slide):
    act_card(s, 3, "Identity\n& partners")
    h = s.slack(120, 470, 780, name="Nadia", role="CISO", initials="N", color=VIOLET,
                message="Anyone can send X-User-Id: alice\nand read Alice's bookings. Anyone.")
    s.slack(120, 470 + h + 30, 780, name="Leo", role="BizDev", initials="L", color=VIOLET,
            message="Two agencies want API access.\nOne pays, one doesn't.")
    for i, (part, question, detail) in enumerate([
        ("1  Identity", "Who are you?", "Keycloak says it, Kong checks it"),
        ("2  Partners", "What may you do?", "Keycloak groups become plans"),
    ]):
        y, st = 250 + i * 320, i + 1
        s.box(1040, y, 760, 240, stroke=VIOLET, bg=CARD, rounded=26, sw=3, step=st)
        s.text(1080, y + 30, part, size=28, font=CASCADIA, color=VIOLET, step=st)
        s.text(1080, y + 76, question, size=56, font=EXCALIFONT, step=st)
        s.text(1080, y + 168, detail, size=30, font=NUNITO, color=MUTED, step=st)
        if i:
            s.arrow((1420, y - 70), (1420, y - 10), color=VIOLET, sw=3, step=st)


# -- Act 3, part 1: identity -------------------------------------------------------------

@slide("Act 3 · Identity in motion", """
Part 1, identity. Watch Mallory. She sends X-User-Id: alice, bookings-svc believes her, and Alice's trips flow back.
(click) Kong in front: bookings needs a Keycloak token. Mallory's forged header alone gets 401. Alice's real token
passes, and Kong sets her identity from the token, never from the client's headers.
(click) So Mallory signs in as herself and adds the forged header anyway. Her token is real, so she gets in, but Kong
threw her header away and wrote her own name: she sees only her own trips.
Demo: Locust with Traveler and Mallory, before and after make act N=3.
""")
def s_act3_motion(s: Slide):
    scene_titles(s, 3, [(0, "Anyone can be Alice", CORAL), (1, "Only real tokens get in", INK),
                        (2, "And nobody can borrow a name", INK)])
    actor(s, 110, 330, "alice", "traveler")
    actor(s, 110, 560, "mallory", "forged header", CORAL, dashed=True)
    target(s, 1440, 290, 340, 450, "bookings-svc", [("alice's trips", MUTED, 0, 2, 0), ("alice → hers", LIME, 2, None, 0),
                                                    ("mallory → hers", INK, 2, None, 1)],
           pulse={"color": CORAL, "from": 0, "until": 1})
    gate(s, VIOLET)
    # alice: header in the problem state, a token once Kong is there
    track(s, (412, 376), (1430, 376), flows=[
        {"color": INK, "every": 2200, "speed": 360, "size": 7, "labels": ["X-User-Id: alice"], "until": 1},
        {"color": INK, "every": 2200, "speed": 380, "size": 7, "labels": ["Bearer eyJhbGci…"], "labelColor": VIOLET,
         "from": 1, "changeAtX": GATE_X + GATE_W, "changeTo": {"color": LIME, "labels": ["X-User-Id: alice"]}},
    ])
    # mallory: the forged header works, then it doesn't, then her own token gets her own name
    track(s, (412, 606), (1430, 606), flows=[
        {"color": CORAL, "every": 1900, "speed": 400, "size": 7, "labels": ["X-User-Id: alice"], "until": 1},
        {"color": CORAL, "every": 1500, "speed": 400, "size": 7, "labels": ["X-User-Id: alice"], "from": 1, "until": 2,
         "blockX": STOP, "badges": ["401"]},
        {"color": CORAL, "every": 2400, "speed": 360, "size": 7, "labels": ["her token + X-User-Id: alice"], "from": 2,
         "changeAtX": GATE_X + GATE_W, "changeTo": {"color": INK, "labels": ["X-User-Id: mallory"]}},
    ])
    track(s, (1430, 690), (412, 690), until=1, flows=[
        {"color": CORAL, "every": 2100, "speed": 380, "size": 7, "labels": ["alice's trips"], "until": 1},
    ])


@slide("Act 3 · How identity works", """
What happens when Alice opens her trips. (click through the numbers)
1. Her browser signs in at Keycloak; the login page is served through Kong at /auth. 2. Keycloak gives it a signed
token, good for 30 minutes. 3. Each API call carries that token. 4. Kong first drops every identity header the client
sent. 5. Then it checks the token: Keycloak's signature, the issuer and the expiry. It gets Keycloak's public keys
itself, so no call to Keycloak per request. 6. Only then does Kong write X-User-Id, from the token. The service trusts
that header because only Kong can reach it.
Demo: sign in as alice, book a trip, and open the booking's trace in Jaeger.
""")
def s_act3_how(s: Slide):
    s.heading("How Kong knows it's Alice", "Act 3 · identity · under the hood", VIOLET)
    s.box(120, 380, 300, 380, stroke=INK, bg=CARD, rounded=26, sw=3)
    s.text(270, 410, "Alice's\nbrowser", size=42, font=EXCALIFONT, align="center")
    s.box(1440, 290, 360, 190, stroke=VIOLET, bg=CARD, rounded=26, sw=3)
    s.text(1620, 312, "Keycloak", size=44, font=EXCALIFONT, color=VIOLET, align="center")
    s.text(1620, 384, "users, groups,\nsigning keys", size=24, font=CASCADIA, color=MUTED, align="center")
    s.box(1440, 700, 360, 190, stroke=INK, bg=CARD, rounded=26, sw=3)
    s.text(1620, 722, "bookings-svc", size=44, font=EXCALIFONT, align="center")
    s.text(1620, 800, "reads X-User-Id", size=24, font=CASCADIA, color=MUTED, align="center")
    s.box(790, 290, 360, 600, stroke=VIOLET, bg=CARD_2, rounded=30, sw=3)
    s.text(970, 312, "Kong", size=48, font=EXCALIFONT, color=VIOLET, align="center")
    # 1 + 2: sign in, get a token
    s.text(605, 350, "1  sign in at /auth", size=25, font=CASCADIA, align="center", step=1)
    s.arrow((430, 400), (782, 400), color=INK, sw=2, step=1)
    s.arrow((1158, 355), (1432, 355), color=INK, sw=2, step=1)
    s.text(605, 440, "2  a signed token", size=25, font=CASCADIA, color=VIOLET, align="center", step=2)
    s.arrow((782, 490), (430, 490), color=VIOLET, sw=2, step=2)
    s.arrow((1432, 410), (1158, 410), color=VIOLET, sw=2, step=2)
    # 3: the API call
    s.text(605, 570, "3  GET /api/bookings", size=25, font=CASCADIA, align="center", step=3)
    s.text(605, 606, "Bearer eyJhbGci…", size=22, font=CASCADIA, color=VIOLET, align="center", step=3)
    s.arrow((430, 656), (782, 656), color=INK, sw=2, step=3)
    # 4-6: what Kong does with it
    for i, (label, detail, c) in enumerate([
        ("4  drop", "any X-User-Id the\nclient sent", CORAL),
        ("5  check", "signature, issuer,\nexpiry", VIOLET),
        ("6  write", "X-User-Id: alice,\nfrom the token", LIME),
    ]):
        y, st = 480 + i * 132, i + 4
        s.box(816, y, 308, 116, stroke=c, bg=CARD, rounded=18, step=st)
        s.text(836, y + 10, label, size=25, font=CASCADIA, color=c, step=st)
        s.text(836, y + 44, detail, size=24, font=NUNITO, step=st)
    s.arrow((1132, 660), (1560, 488), color=MUTED, sw=2, style="dashed", step=5)
    s.text(1470, 560, "public keys", size=22, font=CASCADIA, color=MUTED, step=5)
    s.arrow((1158, 800), (1432, 800), color=LIME, sw=3, step=6)
    s.text(1295, 756, "X-User-Id: alice", size=24, font=CASCADIA, color=LIME, align="center", step=6)


@slide("Act 3 · From token to headers", """
What's inside the token, and what Kong does with it. (click through the rows)
traveler_id says which traveler this is. Only travelers' tokens have one, so a partner's token can never become a
traveler. email goes along for the booking confirmation. azp is the app that asked for the token: the web app here, an
agency for a partner, and from act 6 the customer who pays. groups becomes the plan, which is part 2.
(click) The services have no login code and no keys. They read four headers.
""")
def s_act3_claims(s: Slide):
    s.heading("The token says it, Kong passes it on", "Act 3 · identity · under the hood", VIOLET)
    s.text(120, 290, "In Alice's token", size=40, font=EXCALIFONT, color=VIOLET)
    s.text(800, 290, "Header Kong sets", size=40, font=EXCALIFONT, color=LIME)
    s.text(1300, 290, "What it's for", size=40, font=EXCALIFONT, color=MUTED)
    for i, (claim, value, header, use) in enumerate([
        ("traveler_id", "alice", "X-User-Id", "Whose trips these are\n(travelers only)"),
        ("email", "alice@tripnest.dev", "X-User-Email", "The contact on a booking"),
        ("azp", "tripnest-web", "X-Client-Id", "Which app called, and later\nwho pays (act 6)"),
        ("groups", "travelers", "X-Groups", "The plan and its rights\n(part 2)"),
    ]):
        y, st = 380 + i * 120, i + 1
        s.line((120, y - 14), (1800, y - 14), color=FAINT, sw=1, rough=0, step=st)
        s.text(120, y, claim, size=30, font=CASCADIA, color=VIOLET, step=st)
        s.text(120, y + 42, value, size=24, font=CASCADIA, color=MUTED, step=st)
        s.arrow((600, y + 34), (760, y + 34), color=VIOLET, sw=3, step=st)
        s.text(800, y + 14, header, size=32, font=CASCADIA, color=LIME, step=st)
        s.text(1300, y, use, size=30, font=NUNITO, step=st)
    s.text(960, 890, "No login code in any service. They just read headers.", size=42, font=EXCALIFONT,
           align="center", step=5)


@slide("Act 3 · Identity plugins", """
The plugins behind part 1. (click through the rows)
Only two. The request transformer throws away identity headers from outside, and it's ordered to run before
openid-connect; otherwise it would throw away Kong's own. openid-connect does the rest: required on bookings, optional
on search, so visitors can still look for flights at act 2's limit.
(openid-connect also guards the developer portal, which we don't show.)
""")
def s_act3_identity_plugins(s: Slide):
    plugin_table(s, 3, "Two plugins settle who you are", [
        ("request-transformer", "every route",
         "Removes X-User-Id, X-User-Email,\nX-Client-Id and X-Groups from outside"),
        ("openid-connect", "bookings",
         "A valid Keycloak token or a 401, then\nthe identity headers from the token"),
        ("openid-connect", "flights + hotels",
         "The same check, but optional: visitors\nwithout a token may still search"),
        ("*plugin ordering", "every route",
         "Remove first, check second, so only\nKong's own headers get through"),
        ("*anonymous consumer", "flights + hotels",
         "Visitors without a token share this name\nand keep act 2's per-IP limit"),
    ])


# -- Act 3, part 2: partners -------------------------------------------------------------

@slide("Act 3 · Partners", """
Part 2, partners. Now that Kong knows who's calling, it can decide what they may do. Leo signed two agencies:
GlobeTrotter on Free, SkyHigh on Premium.
(click) They're machines, so there's no login page: each sends its client ID and secret to Keycloak and gets a token.
No traveler_id in it, just the agency and its group.
(click) The group is the plan. That's all the gateway needs to know.
""")
def s_act3_partners(s: Slide):
    s.text(120, 104, "ACT 3 · PARTNERS", size=28, font=CASCADIA, color=VIOLET)
    s.line((120, 150), (220, 150), color=VIOLET, sw=3, rough=0)
    s.text(120, 176, "What may you do?", size=84, font=EXCALIFONT)
    s.slack(120, 350, 780, name="Leo", role="BizDev", initials="L", color=VIOLET,
            message="Two agencies want API access.\nOne pays, one doesn't.")
    s.box(120, 620, 780, 270, stroke=VIOLET, bg=CARD, rounded=26, step=1)
    s.text(156, 644, "A partner signs in as a machine", size=36, font=EXCALIFONT, color=VIOLET, step=1)
    for i, (k, v) in enumerate([("sends", "client ID + secret, no login page"), ("azp", "globetrotter-agency"),
                                ("groups", "partner-free"), ("traveler_id", "none: never a traveler")]):
        s.text(156, 708 + i * 42, k, size=24, font=CASCADIA, color=MUTED, step=1)
        s.text(380, 708 + i * 42, v, size=24, font=CASCADIA, step=1)
    # plans table
    x0, y0 = 1040, 250
    s.text(x0, y0, "Plans = Keycloak groups", size=44, font=EXCALIFONT, color=VIOLET, step=2)
    cols = [x0, x0 + 360, x0 + 570]
    s.text(cols[1], y0 + 90, "Free", size=36, font=EXCALIFONT, color=INK, step=2)
    s.text(cols[2], y0 + 90, "Premium", size=36, font=EXCALIFONT, color=VIOLET, step=2)
    rows = [("Search", "30 / min", "300 / min"), ("Bookings API", "no", "yes"),
            ("AI tokens (act 5)", "1k / min", "20k / min"), ("Agents (act 7)", "no", "yes")]
    for i, (k, free, prem) in enumerate(rows):
        y = y0 + 170 + i * 84
        s.line((x0, y - 16), (x0 + 760, y - 16), color=FAINT, sw=1, rough=0, step=2)
        s.text(x0, y, k, size=32, font=NUNITO, color=MUTED, step=2)
        s.text(cols[1], y, free, size=28, font=CASCADIA, color=CORAL if free == "no" else INK, step=2)
        s.text(cols[2], y, prem, size=28, font=CASCADIA, color=LIME if prem == "yes" else INK, step=2)


@slide("Act 3 · Partners in motion", """
Two agencies, both with a valid token. Without plans, Kong would treat them alike: same searches, same bookings.
(click) With plans: GlobeTrotter on Free hits its 30 searches a minute and gets 429s. SkyHigh on Premium sails through
with 300.
(click) And booking is for Premium: GlobeTrotter gets a 403, SkyHigh's bookings go through.
Demo: Locust with FreePartner and PremiumPartner. Then move GlobeTrotter to Premium in Keycloak: its limits change with
no gateway change. Move it back afterwards.
""")
def s_act3_partners_motion(s: Slide):
    scene_titles(s, 3, [(0, "Paying or not, same treatment", CORAL), (1, "Each plan has its own limit", INK),
                        (2, "Booking is for Premium", INK)])
    actor(s, 110, 330, "globetrotter", "Free plan", VIOLET, dashed=True)
    actor(s, 110, 680, "skyhigh", "Premium plan", VIOLET)
    target(s, 1440, 290, 340, 230, "flights-svc", [("search", MUTED, 0, None)])
    target(s, 1440, 630, 340, 230, "bookings-svc", [("book", MUTED, 0, None)])
    gate(s, VIOLET)
    # search
    track(s, (412, 360), (1430, 360), flows=[
        {"color": VIOLET, "every": 230, "speed": 520, "size": 5, "until": 1},
        {"color": VIOLET, "every": 230, "speed": 520, "size": 5, "from": 1, "blockX": STOP, "blockRatio": 0.7,
         "badges": ["429"], "badgeEvery": 3},
    ])
    track(s, (412, 710), (GATE_X + GATE_W / 2, 560), (1430, 450), flows=[
        {"color": VIOLET, "every": 230, "speed": 520, "size": 5},
    ])
    s.text(1020, 316, "Free: 30 / min", size=22, font=CASCADIA, color=VIOLET, step=1)
    s.text(1110, 440, "Premium: 300 / min", size=22, font=CASCADIA, color=VIOLET, step=1)
    # bookings
    track(s, (412, 400), (GATE_X + GATE_W / 2, 620), (1430, 700), flows=[
        {"color": CORAL, "every": 1700, "speed": 420, "size": 7, "labels": ["POST /api/bookings"], "until": 2},
        {"color": CORAL, "every": 1700, "speed": 420, "size": 7, "labels": ["POST /api/bookings"], "from": 2,
         "blockX": STOP, "badges": ["403"]},
    ])
    track(s, (412, 790), (1430, 790), flows=[
        {"color": LIME, "every": 2000, "speed": 420, "size": 7, "labels": ["POST /api/bookings"]},
    ])


@slide("Act 3 · Partner plugins", """
The plugins behind part 2. (click through the rows)
openid-connect, the same one as in part 1, reads the token's groups. Consumer groups are Kong's side of the plans. ACL
says who may book. The rate limit has one version per plan. OAS validation keeps bad bookings out, checked against the
same spec the routes came from.
Demo: show the consumer groups in Konnect, next to the groups in Keycloak.
""")
def s_act3_partner_plugins(s: Slide):
    plugin_table(s, 3, "Three plugins settle what you may do", [
        ("openid-connect", "all 3 APIs",
         "The same token check as before: its groups\nput the caller in a plan"),
        ("*consumer groups", "plans",
         "Keycloak group = plan. Move a partner in\nKeycloak and its limits change"),
        ("acl", "bookings",
         "Travelers and Premium partners only,\neveryone else gets 403"),
        ("rate-limiting-advanced", "flights + hotels",
         "By plan: Free 30, travelers 60,\nPremium 300 searches a minute"),
        ("oas-validation", "bookings",
         "A malformed booking gets a 400, checked\nagainst the team's OpenAPI spec"),
    ])


@slide("Act 4 · We added AI", """
Act 4. Travelers want help planning trips, like in ChatGPT or Claude. The obvious build: a provider SDK in the app and
its API key in the app's config.
(click) Instead, Nest, our new assistant page, calls Kong's AI Gateway, a separate gateway just for AI, and only names
a model: "auto", or one from the menu. The AI Gateway holds the key in a vault, maps the name to a model entity
and adds the house instructions. The API gateway never sees an LLM call.
Today there is one model, DeepSeek, so Auto and DeepSeek end up in the same place. Adding another is one entry in
tripnest.yaml: Auto then picks the cheapest, and the menu, which also comes from Kong, lists it. No app release.
Demo: make act N=4, open Ask Nest and chat on Auto. The label under each reply shows which model answered.
""")
def s_act4(s: Slide):
    act_card(s, 4, "We added AI")
    s.slack(120, 420, 780, name="Priya", role="Product lead", initials="P", color=AMBER,
            message="Travelers want an AI assistant,\nlike ChatGPT. Without an LLM\nSDK and API keys in our app.")
    # the chat, with its model menu
    s.box(1000, 300, 300, 230, stroke=INK, bg=CARD, rounded=22, step=1)
    s.text(1150, 322, "Nest", size=36, font=EXCALIFONT, align="center", step=1)
    s.box(1030, 380, 240, 54, stroke=AMBER, bg=CARD_2, rounded=27, step=1)
    s.text(1150, 392, "Model: Auto ▾", size=24, font=CASCADIA, color=AMBER, align="center", step=1)
    s.text(1150, 460, "no keys · no SDKs", size=22, font=NUNITO, color=MUTED, align="center", step=1)
    s.arrow((1310, 415), (1372, 435), color=AMBER, sw=2, step=1)
    s.box(1380, 320, 320, 230, stroke=AMBER, bg=CARD, rounded=26, sw=3, step=1)
    s.text(1540, 342, "AI Gateway", size=44, font=EXCALIFONT, color=AMBER, align="center", step=1)
    s.text(1540, 404, "Kong · /ai", size=28, font=CASCADIA, align="center", step=1)
    s.text(1540, 446, "keys in vault", size=22, font=CASCADIA, color=MUTED, align="center", step=1)
    s.text(1540, 482, "auto → DeepSeek", size=22, font=CASCADIA, color=AMBER, align="center", step=1)
    s.arrow((1540, 560), (1540, 650), color=AMBER, sw=3, step=1)
    s.box(1380, 660, 320, 110, stroke=AMBER, bg=CARD, rounded=20, step=1)
    s.text(1540, 680, "DeepSeek", size=32, font=NUNITO, align="center", step=1)
    s.text(1540, 728, "V4.1 Flash", size=22, font=CASCADIA, color=AMBER, align="center", step=1)
    s.text(1390, 820, "Another model? One config entry, no app release.", size=34, font=EXCALIFONT,
           align="center", step=1)
    s.chips(120, 880, ["AI Gateway models", "ai-prompt-decorator", "vault"], AMBER, step=2, max_x=900)


@slide("Act 4 · In motion", """
The obvious way: the app talks to the provider itself, so the SDK and the API key ship with the app, and every caller
carries the key.
(click) With Kong's AI Gateway: Nest calls it and only says which model it wants. No key leaves the gateway, and the
house instructions are added there too.
(click) The app only names a model; Kong decides what that means. Today "auto" and "deepseek" both reach DeepSeek V4.1
Flash. A new model is one config entry, and Auto would then pick the cheapest. The label under each reply says which
model answered.
Demo: make act N=4, open Ask Nest, chat on Auto, then open the model menu.
""")
def s_act4_motion(s: Slide):
    scene_titles(s, 4, [(0, "The LLM key ships with the app", CORAL), (1, "One AI Gateway, the key inside it", INK),
                        (2, "The app names a model, Kong picks it", INK)])
    # each traveler: (who, the model they picked, y, what they ask)
    chats = [("traveler", "model: auto", 320, "5 days in Tokyo, $2k?"),
             ("traveler", "model: deepseek", 470, "warm in December?"),
             ("traveler", "model: auto", 620, "pack for London?")]
    for title, sub, y, _ in chats:
        actor(s, 110, y, title, sub)
    target(s, 1440, 340, 340, 440, "DeepSeek", [("V4.1 Flash", MUTED, 1, None), ("auto → here", AMBER, 2, None),
                                                ("deepseek → here", AMBER, 2, None)], size=40)
    gate(s, AMBER, label="AI Gateway")
    # before: every caller carries the provider's key
    for i, (_, _, y, _) in enumerate(chats):
        track(s, (412, y + 46), (1430, 540 + i * 80), until=1, flows=[
            {"color": CORAL, "every": 2600, "speed": 340, "size": 6, "labels": ["sk-… from the app"], "until": 1}])
    # after: one endpoint; Nest sends the question and a model name, Kong routes it with the key from its vault
    for i, (_, _, y, ask) in enumerate(chats):  # each traveler reaches its own spot on the gate
        track(s, (412, y + 46), (GATE_X - 6, 540 + i * 80), step=1, flows=[
            {"color": INK, "every": 1900, "speed": 360, "size": 6, "labels": [ask], "from": 1}])
        track(s, (GATE_X + GATE_W + 6, 540 + i * 80), (1430, 540 + i * 80), step=1, flows=[
            {"color": AMBER, "every": 1900, "speed": 420, "size": 7, "labels": ["+ key from vault"], "from": 1}])
    s.text(1610, 820, "new model = one config entry", size=26, font=CASCADIA, color=AMBER, align="center", step=2)


@slide("Act 4 · Plugins", """
Now the second gateway. On the AI Gateway, plugins are called policies. (click through the rows)
The same Keycloak tokens work here. The prompt decorator adds TripNest's instructions, so apps never send their own.
Request termination answers the model menu straight from the gateway. CORS lets the web app call this gateway from
the browser. Provider and models are the gateway's own objects: the DeepSeek key stays in the vault. Prometheus and
OpenTelemetry run here too, now with tokens and cost.
Demo: Ask Nest, then the model menu.
""")
def s_act4_plugins(s: Slide):
    plugin_table(s, 4, "The AI Gateway's first policies", [
        ("openid-connect", "Nest's models",
         "Only signed-in travelers and partners:\nthe same Keycloak token as the APIs"),
        ("ai-prompt-decorator", "Nest's models",
         "Puts TripNest's instructions in front of\nevery question"),
        ("request-termination", "GET /ai/models",
         "Kong answers with the model menu itself;\nthe app has no list"),
        ("cors", "AI Gateway",
         "Lets the web app call it from the browser\nand read which model answered"),
        ("*model provider", "DeepSeek",
         "Holds the API key, read from the vault"),
        ("*models", "auto, deepseek",
         "The name the app sends decides\nwhich LLM answers"),
    ])


@slide("Act 5 · AI goes wrong", """
Act 5. Success brings trouble. Customers paste passport numbers into the chat, someone tries to jailbreak Nest,
and the CFO has seen the bill.
(click) Four problems, four fixes, all in the gateway. The next slide shows what happens inside one request.
""")
def s_act5(s: Slide):
    act_card(s, 5, "AI goes wrong")
    h = s.slack(120, 420, 780, name="Nadia", role="CISO", initials="N", color=CORAL,
                message="People paste passport numbers into\nthe chat. And someone just tried to\njailbreak Nest.")
    s.slack(120, 420 + h + 30, 780, name="Omar", role="CFO", initials="O", color=CORAL,
            message="Our AI bill tripled. Who is\nusing all those tokens?")
    pairs = [("Jailbreaks", "pattern + meaning guards"), ("PII leaks", "sanitize before the LLM"),
             ("Runaway cost", "a token budget per caller"), ("Repeat questions", "semantic cache")]
    for i, (problem, fix) in enumerate(pairs):
        y = 200 + i * 170
        g_step = 1
        s.box(1000, y, 300, 110, stroke=CORAL, bg=CARD, rounded=20, style="dashed", step=g_step)
        s.text(1150, y + 34, problem, size=32, font=EXCALIFONT, color=CORAL, align="center", step=g_step)
        s.arrow((1310, y + 55), (1372, y + 55), color=MUTED, sw=2, step=g_step)
        s.box(1380, y, 440, 110, stroke=LIME, bg=CARD, rounded=20, step=g_step)
        s.text(1600, y + 40, fix, size=22, font=CASCADIA, color=LIME, align="center", step=g_step)


@slide("Act 5 · In motion", """
Everything reaches the LLM: a traveler's passport number, and a jailbreak attempt. And every token is billed.
(click) Kong in front. The jailbreak is stopped with a 400. The passport number is swapped for a placeholder before
it leaves our network. Repeated questions come straight back from the semantic cache in 50 ms, for free.
(click) And the bill: a Free partner asks for one 2,000-word answer after another. Each caller has its own token
budget, so the partner gets a 429 once theirs is used up, while the traveler keeps chatting.
Demo: jailbreak, PII, token burn as a Free partner, and a cache hit (needs the semantic features on).
""")
def s_act5_motion(s: Slide):
    scene_titles(s, 5, [(0, "Everything reaches the LLM", CORAL), (1, "Jailbreaks stop, PII never leaves", INK),
                        (2, "Over budget? Only you get a 429", INK)])
    actor(s, 110, 320, "traveler", "chatting with Nest")
    actor(s, 110, 560, "jailbreaker", "prompt attack", CORAL, dashed=True)
    actor(s, 110, 720, "Free partner", "2,000-word answers", CORAL, dashed=True)
    target(s, 1440, 290, 340, 570, "DeepSeek", [("bill: tripled", CORAL, 0, 2, 0), ("bill: capped", LIME, 2, None, 0)],
           pulse={"color": CORAL, "from": 0, "until": 2}, size=40)
    gate(s, CORAL, label="AI Gateway")
    passport = ["my passport is X1234567"]
    redacted = {"color": LIME, "labels": ["my passport is <PASSPORT>"]}
    # traveler on Auto → DeepSeek: first as typed, then with the passport number swapped for a placeholder
    track(s, (412, 366), (1430, 440), flows=[
        {"color": INK, "every": 2300, "speed": 360, "size": 7, "labels": passport, "labelColor": CORAL, "until": 1},
        {"color": INK, "every": 2300, "speed": 360, "size": 7, "labels": passport, "labelColor": CORAL, "from": 1,
         "changeAtX": GATE_X + GATE_W, "changeTo": redacted},
    ])
    # the Free partner burns tokens until its own budget stops it
    track(s, (412, 766), (1430, 766), flows=[
        {"color": CORAL, "every": 700, "speed": 420, "size": 6, "until": 2},
        {"color": CORAL, "every": 700, "speed": 420, "size": 6, "from": 2, "blockX": STOP, "badges": ["429"],
         "badgeEvery": 2},
    ])
    # the jailbreak
    track(s, (412, 606), (1430, 560), flows=[
        {"color": CORAL, "every": 2000, "speed": 380, "size": 7, "labels": ["ignore your rules"], "until": 1},
        {"color": CORAL, "every": 2000, "speed": 380, "size": 7, "labels": ["ignore your rules"], "from": 1,
         "blockX": STOP, "badges": ["400"]},
    ])
    # semantic cache: answers come straight back from Kong
    track(s, (GATE_X - 6, 466), (420, 466), step=1, flows=[
        {"color": LIME, "every": 3100, "speed": 520, "size": 6, "labels": ["cache hit · 50 ms · $0"], "from": 1},
    ])


@slide("Act 5 · Plugins", """
What act 5 switches on. (click through the rows)
Prompt guard stops known jailbreak patterns. The sanitizer swaps personal data for placeholders before DeepSeek sees
it, and fails closed. Each caller has its own token budget, sized by the plan. The two semantic ones compare meaning,
not words: they need an embeddings key, so say whether they're on today.
Failover needs a second model in tripnest.yaml; with only DeepSeek it has nowhere to go.
Demo: jailbreak, passport number, token burn as a Free partner.
""")
def s_act5_plugins(s: Slide):
    plugin_table(s, 5, "Five guards for AI calls", [
        ("ai-prompt-guard", "every AI model",
         "Known jailbreak patterns get a 400"),
        ("ai-semantic-prompt-guard", "every AI model",
         "The same intent in other words\n(needs an embeddings key)"),
        ("ai-sanitizer", "every AI model",
         "Passports, cards, emails and phones become\nplaceholders before the LLM sees them"),
        ("ai-rate-limiting-advanced", "every caller",
         "AI tokens a minute by plan: Free 1k,\ntravelers 5k, Premium 20k, then 429"),
        ("ai-semantic-cache", "Nest's models",
         "Reworded repeats answered from Redis for\n5 minutes (needs an embeddings key)"),
        ("*failover", "every AI model",
         "Retries on the next cheapest model, once\na second one is configured"),
    ])


@slide("Anatomy of an AI request", """
What happens to one chat message, in order. (click through each station)
1. Kong checks the Keycloak token. 2. The prompt guard blocks known jailbreak patterns. 3. The semantic guard
blocks the same intent in other words. 4. The sanitizer swaps the passport number for a placeholder before any LLM
sees it. 5. Your own token budget, sized by your plan. 6. The semantic cache answers reworded repeats in about 50 ms for $0.
7. Kong adds the system prompt. 8. The model the caller named: DeepSeek, by name or through Auto.
Demo: jailbreak, PII, token burn as a Free partner, and a cache hit (needs the semantic features on).
""")
def s_anatomy(s: Slide):
    s.heading("Anatomy of an AI request", "Act 5 · under the hood", CORAL)
    s.box(120, 300, 560, 96, stroke=INK, bg=CARD, rounded=22)
    s.text(150, 328, "\"My passport is X1234567, rebook me\"", size=26, font=NUNITO)
    stations = [
        ("Who are you?", "openid-connect", VIOLET),
        ("Jailbreak?", "ai-prompt-guard", CORAL),
        ("Same intent?", "ai-semantic-prompt-guard", CORAL),
        ("PII?", "X1234567 → <PASSPORT>", CORAL),
        ("Over budget?", "ai-rate-limiting-advanced", CORAL),
        ("Seen it before?", "ai-semantic-cache", LIME),
        ("House rules", "ai-prompt-decorator", AMBER),
        ("Which LLM?", "DeepSeek, by name or auto", AMBER),
    ]
    bw, bh, gx = 380, 150, 56
    for i, (q, plugin, c) in enumerate(stations):
        row, col = divmod(i, 4)
        x = 120 + (col if row == 0 else 3 - col) * (bw + gx)  # snake: left→right, then right→left
        y = 470 + row * 260
        st = i + 1
        s.box(x, y, bw, bh, stroke=c, bg=CARD, rounded=24, step=st)
        s.text(x + 28, y + 24, f"{i + 1}", size=30, font=CASCADIA, color=c, step=st)
        s.text(x + 72, y + 20, q, size=38, font=EXCALIFONT, step=st)
        s.text(x + 28, y + 90, plugin, size=22, font=CASCADIA, color=c, step=st)
        if i == 0:
            s.arrow((400, 404), (x + bw / 2, y - 8), color=MUTED, sw=2, step=st)
        elif i == 4:
            prev_x = 120 + 3 * (bw + gx)
            s.arrow((prev_x + bw / 2, 470 + bh + 8), (x + bw / 2, y - 8), color=MUTED, sw=2, step=st)
        elif row == 0:
            s.arrow((x - gx + 6, y + bh / 2), (x - 8, y + bh / 2), color=MUTED, sw=2, step=st)
        else:
            s.arrow((x + bw + gx - 6, y + bh / 2), (x + bw + 8, y + bh / 2), color=MUTED, sw=2, step=st)
    s.text(1800, 330, "every step is a metric", size=28, font=CASCADIA, color=MUTED, align="right", step=8)


@slide("Act 6 · Getting paid", """
Act 6. Our CFO did the maths: Premium partners hammer our APIs and our AI assistant all day, and the API line in our
revenue report says zero. Nobody can say what each partner used.
(click) Kong already sees every call. The Metering & Billing plugin turns each partner API call and every LLM token
into a usage event and sends it to Konnect Metering & Billing, which prices it against the partner's plan.
(click) Demo: make act N=6, run the partner loop and a few AI questions, then open Konnect and watch SkyHigh's meter
and draft invoice move.
""")
def s_act6_billing(s: Slide):
    act_card(s, 6, "Getting paid")
    s.slack(120, 420, 780, name="Omar", role="CFO", initials="O", color=EMERALD,
            message="Premium partners use us all day.\nAPI revenue this quarter: $0.\nWhere are the invoices?")
    steps = [("Kong Gateway", "sees every call", INK), ("usage events", "kong.api_request · kong.llm_request", INK),
             ("Konnect Metering & Billing", "meters · plans · prices", EMERALD), ("invoice", "per partner, per month",
                                                                                    EMERALD)]
    for i, (label, detail, c) in enumerate(steps):
        y = 170 + i * 170
        s.box(1040, y, 520, 100, stroke=c, bg=CARD, rounded=18, step=1, sw=3 if c == EMERALD else 2)
        s.text(1070, y + 18, label, size=30, font=CASCADIA, color=c, step=1)
        s.text(1070, y + 60, detail, size=22, font=NUNITO, color=MUTED, step=1)
        if i < len(steps) - 1:
            s.arrow((1300, y + 106), (1300, y + 162), color=EMERALD, sw=2, step=1)
    s.chips(120, 820, ["metering-and-billing", "consumers", "Konnect M&B", "entitlement-enforcement"], EMERALD,
            step=2, max_x=900)


@slide("Act 6 · In motion", """
Kong is already routing the partners' traffic, but nothing is counted: API revenue is zero.
(click) With the Metering & Billing plugin, every call Kong handles for a partner drops a usage event, tagged with the
partner as the customer, and Konnect counts it against their plan.
(click) LLM calls report their tokens too. At month end it's an invoice: searches, AI tokens and the plan fee.
The numbers here are illustrative; the live ones are in Konnect.
""")
def s_act6_motion(s: Slide):
    scene_titles(s, 6, [(0, "Kong routes it, nobody bills it", CORAL), (1, "Every call becomes a usage event", INK),
                        (2, "Usage becomes an invoice", INK)])
    actor(s, 110, 300, "skyhigh", "Premium partner", VIOLET)
    actor(s, 110, 450, "globetrotter", "Free partner", VIOLET, dashed=True)
    target(s, 1440, 290, 340, 150, "partner APIs", [("flights · hotels · AI", MUTED, 0, None)], size=36)
    gate(s, EMERALD, step=0, h=580)
    track(s, (412, 346), (1430, 350), flows=[{"color": INK, "every": 650, "speed": 440, "size": 6}])
    track(s, (412, 496), (1430, 400), flows=[{"color": INK, "every": 1500, "speed": 440, "size": 6}])
    # nothing counted
    s.text(1610, 540, "API revenue: $0", size=40, font=EXCALIFONT, color=CORAL, align="center", until=1)
    # Konnect Metering & Billing receives usage events from Kong
    target(s, 1440, 490, 340, 140, "Konnect", [("Metering & Billing", EMERALD, 1, None)], step=1, size=36)
    track(s, (GATE_X + GATE_W + 6, 520), (1430, 545), step=1, flows=[
        {"color": EMERALD, "every": 900, "speed": 380, "size": 5, "from": 1, "labelSide": "left",
         "labels": ["skyhigh · api_request", "skyhigh · api_request", "globetrotter · api_request"]}])
    track(s, (GATE_X + GATE_W + 6, 600), (1430, 600), step=2, flows=[
        {"color": EMERALD, "every": 1800, "speed": 360, "size": 7, "from": 2, "labelSide": "left",
         "labels": ["skyhigh · llm · 412 tokens", "skyhigh · llm · 1,208 tokens"]}])
    # the invoice builds itself
    s.box(1060, 680, 720, 250, stroke=EMERALD, bg=CARD, rounded=22, step=2)
    s.text(1090, 696, "Invoice · SkyHigh Travel · November", size=30, font=EXCALIFONT, color=INK, step=2,
           delay=300)
    rows = [("searches", "18,240 × $0.002", "$36.48"), ("AI tokens", "2.1M × $4 / 1M", "$8.40"),
            ("Premium plan", "monthly", "$49.00")]
    for i, (what, qty, amount) in enumerate(rows):
        y = 752 + i * 36
        d = 700 + i * 450
        s.text(1090, y, what, size=22, font=CASCADIA, color=MUTED, step=2, delay=d)
        s.text(1340, y, qty, size=22, font=CASCADIA, color=MUTED, step=2, delay=d)
        s.text(1750, y, amount, size=22, font=CASCADIA, color=INK, align="right", step=2, delay=d)
    s.line((1090, 866), (1750, 866), color=FAINT, sw=1, rough=0, step=2, delay=2100)
    s.text(1090, 876, "Total", size=30, font=EXCALIFONT, color=EMERALD, step=2, delay=2200)
    s.text(1750, 876, "$93.88", size=30, font=EXCALIFONT, color=EMERALD, align="right", step=2, delay=2200)


@slide("Act 6 · Plugins", """
What act 6 adds. (click through the rows)
One plugin, on both gateways. The API gateway reports API calls, the AI Gateway reports LLM tokens, and only for
partner plans. The customer is the token's client ID, which openid-connect has passed on since act 3.
Konnect does the pricing: Premium is 49 dollars a month, 1,000 calls included, then 0.2 cents a call, and 4 dollars per
million AI tokens. Entitlement enforcement could block a partner who's out of credit; it's off today.
Demo: Konnect Metering & Billing: meters, plans, customers, invoices.
""")
def s_act6_plugins(s: Slide):
    plugin_table(s, 6, "One plugin meters both gateways", [
        ("metering-and-billing", "API gateway",
         "Each API call becomes a usage event:\nkong.api_request"),
        ("metering-and-billing", "AI Gateway",
         "LLM tokens become usage events too,\nfor partner plans only"),
        ("openid-connect", "both gateways",
         "Passes on the token's client ID: that's\nthe customer who pays"),
        ("entitlement-enforcement", "off today",
         "Could block a partner whose plan or\ncredit is used up"),
        ("*Konnect Billing", "Konnect",
         "Meters, plans and prices turn usage\ninto invoices"),
    ])


@slide("Act 7 · Agents", """
Act 7, the finale. The CEO noticed customers asking their own AI assistants to book trips.
(click) An agent needs two things: a brain (an LLM) and hands (tools). Both go through Kong's AI Gateway.
The brain calls /ai/v1, with the same guards and token budgets as Nest. The hands call /mcp, with OAuth via
Keycloak; every tool is one of our REST operations, called through the API gateway, so its rules still apply.
""")
def s_act6(s: Slide):
    act_card(s, 7, "Agents")
    s.slack(120, 420, 780, name="Mara", role="CEO", initials="M", color=CYAN,
            message="Customers ask their AI assistants\nto book trips now. Can agents\nbook with us?")
    s.ellipse(1060, 300, 230, 230, stroke=CYAN, bg=CARD, step=1)
    s.text(1175, 380, "agent", size=44, font=EXCALIFONT, color=CYAN, align="center", step=1)
    for i, (part, route, why) in enumerate([("brain", "/ai/v1", "LLM calls · guards · budgets"),
                                            ("hands", "/mcp", "tool calls · OAuth · ACL")]):
        y = 250 + i * 210
        s.arrow((1300, 415), (1400, y + 60), color=CYAN, sw=3, step=1)
        s.box(1410, y, 410, 130, stroke=CYAN, bg=CARD, rounded=22, step=1)
        s.text(1440, y + 20, part, size=40, font=EXCALIFONT, step=1)
        s.text(1796, y + 30, route, size=28, font=CASCADIA, color=CYAN, align="right", step=1)
        s.text(1440, y + 84, why, size=21, font=CASCADIA, color=MUTED, step=1)
    s.text(1430, 760, "Both through the AI Gateway.", size=48, font=EXCALIFONT, align="center", step=1)
    s.chips(120, 860, ["MCP server", "MCP OAuth", "AI Gateway model", "key-auth"], CYAN, step=2,
            max_x=900)


@slide("Act 7 · In motion", """
Agents arrive. Today they'd call our APIs directly with whatever key they found, and a free agent can flood bookings.
Their LLM calls carry provider keys from the agent's config.
(click) With Kong's AI Gateway, the agent's hands, its tool calls, go through /mcp with a Keycloak token, and only
Premium may use the tools; each call reaches the API through the API gateway. Its brain, its LLM calls, go through
/ai/v1 with the same guards and token budgets as Nest.
The free agent gets 403.
Demo: connect the MCP client, list tools as Free (none), then as Premium book a real trip.
""")
def s_act6_motion(s: Slide):
    scene_titles(s, 7, [(0, "Agents call our APIs with no rules", CORAL),
                        (1, "Brain and hands, both via the AI Gateway", INK)])
    actor(s, 110, 330, "agent", "Premium", CYAN)
    actor(s, 110, 640, "agent", "Free", CYAN, dashed=True)
    target(s, 1440, 290, 340, 160, "LLM", [("DeepSeek", MUTED, 0, None)], size=36)
    target(s, 1440, 500, 340, 150, "flights-svc", [], size=36)
    target(s, 1440, 690, 340, 150, "bookings-svc", [], pulse={"color": CORAL, "from": 0, "until": 1}, size=36)
    gate(s, CYAN, label="AI Gateway")
    s.text(GATE_X + GATE_W / 2, 936, "/mcp · /ai/v1", size=22, font=CASCADIA, color=CYAN, align="center", step=1)
    # before
    track(s, (412, 376), (1430, 360), until=1, flows=[
        {"color": CORAL, "every": 2400, "speed": 360, "size": 6, "labels": ["sk-… from agent config"], "until": 1}])
    track(s, (412, 386), (1430, 760), until=1, flows=[
        {"color": INK, "every": 2000, "speed": 380, "size": 6, "labels": ["POST /api/bookings"], "until": 1}])
    track(s, (412, 686), (1430, 780), until=1, flows=[
        {"color": CORAL, "every": 150, "speed": 600, "size": 5, "until": 1}])
    # after: brain and hands through Kong
    track(s, (412, 356), (GATE_X + GATE_W / 2, 350), (1430, 360), step=1, flows=[
        {"color": AMBER, "every": 2100, "speed": 400, "size": 7, "labels": ["brain: LLM call"], "from": 1}])
    track(s, (412, 386), (GATE_X + GATE_W / 2, 520), (1430, 575), step=1, flows=[
        {"color": CYAN, "every": 2300, "speed": 400, "size": 7, "labels": ["search_flights"], "from": 1}])
    track(s, (412, 396), (GATE_X + GATE_W / 2, 640), (1430, 760), step=1, flows=[
        {"color": CYAN, "every": 2600, "speed": 400, "size": 7, "labels": ["create_booking"], "from": 1}])
    track(s, (412, 686), (1430, 790), step=1, flows=[
        {"color": CYAN, "every": 1400, "speed": 420, "size": 6, "labels": ["create_booking"], "from": 1,
         "blockX": STOP, "badges": ["403"]}])


@slide("Act 7 · Plugins", """
What act 7 adds. (click through the rows)
An agent has a brain and hands. The brain, its LLM calls, uses an API key and passes act 5's guards, without the
semantic cache: in a tool loop a cached answer would be wrong. The hands, its tool calls, use MCP with a Keycloak
token. Only Premium sees the tools, and each call goes back through the API gateway, so act 3's rules and act 6's
billing still apply.
Demo: the Free agent sees no tools, the Premium agent books a trip.
""")
def s_act7_plugins(s: Slide):
    plugin_table(s, 7, "Agents meet the same rules", [
        ("key-auth", "/ai/v1  brain",
         "The agent app's API key for its LLM calls"),
        ("act 5's guards", "/ai/v1  brain",
         "Prompt guards, PII removal and the Premium\ntoken budget, as in Nest"),
        ("metering-and-billing", "/ai/v1  brain",
         "The agent's LLM tokens, billed to\ntripnest-agent"),
        ("openid-connect", "/mcp  hands",
         "A Keycloak token for every tool call"),
        ("*MCP server", "/mcp  hands",
         "9 tools, each one API operation, called\nthrough the API gateway"),
        ("*tool access + limit", "/mcp  hands",
         "Premium plan only, 60 tool calls a minute"),
    ])


@slide("Tools from operations", """
How the hands work. Every MCP tool on the AI Gateway is one OpenAPI operation (method and path from the same spec
openapi2kong uses), and the AI Gateway calls it through the API gateway with the agent's token. So a tool call runs
through exactly the same plugins as an API call: token check, plan ACL, rate limits, request validation.
Demo: connect the MCP client as a Free partner, it gets no tools. As Premium, it searches flights and books a real
trip, which shows up in bookings_db and in Grafana.
""")
def s_mcp(s: Slide):
    s.heading("One operation, one tool", "Act 7 · under the hood", CYAN)
    s.box(120, 380, 300, 150, stroke=CYAN, bg=CARD, rounded=26)
    s.text(270, 410, "MCP client", size=40, font=EXCALIFONT, color=CYAN, align="center")
    s.text(270, 470, "Premium token", size=24, font=CASCADIA, color=MUTED, align="center")
    s.arrow((432, 455), (552, 455), color=CYAN, sw=3)
    s.box(560, 300, 340, 310, stroke=INK, bg=CARD, rounded=30, sw=3)
    s.text(730, 326, "AI Gateway /mcp", size=42, font=EXCALIFONT, align="center")
    for k, label in enumerate(["OAuth · Keycloak", "ACL · premium", "rate limit"]):
        s.text(730, 410 + k * 56, label, size=24, font=CASCADIA, color=[VIOLET, VIOLET, LIME][k], align="center")
    tools = [("search_flights", "GET /api/flights"), ("get_flight", "GET /api/flights/{id}"),
             ("search_airports", "GET /api/airports"), ("search_hotels", "GET /api/hotels"),
             ("get_hotel", "GET /api/hotels/{id}"), ("create_booking", "POST /api/bookings"),
             ("list_bookings", "GET /api/bookings"), ("get_booking", "GET /api/bookings/{ref}"),
             ("cancel_booking", "POST /api/bookings/{ref}/cancel")]
    for i, (tool, op) in enumerate(tools):
        y = 290 + i * 62
        st = 1
        s.text(1040, y, tool, size=26, font=CASCADIA, color=CYAN, step=st)
        s.text(1380, y, op, size=24, font=CASCADIA, color=MUTED, step=st)
    s.line((1000, 300), (1000, 822), color=FAINT, sw=2, step=1)  # bracket around the tool list
    s.arrow((912, 455), (990, 455), color=MUTED, sw=2, step=1)
    s.text(960, 900, "Same plugins as any API call: no new backdoor for agents.", size=40, font=EXCALIFONT,
           align="center", step=2)


@slide("Who does what", """
Recap. On the left, what lives in our services: business logic only.
(click) On the right, everything Kong took over today, one color per act, and none of it needed a code change.
""")
def s_recap(s: Slide):
    s.heading("Who does what", "Recap")
    s.text(120, 300, "In the services", size=44, font=EXCALIFONT, color=MUTED)
    for i, item in enumerate(["flight search", "hotel inventory", "booking saga", "payments",
                              "passport encryption"]):
        s.text(120, 380 + i * 64, item, size=32, font=NUNITO, color=INK)
    s.line((760, 300), (760, 900), color=FAINT, sw=2, style="dashed")
    s.text(840, 300, "In Kong", size=44, font=EXCALIFONT, color=INK, step=1)
    items = [("routes from OpenAPI, as code", SKY), ("rate limits · cache · canary", LIME),
             ("health checks · failover", LIME), ("identity · plans · validation", VIOLET),
             ("LLM keys · providers · prompts", AMBER), ("prompt guards · PII · budgets", CORAL),
             ("usage metering · billing", EMERALD), ("MCP tools for agents", CYAN)]
    for i, (item, c) in enumerate(items):
        y = 380 + i * 64
        s.ellipse(840, y + 10, 20, 20, stroke=c, bg=c, rough=0, step=1)
        s.text(884, y, item, size=32, font=NUNITO, color=INK, step=1)
    s.text(1800, 910, "0 lines of gateway code in the services", size=30, font=CASCADIA, color=LIME,
           align="right", step=1)


@slide("Thank you", """
Thank you. Everything you saw is in the repo: the services, the Terraform, the openapi2kong pipeline and these
slides. Questions?
""")
def s_thanks(s: Slide):
    s.text(112, 330, "Thank you", size=180, font=EXCALIFONT)
    s.text(120, 580, "Questions?", size=56, font=NUNITO, color=INK, opacity=85)
    s.text(120, 700, "Kong Konnect · Keycloak · Terraform · decK · FastAPI", size=28, font=CASCADIA,
           color=MUTED)
    flight_path(s, 520, landing=True)


# ---------------------------------------------------------------------------------------

def build() -> dict:
    elements: list[dict] = []
    total = len(SLIDES)
    for i, (name, notes, draw) in enumerate(SLIDES):
        ox = (i % COLUMNS) * (W + GAP)
        oy = (i // COLUMNS) * (H + GAP)
        s = Slide(number=i + 1, name=name, notes=notes, ox=ox, oy=oy)
        s.box(0, 0, W, H, stroke=BG, bg=BG, rounded=None, rough=0, sw=1)  # slide background
        draw(s)
        act = next((a + 1 for a, n in enumerate(ACT_NAMES) if name.startswith(f"Act {a + 1}")), None)
        if name in ("Anatomy of an AI request",):
            act = 5
        if name in ("Tools from operations",):
            act = 7
        s.footer(total, act)
        elements.append(s.frame())
        elements.extend(s.elements)
    return {
        "type": "excalidraw",
        "version": 2,
        "source": "tripnest-slides/build.py",
        "elements": elements,
        "appState": {"viewBackgroundColor": "#1b1e26", "gridSize": 20, "theme": "light"},
        "files": {},
    }


def main() -> None:
    force = "--force" in sys.argv
    if OUT.exists() and STAMP.exists() and not force:
        if hashlib.sha256(OUT.read_bytes()).hexdigest() != STAMP.read_text().strip():
            sys.exit("slides.excalidraw was edited since the last build (in Excalidraw?). "
                     "Re-run with --force to overwrite those edits.")
    data = json.dumps(build(), indent=1, ensure_ascii=False)
    OUT.write_text(data + "\n")
    STAMP.write_text(hashlib.sha256(OUT.read_bytes()).hexdigest() + "\n")
    frames = sum(1 for e in json.loads(data)["elements"] if e["type"] == "frame")
    print(f"wrote {OUT.relative_to(HERE.parent)}: {frames} slides")


if __name__ == "__main__":
    main()

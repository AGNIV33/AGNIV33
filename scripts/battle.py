"""Draws profile/battle.svg: a space battle built from the last 12 months of the contribution graph.
Every empty day is an enemy fighter in formation. Every day with contributions is a shield block
that holds. A starfighter sweeps along the bottom and blasts every enemy, column by column, while
the fleet fires back at its shield. Then the fleet warps back in and the battle loops.
Real data from the GitHub GraphQL API. Standard library only. Original ship designs.

Usage: GITHUB_TOKEN=... python3 scripts/battle.py <github-user> <output.svg> [--accent "#f0a04b"] [--cells "#39d353"]
"""
import math
import os
import random
import sys

from city import fetch, level

P, S = 15, 12            # cell pitch, cell size
GX, GY = 34, 62          # grid origin inside the panel
COL_TIME = 0.34          # seconds the fighter spends per week column
BOLT_TIME = 0.22         # seconds a laser bolt takes to reach its target
RESPAWN = 3.0            # seconds of the warp-in at the end of each loop
ACCENT = "#f0a04b"       # set with --accent: hero lasers, labels
ENEMY = "#ff3b5c"        # enemy glow and return fire
MONO = 'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"'


def palette(color):
    """Four shield levels, mixed from the colour into the space colour."""
    a = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    base = (10, 14, 40)
    return ["#ffffff"] + ["#" + "".join(f"{round(b + (x - b) * t):02x}" for x, b in zip(a, base)) for t in (.3, .5, .72)] + [color]


CELLS = palette("#39d353")


def kt(*ts):
    """Clamp and force strictly increasing keyTimes inside [0, 1]."""
    out, last = [], -1.0
    for t in ts:
        t = min(max(t, 0.0), 1.0)
        if t <= last:
            t = last + 0.0001
        out.append(min(t, 1.0))
        last = out[-1]
    out[0], out[-1] = 0.0, 1.0
    return ";".join(f"{t:.4f}" for t in out)


def hero_shape(A):
    """Original starfighter, nose at (0,-18), pointing up."""
    return (
        f'<g><polygon points="-6,11 -3,11 -4.5,{22}" fill="{A}"><animate attributeName="points" values="-6,11 -3,11 -4.5,20;-6,11 -3,11 -4.5,27;-6,11 -3,11 -4.5,20" dur=".18s" repeatCount="indefinite"/></polygon>'
        f'<polygon points="3,11 6,11 4.5,22" fill="{A}"><animate attributeName="points" values="3,11 6,11 4.5,22;3,11 6,11 4.5,28;3,11 6,11 4.5,22" dur=".21s" repeatCount="indefinite"/></polygon>'
        '<polygon points="-5,11 -4,11 -4.5,17" fill="#fff"/><polygon points="4,11 5,11 4.5,17" fill="#fff"/></g>'
        '<polygon points="-5,-2 -19,9 -20,14 -6,9" fill="url(#wing)"/><polygon points="5,-2 19,9 20,14 6,9" fill="url(#wing)"/>'
        f'<line x1="-18" y1="10" x2="-18" y2="2" stroke="#cfd6ff" stroke-width="1.6"/><line x1="18" y1="10" x2="18" y2="2" stroke="#cfd6ff" stroke-width="1.6"/>'
        f'<polygon points="-9,6 -16,11.5 -15,12.5 -8,8" fill="{A}"/><polygon points="9,6 16,11.5 15,12.5 8,8" fill="{A}"/>'
        '<polygon points="0,-18 5,-6 6,8 3,12 -3,12 -6,8 -5,-6" fill="url(#hull)" stroke="#ffffff" stroke-opacity=".5" stroke-width=".6"/>'
        '<ellipse cx="0" cy="-5" rx="2.2" ry="4.5" fill="url(#glass)"/>'
    )


def enemy_shape():
    """Original enemy fighter, pointing down: swept arrow wings, red core."""
    return (
        f'<path d="M0 5 L6 -3 L2.4 -1.4 L0 -5 L-2.4 -1.4 L-6 -3 Z" fill="url(#ewing)" stroke="{ENEMY}" stroke-width=".9"/>'
        f'<circle r="1.7" fill="{ENEMY}"><animate attributeName="opacity" values="1;.4;1" dur="1.3s" repeatCount="indefinite"/></circle>'
    )


def render(weeks, total, A):
    rnd = random.Random(7)  # fixed seed: the stars stay put from day to day
    n = len(weeks)
    W = GX * 2 + n * P - (P - S)
    grid_bottom = GY + 7 * P - (P - S)
    SY = grid_bottom + 78                  # fighter's y
    H = SY + 36 + 40
    days = {}
    for c, wk in enumerate(weeks):
        for d in wk["contributionDays"]:
            days[(c, d["weekday"])] = d["contributionCount"]
    empty = sorted(k for k, v in days.items() if v == 0)
    active = len(days) - len(empty)

    # perspective: the grid is a battlefield floor tilting away; the far rows (top) are smaller
    Wc, FAR = W / 2, 1.0  # 1.0 = flat 2D board; below 1 tilts it back in perspective
    sc = [FAR + (1 - FAR) * r / 6 for r in range(7)]
    rows_y, y = [], GY + S / 2 * sc[0]
    for r in range(7):
        rows_y.append(y)
        if r < 6:
            y += P * (sc[r] + sc[r + 1]) / 2

    def cx(c, r=6):
        return Wc + (GX + c * P + S / 2 - Wc) * sc[r]

    def cy(r):
        return rows_y[r]

    x0, x1 = cx(0), cx(n - 1)
    sweep = COL_TIME * n
    T = 1.2 + sweep + 0.8 + RESPAWN
    start = 1.2 / T                         # fighter flies in first
    end = (1.2 + sweep) / T
    respawn_at = (T - RESPAWN + .6) / T

    def ship_x(t):  # t in seconds from loop start
        if t <= 1.2:
            return x0
        if t >= 1.2 + sweep:
            return x1
        return x0 + (t - 1.2) / sweep * (x1 - x0)

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Space battle: a starfighter blasts every empty day of the contribution graph while the days with contributions hold as shields.">',
         '<defs><radialGradient id="space" cx="30%" cy="20%" r="100%"><stop offset="0" stop-color="#16123a"/><stop offset=".55" stop-color="#070a1f"/><stop offset="1" stop-color="#020309"/></radialGradient>'
         '<radialGradient id="planet" cx="35%" cy="30%" r="75%"><stop offset="0" stop-color="#5a4bb8"/><stop offset=".6" stop-color="#241a5c"/><stop offset="1" stop-color="#0a0820"/></radialGradient>'
         '<linearGradient id="hull" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#9aa3c7"/></linearGradient>'
         '<linearGradient id="wing" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d9def5"/><stop offset="1" stop-color="#5b6390"/></linearGradient>'
         '<linearGradient id="glass" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#bff4ff"/><stop offset="1" stop-color="#1b6b8a"/></linearGradient>'
         f'<linearGradient id="hb" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{A}" stop-opacity="0"/><stop offset=".5" stop-color="{A}"/><stop offset="1" stop-color="#ffffff"/></linearGradient>'
         f'<linearGradient id="eb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{ENEMY}" stop-opacity="0"/><stop offset=".5" stop-color="{ENEMY}"/><stop offset="1" stop-color="#ffd0d8"/></linearGradient>'
         '<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="22"/></filter>'
         '<filter id="glow" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="1.6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
         '<linearGradient id="floor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3b4fb8" stop-opacity=".10"/><stop offset="1" stop-color="#1a2160" stop-opacity=".42"/></linearGradient>'
         '<linearGradient id="gloss" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".32"/><stop offset=".45" stop-color="#fff" stop-opacity=".05"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient>'
         '<linearGradient id="ewing" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5a1830"/><stop offset="1" stop-color="#16050d"/></linearGradient>'
         f'<radialGradient id="engine"><stop offset="0" stop-color="{A}" stop-opacity=".55"/><stop offset="1" stop-color="{A}" stop-opacity="0"/></radialGradient>'
         f'<clipPath id="panel"><rect width="{W}" height="{H}" rx="18"/></clipPath></defs>',
         f'<g clip-path="url(#panel)"><rect width="{W}" height="{H}" fill="url(#space)"/>']

    # nebulae and a ringed planet far away
    o.append('<defs><radialGradient id="neb1"><stop offset="0" stop-color="#6a2c8f" stop-opacity=".42"/><stop offset="1" stop-color="#6a2c8f" stop-opacity="0"/></radialGradient>'
             '<radialGradient id="neb2"><stop offset="0" stop-color="#1a6a8f" stop-opacity=".34"/><stop offset="1" stop-color="#1a6a8f" stop-opacity="0"/></radialGradient></defs>'
             f'<ellipse cx="{W * .18:.0f}" cy="{H * .75:.0f}" rx="230" ry="110" fill="url(#neb1)"/>'
             f'<ellipse cx="{W * .62:.0f}" cy="{H * .3:.0f}" rx="250" ry="100" fill="url(#neb2)"/>')
    px, py = W - 24, SY - 14
    o.append(f'<g opacity=".85"><circle cx="{px}" cy="{py}" r="58" fill="url(#planet)"/>'
             f'<ellipse cx="{px}" cy="{py}" rx="96" ry="14" fill="none" stroke="#a99cff" stroke-opacity=".35" stroke-width="5" transform="rotate(-14 {px} {py})"/></g>')

    # twinkling stars, and streaks rushing past (the fighter is flying forward)
    for _ in range(55):
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, H), rnd.choice((.5, .7, .9, 1.2))
        d = rnd.uniform(1.5, 4.5)
        o.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="#ffffff" opacity=".7">'
                 f'<animate attributeName="opacity" values=".8;.2;.8" dur="{d:.1f}s" begin="{rnd.uniform(0, 3):.1f}s" repeatCount="indefinite"/></circle>')
    for i in range(10):
        x, d = rnd.uniform(10, W - 10), rnd.uniform(1.2, 2.6)
        o.append(f'<line x1="{x:.0f}" y1="-30" x2="{x:.0f}" y2="-12" stroke="#cfe3ff" stroke-opacity=".45" stroke-width="1">'
                 f'<animateTransform attributeName="transform" type="translate" values="0 0;0 {H + 60}" dur="{d:.1f}s" begin="{i * .37:.2f}s" repeatCount="indefinite"/></line>')

    # the floor plane under the grid, receding to the far edge, with a soft horizon glow
    pad = 10
    bl, br = cx(0) - S / 2 - pad, cx(n - 1) + S / 2 + pad
    tl, tr = cx(0, 0) - S / 2 * sc[0] - pad * sc[0], cx(n - 1, 0) + S / 2 * sc[0] + pad * sc[0]
    top, bot = cy(0) - S / 2 * sc[0] - pad * .8, cy(6) + S / 2 + pad
    o.append(f'<polygon points="{tl:.1f},{top:.1f} {tr:.1f},{top:.1f} {br:.1f},{bot:.1f} {bl:.1f},{bot:.1f}" fill="url(#floor)" stroke="#8fa0ff" stroke-opacity=".18"/>'
             f'<line x1="{tl:.1f}" y1="{top:.1f}" x2="{tr:.1f}" y2="{top:.1f}" stroke="#9fb4ff" stroke-opacity=".45" stroke-width="1.2"/>')

    def block(c, r, top_fill, side_fill, depth, extra="", inner=""):
        s = sc[r]
        w = S * s
        x, y = cx(c, r) - w / 2, cy(r) - w / 2
        d = depth * s
        return (f'<rect x="{x:.1f}" y="{y + d:.1f}" width="{w:.1f}" height="{w:.1f}" rx="{2.5 * s:.1f}" fill="{side_fill}"/>'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{w:.1f}" rx="{2.5 * s:.1f}" fill="{top_fill}"{extra}>{inner}</rect>'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{w:.1f}" rx="{2.5 * s:.1f}" fill="url(#gloss)"/>')

    # empty grid boxes: a raised 3D tile under every enemy; they stay after the enemy is destroyed
    # (one patterned rect instead of ~1,000 shapes: GitHub shows the panel as an image, and the browser
    #  redraws the whole image every frame, so fewer shapes = smoother animation)
    o.append(f'<defs><pattern id="tile" x="{GX}" y="{GY}" width="{P}" height="{P}" patternUnits="userSpaceOnUse">'
             f'<rect y="2.4" width="{S}" height="{S}" rx="2.5" fill="#05071a"/>'
             f'<rect width="{S}" height="{S}" rx="2.5" fill="#1b2350" stroke="#ffffff" stroke-opacity=".12" stroke-width=".6"/>'
             f'<rect width="{S}" height="{S}" rx="2.5" fill="url(#gloss)"/></pattern></defs>')
    full = [c for c in range(n) if len(weeks[c]["contributionDays"]) == 7]
    c0, c1 = (min(full), max(full)) if full else (0, -1)
    if c1 >= c0:
        o.append(f'<rect x="{GX + c0 * P}" y="{GY}" width="{(c1 - c0 + 1) * P - (P - S)}" height="{7 * P - (P - S) + 3}" fill="url(#tile)"/>')
    for c, r in empty:
        if not c0 <= c <= c1:
            o.append(block(c, r, "#1b2350", "#05071a", 2.4, ' stroke="#ffffff" stroke-opacity=".12" stroke-width=".6"'))

    def darker(hexc, t=.45):
        a = [int(hexc[i:i + 2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{round(x * (1 - t)):02x}" for x in a)

    # shields: the days with contributions, taller glowing blocks
    for (c, r), cnt in days.items():
        if cnt:
            col = CELLS[level(cnt)]
            anim = f'<animate attributeName="stroke-opacity" values=".15;.8;.15" dur="2.2s" begin="{(c % 9) * .2:.1f}s" repeatCount="indefinite"/>'
            w = S * sc[r] + 6
            halo = f'<rect x="{cx(c, r) - w / 2:.1f}" y="{cy(r) - w / 2:.1f}" width="{w:.1f}" height="{w + 3:.1f}" rx="5" fill="{col}" opacity=".22"/>'
            o.append(halo + block(c, r, col, darker(col), 3.6, ' stroke="#d6ffe0" stroke-opacity=".5" stroke-width=".8"', anim))

    # enemies, hero bolts and explosions
    by_col = {}
    for c, r in empty:
        by_col.setdefault(c, []).append(r)
    kills = {}
    for c, rows in by_col.items():
        t_col = 1.2 + c * COL_TIME
        for j, r in enumerate(sorted(rows, reverse=True)):  # nearest first
            fire = t_col + j * (COL_TIME / max(len(rows), 1)) * .9
            hit = fire + BOLT_TIME * (SY - 18 - cy(r)) / (SY - GY) + .02
            kills[(c, r)] = (fire / T, hit / T)
    o.append('<defs><g id="en"><ellipse cy="5.5" rx="5" ry="1.5" fill="#000" opacity=".55"/><g><animateTransform attributeName="transform" type="translate" values="0 0;0 -1.3;0 0" dur="1.6s" '
             'repeatCount="indefinite" calcMode="spline" keySplines=".42 0 .58 1;.42 0 .58 1"/>' + enemy_shape() + '</g></g>'
             '<radialGradient id="boom"><stop offset="0" stop-color="#ffffff"/><stop offset=".3" stop-color="#ffe29a"/>'
             f'<stop offset=".62" stop-color="{A}" stop-opacity=".75"/><stop offset=".82" stop-color="{A}" stop-opacity=".25"/>'
             f'<stop offset=".92" stop-color="{A}" stop-opacity=".9"/><stop offset="1" stop-color="{A}" stop-opacity="0"/></radialGradient>'
             '<g id="bolt"><rect x="-3" y="-1" width="6" height="15" rx="3" fill="url(#hb)" opacity=".35"/><rect x="-1.1" y="0" width="2.2" height="12" rx="1.1" fill="url(#hb)"/></g></defs>')
    # Few timed animations = smooth. The whole fleet sits in one group, and a single clip removes it
    # column by column as the fighter passes (one animation instead of one per enemy).
    col_done = {}
    for (c, r), (kf, kh) in kills.items():
        col_done[c] = max(col_done.get(c, 0), kh)
    steps = sorted(col_done.items())
    left = GX - 12
    edges = [left] + [GX + c * P + S + 1 for c, _ in steps] + [left, left]
    times = [0] + [t for _, t in steps] + [respawn_at, 1]
    o.append(f'<defs><clipPath id="alive"><rect x="{left}" y="0" width="{W + 40}" height="{H}">'
             f'<animate attributeName="x" values="{";".join(f"{e:.1f}" for e in edges)}" keyTimes="{kt(*times)}" '
             f'dur="{T:.2f}s" repeatCount="indefinite" calcMode="discrete"/></rect></clipPath></defs>')
    o.append('<g clip-path="url(#alive)">' + "".join(
        f'<use href="#en" transform="translate({cx(c, r):.1f} {cy(r):.1f}) scale({sc[r]:.3f})"/>' for (c, r) in kills) + '</g>')
    # the action (fighter, lasers, explosions) shakes very slightly, like a hull under fire;
    # the board, the fleet and the stars stay still, so the frame stays cheap to draw
    o.append('<g><animateTransform attributeName="transform" type="translate" '
             'values="0 0;.45 -.3;-.35 .3;.3 .4;-.45 -.2;.2 -.4;-.3 .3;0 0" dur=".9s" repeatCount="indefinite" calcMode="spline" keySplines=".42 0 .58 1;.42 0 .58 1;.42 0 .58 1;.42 0 .58 1;.42 0 .58 1;.42 0 .58 1;.42 0 .58 1"/>')

    for (c, r), (kf, kh) in kills.items():
        x, y = cx(c, r), cy(r)
        boom_end = kh + .5 / T
        # explosion: one circle, a gradient gives it a hot core, fireball and shockwave rim
        o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="0" fill="url(#boom)" opacity="0">'
                 f'<animate attributeName="r" values="0;0;9;13;13" keyTimes="{kt(0, kh, kh + .12 / T, boom_end, 1)}" dur="{T:.2f}s" repeatCount="indefinite" calcMode="spline" keySplines="0 0 1 1;.2 .8 .4 1;.2 .6 .4 1;0 0 1 1"/>'
                 f'<animate attributeName="opacity" values="0;0;1;0;0" keyTimes="{kt(0, kh, kh + .04 / T, boom_end, 1)}" dur="{T:.2f}s" repeatCount="indefinite"/></circle>')

    # return fire from the fleet: some enemies shoot at the fighter before they go down
    hits = []
    shooters = [e for i, e in enumerate(empty) if i % 23 == 5]
    for c, r in shooters:
        kf, kh = kills[(c, r)]
        t_fire = max(kf * T - 1.6, .4)
        t_hit = t_fire + .45
        sx, tx = cx(c, r), ship_x(t_hit)
        f0, f1 = t_fire / T, t_hit / T
        o.append(f'<g opacity="0"><line x1="0" y1="0" x2="{(tx - sx) * .06:.1f}" y2="9" stroke="url(#eb)" stroke-width="5" stroke-linecap="round" opacity=".3"/><line x1="0" y1="0" x2="{(tx - sx) * .06:.1f}" y2="9" stroke="url(#eb)" stroke-width="2" stroke-linecap="round"/>'
                 f'<animate attributeName="opacity" values="0;0;1;1;0;0" keyTimes="{kt(0, f0, f0 + .0005, f1, f1 + .0005, 1)}" dur="{T:.2f}s" repeatCount="indefinite"/>'
                 f'<animateTransform attributeName="transform" type="translate" values="{sx:.1f} {cy(r):.1f};{sx:.1f} {cy(r):.1f};{tx:.1f} {SY - 26};{tx:.1f} {SY - 26}" keyTimes="{kt(0, f0, f1, 1)}" dur="{T:.2f}s" repeatCount="indefinite"/></g>')
        hits.append(f1)

    # the fighter: flies in from below, sweeps, flies out, the fleet warps back in
    xs = f"{x0:.1f} {H + 40};{x0:.1f} {SY};{x1:.1f} {SY};{x1:.1f} {H + 40};{x0:.1f} {H + 40}"
    sh = ""
    if hits:  # shield ripples where enemy fire lands
        vals, keys = ["0"], [0.0]
        for h in sorted(hits):
            vals += ["0", ".85", "0"]
            keys += [h - .0005, h, h + .35 / T]
        vals.append("0")
        keys.append(1.0)
        sh = (f'<circle r="25" fill="none" stroke="#8fd8ff" stroke-width="1.8" opacity="0">'
              f'<animate attributeName="opacity" values="{";".join(vals)}" keyTimes="{kt(*keys)}" dur="{T:.2f}s" repeatCount="indefinite"/></circle>'
              f'<circle r="25" fill="#8fd8ff" opacity="0"><animate attributeName="opacity" values="{";".join(v if v == "0" else ".12" for v in vals)}" keyTimes="{kt(*keys)}" dur="{T:.2f}s" repeatCount="indefinite"/></circle>')
    o.append(f'<g><animateTransform attributeName="transform" type="translate" values="{xs}" keyTimes="{kt(0, start, end, end + .8 / T, 1)}" dur="{T:.2f}s" repeatCount="indefinite" calcMode="spline" keySplines=".2 .7 .4 1;0 0 1 1;.6 0 .8 .3;0 0 1 1"/>'
             f'<g><animateTransform attributeName="transform" type="translate" values="0 0;0 -3;0 0" dur="1.6s" repeatCount="indefinite" calcMode="spline" keySplines=".42 0 .58 1;.42 0 .58 1"/><ellipse cy="20" rx="16" ry="9" fill="url(#engine)"/><g opacity="0"><animate attributeName="opacity" values="0;0;1;1;0;0" keyTimes="{kt(0, start, start + .002, end, end + .002, 1)}" dur="{T:.2f}s" repeatCount="indefinite"/>{"".join(f'<use href="#bolt"><animateTransform attributeName="transform" type="translate" values="0 -22;0 {GY - SY:.0f}" dur=".24s" begin="{b * .08:.2f}s" repeatCount="indefinite"/><animate attributeName="opacity" values="1;1;0" keyTimes="0;.85;1" dur=".24s" begin="{b * .08:.2f}s" repeatCount="indefinite"/></use>' for b in range(3))}</g>{sh}<g><animateTransform attributeName="transform" type="rotate" values="-3;3;-3" dur="2.6s" repeatCount="indefinite" calcMode="spline" keySplines=".42 0 .58 1;.42 0 .58 1"/>{hero_shape(A)}</g></g></g>')
    o.append('</g>')  # end of the shaking battle layer

    # warp-in flash for the respawning fleet
    o.append(f'<rect x="{GX - 8}" y="{GY - 8}" width="{W - 2 * GX + 16}" height="{grid_bottom - GY + 16}" rx="8" fill="#ffffff" opacity="0">'
             f'<animate attributeName="opacity" values="0;0;.12;0;0" keyTimes="{kt(0, respawn_at - .005, respawn_at + .01, respawn_at + .06, 1)}" dur="{T:.2f}s" repeatCount="indefinite"/></rect>')

    o.append(f'<text x="{GX}" y="36" {MONO} font-size="14" font-weight="600" fill="{A}">~/space-battle</text>')
    o.append(f'<text x="{W - GX}" y="36" {MONO} font-size="12" fill="#8f9bc4" text-anchor="end">every empty day gets blasted. the commits hold the shield.</text>')
    o.append(f'<text x="{GX}" y="{H - 18}" {MONO} font-size="12" fill="#8f9bc4">{active} shields held · {total:,} contributions · {len(empty)} enemies destroyed</text>')
    o.append(f'<text x="{W - GX}" y="{H - 18}" {MONO} font-size="12" fill="#5d6890" text-anchor="end">fleet respawns daily</text>')
    o.append(f'</g><rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="18" fill="none" stroke="#ffffff" stroke-opacity=".12" stroke-width="1.5"/></svg>')
    return "".join(o)


if __name__ == "__main__":
    args = sys.argv[1:]
    for flag in ("--accent", "--cells"):
        if flag in args:
            i = args.index(flag)
            if flag == "--accent":
                ACCENT = args[i + 1]
            else:
                CELLS[:] = palette(args[i + 1])
            del args[i:i + 2]
    login, out = args[0], args[1]
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN")
    data = fetch(login, token)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(render(data["weeks"], data["total"], ACCENT))
    print(f"wrote {out}")

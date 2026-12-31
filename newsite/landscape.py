"""Quellen-Landschaft: sieben Zahlen formen ein zusammenhängendes Gelände.

    landscape({"europe_central_asia": 28, ...}, NAMES, "wide")  ->  '<svg ...>'

Alle Regionen liegen auf demselben Festland. Je Quelle steigt der Boden um eine Stufe,
ohne Quelle bricht er weg. Nur Standardbibliothek, gleiche Zahlen ergeben immer dasselbe Bild.
"""
import math
from html import escape
from zlib import crc32

GAP = "#ca8a04"
TILT = .5       # Blick schräg von oben: Tiefe wird auf die Hälfte gestaucht
BASE = 3        # Stufen des Sockels, auf dem alles steht
FOOT = 1.15     # Form der Berge: kleiner heißt, der Fuß läuft weiter aus

# h Höhe je Quelle, b Breite eines Bergs bei 28 Quellen, shore Abstand Region bis Küste, fill wie weit die Buchten
# gefüllt sind, back Land hinter der letzten Region für die Beschriftung, flare dessen Breite, hole Halbmesser einer Lücke,
# step Breite und low Höhe einer Sockelstufe, grid Rasterweite, line halbe Linienstärke, name und num Schriftgrößen
# at Lage der Regionen: x fest, y Wunschplatz nach vorn (hinten 0), den place() bei Bedarf nach vorn schiebt
SIZES = {
    "wide": dict(w=1096, h=10, b=68, shore=122, fill=.5, back=58, flare=.08, hole=80, step=14, low=8, grid=5, line=1.2, name=17, num=40, at={
        "europe_central_asia": (468, 0), "east_asia_pacific": (912, 48), "north_america": (172, 48),
        "middle_east_north_africa": (694, 112), "south_asia": (880, 200), "latin_america_caribbean": (278, 200),
        "sub_saharan_africa": (532, 236)}),
    "narrow": dict(w=358, h=6, b=29, shore=53, fill=.85, back=40, flare=.1, hole=34, step=4.5, low=3.6, grid=2.4, line=.8, name=14.5, num=28, at={
        "europe_central_asia": (177, 0), "east_asia_pacific": (281, 38), "north_america": (77, 38),
        "middle_east_north_africa": (220, 104), "south_asia": (278, 180), "latin_america_caribbean": (82, 150),
        "sub_saharan_africa": (158, 214)}),
    "mark": dict(w=160, h=2.4, b=10.5, shore=19.8, fill=.5, back=6, flare=.05, hole=12, step=1.9, low=1.5, grid=1.1, line=.36, name=0, num=0, at={
        "europe_central_asia": (68, 0), "east_asia_pacific": (132, 6), "north_america": (27, 6),
        "middle_east_north_africa": (101, 16), "south_asia": (128, 29), "latin_america_caribbean": (41, 29),
        "sub_saharan_africa": (78, 34)}),
}


# ---------- Form ----------

def warp(x, y, s):
    """Verzieht die Ebene leicht, damit Grate und Buchten entstehen. Die Verzerrung ist jeden Tag dieselbe."""
    u, v = x / s["b"], y / TILT / s["b"]
    return (x + s["b"] * (.17 * math.sin(1.35 * v + .5 * u) + .07 * math.sin(2.9 * v - 1.2 * u + 1) + .02 * math.sin(6 * v + 2)),
            y / TILT + s["b"] * (.17 * math.sin(1.25 * u - .45 * v + 2) + .08 * math.sin(2.7 * u + v) + .025 * math.sin(5.6 * u + 1)))


def width(n, s):
    return s["b"] * (n / 28) ** .2


def reach(n, i, s):
    """So weit vom Gipfel liegt die Stufe i (0 = unterste) eines Bergs aus n Quellen."""
    return width(n, s) * math.sqrt((n / (i + .5)) ** (1 / FOOT) - 1)


def edge(px, py, hull):
    """Abstand zur gespannten Hülle um alle Regionen, innen negativ."""
    best, inside = 1e9, True
    for (ax, ay), (bx, by) in zip(hull, hull[1:] + hull[:1]):
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(px - ax - t * dx, py - ay - t * dy))
        inside = inside and dx * (py - ay) - dy * (px - ax) >= 0
    return -best if inside else best


def convex(points):
    pts, out = sorted(points), []
    for run in (pts, pts[::-1]):
        part = []
        for p in run:
            while len(part) > 1 and (part[-1][0] - part[-2][0]) * (p[1] - part[-2][1]) <= (part[-1][1] - part[-2][1]) * (p[0] - part[-2][0]):
                part.pop()
            part.append(p)
        out += part[:-1]
    return out


def near_and_far(f, first, then, r):
    """Ersetzt jeden Wert durch den größten (kleinsten) im Umkreis und nimmt das danach umgekehrt zurück."""
    for pick in (first, then):
        for _ in range(2):                      # Zeilen, dann gekippt die Spalten
            f = [list(z) for z in zip(*([pick(row[max(0, i - r):i + r + 1]) for i in range(len(row))] for row in f))]
    return f


def terrain(counts, spots, s, back):
    """Zwei Felder über einem Raster: hill = Höhe in Quellen über dem Boden, base = Stufen des Sockels."""
    at = {k: warp(x, y, s) for k, x, y in spots}
    ys = [y for _, _, y in spots]
    ys.append(back)
    hull = convex([*at.values(), *(warp(x + (x - s["w"] / 2) * s["flare"], ys[-1], s) for _, x, _ in spots)])
    room = (s["shore"] + BASE * s["step"]) * 1.4
    gx, gy = s["grid"], s["grid"] * TILT
    nx = math.ceil((s["w"] + 2 * gx) / gx) + 1
    y0 = min(ys) - room * TILT
    ny = math.ceil((max(ys) + room * TILT - y0) / gy) + 1
    hill, base, core = [], [], []
    soft = s["shore"] * .35
    for j in range(ny):
        y, rh, rb, rc = y0 + j * gy, [], [], []
        for i in range(nx):
            px, py = warp((i - 1) * gx, y, s)
            dist = {k: math.hypot(px - a, py - b) for k, (a, b) in at.items()}
            near = -soft * math.log(sum(math.exp(-(d - s["shore"]) / soft) for d in dist.values()))
            low = -min(near, edge(px, py, hull) - s["shore"] * s["fill"]) / s["step"]
            for k, d in dist.items():
                if not counts[k]:
                    low = min(low, (d - s["hole"]) / s["step"] - BASE + 1)
            up = 0
            if low > 0:
                own = {k: math.exp(-(d / s["b"] / 1.75) ** 4) for k, d in dist.items()}
                for k, d in dist.items():
                    if counts[k]:                # Ausläufer der anderen Berge enden, wo eine Region ihren Platz hat
                        t = counts[k] * (1 + (d / width(counts[k], s)) ** 2) ** -FOOT
                        for q in own:
                            if q != k:
                                t *= 1 - own[q] * d ** 4 / (d ** 4 + dist[q] ** 4 + 1e-9)
                        up += t * t          # wie eine weiche Obergrenze: Ausläufer häufen sich nicht auf
                up = math.sqrt(up) * (1 - math.exp(-(low / 2.5) ** 2))  # zur Küste und zu den Lücken fällt das Land ab
            rh.append(up)
            rb.append(low)
            rc.append(min(dist.values()) < s["b"])
        hill.append(rh)
        base.append(rb)
        core.append(rc)
    r = round(s["b"] / gx / 7)
    calm = near_and_far(hill, max, min, r)      # die flache erste Stufe ohne schmale Rinnen und Zungen
    calm = near_and_far(calm, min, max, r)
    calm = [[max(c, u) if u >= 1.5 or m else c for c, u, m in zip(*z)] for z in zip(calm, hill, core)]
    return dict(hill=hill, calm=calm, base=base, x0=-gx, y0=y0, gx=gx, gy=gy)


# ---------- Linien ----------

def rings(f, level, t):
    """Höhenlinien eines Feldes als geschlossene Ringe, die höhere Seite liegt immer rechts."""
    nxt = {}
    ny, nx = len(f), len(f[0])
    v = lambda i, j: f[j][i] if 0 < i < nx - 1 and 0 < j < ny - 1 else min(f[j][i], level - 1e-6)

    def cut(i, j, k, l):
        a, b = v(i, j), v(k, l)
        w = (level - a) / (b - a)
        return (t["x0"] + (i + (k - i) * w) * t["gx"], t["y0"] + (j + (l - j) * w) * t["gy"])

    for j in range(ny - 1):
        r0, r1 = f[j], f[j + 1]
        for i in range(nx - 1):
            q = (r0[i], r0[i + 1], r1[i + 1], r1[i])
            if min(q) >= level and 0 < i < nx - 2 and 0 < j < ny - 2 or max(q) < level:
                continue
            c = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
            hi = [v(*p) >= level for p in c]
            if all(hi) or not any(hi):
                continue
            into = [e for e in range(4) if not hi[e] and hi[(e + 1) % 4]]
            out = [e for e in range(4) if hi[e] and not hi[(e + 1) % 4]]
            key = lambda e: tuple(sorted((c[e], c[(e + 1) % 4])))
            for e in into:
                o = next((e + d) % 4 for d in (1, 2, 3) if (e + d) % 4 in out)
                nxt[key(e)] = (key(o), cut(*c[e], *c[(e + 1) % 4]))
    found = []
    while nxt:
        start, (k, p) = next(iter(nxt.items()))
        del nxt[start]
        ring = [p]
        while k in nxt:
            n, p = nxt.pop(k)
            ring.append(p)
            k = n
        if len(ring) > 5:
            found.append(ring)
    return found


def thin(p, tol):
    """Lässt Punkte weg, die auf der Linie zwischen ihren Nachbarn liegen (Douglas-Peucker)."""
    keep, stack = {0, len(p) - 1}, [(0, len(p) - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = p[a], p[b]
        dx, dy = bx - ax, by - ay
        n = math.hypot(dx, dy) or 1
        far, at = tol, None
        for i in range(a + 1, b):
            d = abs(dx * (p[i][1] - ay) - dy * (p[i][0] - ax)) / n if n > 1e-9 and (dx or dy) else math.hypot(p[i][0] - ax, p[i][1] - ay)
            if d > far:
                far, at = d, i
        if at:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return [p[i] for i in sorted(keep)]


def smooth(ring):
    """Nimmt dem Raster die Ecken. Kleine Ringe bekommen Punkte dazu, große rücken zur Mitte ihrer Nachbarn."""
    while len(ring) < 24:
        ring = [((a * u + c * (4 - u)) / 4, (b * u + d * (4 - u)) / 4) for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]) for u in (3, 1)]
    for _ in range(min(5, len(ring) // 10)):
        ring = [((a + 2 * c + e) / 4, (b + 2 * d + f) / 4) for (a, b), (c, d), (e, f) in zip(ring[-1:] + ring[:-1], ring, ring[1:] + ring[:1])]
    return ring


def slab(ring, lo, hi, tol):
    """Eine Stufe mit Dicke: zum Betrachter hin die Unterkante, nach hinten die Oberkante, dazwischen die Wand."""
    pts, last = [], None
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        d = lo if bx > ax else hi
        if last not in (None, d):
            pts.append((ax, ay - last))
        pts.append((ax, ay - d))
        last = d
    pts = thin(pts + pts[:1], tol)[:-1]
    pts = [(round(a * 10), round(b * 10)) for a, b in pts]
    num = lambda z: f"{z / 10:g}"
    step = " ".join(f"{num(c - a)} {num(d - b)}" for (a, b), (c, d) in zip(pts, pts[1:]))
    return f"M{num(pts[0][0])} {num(pts[0][1])}l{step}z", pts


# ---------- Platz ----------

def split(name):
    """„Europa und Zentralasien“ in zwei Zeilen, „Südasien“ bleibt in einer."""
    for w in (" und ", " and "):
        if w in name:
            a, b = name.split(w, 1)
            return [a + w.rstrip(), b]
    return [name]


def box(x0, x1, y0, y1):
    return {c: (y0, y1) for c in range(round(x0), round(x1) + 1)}


def dome(rx, ry, top):
    """Halbe Ellipse von der Mitte nach vorn, darüber bis zur Höhe top(x)."""
    r = round(rx)
    return {c: (-top(abs(c)), ry * math.sqrt(max(0, 1 - (c / rx) ** 2))) for c in range(-r, r + 1)}


def parts(key, n, s, names):
    """Körper, geschützter Gipfel und Beschriftung einer Region um den Nullpunkt."""
    lines = split(names[key]) if s["name"] else []
    wide = max((len(l) for l in lines), default=0) * s["name"] * .56
    tall = len(lines) * s["name"] * 1.16
    if n:
        w = width(n, s)
        high = lambda d: n * s["h"] * (1 + (d / w) ** 2) ** -FOOT
        r = reach(n, min(1, n - 1), s) * 1.15    # die unterste Stufe darf mit der Nachbarschaft verschmelzen
        body = dome(r, r * TILT, high)
        q = max(reach(n, n - 1, s) * 1.3, s["h"])
        foot = -n * s["h"] * .5 if n > 3 else q * TILT
        safe = {c: (a, max(foot, q * TILT - (n - 1) * s["h"])) for c, (a, b) in body.items() if a < foot or abs(c) < q}
        peak = -n * s["h"] - 3
        wide, tall = max(wide, len(str(n)) * s["num"] * .62), tall + s["num"]
    else:
        r = s["hole"] + BASE * s["step"] * .8
        body = safe = box(-r, r, -r * TILT, r * TILT)
        peak = -(s["hole"] + (BASE - 1) * s["step"]) * TILT
    label = box(-wide / 2, wide / 2, peak - 10 - tall, peak - 4) if lines else {}
    return dict(body=body, safe=safe, label=label, peak=peak)


def hit(a, xa, ya, b, xb, yb, air):
    for c, (u, v) in a.items():
        o = b.get(c + xa - xb)
        if o and u + ya - air < o[1] + yb and v + ya + air > o[0] + yb:
            return True
    return False


def place(counts, s, names, at):
    """Von hinten nach vorn: jede Region rückt so weit vor, bis kein Berg etwas Wichtiges verdeckt."""
    done, air = [], max(1, s["name"] * .3)
    for key, (x, y) in sorted(at.items(), key=lambda z: z[1][1]):
        p = parts(key, counts[key], s, names)
        while any(
            hit(p["body"], x, y, q["safe"], qx, qy, 0) or hit(p["body"], x, y, q["label"], qx, qy, air)
            or hit(p["label"], x, y, q["body"], qx, qy, air) or hit(p["label"], x, y, q["label"], qx, qy, air)
            or hit(p["safe"], x, y, q["body"], qx, qy, 0)
            for _, qx, qy, q in done
        ):
            y += 1
        done.append((key, x, y, p))
    return done


def crossing(spots, t, s, depth):
    """Läuft die hintere Kante des Landes durch einen Namen? Dann bekommt es hinten so viel mehr Tiefe, dass der Name frei steht."""
    for _, x, y, p in spots:
        if not p["label"]:
            continue
        a, b = next(iter(p["label"].values()))
        a, b, tops = a + y, b + y, []
        for i in range(round((x + min(p["label"]) - t["x0"]) / t["gx"]), round((x + max(p["label"]) - t["x0"]) / t["gx"]) + 1):
            rim = [t["y0"] + j * t["gy"] - math.floor(t["hill"][j][i] + .5) * s["h"] for j in range(len(t["base"]))
                   if t["base"][j][i] >= 1 and t["hill"][j][i] < 2.5]
            tops += [min(rim)] if rim else []
        if tops and max(tops) > a and min(tops) < b:
            return depth + max(tops) - a + s["b"] * .12
    return None


def covered(counts, spots, t, s):
    """Misst am fertigen Gelände nach: Liegt vor einem Gipfel Boden, der ihn verdeckt? Dann rückt die vordere der beiden Regionen vor."""
    for k, x, y, _ in spots:
        n = counts[k]
        if not n:
            continue
        q = max(reach(n, n - 1, s), s["h"] * .6)
        edge_y = y + q * TILT - (n - .8) * s["h"]
        for j in range(math.ceil((y + 1.6 * q * TILT - t["y0"]) / t["gy"]), len(t["hill"])):
            yy = t["y0"] + j * t["gy"]
            for i in range(round((x - q - t["x0"]) / t["gx"]), round((x + q - t["x0"]) / t["gx"]) + 1):
                if yy - math.floor(t["hill"][j][i] + .5) * s["h"] < edge_y:
                    xx = t["x0"] + i * t["gx"]
                    pull = lambda z: counts[z[0]] * (1 + (math.hypot(z[1] - xx, (z[2] - yy) / TILT) / width(max(1, counts[z[0]]), s)) ** 2) ** -FOOT
                    other = max((z for z in spots if z[0] != k), key=pull)
                    return other[0] if other[2] > y else k
    return None


def settle(counts, s, names):
    """Plätze und Gelände. Meist reicht ein Durchgang, sonst rückt nach, was stört."""
    at, depth = s["at"], s["back"]
    for _ in range(40):
        spots = place(counts, s, names, at)
        t = terrain(counts, [(k, x, y) for k, x, y, _ in spots], s, min(z[2] for z in spots) - depth)
        front = covered(counts, spots, t, s)
        more = None if front else crossing(spots, t, s, depth)
        if front:
            at = {k: (x, y + round(2 * s["h"]) * (k == front)) for k, x, y, _ in spots}
        elif more and more < 4 * s["back"]:
            depth = more
        else:
            break
    return spots, t


# ---------- Bild ----------

def landscape(counts, names, size="wide", label=None):
    """counts: Region -> Zahl der Quellen, names: Region -> Name in der Sprache der Seite."""
    s = SIZES[size]
    counts = {k: counts.get(k, 0) for k in s["at"]}
    spots, t = settle(counts, s, names)
    tol, sheets, sky = s["grid"] * .05, [], {}

    def sheet(field, level, lo, hi, i):
        d = ""
        for ring in rings(field, level, t):
            path, pts = slab(smooth(ring), lo, hi, tol)
            d += path
            for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):      # Umriss des Ganzen, für die Schrift
                for c in range(math.ceil(min(ax, bx) / 20), max(ax, bx) // 20 + 1):
                    v = ay if ax == bx else ay + (by - ay) * (c * 20 - ax) / (bx - ax)
                    a, b = sky.get(c, (v, v))
                    sky[c] = (min(a, v), max(b, v))
        sheets.append(f'<path style="--i:{i}" d="{d}"/>')

    for j in range(BASE):                       # Sockel, von unten nach oben
        sheet(t["base"], j + 1 - BASE, (j - BASE) * s["low"], (j + 1 - BASE) * s["low"], 0)
    for i in range(max(counts.values())):       # je Quelle eine Stufe, über alle Regionen zugleich
        sheet(t["hill" if i else "calm"], i + .5, i * s["h"], (i + 1) * s["h"], i + 1)

    r = s["hole"] + s["step"]
    floor = "".join(f'<ellipse cx="{x}" cy="{y + BASE * s["low"]:g}" rx="{r * 1.2:g}" ry="{r * 1.2 * TILT:g}"/>' for k, x, y, _ in spots if not counts[k])
    land = (f'<g fill="{GAP}">{floor}</g><g class="s" fill="currentColor" stroke="var(--bg,#fff)" stroke-width="{2 * s["line"]:g}" '
            f'stroke-linejoin="round" paint-order="stroke">{"".join(sheets)}</g>')
    cols = sorted(sky)
    top, end = min(a for a, _ in sky.values()) / 10, max(b for _, b in sky.values()) / 10

    text = zero = ""
    if s["name"]:
        for k, x, y, p in spots:
            n, b = counts[k], y + p["peak"] - 9
            top = min(top, y + min(v[0] for v in p["label"].values()))
            big = f'font-size="{s["num"]}" font-weight="700" letter-spacing="{-.03 * s["num"]:.2f}"'
            if n:
                text += f'<text x="{x}" y="{b:.1f}" {big}>{n}</text>'
                b -= s["num"] * .84
            else:
                # sichtbar ist der Boden der Lücke zwischen der hinteren Wand und der vorderen Kante
                deep, wall = BASE * s["low"], (BASE - 1) * s["step"] * TILT
                size0 = min(s["num"], (2 * s["hole"] * TILT + wall - deep) * .95)
                zero += f'<text x="{x}" y="{y + (deep + wall) / 2 + size0 * .35:.1f}" font-size="{size0:.3g}" font-weight="700">0</text>'
            for j, line in enumerate(reversed(split(names[k]))):
                text += f'<text x="{x}" y="{b - j * s["name"] * 1.16:.1f}" font-size="{s["name"]}" font-weight="500">{escape(line)}</text>'
        # Schrift über dem Land erscheint hell, über dem Himmel dunkel. Der Umriss des Landes schneidet beides.
        shape = "M" + "L".join(f"{c * 2} {sky[c][0] / 10:g}" for c in cols) + "L" + "L".join(f"{c * 2} {sky[c][1] / 10:g}" for c in reversed(cols)) + "z"
        u = f"{size[0]}{crc32(repr((sorted(counts.items()), sorted(names.items()))).encode()):x}"
        text = (f'<clipPath id="c{u}"><path d="{shape}"/></clipPath><g text-anchor="middle" font-family="Space Grotesk Variable, Space Grotesk, sans-serif">'
                f'<g id="t{u}">{text}</g><g clip-path="url(#c{u})"><use href="#t{u}" fill="var(--bg,#fff)" stroke="currentColor" stroke-width="{s["name"] * .4:g}" '
                f'stroke-linejoin="round" paint-order="stroke"/></g><g fill="#000">{zero}</g></g>').replace(f'<g id="t{u}">', f'<g fill="currentColor"><g id="t{u}">', 1).replace('</g><g clip-path', '</g></g><g clip-path', 1)
    top, end = math.floor(top) - 2, math.ceil(end) + 2
    a11y = f'role="img" aria-label="{escape(label, True)}"' if label else 'aria-hidden="true"'
    return f'<svg viewBox="0 {top} {s["w"]} {end - top}" class="land land-{size[0]}" {a11y}>{land}{text}</svg>'

"""Zeichnungen als SVG. Fläche = berichtet, Schraffur = umstritten, Ocker = fehlt."""
import math
from html import escape

INK = "currentColor"
GAP = "#ca8a04"


def svg(w, h, body, label=None, cls=""):
    a11y = f'role="img" aria-label="{escape(label, True)}"' if label else 'aria-hidden="true"'
    c = f' class="{cls}"' if cls else ""
    return f'<svg viewBox="0 0 {w:g} {h:g}"{c} {a11y}>{body}</svg>'


def sign(kind):
    body = {
        "k": f'<rect width="20" height="20" fill="{INK}"/>',
        "r": f'<rect x="1" y="1" width="18" height="18" fill="url(#a)" stroke="{INK}" stroke-width="2"/>',
        "o": f'<rect width="20" height="20" fill="{GAP}"/><rect x="1" y="1" width="18" height="18" fill="none" stroke="#000" stroke-width="2" stroke-dasharray="4 3.2"/>',
    }[kind]
    return f'<i class="sign">{svg(20, 20, body)}</i>'


def stroke_unit(top):
    """Wie viel ein Strich zählt: höchstens 1.000 Striche je Seite."""
    return 1 if top <= 1000 else 10 ** math.ceil(math.log10(top / 1000))


def _strokes(n, per, rising, label, cls):
    w, g, st = (358, 18, 2) if per == 50 else (1096, 26, 2.6)
    step = (w - g - 2) / (per - 1)
    d = "".join(
        f"M{1 + i % per * step:.2f} {i // per * (g + 3) + (g if rising else 0)}l{g} {-g if rising else g}" for i in range(n)
    )
    return svg(w, math.ceil(n / per) * (g + 3) - 3, f'<path d="{d}" stroke="{INK}" stroke-width="{st}" fill="none"/>', label, cls)


def strokes(n, rising, label):
    return _strokes(n, 50, rising, label, "narrow") + _strokes(n, 100, rising, label, "wide")


def squares(n, per, filled, label=None):
    u = 20
    body = "".join(
        f'<rect x="{i % per * u + .75:g}" y="{i // per * u + .75:g}" width="15" height="15" fill="{INK if i < filled else "none"}" stroke="{INK}" stroke-width="1.3"/>'
        for i in range(n)
    )
    return svg(per * u - 4, math.ceil(n / per) * u - 3, body, label)


def ticks(n):
    n = min(n, 60)
    w = max(358, 2 + n * 11 + n // 5 * 9)
    d = "".join(f"M{2 + i * 11 + i // 5 * 9} 0v18" for i in range(n))
    return svg(w, 18, f'<path d="{d}" stroke="{INK}" stroke-width="3.4"/>')


def bars(n):
    n = min(n, 60)
    d = "".join(f"M{2.5 + i * 7:g} 0v20" for i in range(n))
    return svg(max(198, n * 7), 20, f'<path d="{d}" stroke="{INK}" stroke-width="4.6"/>')


def dots(n, special, label):
    """Ein Punkt je Quelle, die besonderen stehen getrennt darunter."""
    c = 93
    at = lambda i: f"M{i % c * 4} {i // c * 4}h2.6v2.6h-2.6z"
    rest = n - special
    big = svg(c * 4 - 1.4, max(1, math.ceil(rest / c)) * 4 - 1.4, f'<path d="{"".join(map(at, range(rest)))}" fill="{INK}"/>')
    rows = max(1, math.ceil(special / c))
    small = svg(370, rows * 4, f'<path d="{"".join(map(at, range(special)))}" fill="#000"/>')
    return f'<div role="img" aria-label="{escape(label, True)}"><div class="dots">{big}</div><div class="hole few">{small}</div></div>'


def clash():
    return '<svg class="clash-bar" aria-hidden="true"><rect width="100%" height="16" fill="url(#a)"/><rect y="18" width="100%" height="16" fill="url(#b)"/></svg>'


def pattern(i):
    return f'<svg aria-hidden="true"><rect width="100%" height="100%" fill="url(#{"abcd"[i % 4]})"/></svg>'


DEFS = '''<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<pattern id="a" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="2.2" height="7" fill="currentColor"/></pattern>
<pattern id="b" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><rect width="2.2" height="7" fill="currentColor"/></pattern>
<pattern id="c" width="7" height="7" patternUnits="userSpaceOnUse"><rect width="7" height="2.2" fill="currentColor"/></pattern>
<pattern id="d" width="7" height="7" patternUnits="userSpaceOnUse"><rect width="2.2" height="7" fill="currentColor"/></pattern>
</defs></svg>'''

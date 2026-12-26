"""Head lines shared by the renderer and the publisher: canonical, hreflang, fonts.

``upgrade_page`` brings an already rendered page to the same state. ``publish.py`` needs
it every day, because it copies the stored ``output/<date>/tp-*.html`` files, which keep
the template they were rendered with, over ``site/reports/``.
"""
from __future__ import annotations

import html as _html
import re

SITE_BASE = "https://independent-wire.org"

# Space Grotesk / Space Mono are served from site/assets/fonts (OFL, licence files beside
# them). A visitor's browser makes no request to Google.
FONT_LINK = '<link href="/assets/fonts/fonts.css" rel="stylesheet">'

_GOOGLE_FONT_LINK = re.compile(r'<link\b[^>]*https://fonts\.googleapis\.com/[^>]*>')
_CANONICAL = re.compile(r'<link rel="canonical" href="[^"]*">')
_OG_URL = re.compile(r'<meta property="og:url" content="[^"]*">')
_SHARE_URL = re.compile(r'(<button class="share-btn" data-url=")[^"]*(")')
_HREFLANG = re.compile(r'<link rel="alternate" hreflang="[^"]*" href="[^"]*">\n')
# Follow-up box without a target: the editor had written "null" as the id.
_EMPTY_FOLLOW_UP = re.compile(
    r'<div class="follow-up-ref"(?:(?!</div>).)*?<!-- FOLLOW_UP_LINK:(?:null|none)? -->\s*</div>\n?',
    re.DOTALL | re.IGNORECASE,
)


def report_url(tp_id: str, lang: str = "en") -> str:
    prefix = "/de" if lang == "de" else ""
    return f"{SITE_BASE}{prefix}/reports/{tp_id}.html"


def index_url(lang: str = "en") -> str:
    return f"{SITE_BASE}/de/" if lang == "de" else f"{SITE_BASE}/"


def hreflang_links(url_en: str, url_de: str) -> str:
    """The same pair belongs on both editions; each line ends with a newline."""
    return "".join(
        f'<link rel="alternate" hreflang="{lang}" href="{_html.escape(url)}">\n'
        for lang, url in (("en", url_en), ("de", url_de))
    )


def localize_fonts(page: str) -> str:
    return _GOOGLE_FONT_LINK.sub(FONT_LINK, page)


def upgrade_page(page: str, url: str, alternates: tuple[str, str] | None) -> str:
    """Set the page's own URL, its (en, de) alternates and the local fonts. Idempotent."""
    head, sep, body = page.partition("</head>")
    own = _html.escape(url)
    head = _HREFLANG.sub("", localize_fonts(head))
    canonical = f'<link rel="canonical" href="{own}">'
    if alternates:
        canonical += "\n" + hreflang_links(*alternates).rstrip("\n")
    head = _CANONICAL.sub(lambda _: canonical, head, count=1)
    head = _OG_URL.sub(lambda _: f'<meta property="og:url" content="{own}">', head, count=1)
    body = _SHARE_URL.sub(lambda m: m[1] + own + m[2], body, count=1)
    body = _EMPTY_FOLLOW_UP.sub("", body)
    return head + sep + body

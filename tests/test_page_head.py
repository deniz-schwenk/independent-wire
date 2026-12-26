"""Canonical / hreflang / sitemap per edition, local fonts, upgrade of stored pages."""
import re
from pathlib import Path

from scripts import page_head, publish, render

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://independent-wire.org"
TP = {"id": "tp-2026-12-01-001", "metadata": {"date": "2026-12-01"},
      "article": {"headline": "H", "summary": "S", "body": "B"}, "sources": []}
OLD = (
    '<html lang="en"><head>\n'
    '<link href="https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&display=swap" rel="stylesheet">\n'
    f'<link rel="canonical" href="{BASE}/reports/tp-2026-12-01-001.html">\n'
    f'<meta property="og:url" content="{BASE}/reports/tp-2026-12-01-001.html">\n'
    '</head><body>\n'
    f'<button class="share-btn" data-url="{BASE}/reports/tp-2026-12-01-001.html" data-title="H">Share</button>\n'
    '<div class="follow-up-ref" style="x">\nFollow-up to: &ldquo;&rdquo; ()\n<!-- FOLLOW_UP_LINK:null -->\n</div>\n'
    '<p>text</p></body></html>'
)


def _own(page):
    return (re.search(r'rel="canonical" href="([^"]*)"', page)[1],
            re.search(r'og:url" content="([^"]*)"', page)[1],
            re.search(r'class="share-btn" data-url="([^"]*)"', page)[1])


def test_german_report_points_at_itself_and_names_both_editions():
    page = render.render(TP, lang="de")
    de = f"{BASE}/de/reports/tp-2026-12-01-001.html"
    assert _own(page) == (de, de, de)
    assert f'hreflang="en" href="{BASE}/reports/tp-2026-12-01-001.html"' in page
    assert f'hreflang="de" href="{de}"' in page


def test_english_report_keeps_its_url_and_no_page_calls_google():
    page = render.render(TP)
    en = f"{BASE}/reports/tp-2026-12-01-001.html"
    assert _own(page) == (en, en, en)
    for html in (page, publish.build_index([]), publish.build_index([], lang="de")):
        assert "googleapis" not in html and page_head.FONT_LINK in html


def test_index_urls_per_edition():
    assert _own(publish.build_index([]))[0] == f"{BASE}/"
    de = publish.build_index([], lang="de")
    assert _own(de) == (f"{BASE}/de/",) * 3
    assert f'hreflang="en" href="{BASE}/"' in de


def test_upgrade_is_complete_and_idempotent(tmp_path):
    en, de = tmp_path / "reports", tmp_path / "de" / "reports"
    en.mkdir(), de.mkdir(parents=True)
    for name in ("tp-2026-12-01-001", "tp-2026-12-01-002"):
        (en / f"{name}.html").write_text(OLD, encoding="utf-8")
    (de / "tp-2026-12-01-001.html").write_text(OLD, encoding="utf-8")
    assert publish.upgrade_reports(tmp_path) == 2
    assert publish.upgrade_reports(tmp_path, "de") == 1
    assert publish.upgrade_reports(tmp_path) == publish.upgrade_reports(tmp_path, "de") == 0

    translated = (en / "tp-2026-12-01-001.html").read_text(encoding="utf-8")
    german = (de / "tp-2026-12-01-001.html").read_text(encoding="utf-8")
    untranslated = (en / "tp-2026-12-01-002.html").read_text(encoding="utf-8")
    assert "googleapis" not in translated and "follow-up-ref" not in translated
    assert "<p>text</p>" in translated
    assert _own(german) == (f"{BASE}/de/reports/tp-2026-12-01-001.html",) * 3
    assert translated.count("hreflang") == german.count("hreflang") == 2
    assert "hreflang" not in untranslated
    # today's dossiers: the translation follows right after the publish
    publish.upgrade_reports(tmp_path, newest="2026-12-01")
    assert "hreflang" in (en / "tp-2026-12-01-002.html").read_text(encoding="utf-8")


def test_real_follow_up_box_survives_the_upgrade():
    box = OLD.replace("&ldquo;&rdquo;", "&ldquo;Old&rdquo;").replace(
        "<!-- FOLLOW_UP_LINK:null -->", '<a href="tp-2026-11-01-001.html">Read previous</a>')
    page = page_head.upgrade_page(box + OLD.split("</head>")[1], f"{BASE}/", None)
    assert page.count("follow-up-ref") == 1 and "Read previous" in page


def test_sitemap_lists_german_pages_only_when_present(tmp_path):
    (tmp_path / "de" / "reports").mkdir(parents=True)
    (tmp_path / "de" / "index.html").write_text("x")
    (tmp_path / "de" / "reports" / "tp-2026-12-01-001.html").write_text("x")
    xml = publish.build_sitemap(
        [{"id": f"tp-2026-12-01-00{n}", "date": "2026-12-01"} for n in (1, 2)], tmp_path)
    locs = re.findall(r"<loc>(.*?)</loc>", xml)
    assert locs == [f"{BASE}/", f"{BASE}/de/", f"{BASE}/reports/tp-2026-12-01-002.html",
                    f"{BASE}/reports/tp-2026-12-01-001.html",
                    f"{BASE}/de/reports/tp-2026-12-01-001.html"]


def test_font_files_and_licences_are_delivered():
    fonts = ROOT / "site" / "assets" / "fonts"
    css = (fonts / "fonts.css").read_text(encoding="utf-8")
    files = re.findall(r"url\('([^']+)'\)", css)
    assert len(files) == 9 and all((fonts / f).read_bytes()[:4] == b"wOF2" for f in files)
    for name in ("OFL-spacegrotesk.txt", "OFL-spacemono.txt"):
        assert "SIL OPEN FONT LICENSE" in (fonts / name).read_text(encoding="utf-8")


def test_no_published_page_requests_google_fonts():
    for page in (ROOT / "site").rglob("*.html"):
        with page.open(encoding="utf-8") as fh:
            assert "fonts.googleapis.com" not in fh.read(20000), page

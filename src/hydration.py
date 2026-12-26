"""Independent Wire — Hydration fetch + text extraction.

Respectful async fetcher for RSS-sourced article URLs. Takes a list of input
dicts (at minimum: ``url``, ``outlet``, ``language``, ``country``), fetches
each URL with aiohttp, extracts full-text with trafilatura, and returns a
same-length list where each input dict is extended with five originary fields:
``status``, ``extracted_text``, ``word_count``, ``error``, ``fetch_duration_ms``.

Design choices:

- **aiohttp, not httpx.** Empirically more tolerant of non-conforming server
  responses (Anadolu Agency sends duplicate ``Transfer-Encoding`` headers that
  httpx rejects — aiohttp accepts).
- **Permissive TLS.** SSL verification disabled at the connector level. Rules
  out TLS-version mismatches as a reason for connection failures. Only
  acceptable because we are a named, identifiable fetcher and outlets can
  block us by user-agent if they object.
- **robots.txt respected.** Domains that disallow our user-agent (or ``*``)
  return status ``robots_disallowed`` without any fetch attempt.
- **Per-domain rate limit.** At most one request every
  ``per_domain_rate_limit_s`` seconds to any single host. Different hosts
  run in parallel.
- **No bot-challenge circumvention.** Cloudflare / access-denied pages
  classify as ``bot_blocked`` and move on.
- **Failures are classified, never raised.** Every input URL produces exactly
  one output dict, even if every network call fails.

Status values (one of exactly these seven):

- ``success`` — HTTP 200, extraction ≥ partial threshold words.
- ``partial`` — HTTP 200, extraction < partial threshold words (paywall
  stubs, teaser content, empty extractions).
- ``bot_blocked`` — HTTP 403/429, or HTTP 200 body containing a known bot
  challenge marker.
- ``robots_disallowed`` — robots.txt disallows our user-agent for the URL.
- ``http_error`` — HTTP 4xx/5xx other than 403/429.
- ``connection_error`` — DNS failure, TLS error, connection refused, or
  another network-layer failure.
- ``timeout`` — whole request exceeded the configured timeout.
"""

from __future__ import annotations

import asyncio
import logging
import ssl
import time
from collections import defaultdict
from typing import Any, Iterable, Literal, Mapping
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import aiohttp
import trafilatura

from src.outlet_registry import lookup_outlet

logger = logging.getLogger(__name__)


Status = Literal[
    "success",
    "partial",
    "bot_blocked",
    "robots_disallowed",
    "http_error",
    "connection_error",
    "timeout",
]

STATUS_VALUES: tuple[Status, ...] = (
    "success",
    "partial",
    "bot_blocked",
    "robots_disallowed",
    "http_error",
    "connection_error",
    "timeout",
)

DEFAULT_USER_AGENT = "Independent-Wire-Bot/1.0 +https://independent-wire.org"
DEFAULT_PER_DOMAIN_RATE_LIMIT_S = 1.0
DEFAULT_TIMEOUT_S = 30.0
DEFAULT_PARTIAL_WORD_THRESHOLD = 50

MAX_REDIRECTS = 5
ROBOTS_FETCH_TIMEOUT_S = 10.0

_BOT_CHALLENGE_MARKERS: tuple[str, ...] = (
    "cf-browser-verification",
    "Just a moment...",
    "challenge-platform",
    "_cf_chl_opt",
    "DDoS protection",
    "Attention Required! | Cloudflare",
    "Access denied",
    "Enable JavaScript and cookies to continue",
    "Please enable cookies",
)


# ---------- helpers ----------

# Han ideographs (incl. extension A and compatibility forms) and Japanese kana.
# Hangul is deliberately absent: Korean separates words with spaces.
_CJK_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9f]")
_CJK_CHARS_PER_WORD = 2


def _count_words(text: str | None) -> int:
    """Word count used for the ``partial`` threshold.

    Chinese and Japanese do not put spaces between words, so ``split()`` sees a
    whole article as a dozen "words" and every such page was classified
    ``partial``. When most visible characters are CJK, two characters count as
    one word; every other language keeps the plain whitespace count."""
    if not text:
        return 0
    tokens = text.split()
    visible = sum(len(t) for t in tokens)
    if visible and len(_CJK_RE.findall(text)) * 2 > visible:
        return visible // _CJK_CHARS_PER_WORD
    return len(tokens)


class _DomainRateLimiter:
    """Serialize requests per domain with a minimum interval between them."""

    def __init__(self, min_interval_s: float) -> None:
        self._min_interval = max(0.0, float(min_interval_s))
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._last: dict[str, float] = {}

    async def acquire(self, domain: str) -> None:
        async with self._locks[domain]:
            now = time.monotonic()
            elapsed = now - self._last.get(domain, 0.0)
            if elapsed < self._min_interval:
                await asyncio.sleep(self._min_interval - elapsed)
            self._last[domain] = time.monotonic()


class _RobotsCache:
    """Per-domain robots.txt cache scoped to a single hydrate_urls call."""

    def __init__(self, *, user_agent: str, fetch_timeout_s: float) -> None:
        self._user_agent = user_agent
        self._fetch_timeout_s = fetch_timeout_s
        self._cache: dict[str, RobotFileParser | None] = {}
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def is_allowed(
        self,
        session: aiohttp.ClientSession,
        url: str,
        limiter: _DomainRateLimiter,
        domain: str,
    ) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        async with self._locks[origin]:
            if origin not in self._cache:
                # First request to this origin — use the rate limiter so the
                # robots.txt fetch counts against the per-domain budget.
                await limiter.acquire(domain)
                self._cache[origin] = await self._fetch_parser(session, origin)
        parser = self._cache[origin]
        if parser is None:
            # Permissive when robots.txt is unreachable or malformed —
            # standard crawler convention.
            return True
        return parser.can_fetch(self._user_agent, url)

    async def _fetch_parser(
        self,
        session: aiohttp.ClientSession,
        origin: str,
    ) -> RobotFileParser | None:
        robots_url = f"{origin}/robots.txt"
        timeout = aiohttp.ClientTimeout(total=self._fetch_timeout_s)
        try:
            async with session.get(
                robots_url,
                timeout=timeout,
                allow_redirects=True,
                max_redirects=MAX_REDIRECTS,
            ) as response:
                if response.status >= 400:
                    return None
                raw = await response.read()
        except (asyncio.TimeoutError, aiohttp.ClientError, OSError) as exc:
            logger.debug("robots.txt unreachable at %s: %s", robots_url, exc)
            return None

        text = _decode(raw, getattr(response, "charset", None))
        parser = RobotFileParser()
        parser.parse(text.splitlines())
        return parser


_META_CHARSET_RE = re.compile(
    rb"""<meta[^>]+charset\s*=\s*["']?\s*([a-zA-Z0-9_\-:.]+)""", re.IGNORECASE
)


def _sniff_html_charset(raw: bytes) -> str | None:
    """Best-effort charset from the RAW BYTES: BOM or an HTML ``<meta charset>``
    / ``<meta http-equiv="Content-Type" content="...charset=...">`` declaration
    in the first 2 KiB (the cheap prefix of the HTML5 encoding-sniffing
    algorithm). Returns a codec name Python recognises, or ``None``."""
    head = raw[:2048]
    if head.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    m = _META_CHARSET_RE.search(head)
    if not m:
        return None
    import codecs

    try:
        enc = m.group(1).decode("ascii").strip().lower()
        codecs.lookup(enc)
    except (UnicodeDecodeError, LookupError):
        return None
    return enc


def _decode(raw: bytes, declared_charset: str | None) -> str:
    """Decode a response body to text, letting encoding detection see the RAW
    BYTES so pages that declare their charset only in an HTML ``<meta>`` tag are
    not silently mojibaked.

    Order: HTTP header charset → HTML ``<meta>``/BOM sniff → utf-8 (strict) →
    charset_normalizer statistical detection → latin-1 replace (never fails).
    The old header→utf-8→latin-1 chain decoded windows-1256 (Arabic) and
    TIS-620 (Thai) ``<meta>``-only pages as latin-1 garbage
    (CODE-REVIEW-2026-07-02 H6)."""
    candidates: list[str] = []
    if declared_charset:
        candidates.append(declared_charset)
    sniffed = _sniff_html_charset(raw)
    if sniffed:
        candidates.append(sniffed)
    candidates.append("utf-8")
    tried: set[str] = set()
    for enc in candidates:
        key = enc.lower()
        if key in tried:
            continue
        tried.add(key)
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    # No usable declaration and not utf-8 → statistical detection (handles the
    # legacy single-byte code pages the non-Latin feeds sometimes serve).
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(raw).best()
        if best is not None:
            return str(best)
    except Exception:
        pass
    return raw.decode("latin-1", errors="replace")


def _looks_like_bot_challenge(body: str) -> bool:
    return any(marker in body for marker in _BOT_CHALLENGE_MARKERS)


def _blank_originary_fields() -> dict[str, Any]:
    return {
        "status": None,
        "extracted_text": None,
        "word_count": 0,
        "error": None,
        "fetch_duration_ms": 0,
        # ``published_date`` is filled when one of three sources resolves to a
        # date: trafilatura metadata, the HTTP Last-Modified header, or a
        # date pattern in the URL. ``None`` is honest unknown.
        "published_date": None,
    }


# ---------- date extraction ----------

_URL_DATE_YMD = re.compile(r"/(\d{4})[/-](\d{2})[/-](\d{2})(?:/|[^0-9])")
_URL_DATE_YMD_COMPACT = re.compile(r"/(\d{4})(\d{2})(\d{2})(?:/|[^0-9]|$)")
_URL_DATE_YM = re.compile(r"/(\d{4})[/-](\d{2})(?:/|[^0-9])")


def _normalise_date_to_iso(raw: Any) -> str | None:
    """Return ``YYYY-MM-DD`` for a date-like input, or ``None`` if no
    plausible calendar date can be recovered.

    Handles the formats trafilatura is observed to return: bare ISO date
    (``2026-05-04``), ISO datetime (``2026-05-04T12:34:56+00:00``),
    space-separated (``2026-05-04 12:34:56``), and English long-form
    (``May 4, 2026``). All others fall through to ``None`` rather than
    persisting a partial / unparseable value.
    """
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date().isoformat()
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None
    # ISO-prefix shortcut (handles "YYYY-MM-DD" plus any T-separated tail).
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    # English long form (best-effort; trafilatura sometimes returns this).
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _extract_date_from_url(url: str) -> str | None:
    """URL-pattern date fall-back. Mirrors the helpers in
    ``src/agent_stages.py`` and ``src/stages/topic_stages.py``."""
    if not url:
        return None
    m = _URL_DATE_YMD.search(url)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 2020 <= y <= 2030 and 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m = _URL_DATE_YMD_COMPACT.search(url)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 2020 <= y <= 2030 and 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m = _URL_DATE_YM.search(url)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if 2020 <= y <= 2030 and 1 <= mo <= 12:
            return f"{y:04d}-{mo:02d}-01"
    return None


def _extract_date_from_last_modified(header_value: str | None) -> str | None:
    """Parse an HTTP ``Last-Modified`` header to ``YYYY-MM-DD`` UTC."""
    if not header_value:
        return None
    try:
        dt = parsedate_to_datetime(header_value)
    except (TypeError, ValueError):
        return None
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc)
    return dt.date().isoformat()


def _extract_published_date(html: str, url: str, last_modified: str | None) -> str | None:
    """Resolve a publication date from the strongest available signal.

    Priority: trafilatura metadata > HTTP Last-Modified > URL pattern.
    Returns ``None`` when no signal yields a plausible date.
    """
    # 1. trafilatura metadata (covers <meta property="article:published_time">,
    #    JSON-LD datePublished, <time datetime="...">, etc.)
    if html:
        try:
            meta = trafilatura.extract_metadata(html)
        except Exception as exc:  # trafilatura is third-party; never let it
                                  # crash the fetcher
            logger.debug("trafilatura.extract_metadata error for %s: %s", url, exc)
            meta = None
        if meta is not None:
            iso = _normalise_date_to_iso(getattr(meta, "date", None))
            if iso:
                return iso
    # 2. HTTP Last-Modified header.
    iso = _extract_date_from_last_modified(last_modified)
    if iso:
        return iso
    # 3. Date pattern in URL path.
    return _extract_date_from_url(url)


# ---------- per-URL worker ----------

async def _hydrate_one(
    session: aiohttp.ClientSession,
    entry: Mapping[str, Any],
    limiter: _DomainRateLimiter,
    robots_cache: _RobotsCache,
    *,
    partial_word_threshold: int,
) -> dict[str, Any]:
    output: dict[str, Any] = dict(entry)
    output.update(_blank_originary_fields())

    url = entry.get("url")
    # Outlet/country enrichment happens before any network call so that
    # failed fetches still carry resolved metadata downstream. The input
    # dict's ``country`` is used as a defence-in-depth fallback when the
    # URL hostname is missing or the registry has no entry.
    if isinstance(url, str) and url:
        registry_entry = lookup_outlet(url)
        if registry_entry:
            output["outlet"] = registry_entry.get("outlet") or output.get("outlet")
            resolved_country = registry_entry.get("country")
            if resolved_country:
                output["country"] = resolved_country
    if not output.get("country"):
        output["country"] = "unknown"

    # URL-pattern date is the weakest signal but works even on fetch
    # failures. The success branch upgrades to trafilatura/Last-Modified
    # when those are stronger.
    if isinstance(url, str) and url:
        url_date = _extract_date_from_url(url)
        if url_date:
            output["published_date"] = url_date

    if not isinstance(url, str) or not url:
        output["status"] = "connection_error"
        output["error"] = "invalid_url: missing or non-string"
        return output

    try:
        parts = urlsplit(url)
        domain = (parts.hostname or "").lower()
    except Exception as exc:
        output["status"] = "connection_error"
        output["error"] = f"invalid_url: {type(exc).__name__}: {exc}"
        return output

    if not domain or parts.scheme not in {"http", "https"}:
        output["status"] = "connection_error"
        output["error"] = "invalid_url: unsupported scheme or no host"
        return output

    start_mono = time.monotonic()

    # robots.txt check (cached per origin for the duration of the call).
    try:
        allowed = await robots_cache.is_allowed(session, url, limiter, domain)
    except Exception as exc:  # Defensive — cache itself should not raise.
        logger.warning("robots cache error for %s: %s", domain, exc)
        allowed = True

    if not allowed:
        output["status"] = "robots_disallowed"
        output["error"] = "disallowed by robots.txt"
        output["fetch_duration_ms"] = int((time.monotonic() - start_mono) * 1000)
        return output

    # Main fetch.
    await limiter.acquire(domain)
    status_code: int | None = None
    charset: str | None = None
    raw: bytes = b""
    last_modified: str | None = None
    try:
        async with session.get(
            url,
            allow_redirects=True,
            max_redirects=MAX_REDIRECTS,
        ) as response:
            status_code = response.status
            charset = response.charset
            raw = await response.read()
            last_modified = response.headers.get("Last-Modified")
    except asyncio.TimeoutError:
        output["status"] = "timeout"
        output["error"] = "request exceeded timeout"
        output["fetch_duration_ms"] = int((time.monotonic() - start_mono) * 1000)
        return output
    except (aiohttp.ClientError, OSError, ssl.SSLError) as exc:
        output["status"] = "connection_error"
        output["error"] = f"{type(exc).__name__}: {exc}".strip()
        output["fetch_duration_ms"] = int((time.monotonic() - start_mono) * 1000)
        return output

    body = _decode(raw, charset)

    if status_code in (403, 429):
        output["status"] = "bot_blocked"
        output["error"] = f"HTTP {status_code}"
    elif status_code is not None and 400 <= status_code < 600:
        output["status"] = "http_error"
        output["error"] = f"HTTP {status_code}"
    elif _looks_like_bot_challenge(body):
        output["status"] = "bot_blocked"
        output["error"] = "bot-challenge markers in response body"
    else:
        try:
            # Pass the RAW BYTES, not the decoded str: trafilatura runs its own
            # bytes-level charset detection (BOM / <meta> / statistical), so a
            # <meta>-only windows-1256 / TIS-620 page extracts as legible text
            # instead of latin-1 mojibake (CODE-REVIEW-2026-07-02 H6). `body`
            # (decoded via the improved _decode above) is still used for the
            # ASCII bot-challenge markers and date-meta scan.
            extracted = trafilatura.extract(raw) or ""
        except Exception as exc:
            logger.warning("trafilatura error for %s: %s", url, exc)
            extracted = ""
        word_count = _count_words(extracted)
        if word_count >= partial_word_threshold:
            output["status"] = "success"
            output["extracted_text"] = extracted
            output["word_count"] = word_count
        else:
            output["status"] = "partial"
            output["extracted_text"] = extracted or None
            output["word_count"] = word_count
            if not extracted:
                output["error"] = "empty extraction"
            else:
                output["error"] = (
                    f"word_count {word_count} below threshold {partial_word_threshold}"
                )

    # Pubdate extraction is best-effort and runs whenever we have an HTML
    # body to inspect — including ``partial`` and ``bot_blocked`` outcomes
    # where the body still contains JSON-LD / og:published_time tags. The
    # URL fall-back inside ``_extract_published_date`` covers the cases
    # where no body was retrieved at all.
    output["published_date"] = _extract_published_date(body, url, last_modified)

    output["fetch_duration_ms"] = int((time.monotonic() - start_mono) * 1000)
    return output


# ---------- public API ----------

async def hydrate_urls(
    entries: Iterable[Mapping[str, Any]],
    *,
    user_agent: str = DEFAULT_USER_AGENT,
    per_domain_rate_limit_s: float = DEFAULT_PER_DOMAIN_RATE_LIMIT_S,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    partial_word_threshold: int = DEFAULT_PARTIAL_WORD_THRESHOLD,
) -> list[dict[str, Any]]:
    """Fetch and extract full-text for each input URL.

    Args:
        entries: Iterable of input dicts. Each must contain at least ``url``,
            ``outlet``, ``language``, ``country``. Any additional keys pass
            through to the output unchanged.
        user_agent: UA string sent on every request.
        per_domain_rate_limit_s: Minimum seconds between successive requests
            to the same host.
        timeout_s: Total per-request timeout (applies to both robots.txt and
            the article fetch).
        partial_word_threshold: Word-count cutoff between ``success`` and
            ``partial``. Extractions at or above this count classify as
            ``success``; below classify as ``partial``.

    Returns:
        A list of dicts, one per input, in the same order. Each output dict
        contains all input keys plus these originary fields:

        - ``status`` (str): one of the seven values in ``STATUS_VALUES``.
        - ``extracted_text`` (str | None): trafilatura output when present.
        - ``word_count`` (int): word count of ``extracted_text`` (whitespace split;
          two characters per word for mostly-CJK text)
          (0 when no text was extracted).
        - ``error`` (str | None): short failure description, or ``None`` on
          success.
        - ``fetch_duration_ms`` (int): wall-clock ms for this URL's full
          fetch-and-extract step, including any rate-limit wait.

    Per-URL exceptions never propagate — failures are classified. The only
    way this function raises is if ``aiohttp`` itself fails to construct a
    session, which would be a programming or environment error.
    """
    entries_list = [dict(e) for e in entries]
    if not entries_list:
        return []

    limiter = _DomainRateLimiter(per_domain_rate_limit_s)
    robots_cache = _RobotsCache(
        user_agent=user_agent,
        fetch_timeout_s=min(ROBOTS_FETCH_TIMEOUT_S, timeout_s),
    )

    # Permissive SSL — see module docstring.
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    connector = aiohttp.TCPConnector(ssl=ssl_ctx, limit=0, limit_per_host=0)
    timeout = aiohttp.ClientTimeout(total=timeout_s)
    headers = {"User-Agent": user_agent, "Accept": "*/*"}

    async with aiohttp.ClientSession(
        timeout=timeout,
        headers=headers,
        connector=connector,
    ) as session:
        tasks = [
            _hydrate_one(
                session,
                entry,
                limiter,
                robots_cache,
                partial_word_threshold=partial_word_threshold,
            )
            for entry in entries_list
        ]
        return await asyncio.gather(*tasks)

"""Turn what a user gives us (an article URL, an RSS feed, or pasted text) into Articles.

Fetching is guarded: only http(s), only public addresses (checked on every redirect), a size
cap, and a timeout, because a public deploy fetches URLs anyone types in and runs next to
the graph database.
"""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import socket
from datetime import UTC, datetime
from urllib.parse import urljoin, urlparse

import httpx

from bench.data import Article

MAX_BYTES = 3_000_000
MAX_REDIRECTS = 5
MIN_TEXT_CHARS = 200
MAX_BODY_CHARS = 40_000  # about 10k tokens: one long feature, and a cap on ingest cost
USER_AGENT = "Mozilla/5.0 (compatible; Wirepath/0.1; +https://github.com/saurav-shakya/hydradb-hack)"


class SourceError(ValueError):
    """The input cannot become an article; the message is safe to show the user."""


async def _check_public(url: str) -> None:
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SourceError("only http and https links can be added")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SourceError(f"could not resolve {parts.hostname}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise SourceError("that address is not on the public internet")


async def fetch(url: str, client: httpx.AsyncClient | None = None) -> tuple[str, bytes]:
    """GET a public URL; returns (final URL, body)."""
    own = client is None
    client = client or httpx.AsyncClient(timeout=20, headers={"user-agent": USER_AGENT})
    try:
        for _ in range(MAX_REDIRECTS + 1):
            await _check_public(url)
            async with client.stream("GET", url, follow_redirects=False) as res:
                if res.is_redirect and "location" in res.headers:
                    url = urljoin(url, res.headers["location"])
                    continue
                if res.status_code >= 400:
                    raise SourceError(f"{urlparse(url).hostname} answered HTTP {res.status_code}")
                body = b""
                async for part in res.aiter_bytes():
                    body += part
                    if len(body) > MAX_BYTES:
                        raise SourceError("the page is larger than 3 MB")
                return url, body
        raise SourceError("too many redirects")
    except httpx.HTTPError as exc:
        raise SourceError(f"could not fetch the page ({type(exc).__name__})") from exc
    finally:
        if own:
            await client.aclose()


def _iso(value: str | None) -> str | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat()


def today() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def article_from_html(url: str, html: bytes, *, fallback_date: str | None = None) -> Article:
    import trafilatura

    doc = trafilatura.bare_extraction(html.decode("utf-8", "replace"), url=url, with_metadata=True, include_comments=False)
    if doc is None:
        raise SourceError("no article text found on that page")
    meta = doc if isinstance(doc, dict) else doc.as_dict()
    text = (meta.get("text") or "").strip()
    if len(text) < MIN_TEXT_CHARS:
        raise SourceError("the page has too little article text (is it behind a paywall or login?)")
    return Article(
        id=url,
        title=(meta.get("title") or urlparse(url).path.rsplit("/", 1)[-1] or url).strip(),
        author=(meta.get("author") or "").strip(),
        source=(meta.get("sitename") or meta.get("hostname") or urlparse(url).hostname or "web").strip(),
        published_at=_iso(meta.get("date")) or fallback_date or today(),
        category=(meta.get("categories") or [""])[0] if isinstance(meta.get("categories"), list) else "",
        body=text[:MAX_BODY_CHARS],
    )


async def from_url(url: str) -> Article:
    final, body = await fetch(url.strip())
    return article_from_html(final, body)


async def from_feed(url: str, limit: int = 10) -> list[Article | SourceError]:
    """The newest `limit` items of an RSS or Atom feed, each fetched as an article."""
    import feedparser

    _, body = await fetch(url.strip())
    feed = feedparser.parse(body)
    if not feed.entries:
        raise SourceError("no items found; is that an RSS or Atom feed?")
    out: list[Article | SourceError] = []
    async with httpx.AsyncClient(timeout=20, headers={"user-agent": USER_AGENT}) as client:

        async def one(entry) -> Article | SourceError:
            link = entry.get("link")
            if not link:
                return SourceError("feed item has no link")
            published = entry.get("published_parsed") or entry.get("updated_parsed")
            date = datetime(*published[:6], tzinfo=UTC).isoformat() if published else None
            try:
                final, html = await fetch(link, client)
                return article_from_html(final, html, fallback_date=date)
            except SourceError as exc:
                return SourceError(f"{link}: {exc}")

        out = await asyncio.gather(*(one(e) for e in feed.entries[:limit]))
    return list(out)


def from_text(text: str, *, title: str | None = None, source: str | None = None,
              published_at: str | None = None) -> Article:
    body = text.strip()
    if len(body) < MIN_TEXT_CHARS:
        raise SourceError(f"paste at least {MIN_TEXT_CHARS} characters")
    first = body.splitlines()[0].strip()
    title = (title or first[:120]).strip()
    if not title:
        raise SourceError("give the text a title")
    if body.startswith(first) and title == first[:120]:
        body = body[len(first):].strip() or body
    return Article(
        id="text:" + hashlib.sha256(body.encode()).hexdigest()[:16],
        title=title,
        author="",
        source=(source or "Pasted text").strip(),
        published_at=_iso(published_at) or today(),
        category="",
        body=body[:MAX_BODY_CHARS],
    )

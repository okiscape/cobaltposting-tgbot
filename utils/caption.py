"""Fetch original post text for Telegram <blockquote> captions."""

from __future__ import annotations

import asyncio
import html
import json
import re
from typing import Optional
from urllib.parse import quote

import aiohttp

from utils.parser import UrlMeta
from utils.shortcuts import escapeHtml

_MAX_QUOTE = 900
_OG_RE = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:description|twitter:description|description)["\'][^>]*>',
    re.I,
)
_OG_CONTENT_RE = re.compile(r'content=["\'](.*?)["\']', re.I | re.S)
_TIMEOUT = aiohttp.ClientTimeout(total=8)
_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


def _clean(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip()
    return text or None


def _truncate(text: str, limit: int = _MAX_QUOTE) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def format_post_caption(meta: UrlMeta, post_text: Optional[str]) -> str:
    if meta.publisher:
        head = meta.format(
            '<a href="{post_url}">&gt; {service_lower}/{publisher}</a>'
        )
    else:
        head = meta.format('<a href="{post_url}">&gt; {service_lower}</a>')

    post_text = _clean(post_text)
    if not post_text:
        return head

    post_text = _truncate(post_text)
    tag = "blockquote expandable" if len(post_text) > 150 else "blockquote"
    return f"<{tag}>{escapeHtml(post_text)}</blockquote>\n{head}"


def _og_from_html(raw: str) -> Optional[str]:
    for tag in _OG_RE.findall(raw):
        m = _OG_CONTENT_RE.search(tag)
        if m:
            return _clean(m.group(1))
    return None


async def _get_json(session: aiohttp.ClientSession, url: str, **kwargs) -> Optional[dict]:
    async with session.get(url, timeout=_TIMEOUT, **kwargs) as resp:
        if resp.status != 200:
            return None
        return await resp.json(content_type=None)


async def _get_text(session: aiohttp.ClientSession, url: str, **kwargs) -> Optional[str]:
    headers = {"User-Agent": _BROWSER_UA, **(kwargs.pop("headers", {}) or {})}
    async with session.get(url, timeout=_TIMEOUT, headers=headers, **kwargs) as resp:
        if resp.status != 200:
            return None
        return await resp.text()


async def _tiktok(session: aiohttp.ClientSession, url: str) -> Optional[str]:
    data = await _get_json(
        session,
        f"https://www.tiktok.com/oembed?url={quote(url, safe='')}",
        headers={"User-Agent": _BROWSER_UA},
    )
    if not data:
        return None
    return _clean(data.get("title"))


async def _youtube(session: aiohttp.ClientSession, url: str) -> Optional[str]:
    data = await _get_json(
        session,
        f"https://www.youtube.com/oembed?url={quote(url, safe='')}&format=json",
        headers={"User-Agent": _BROWSER_UA},
    )
    if not data:
        return None
    return _clean(data.get("title"))


async def _twitter(session: aiohttp.ClientSession, meta: UrlMeta) -> Optional[str]:
    tweet_id = meta.video_id
    if not tweet_id:
        return None
    data = await _get_json(
        session,
        f"https://api.fxtwitter.com/status/{tweet_id}",
        headers={"User-Agent": _BROWSER_UA},
    )
    if not data:
        return None
    tweet = data.get("tweet") or {}
    return _clean(tweet.get("text") or tweet.get("full_text"))


async def _reddit(session: aiohttp.ClientSession, meta: UrlMeta) -> Optional[str]:
    url = (meta.post_url or meta.url).rstrip("/") + ".json"
    data = await _get_json(
        session,
        url,
        headers={"User-Agent": "cobaltpostbot/1.0"},
    )
    if not data or not isinstance(data, list):
        return None
    try:
        post = data[0]["data"]["children"][0]["data"]
    except (KeyError, IndexError, TypeError):
        return None
    title = _clean(post.get("title"))
    body = _clean(post.get("selftext"))
    if title and body:
        return f"{title}\n\n{body}"
    return title or body


async def _bluesky(session: aiohttp.ClientSession, meta: UrlMeta) -> Optional[str]:
    if not meta.publisher_name or not meta.video_id:
        return None
    uri = f"at://{meta.publisher_name}/app.bsky.feed.post/{meta.video_id}"
    data = await _get_json(
        session,
        "https://public.api.bsky.app/xrpc/app.bsky.feed.getPostThread"
        f"?uri={quote(uri, safe='')}&depth=0",
        headers={"User-Agent": _BROWSER_UA},
    )
    if not data:
        return None
    try:
        record = data["thread"]["post"]["record"]
    except (KeyError, TypeError):
        return None
    return _clean(record.get("text"))


async def _instagram(session: aiohttp.ClientSession, meta: UrlMeta) -> Optional[str]:
    url = meta.post_url or meta.url
    raw = await _get_text(
        session,
        url,
        headers={"User-Agent": "facebookexternalhit/1.1"},
    )
    desc = _og_from_html(raw or "")
    if not desc:
        return None
    m = re.search(r'on Instagram:\s*"(.*)"', desc, re.S)
    if m:
        return _clean(m.group(1))
    return desc


async def _og(session: aiohttp.ClientSession, url: str) -> Optional[str]:
    raw = await _get_text(session, url)
    return _og_from_html(raw or "")


async def fetch_post_caption(
    session: aiohttp.ClientSession, meta: UrlMeta
) -> Optional[str]:
    url = meta.post_url or meta.url
    service = meta.service_lower
    try:
        if service == "tiktok":
            return await _tiktok(session, url)
        if service == "youtube":
            return await _youtube(session, url)
        if service == "x":
            return await _twitter(session, meta)
        if service == "reddit":
            return await _reddit(session, meta)
        if service == "bluesky":
            return await _bluesky(session, meta)
        if service == "instagram":
            return await _instagram(session, meta)
        return await _og(session, url)
    except (aiohttp.ClientError, asyncio.TimeoutError, json.JSONDecodeError):
        return None
    except Exception:
        return None

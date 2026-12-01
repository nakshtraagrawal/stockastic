"""NSE corporate announcements RSS (public, no key). Used in every data mode."""
import hashlib
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import feedparser
import httpx

from app.data import cache, instruments
from app.data.base import NewsItem

log = logging.getLogger(__name__)
RSS_URL = "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml"
IST = ZoneInfo("Asia/Kolkata")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/128.0 Safari/537.36",
    "Accept": "application/rss+xml,application/xml;q=0.9,*/*;q=0.8",
}


def _parse_pubdate(s: str) -> datetime:
    for fmt in ("%d-%b-%Y %H:%M:%S", "%a, %d %b %Y %H:%M:%S %z"):
        try:
            dt = datetime.strptime(s.strip(), fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            return dt.astimezone(timezone.utc)
        except ValueError:
            continue
    return datetime.now(timezone.utc)


def parse_feed(xml: str | bytes, universe_only: bool = True) -> list[NewsItem]:
    feed = feedparser.parse(xml)
    items: list[NewsItem] = []
    for e in feed.entries:
        title = e.get("title", "")
        desc = e.get("description", "") or e.get("summary", "")
        symbol = instruments.match_company(title, exact=True)
        if universe_only and not symbol:
            continue
        subject = desc.split("|SUBJECT:", 1)[-1].strip() if "|SUBJECT:" in desc else desc.strip()
        items.append(NewsItem(
            source="nse_filing", symbol=symbol,
            headline=f"{title.strip()}: {subject[:200]}",
            body=desc.strip(), url=e.get("link", ""),
            published_at=_parse_pubdate(e.get("published", "") or e.get("pubDate", "")),
        ))
    return items


def fetch_filings() -> list[NewsItem]:
    """Poll at most once per minute (cached). Returns [] on network failure (logged)."""
    def _fetch():
        try:
            r = httpx.get(RSS_URL, headers=HEADERS, timeout=20, follow_redirects=True)
            r.raise_for_status()
            return parse_feed(r.content)
        except Exception as exc:  # network / NSE blocking -> no events, never fake ones
            log.warning("NSE RSS fetch failed: %s", exc)
            return []
    return cache.cached("nse_rss", 60, _fetch)


def item_hash(item: NewsItem) -> str:
    return hashlib.sha256(f"{item.source}|{item.headline}|{item.url}".encode()).hexdigest()[:32]

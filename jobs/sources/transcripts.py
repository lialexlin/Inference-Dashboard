from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from jobs.io import write_json

log = logging.getLogger(__name__)

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
BASE = "https://earningscalls.dev"

ADR_MAP: dict[str, str] = {
}

MAX_AGE_DAYS = 400


@dataclass
class TranscriptResult:
    fetched: list[dict] = field(default_factory=list)
    cached: list[str] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)
    rate_limited: list[str] = field(default_factory=list)
    unmapped: list[str] = field(default_factory=list)


def _resolve_symbol(ticker: str) -> str | None:
    if "." not in ticker:
        return ticker
    return ADR_MAP.get(ticker)


def _latest_call_id(session, symbol: str) -> tuple[int | None, int]:
    r = session.get(f"{BASE}/transcripts/{symbol}", allow_redirects=False, timeout=15)
    if r.status_code == 302:
        loc = r.headers.get("Location", "")
        m = re.search(r"/transcript/(\d+)", loc)
        if m:
            return int(m.group(1)), 302
    return None, r.status_code


def _parse_transcript_page(html: str) -> dict:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")

    h1 = soup.find("h1")
    company = h1.get_text(strip=True) if h1 else None
    h2 = soup.find("h2")
    call_type = h2.get_text(strip=True) if h2 else None
    if call_type and company and call_type.startswith(company):
        call_type = call_type[len(company):].lstrip(" -–—,").strip()
        if "," in call_type:
            parts = [p.strip() for p in call_type.split(",")]
            for part in parts:
                if "Call" in part or "Earnings" in part:
                    call_type = part
                    break

    info: dict[str, str] = {}
    for item in soup.select(".info-item"):
        label = item.select_one(".label")
        value = item.select_one(".value")
        if label and value:
            info[label.get_text(strip=True).rstrip(":").lower()] = value.get_text(strip=True)

    iso_date = None
    raw_date = info.get("date")
    if raw_date:
        for fmt in ("%A, %B %d, %Y", "%B %d, %Y", "%Y-%m-%d"):
            try:
                iso_date = datetime.strptime(raw_date.strip(), fmt).date().isoformat()
                break
            except ValueError:
                continue

    segments: list[dict] = []
    for seg in soup.select(".speaker-segment"):
        name_el = seg.select_one(".speaker-name")
        role_el = seg.select_one(".speaker-role")
        text_el = seg.select_one(".speaker-text")
        if not text_el:
            continue
        segments.append({
            "speaker": name_el.get_text(strip=True) if name_el else None,
            "role": role_el.get_text(strip=True) if role_el else None,
            "text": text_el.get_text(" ", strip=True),
        })

    return {
        "company": company,
        "call_type": call_type,
        "date": iso_date,
        "raw_date": raw_date,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "segments": segments,
        "word_count": sum(len(s["text"].split()) for s in segments),
    }


def _store_path(data_dir: Path, ticker: str, call_id: int) -> Path:
    safe = ticker.replace("/", "_").replace(":", "_")
    return data_dir / f"{safe}-{call_id}.json"


def fetch(
    tickers: list[str],
    data_dir: Path,
    sleep_between: float = 2.5,
    max_429_retries: int = 2,
) -> TranscriptResult:
    import requests

    data_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})

    result = TranscriptResult()
    cutoff = datetime.now(timezone.utc).date().toordinal() - MAX_AGE_DAYS

    for ticker in tickers:
        symbol = _resolve_symbol(ticker)
        if symbol is None:
            result.unmapped.append(ticker)
            log.debug("Skip %s (no ADR mapping)", ticker)
            continue

        call_id: int | None = None
        for attempt in range(max_429_retries + 1):
            try:
                call_id, status = _latest_call_id(session, symbol)
            except Exception as e:
                result.errors[ticker] = f"probe failed: {e}"
                log.warning("FAIL transcripts %s: %s", ticker, e)
                break
            if call_id is not None:
                break
            if status == 429:
                wait = sleep_between * (attempt + 2)
                log.info("RATE_LIMIT %s — sleeping %.1fs", ticker, wait)
                time.sleep(wait)
                continue
            if status == 404:
                result.errors[ticker] = "not found on earningscalls.dev"
                break
            result.errors[ticker] = f"http {status}"
            break

        if call_id is None:
            if ticker not in result.errors:
                result.rate_limited.append(ticker)
            time.sleep(sleep_between)
            continue

        out_path = _store_path(data_dir, ticker, call_id)
        if out_path.exists():
            result.cached.append(ticker)
            log.debug("CACHED %s call_id=%d", ticker, call_id)
            time.sleep(sleep_between)
            continue

        try:
            r = session.get(f"{BASE}/transcript/{call_id}", timeout=20)
            if r.status_code != 200:
                result.errors[ticker] = f"transcript page http {r.status_code}"
                time.sleep(sleep_between)
                continue
            parsed = _parse_transcript_page(r.text)
        except Exception as e:
            result.errors[ticker] = f"parse failed: {e}"
            log.warning("FAIL transcripts parse %s: %s", ticker, e)
            time.sleep(sleep_between)
            continue

        if not parsed.get("date"):
            log.info("NODATE %s call_id=%d — unparseable date, skipping write", ticker, call_id)
            time.sleep(sleep_between)
            continue
        try:
            d = datetime.strptime(parsed["date"], "%Y-%m-%d").date()
            if d.toordinal() < cutoff:
                log.info("STALE %s call_id=%d date=%s — skipping write", ticker, call_id, parsed["date"])
                time.sleep(sleep_between)
                continue
        except ValueError:
            pass

        entry = {
            "ticker": ticker,
            "symbol_used": symbol,
            "call_id": call_id,
            "source": "earningscalls.dev",
            "url": f"{BASE}/transcript/{call_id}",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            **parsed,
        }

        write_json(out_path, entry)
        result.fetched.append(entry)
        log.info("OK transcripts %s: call_id=%d, %s, %d segments, %d words",
                 ticker, call_id, parsed.get("call_type") or "?",
                 len(parsed.get("segments") or []), parsed.get("word_count") or 0)

        time.sleep(sleep_between)

    return result


def build_index(data_dir: Path) -> dict:
    import json
    by_ticker: dict[str, list[dict]] = {}
    if not data_dir.exists():
        return {"by_ticker": {}, "total_calls": 0, "tickers_covered": 0}
    for p in sorted(data_dir.glob("*.json")):
        try:
            entry = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            log.warning("Skip unreadable transcript %s: %s", p.name, e)
            continue
        t = entry.get("ticker")
        if not t:
            continue
        by_ticker.setdefault(t, []).append({
            "call_id": entry.get("call_id"),
            "call_type": entry.get("call_type"),
            "date": entry.get("date"),
            "url": entry.get("url"),
            "segments": len(entry.get("segments") or []),
            "word_count": entry.get("word_count"),
            "source": entry.get("source"),
        })
    for t, calls in by_ticker.items():
        calls.sort(key=lambda c: c.get("date") or "", reverse=True)
    return {
        "by_ticker": by_ticker,
        "total_calls": sum(len(v) for v in by_ticker.values()),
        "tickers_covered": len(by_ticker),
    }

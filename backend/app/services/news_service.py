from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import html
import json
import re
import xml.etree.ElementTree as ET

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import NewsArticle, SentimentResult

_POSITIVE_LEXICON = {
    'surge': 1.2, 'rally': 1.2, 'bullish': 1.4, 'gain': 0.9, 'gains': 0.9, 'approval': 1.3,
    'approved': 1.3, 'adoption': 1.1, 'inflow': 1.2, 'inflows': 1.2, 'record': 0.8,
    'breakout': 1.1, 'growth': 0.9, 'upgrade': 1.0, 'partnership': 1.0, 'accumulation': 1.0,
    'recovery': 1.0, 'rebound': 1.0, 'outperform': 1.1, 'institutional': 0.8, 'etf': 0.6,
}
_NEGATIVE_LEXICON = {
    'crash': 1.5, 'plunge': 1.4, 'bearish': 1.4, 'hack': 1.6, 'hacked': 1.6, 'exploit': 1.5,
    'fraud': 1.6, 'lawsuit': 1.3, 'sec': 0.5, 'ban': 1.4, 'outflow': 1.2, 'outflows': 1.2,
    'liquidation': 1.3, 'liquidations': 1.3, 'drop': 0.9, 'decline': 0.9, 'slump': 1.2,
    'bankruptcy': 1.7, 'insolvency': 1.7, 'warning': 0.8, 'selloff': 1.3, 'scam': 1.6,
}


def _sanitize_text(raw: str, max_len: int = 800) -> str:
    no_tags = re.sub(r'<[^>]+>', ' ', raw or '')
    cleaned = html.unescape(no_tags)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    return cleaned[:max_len]


def score_financial_sentiment(title: str, summary: str) -> tuple[str, float, str]:
    text = f'{title} {summary}'.lower()
    tokens = re.findall(r'[a-z]+', text)
    if not tokens:
        return 'neutral', 0.0, 'lexicon-fin-v1'
    pos = sum(_POSITIVE_LEXICON.get(t, 0.0) for t in tokens)
    neg = sum(_NEGATIVE_LEXICON.get(t, 0.0) for t in tokens)
    raw = (pos - neg) / max(1.0, (pos + neg + 1.5))
    score = round(max(-1.0, min(1.0, raw)), 3)
    if score >= 0.15:
        label = 'positive'
    elif score <= -0.15:
        label = 'negative'
    else:
        label = 'neutral'
    return label, score, 'lexicon-fin-v1'


def fetch_and_analyze_news(db: Session, limit: int = 20, force_refresh: bool = False) -> dict:
    now = datetime.now(timezone.utc)
    existing = db.scalars(
        select(NewsArticle).order_by(NewsArticle.published_at.desc()).limit(limit)
    ).all()

    if existing and not force_refresh:
        newest_fetch = max(
            (a.fetched_at.replace(tzinfo=timezone.utc) if a.fetched_at.tzinfo is None else a.fetched_at)
            for a in existing
        )
        if (now - newest_fetch) <= timedelta(minutes=15):
            return _format_news_response(existing, status='cached', fetched_at=newest_fetch)

    settings = get_settings()
    articles_raw: list[dict] = []
    source_label = 'cryptocompare'
    warning: str | None = None

    try:
        if settings.cryptopanic_api_key:
            source_label = 'cryptopanic'
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(
                    'https://cryptopanic.com/api/v1/posts/',
                    params={'auth_token': settings.cryptopanic_api_key, 'public': 'true', 'kind': 'news'},
                )
            resp.raise_for_status()
            for item in resp.json().get('results', [])[:limit]:
                articles_raw.append({
                    'external_id': f"cp-{item.get('id')}",
                    'title': item.get('title', ''),
                    'source': (item.get('source') or {}).get('title', 'CryptoPanic'),
                    'author': None,
                    'url': item.get('url', ''),
                    'summary': item.get('title', ''),
                    'published_at': datetime.fromisoformat(str(item['published_at']).replace('Z', '+00:00')),
                    'currencies': [c.get('code', '').upper() for c in item.get('currencies', []) if c.get('code')],
                })
        else:
            source_label = 'coindesk_rss'
            rss_urls = [
                ('CoinDesk', 'https://www.coindesk.com/arc/outboundfeeds/rss/'),
                ('Cointelegraph', 'https://cointelegraph.com/rss'),
            ]
            with httpx.Client(timeout=10.0, follow_redirects=True, headers={'User-Agent': 'CryptoVision/1.0'}) as client:
                for feed_name, feed_url in rss_urls:
                    try:
                        resp = client.get(feed_url)
                        if resp.status_code != 200:
                            continue
                        root = ET.fromstring(resp.text)
                        for item_el in root.findall('.//item')[:limit]:
                            title_txt = item_el.findtext('title') or ''
                            link_txt = item_el.findtext('link') or ''
                            desc_txt = item_el.findtext('description') or ''
                            pub_txt = item_el.findtext('pubDate') or ''
                            author_txt = item_el.findtext('{http://purl.org/dc/elements/1.1/}creator') or item_el.findtext('author')
                            try:
                                pub_dt = parsedate_to_datetime(pub_txt).astimezone(timezone.utc) if pub_txt else now
                            except Exception:
                                pub_dt = now
                            articles_raw.append({
                                'external_id': f"rss-{sha256(link_txt.encode('utf-8')).hexdigest()[:24]}",
                                'title': title_txt,
                                'source': feed_name,
                                'author': author_txt,
                                'url': link_txt,
                                'summary': desc_txt or title_txt,
                                'published_at': pub_dt,
                                'currencies': [],
                            })
                        if articles_raw:
                            break
                    except Exception:
                        continue
            if not articles_raw:
                raise RuntimeError('Public crypto RSS feeds returned no articles.')

        for item in articles_raw:
            title = _sanitize_text(item['title'], 380)
            summary = _sanitize_text(item['summary'], 600)
            url = str(item['url']).strip()
            if not title or not url.startswith(('http://', 'https://')):
                continue
            ext_id = item['external_id'] or sha256(url.encode('utf-8')).hexdigest()[:32]
            existing_row = db.scalar(
                select(NewsArticle).where((NewsArticle.external_id == ext_id) | (NewsArticle.url == url))
            )
            if existing_row is None:
                article = NewsArticle(
                    external_id=ext_id,
                    title=title,
                    source=_sanitize_text(item['source'], 110),
                    author=_sanitize_text(item['author'], 110) if item['author'] else None,
                    url=url[:990],
                    summary=summary,
                    published_at=item['published_at'],
                    currencies_json=json.dumps(item['currencies']),
                    fetched_at=now,
                )
                db.add(article)
                db.flush()
                label, score, model_name = score_financial_sentiment(title, summary)
                db.add(
                    SentimentResult(
                        article_id=article.id,
                        label=label,
                        score=score,
                        model_name=model_name,
                        analyzed_at=now,
                    )
                )
        db.commit()
    except Exception as exc:
        db.rollback()
        warning = f'News provider refresh failed ({exc}).'
        if existing:
            return _format_news_response(existing, status='stale', fetched_at=now, warning=warning)
        return {
            'status': 'unavailable',
            'source': source_label,
            'fetched_at': None,
            'warning': warning,
            'summary': {'positive': 0, 'negative': 0, 'neutral': 0, 'avg_score': 0.0},
            'articles': [],
        }

    refreshed = db.scalars(select(NewsArticle).order_by(NewsArticle.published_at.desc()).limit(limit)).all()
    return _format_news_response(refreshed, status='live', fetched_at=now, source=source_label)


def _format_news_response(
    articles: list[NewsArticle],
    status: str,
    fetched_at: datetime,
    source: str = 'cryptocompare',
    warning: str | None = None,
) -> dict:
    formatted: list[dict] = []
    counts = {'positive': 0, 'negative': 0, 'neutral': 0}
    scores: list[float] = []
    for art in articles:
        sent = art.sentiment
        label = sent.label if sent else 'neutral'
        score = float(sent.score) if sent else 0.0
        counts[label] = counts.get(label, 0) + 1
        scores.append(score)
        try:
            currencies = json.loads(art.currencies_json)
        except Exception:
            currencies = []
        formatted.append({
            'id': art.id,
            'title': art.title,
            'source': art.source,
            'author': art.author,
            'url': art.url,
            'summary': art.summary,
            'published_at': art.published_at.isoformat(),
            'currencies': currencies,
            'sentiment': {
                'label': label,
                'score': score,
                'model': sent.model_name if sent else 'lexicon-fin-v1',
            },
        })

    return {
        'status': status,
        'source': source,
        'fetched_at': fetched_at.isoformat(),
        'warning': warning,
        'summary': {
            'positive': counts['positive'],
            'negative': counts['negative'],
            'neutral': counts['neutral'],
            'avg_score': round(sum(scores) / len(scores), 3) if scores else 0.0,
        },
        'articles': formatted,
    }

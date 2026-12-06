from datetime import datetime, timezone
import json

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings, is_placeholder_secret
from app.core.logging_config import get_logger
from app.integrations.market import fetch_market_snapshots

logger = get_logger('assistant')
from app.models import AssistantMessage, Portfolio, User
from app.services.ml_service import generate_asset_prediction
from app.services.news_service import fetch_and_analyze_news
from app.services.optimizer_service import optimize_portfolio
from app.services.portfolio_service import build_portfolio_summary
from app.services.risk_service import compute_portfolio_risk


def run_portfolio_doctor(portfolio: Portfolio, user: User, db: Session) -> dict:
    summary = build_portfolio_summary(portfolio, user, db, target_currency=user.currency)
    holdings = summary['holdings']
    if not holdings:
        return {
            'portfolio_id': portfolio.id,
            'status': 'empty',
            'health_grade': 'N/A',
            'observations': [
                {
                    'severity': 'info',
                    'title': 'No holdings recorded yet',
                    'detail': 'Record your first buy or transfer transaction to run Portfolio Doctor diagnostics.',
                }
            ],
            'recommendations': ['Create transactions in your portfolio before evaluating concentration, volatility, and drawdown.'],
            'metrics_snapshot': None,
        }

    risk = compute_portfolio_risk(portfolio, user, db, window_days=90)
    metrics = risk.get('metrics') or {}
    observations: list[dict] = []
    recommendations: list[str] = []

    top_holding = holdings[0]
    top_weight = float(top_holding['allocation_pct'])
    if top_weight >= 65.0:
        observations.append({
            'severity': 'warning',
            'title': f'High single-asset concentration ({top_holding["symbol"]})',
            'detail': f'{top_holding["symbol"]} accounts for {top_weight:.1f}% of total portfolio value (HHI={metrics.get("hhi_concentration")}).',
        })
        recommendations.append(f'Review whether {top_holding["symbol"]} exposure above 60% matches your risk tolerance; test rebalancing in Portfolio Optimizer.')
    elif len(holdings) >= 3 and top_weight < 50.0:
        observations.append({
            'severity': 'good',
            'title': 'Balanced top-position weight',
            'detail': f'Largest holding ({top_holding["symbol"]}) is {top_weight:.1f}% across {len(holdings)} active assets.',
        })

    ann_vol = metrics.get('annualized_volatility_pct')
    if ann_vol is not None and ann_vol > 75.0:
        observations.append({
            'severity': 'warning',
            'title': 'Elevated annualized volatility',
            'detail': f'Trailing 90D annualized volatility is {ann_vol:.1f}%.',
        })
        recommendations.append('Run stress tests in Risk Analysis to measure drawdown sensitivity under 15-20% market shocks.')
    elif ann_vol is not None:
        observations.append({
            'severity': 'info',
            'title': 'Observed historical volatility',
            'detail': f'Trailing 90D annualized volatility is {ann_vol:.1f}%, with max drawdown {metrics.get("max_drawdown_pct")}%.',
        })

    sharpe = metrics.get('sharpe_ratio')
    if sharpe is not None:
        observations.append({
            'severity': 'good' if sharpe >= 1.0 else 'info',
            'title': 'Risk-adjusted return (Sharpe)',
            'detail': f'Trailing 90D Sharpe ratio is {sharpe:.2f} (Sortino: {metrics.get("sortino_ratio")}).',
        })

    div_ratio = metrics.get('diversification_ratio')
    if div_ratio is not None and div_ratio < 1.1 and len(holdings) > 1:
        observations.append({
            'severity': 'warning',
            'title': 'Tightly correlated holdings',
            'detail': f'Diversification ratio is {div_ratio:.2f}, indicating holdings tend to move together.',
        })
        recommendations.append('Inspect the asset correlation heatmap in Risk Analysis to identify overlapping market betas.')

    if not recommendations:
        recommendations.append('Continue monitoring unrealized P&L, alert thresholds, and periodic rebalancing targets.')

    score = int(risk.get('risk_score') or 50)
    grade = 'A' if score < 35 and len(holdings) >= 3 else ('B' if score < 60 else 'C')

    return {
        'portfolio_id': portfolio.id,
        'status': 'computed',
        'health_grade': grade,
        'risk_score': score,
        'observations': observations,
        'recommendations': recommendations,
        'metrics_snapshot': metrics,
        'generated_at': datetime.now(timezone.utc).isoformat(),
    }


def answer_assistant_question(
    question: str,
    portfolio: Portfolio | None,
    user: User,
    db: Session,
) -> dict:
    q = question.strip()
    ql = q.lower()
    tools_used: list[str] = []
    evidence: dict = {}

    if portfolio is not None:
        summary = build_portfolio_summary(portfolio, user, db, target_currency=user.currency)
        tools_used.append('get_portfolio_summary')
        evidence['portfolio_summary'] = {
            'name': summary['portfolio_name'],
            'currency': summary['currency'],
            'total_value': summary['total_value'],
            'invested': summary['invested'],
            'unrealized_pnl': summary['unrealized_pnl'],
            'realized_pnl': summary['realized_pnl'],
            'holdings_count': len(summary['holdings']),
            'top_holdings': [
                {'symbol': h['symbol'], 'allocation_pct': h['allocation_pct'], 'unrealized_pnl_pct': h['unrealized_pnl_pct']}
                for h in summary['holdings'][:5]
            ],
        }
    else:
        summary = None

    if any(w in ql for w in ['risk', 'drawdown', 'volatility', 'sharpe', 'concentrat', 'stress', 'var']) and portfolio is not None:
        risk = compute_portfolio_risk(portfolio, user, db, window_days=90)
        tools_used.append('get_risk_metrics')
        evidence['risk_metrics'] = {
            'risk_score': risk.get('risk_score'),
            'metrics': risk.get('metrics'),
            'stress_tests': risk.get('stress_tests', [])[:3],
        }

    if any(w in ql for w in ['optimiz', 'rebalanc', 'sharpe', 'allocat']) and portfolio is not None:
        opt = optimize_portfolio(portfolio, user, db)
        tools_used.append('get_optimization')
        evidence['optimization'] = {
            'status': opt.get('status'),
            'current': opt.get('current_portfolio'),
            'optimized': opt.get('optimized_portfolio'),
        }

    if any(w in ql for w in ['market', 'btc', 'bitcoin', 'eth', 'ethereum', 'price', 'trend', 'gainer', 'loser']):
        feed = fetch_market_snapshots(db, per_page=10)
        tools_used.append('get_market_overview')
        evidence['market_overview'] = [
            {'symbol': item.symbol, 'price_usd': float(item.price_usd), 'change_24h_pct': item.change_24h_pct}
            for item in feed.items[:6]
        ]

    if any(w in ql for w in ['news', 'sentiment', 'headline']):
        news = fetch_and_analyze_news(db, limit=6)
        tools_used.append('get_news_sentiment')
        evidence['news_sentiment'] = {
            'summary': news.get('summary'),
            'top_titles': [a['title'] for a in news.get('articles', [])[:3]],
        }

    if any(w in ql for w in ['predict', 'forecast', 'tomorrow', '7 day', '30 day']):
        target_asset = 'ethereum' if 'eth' in ql else 'bitcoin'
        horizon = 30 if '30' in ql else (7 if '7' in ql else 1)
        pred = generate_asset_prediction(target_asset, horizon, 'xgboost', db, currency=user.currency)
        tools_used.append('get_prediction')
        evidence['prediction'] = {
            'asset_id': target_asset,
            'horizon_days': horizon,
            'predicted_price': pred.get('predicted_price'),
            'predicted_return_pct': pred.get('predicted_return_pct'),
            'evaluation': pred.get('evaluation'),
        }

    settings = get_settings()
    if not is_placeholder_secret(settings.llm_api_key) and settings.llm_provider.lower() == 'gemini':
        try:
            prompt = (
                'You are Crypto Vision AI Financial Assistant. Answer concisely and accurately using ONLY the verified JSON tool outputs below. '
                'Clearly distinguish verified facts/calculations from experimental ML forecasts, and never give financial guarantees.\n\n'
                f'User question: {q}\n\nVerified tool data:\n{evidence}'
            )
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{settings.llm_model}:generateContent'
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(url, params={'key': settings.llm_api_key}, json={'contents': [{'parts': [{'text': prompt}]}]})
            if resp.status_code == 200:
                candidates = resp.json().get('candidates', [])
                if candidates:
                    text = candidates[0]['content']['parts'][0]['text']
                    disclaimer = 'Grounded in user-scoped backend tools. Forecasts are experimental and not financial advice.'
                    mode = f'llm:{settings.llm_model}'
                    record = _persist_assistant_turn(
                        db=db,
                        user=user,
                        portfolio=portfolio,
                        question=q,
                        answer=text,
                        mode=mode,
                        tools_used=tools_used,
                        disclaimer=disclaimer,
                    )
                    return {
                        'id': record.id,
                        'answer': text,
                        'mode': mode,
                        'tools_used': tools_used,
                        'evidence': evidence,
                        'disclaimer': disclaimer,
                        'created_at': record.created_at.isoformat(),
                    }
        except Exception as exc:
            logger.warning('LLM synthesis fallback triggered: %s', exc)

    # Deterministic grounded synthesis when LLM key is absent or unavailable
    answer_parts: list[str] = []
    if summary:
        if summary['is_empty']:
            answer_parts.append(
                f'Verified Portfolio Fact: Your portfolio "{summary["portfolio_name"]}" currently has no recorded holdings. '
                'Add a transaction to unlock personalized allocation, P&L, and risk metrics.'
            )
        else:
            top = summary['holdings'][0]
            answer_parts.append(
                f'Verified Portfolio Calculation ({summary["currency"]}): "{summary["portfolio_name"]}" is valued at '
                f'{summary["total_value"]:,.2f} {summary["currency"]} on {summary["invested"]:,.2f} invested '
                f'(Unrealized P&L: {summary["unrealized_pnl"]:,.2f} / {summary["unrealized_pnl_pct"]:+.2f}%). '
                f'Largest holding is {top["symbol"]} at {top["allocation_pct"]:.1f}%.'
            )
    if 'risk_metrics' in evidence and evidence['risk_metrics'].get('metrics'):
        rm = evidence['risk_metrics']['metrics']
        answer_parts.append(
            f'Calculated Risk Metrics (90D): Composite risk score is {evidence["risk_metrics"]["risk_score"]}/100, '
            f'annualized volatility {rm.get("annualized_volatility_pct")}%, max drawdown {rm.get("max_drawdown_pct")}%, '
            f'and Sharpe ratio {rm.get("sharpe_ratio")}.'
        )
    if 'optimization' in evidence and evidence['optimization'].get('status') == 'computed':
        opt_p = evidence['optimization']['optimized']
        answer_parts.append(
            f'Historical Optimization Estimate: Target max-Sharpe weights yield historical annualized return '
            f'{opt_p.get("expected_return_pct")}% at {opt_p.get("expected_volatility_pct")}% volatility (Sharpe {opt_p.get("sharpe_ratio")}).'
        )
    if 'prediction' in evidence and evidence['prediction'].get('predicted_price') is not None:
        pr = evidence['prediction']
        answer_parts.append(
            f'Experimental ML Forecast ({pr["asset_id"]}, {pr["horizon_days"]}D): Estimated price {pr["predicted_price"]:,.2f} '
            f'({pr["predicted_return_pct"]:+.2f}%), directional accuracy {pr["evaluation"]["directional_accuracy_pct"]}% out-of-sample.'
        )
    if 'market_overview' in evidence:
        lines = ', '.join(f"{m['symbol']}: ${m['price_usd']:,.2f} ({m['change_24h_pct']:+.2f}%)" for m in evidence['market_overview'][:4])
        answer_parts.append(f'Market Snapshot (CoinGecko): {lines}.')
    if 'news_sentiment' in evidence:
        ns = evidence['news_sentiment']['summary']
        answer_parts.append(
            f'News Sentiment: {ns["positive"]} positive, {ns["neutral"]} neutral, {ns["negative"]} negative articles (avg score {ns["avg_score"]}).'
        )
    if not answer_parts:
        answer_parts.append(
            'Ask about your portfolio performance, concentration, risk metrics, optimization, market prices, news sentiment, or forecasts.'
        )

    answer_text = '\n\n'.join(answer_parts)
    mode = 'deterministic_grounded_tools'
    disclaimer = (
        'Generated directly from verified user-owned backend tools without unrestricted SQL. '
        'Configure LLM_API_KEY for conversational LLM synthesis.'
    )
    record = _persist_assistant_turn(
        db=db,
        user=user,
        portfolio=portfolio,
        question=q,
        answer=answer_text,
        mode=mode,
        tools_used=tools_used,
        disclaimer=disclaimer,
    )
    return {
        'id': record.id,
        'answer': answer_text,
        'mode': mode,
        'tools_used': tools_used,
        'evidence': evidence,
        'disclaimer': disclaimer,
        'created_at': record.created_at.isoformat(),
    }


def _persist_assistant_turn(
    *,
    db: Session,
    user: User,
    portfolio: Portfolio | None,
    question: str,
    answer: str,
    mode: str,
    tools_used: list[str],
    disclaimer: str,
) -> AssistantMessage:
    record = AssistantMessage(
        user_id=user.id,
        portfolio_id=portfolio.id if portfolio else None,
        question=question,
        answer=answer,
        mode=mode,
        tools_used_json=json.dumps(tools_used),
        disclaimer=disclaimer,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_assistant_history(user: User, db: Session, limit: int = 30) -> list[dict]:
    rows = db.scalars(
        select(AssistantMessage)
        .where(AssistantMessage.user_id == user.id)
        .order_by(AssistantMessage.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            'id': r.id,
            'portfolio_id': r.portfolio_id,
            'question': r.question,
            'answer': r.answer,
            'mode': r.mode,
            'tools_used': json.loads(r.tools_used_json or '[]'),
            'disclaimer': r.disclaimer,
            'created_at': r.created_at.isoformat(),
        }
        for r in rows
    ]


def clear_assistant_history(user: User, db: Session) -> int:
    res = db.execute(delete(AssistantMessage).where(AssistantMessage.user_id == user.id))
    db.commit()
    return int(res.rowcount or 0)

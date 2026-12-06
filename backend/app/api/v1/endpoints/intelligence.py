from datetime import datetime, timezone
from decimal import Decimal
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import InvestmentGoal, Portfolio, ReportRecord, User
from app.services.portfolio_service import build_portfolio_summary

router = APIRouter(prefix='/intelligence', tags=['intelligence'])


class StressTestRequest(BaseModel):
    window_days: int = Field(default=90, ge=30, le=365)
    custom_shocks: dict[str, float] | None = None


class OptimizeRequest(BaseModel):
    objective: Literal['max_sharpe', 'min_volatility'] = 'max_sharpe'
    min_weight: float = Field(default=0.0, ge=0.0, le=0.5)
    max_weight: float = Field(default=0.7, ge=0.1, le=1.0)
    window_days: int = Field(default=90, ge=30, le=365)


class AssistantQueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=800)
    portfolio_id: str | None = None


class GoalCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    portfolio_id: str | None = None
    target_amount: Decimal = Field(gt=0)
    monthly_contribution: Decimal = Field(default=Decimal('0'), ge=0)
    target_date: datetime
    expected_annual_return_pct: float = Field(default=8.0, ge=-50.0, le=100.0)


def _owned_portfolio(portfolio_id: str, user: User, db: Session) -> Portfolio:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio or portfolio.user_id != user.id:
        raise HTTPException(status_code=404, detail='Portfolio not found.')
    return portfolio


@router.post('/risk/{portfolio_id}')
def risk_analysis(
    portfolio_id: str,
    payload: StressTestRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.services.risk_service import compute_portfolio_risk

    portfolio = _owned_portfolio(portfolio_id, current_user, db)
    req = payload or StressTestRequest()
    return compute_portfolio_risk(portfolio, current_user, db, window_days=req.window_days, custom_shocks=req.custom_shocks)


@router.post('/optimize/{portfolio_id}')
def portfolio_optimization(
    portfolio_id: str,
    payload: OptimizeRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.services.optimizer_service import optimize_portfolio

    portfolio = _owned_portfolio(portfolio_id, current_user, db)
    req = payload or OptimizeRequest()
    return optimize_portfolio(
        portfolio,
        current_user,
        db,
        objective=req.objective,
        min_weight=req.min_weight,
        max_weight=req.max_weight,
        window_days=req.window_days,
    )


@router.get('/predict/{asset_id}')
def price_prediction(
    asset_id: str,
    horizon_days: int = Query(default=7),
    model: Literal['xgboost', 'random_forest', 'linear_regression'] = Query(default='xgboost'),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if horizon_days not in (1, 7, 30):
        raise HTTPException(status_code=422, detail='horizon_days must be 1, 7, or 30.')
    from app.services.ml_service import generate_asset_prediction

    return generate_asset_prediction(asset_id.strip().lower(), horizon_days, model, db, currency=current_user.currency)


@router.get('/news')
def news_sentiment(
    limit: int = Query(default=20, ge=5, le=40),
    refresh: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.services.news_service import fetch_and_analyze_news

    return fetch_and_analyze_news(db, limit=limit, force_refresh=refresh)


@router.get('/doctor/{portfolio_id}')
def portfolio_doctor(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.services.assistant_service import run_portfolio_doctor

    portfolio = _owned_portfolio(portfolio_id, current_user, db)
    return run_portfolio_doctor(portfolio, current_user, db)


@router.post('/assistant')
def assistant_query(
    payload: AssistantQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.services.assistant_service import answer_assistant_question

    portfolio: Portfolio | None = None
    if payload.portfolio_id:
        portfolio = _owned_portfolio(payload.portfolio_id, current_user, db)
    else:
        portfolio = db.scalar(
            select(Portfolio).where(Portfolio.user_id == current_user.id).order_by(Portfolio.is_default.desc(), Portfolio.created_at.asc())
        )
    return answer_assistant_question(payload.question, portfolio, current_user, db)


@router.get('/assistant/history')
def get_assistant_history(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    from app.services.assistant_service import list_assistant_history

    return list_assistant_history(current_user, db, limit=limit)


@router.delete('/assistant/history', status_code=status.HTTP_204_NO_CONTENT)
def delete_assistant_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    from app.services.assistant_service import clear_assistant_history

    clear_assistant_history(current_user, db)


@router.get('/reports')
def list_reports(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(
        select(ReportRecord).where(ReportRecord.user_id == current_user.id).order_by(ReportRecord.created_at.desc()).limit(25)
    ).all()
    return [
        {
            'id': r.id,
            'portfolio_id': r.portfolio_id,
            'report_type': r.report_type,
            'format': r.format,
            'title': r.title,
            'summary': json.loads(r.summary_json),
            'created_at': r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post('/reports/{portfolio_id}/pdf')
def download_pdf_report(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    from app.services.report_service import generate_portfolio_pdf_report

    portfolio = _owned_portfolio(portfolio_id, current_user, db)
    pdf_bytes, _ = generate_portfolio_pdf_report(portfolio, current_user, db)
    safe_name = portfolio.name.lower().replace(' ', '_')
    return Response(
        content=pdf_bytes,
        media_type='application/pdf',
        headers={'Content-Disposition': f'attachment; filename="cryptovision_{safe_name}_report.pdf"'},
    )


@router.get('/goals')
def list_goals(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    goals = db.scalars(
        select(InvestmentGoal).where(InvestmentGoal.user_id == current_user.id).order_by(InvestmentGoal.created_at.desc())
    ).all()
    now = datetime.now(timezone.utc)
    results = []
    for g in goals:
        current_val = 0.0
        if g.portfolio_id:
            port = db.get(Portfolio, g.portfolio_id)
            if port and port.user_id == current_user.id:
                current_val = build_portfolio_summary(port, current_user, db, target_currency='USD')['total_value']
        target_dt = g.target_date.replace(tzinfo=timezone.utc) if g.target_date.tzinfo is None else g.target_date
        months = max(1, int((target_dt - now).days / 30))
        r_m = (g.expected_annual_return_pct / 100.0) / 12.0
        fv = current_val
        contrib = float(g.monthly_contribution_usd)
        for _ in range(months):
            fv = fv * (1 + r_m) + contrib
        results.append({
            'id': g.id,
            'title': g.title,
            'portfolio_id': g.portfolio_id,
            'target_amount_usd': float(g.target_amount_usd),
            'monthly_contribution_usd': contrib,
            'expected_annual_return_pct': g.expected_annual_return_pct,
            'target_date': g.target_date.isoformat(),
            'current_value_usd': round(current_val, 2),
            'projected_value_usd': round(fv, 2),
            'assumption_note': 'Deterministic compound projection using monthly contributions and assumed return; returns are not guaranteed.',
        })
    return results


@router.post('/goals', status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: GoalCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.portfolio_id:
        _owned_portfolio(payload.portfolio_id, current_user, db)
    goal = InvestmentGoal(
        user_id=current_user.id,
        portfolio_id=payload.portfolio_id,
        title=payload.title.strip(),
        target_amount_usd=payload.target_amount,
        monthly_contribution_usd=payload.monthly_contribution,
        target_date=payload.target_date,
        expected_annual_return_pct=payload.expected_annual_return_pct,
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return {'id': goal.id, 'title': goal.title}


@router.delete('/goals/{goal_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(
    goal_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    goal = db.get(InvestmentGoal, goal_id)
    if not goal or goal.user_id != current_user.id:
        raise HTTPException(status_code=404, detail='Goal not found.')
    db.delete(goal)
    db.commit()

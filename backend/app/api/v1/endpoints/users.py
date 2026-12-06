from datetime import datetime, timedelta, timezone
from secrets import compare_digest
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth_schemas import UserPreferenceResponse, UserResponse
from app.core.countries import COUNTRY_MAP, SUPPORTED_CURRENCIES
from app.core.database import get_db
from app.core.security import (
    as_utc,
    clear_auth_cookies,
    get_current_user,
    hash_token,
    normalize_email,
    normalize_username,
    validate_username_format,
    verify_password,
)
from app.models import AuditLog, EmailVerification, Notification, Portfolio, PortfolioTransaction, User, UserPreference, Watchlist

router = APIRouter(prefix='/users', tags=['users'])


class UpdateProfileRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    username: str | None = Field(default=None, min_length=3, max_length=32)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    avatar_url: str | None = Field(default=None, max_length=512)


class UpdatePreferencesRequest(BaseModel):
    theme: Literal['dark', 'light', 'system'] | None = None
    number_format: Literal['standard', 'compact'] | None = None
    privacy_hide_balances: bool | None = None
    email_alerts: bool | None = None
    price_alerts: bool | None = None
    market_alerts: bool | None = None
    security_alerts: bool | None = None
    news_alerts: bool | None = None
    default_portfolio_id: str | None = None


class ChangeEmailRequest(BaseModel):
    new_email: EmailStr
    current_password: str
    attempt_id: str = Field(min_length=8, max_length=64)
    verification_proof: str = Field(min_length=16, max_length=128)


class DeleteAccountRequest(BaseModel):
    password: str
    confirmation: Literal['DELETE']


def _serialize_user(user: User, db: Session) -> UserResponse:
    pref = user.preferences or db.get(UserPreference, user.id)
    out = UserResponse.model_validate(user)
    if pref:
        out.preferences = UserPreferenceResponse.model_validate(pref)
    return out


@router.get('/me', response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserResponse:
    return _serialize_user(current_user, db)


@router.patch('/me', response_model=UserResponse)
def update_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()

    if payload.username is not None:
        cleaned = validate_username_format(payload.username)
        norm = normalize_username(cleaned)
        existing = db.scalar(select(User.id).where(User.username_normalized == norm, User.id != current_user.id))
        if existing:
            raise HTTPException(status_code=409, detail='This username is already taken. Please choose another username.')
        current_user.username = cleaned
        current_user.username_normalized = norm

    if payload.country is not None:
        code = payload.country.upper()
        if code not in COUNTRY_MAP:
            raise HTTPException(status_code=422, detail=f'Unsupported country code: {code}')
        current_user.country = code
        current_user.country_code = COUNTRY_MAP[code].dial_code

    if payload.currency is not None:
        cur = payload.currency.upper()
        if cur not in SUPPORTED_CURRENCIES:
            raise HTTPException(status_code=422, detail=f'Unsupported currency: {cur}')
        current_user.currency = cur

    if payload.avatar_url is not None:
        url = payload.avatar_url.strip()
        if url and not url.startswith(('https://', 'http://', 'data:image/')):
            raise HTTPException(status_code=422, detail='Invalid avatar URL scheme.')
        current_user.avatar_url = url or None

    db.add(AuditLog(user_id=current_user.id, event='profile_updated'))
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user, db)


@router.patch('/me/preferences', response_model=UserPreferenceResponse)
def update_preferences(
    payload: UpdatePreferencesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPreferenceResponse:
    pref = db.get(UserPreference, current_user.id)
    if pref is None:
        pref = UserPreference(user_id=current_user.id)
        db.add(pref)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(pref, field, value)
    db.commit()
    db.refresh(pref)
    return UserPreferenceResponse.model_validate(pref)


@router.post('/me/email', response_model=UserResponse)
def change_email_address(
    payload: ChangeEmailRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail='Current password is incorrect.')
    new_email_norm = normalize_email(str(payload.new_email))
    if db.scalar(select(User.id).where(User.email_normalized == new_email_norm, User.id != current_user.id)):
        raise HTTPException(status_code=409, detail='This email address is already in use.')

    now = datetime.now(timezone.utc)
    verification = db.scalar(
        select(EmailVerification).where(
            EmailVerification.attempt_id == payload.attempt_id,
            EmailVerification.email_normalized == new_email_norm,
            EmailVerification.purpose == 'change_email',
        )
    )
    if (
        not verification
        or verification.used_at is not None
        or verification.verified_at is None
        or not verification.proof_token_hash
        or as_utc(verification.expires_at) < now
        or not compare_digest(verification.proof_token_hash, hash_token(payload.verification_proof))
    ):
        raise HTTPException(status_code=403, detail='Valid email OTP verification is required to change your email address.')

    verification.used_at = now
    current_user.email = new_email_norm
    current_user.email_normalized = new_email_norm
    current_user.email_verified = True
    current_user.pending_email = None
    db.add(AuditLog(user_id=current_user.id, event='email_updated'))
    db.add(Notification(user_id=current_user.id, category='security', title='Email address updated', message=f'Your primary account email was updated to {new_email_norm}.'))
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user, db)


@router.get('/me/audit-logs')
def get_login_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    logs = db.scalars(
        select(AuditLog).where(AuditLog.user_id == current_user.id).order_by(AuditLog.created_at.desc()).limit(40)
    ).all()
    return [
        {
            'id': item.id,
            'event': item.event,
            'detail': item.detail,
            'ip_address': item.ip_address,
            'created_at': item.created_at.isoformat(),
        }
        for item in logs
    ]


@router.get('/me/export')
def export_account_data(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    portfolios = db.scalars(select(Portfolio).where(Portfolio.user_id == current_user.id)).all()
    txs = db.scalars(select(PortfolioTransaction).where(PortfolioTransaction.user_id == current_user.id)).all()
    watchlists = db.scalars(select(Watchlist).where(Watchlist.user_id == current_user.id)).all()
    db.add(AuditLog(user_id=current_user.id, event='account_exported'))
    db.commit()
    return {
        'exported_at': datetime.now(timezone.utc).isoformat(),
        'user': {
            'id': current_user.id,
            'full_name': current_user.full_name,
            'username': current_user.username,
            'email': current_user.email,
            'phone': current_user.phone,
            'country': current_user.country,
            'currency': current_user.currency,
            'created_at': current_user.created_at.isoformat(),
        },
        'portfolios': [{'id': p.id, 'name': p.name, 'created_at': p.created_at.isoformat()} for p in portfolios],
        'transactions': [
            {
                'id': t.id,
                'portfolio_id': t.portfolio_id,
                'asset_id': t.asset_id,
                'symbol': t.asset_symbol,
                'type': t.transaction_type,
                'quantity': str(t.quantity),
                'unit_price_usd': str(t.unit_price_usd),
                'fee_usd': str(t.fee_usd),
                'occurred_at': t.occurred_at.isoformat(),
            }
            for t in txs
        ],
        'watchlists': [{'id': w.id, 'name': w.name, 'items': [i.asset_id for i in w.items]} for w in watchlists],
    }


@router.post('/me/delete', status_code=status.HTTP_200_OK)
def delete_account(
    payload: DeleteAccountRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if not verify_password(payload.password, current_user.password_hash):
        raise HTTPException(status_code=400, detail='Incorrect password.')
    db.delete(current_user)
    db.commit()
    clear_auth_cookies(response)
    return {'message': 'Your account and all associated portfolios have been permanently deleted.'}

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re
from secrets import compare_digest, token_urlsafe

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models import User, UserSession

_password_hasher = PasswordHasher(type=Type.ID)
_bearer = HTTPBearer(auto_error=False)

ACCESS_COOKIE = 'cv_access_token'
REFRESH_COOKIE = 'cv_refresh_token'
CSRF_COOKIE = 'cv_csrf_token'

RESERVED_USERNAMES = {
    'admin', 'administrator', 'support', 'system', 'root', 'crypto', 'vision',
    'cryptovision', 'api', 'auth', 'login', 'signup', 'register', 'dashboard',
    'settings', 'security', 'help', 'about', 'terms', 'privacy', 'null', 'undefined',
}
USERNAME_PATTERN = re.compile(r'^[A-Za-z0-9_]{3,32}$')


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def normalize_email(value: str) -> str:
    return value.strip().lower()


def normalize_username(value: str) -> str:
    return value.strip().lower()


def validate_username_format(username: str) -> str:
    cleaned = username.strip()
    if not USERNAME_PATTERN.fullmatch(cleaned):
        raise ValueError('Username must be 3-32 characters using only letters, numbers, and underscores.')
    if normalize_username(cleaned) in RESERVED_USERNAMES:
        raise ValueError('This username is reserved. Please choose another username.')
    return cleaned


E164_PATTERN = re.compile(r'^\+[1-9]\d{6,14}$')


def normalize_phone(value: str, country_code: str | None = None, region: str | None = None) -> str:
    del region
    raw = re.sub(r'[\s().-]+', '', value.strip())
    if not raw:
        return ''
    if raw.startswith('00'):
        raw = '+' + raw[2:]
    if not raw.startswith('+') and country_code:
        cc = re.sub(r'[^\d+]', '', country_code.strip())
        if not cc.startswith('+'):
            cc = '+' + cc
        digits = ''.join(ch for ch in raw if ch.isdigit()).lstrip('0')
        raw = f'{cc}{digits}'
    if not E164_PATTERN.fullmatch(raw):
        raise ValueError('Enter a valid mobile number with country code.')
    return raw


def safe_normalize_phone_lookup(value: str, country_code: str | None = None) -> str:
    try:
        return normalize_phone(value, country_code=country_code)
    except ValueError:
        return ''.join(character for character in value.strip() if character.isdigit() or character == '+')


def validate_password(password: str) -> str:
    if (
        len(password) < 12
        or not any(character.isupper() for character in password)
        or not any(character.islower() for character in password)
        or not any(character.isdigit() for character in password)
        or not any(not character.isalnum() for character in password)
    ):
        raise ValueError(
            'Password must be at least 12 characters and include uppercase, lowercase, number, and special character.'
        )
    return password


def hash_password(password: str) -> str:
    return _password_hasher.hash(validate_password(password))


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError):
        return False


def hash_token(token: str) -> str:
    return sha256(token.encode('utf-8')).hexdigest()


def create_token(subject: str, token_type: str, expires_delta: timedelta, session_id: str | None = None) -> str:
    settings = get_settings()
    payload: dict[str, object] = {
        'sub': subject,
        'type': token_type,
        'exp': datetime.now(timezone.utc) + expires_delta,
        'jti': token_urlsafe(12),
    }
    if session_id:
        payload['sid'] = session_id
    return jwt.encode(payload, settings.jwt_secret_key, algorithm='HS256')


def issue_session(
    user: User,
    db: Session,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[str, str, UserSession]:
    settings = get_settings()
    refresh_secret = token_urlsafe(48)
    now = datetime.now(timezone.utc)
    session = UserSession(
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_secret),
        expires_at=now + timedelta(days=settings.refresh_token_days),
        last_used_at=now,
        user_agent=(user_agent or '')[:512] or None,
        ip_address=(ip_address or '')[:64] or None,
    )
    db.add(session)
    db.flush()
    access = create_token(user.id, 'access', timedelta(minutes=settings.access_token_minutes), session.id)
    refresh = create_token(refresh_secret, 'refresh', timedelta(days=settings.refresh_token_days), session.id)
    return access, refresh, session


def rotate_session_tokens(refresh_token: str, db: Session) -> tuple[User, str, str, UserSession]:
    settings = get_settings()
    try:
        claims = jwt.decode(refresh_token, settings.jwt_secret_key, algorithms=['HS256'])
        if claims.get('type') != 'refresh' or not claims.get('sub') or not claims.get('sid'):
            raise ValueError
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail='Invalid or expired refresh token.') from None

    session = db.get(UserSession, claims['sid'])
    if not session or session.revoked_at or as_utc(session.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail='Refresh session is invalid or expired.')

    if not compare_digest(session.refresh_token_hash, hash_token(claims['sub'])):
        # Token reuse detected -> revoke entire session
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=401, detail='Refresh token reuse detected. Session revoked.')

    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail='Account is unavailable.')

    new_refresh_secret = token_urlsafe(48)
    session.refresh_token_hash = hash_token(new_refresh_secret)
    session.last_used_at = datetime.now(timezone.utc)
    db.flush()

    access = create_token(user.id, 'access', timedelta(minutes=settings.access_token_minutes), session.id)
    refresh = create_token(new_refresh_secret, 'refresh', timedelta(days=settings.refresh_token_days), session.id)
    return user, access, refresh, session


def set_auth_cookies(
    response: Response,
    access_token: str,
    refresh_token: str,
    remember_me: bool = True,
) -> str:
    settings = get_settings()
    secure = settings.cookie_secure or settings.is_production
    samesite = settings.cookie_samesite
    csrf_token = token_urlsafe(24)

    access_max_age = settings.access_token_minutes * 60
    refresh_max_age = settings.refresh_token_days * 86400 if remember_me else None

    response.set_cookie(
        key=ACCESS_COOKIE,
        value=access_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=access_max_age,
        path='/',
    )
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=refresh_max_age,
        path=f'{settings.api_prefix}/auth',
    )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=csrf_token,
        httponly=False,
        secure=secure,
        samesite=samesite,
        max_age=refresh_max_age,
        path='/',
    )
    return csrf_token


def clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(ACCESS_COOKIE, path='/')
    response.delete_cookie(REFRESH_COOKIE, path=f'{settings.api_prefix}/auth')
    response.delete_cookie(CSRF_COOKIE, path='/')


def get_current_session_and_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> tuple[User, UserSession]:
    token: str | None = None
    via_cookie = False

    if credentials and credentials.credentials:
        token = credentials.credentials
    elif request.cookies.get(ACCESS_COOKIE):
        token = request.cookies.get(ACCESS_COOKIE)
        via_cookie = True

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Authentication required.')

    if via_cookie and request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
        csrf_cookie = request.cookies.get(CSRF_COOKIE)
        csrf_header = request.headers.get('X-CSRF-Token')
        if not csrf_cookie or not csrf_header or not compare_digest(csrf_cookie, csrf_header):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Invalid or missing CSRF token.')

    try:
        payload = jwt.decode(token, get_settings().jwt_secret_key, algorithms=['HS256'])
        if payload.get('type') != 'access' or not payload.get('sub') or not payload.get('sid'):
            raise ValueError
    except (JWTError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Invalid or expired access token.') from None

    user = db.get(User, payload['sub'])
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail='Account no longer exists or is inactive.')
    session = db.get(UserSession, payload['sid'])
    if not session or session.user_id != user.id or session.revoked_at or as_utc(session.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail='Session is invalid or expired.')
    return user, session


def get_current_user(
    current: tuple[User, UserSession] = Depends(get_current_session_and_user),
) -> User:
    return current[0]


def suggest_available_usernames(base: str, db: Session, limit: int = 3) -> list[str]:
    clean = re.sub(r'[^A-Za-z0-9_]+', '_', base.strip().lower()).strip('_')
    if len(clean) < 3:
        clean = f'{clean or "user"}_cv'
    clean = clean[:24]
    candidates = [clean, f'{clean}_01', f'{clean}_24', f'{clean}_cv', f'{clean}_pro']
    for suffix in range(10, 99):
        candidates.append(f'{clean[:26]}_{suffix}')
    suggestions: list[str] = []
    for candidate in candidates:
        if candidate in RESERVED_USERNAMES or not USERNAME_PATTERN.fullmatch(candidate):
            continue
        exists = db.scalar(select(User.id).where(User.username_normalized == candidate))
        if not exists and candidate not in suggestions:
            suggestions.append(candidate)
            if len(suggestions) >= limit:
                break
    return suggestions


def new_verification_token() -> str:
    return token_urlsafe(32)

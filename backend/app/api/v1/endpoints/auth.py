from datetime import datetime, timedelta, timezone
import hmac
import hashlib
from secrets import compare_digest, randbelow, token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.auth_schemas import (
    AuthSessionResponse,
    AuthTokens,
    ChangePasswordRequest,
    CountryOption,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordWithEmailOtpRequest,
    SendEmailOtpRequest,
    SendEmailOtpResponse,
    SendOtpRequest,
    SessionItemResponse,
    UserPreferenceResponse,
    UserResponse,
    UsernameCheckResponse,
    VerificationChannelStatusResponse,
    VerifyEmailOtpRequest,
    VerifyOtpRequest,
    VerifyOtpResponse,
)
from app.core.config import get_email_config_diagnostics, get_settings
from app.core.countries import COUNTRY_MAP, SUPPORTED_COUNTRIES, suggest_currency_for_country
from app.core.database import get_db
from app.core.logging_config import get_logger
from app.core.rate_limit import rate_limiter
from app.core.security import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    as_utc,
    clear_auth_cookies,
    get_current_session_and_user,
    get_current_user,
    hash_password,
    hash_token,
    issue_session,
    normalize_email,
    normalize_phone,
    normalize_username,
    rotate_session_tokens,
    set_auth_cookies,
    suggest_available_usernames,
    validate_username_format,
    verify_password,
)
from app.integrations.email import build_otp_email, get_email_provider
from app.models import AuditLog, EmailVerification, Notification, User, UserPreference, UserSession

router = APIRouter(prefix='/auth', tags=['authentication'])
logger = get_logger('auth')

EMAIL_OTP_EXPIRY_MINUTES = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_MAX_ATTEMPTS = 5
PROOF_EXPIRY_MINUTES = 15


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get('x-forwarded-for')
    if forwarded:
        return forwarded.split(',')[0].strip()[:64]
    return (request.client.host if request.client else 'unknown')[:64]


def _public_user(user: User, db: Session) -> UserResponse:
    pref = user.preferences or db.get(UserPreference, user.id)
    data = UserResponse.model_validate(user)
    if pref:
        data.preferences = UserPreferenceResponse.model_validate(pref)
    return data


def _hash_email_otp(attempt_id: str, email_norm: str, code: str) -> str:
    secret = get_settings().jwt_secret_key.encode('utf-8')
    message = f'{attempt_id}:{email_norm}:{code}'.encode('utf-8')
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


@router.get('/countries', response_model=list[CountryOption])
def list_countries() -> list[CountryOption]:
    return [
        CountryOption(
            code=item.code,
            name=item.name,
            dial_code=item.dial_code,
            currency=item.currency,
            currency_symbol=item.currency_symbol,
        )
        for item in SUPPORTED_COUNTRIES
    ]


@router.get('/email-status', response_model=VerificationChannelStatusResponse)
def email_status() -> VerificationChannelStatusResponse:
    provider = get_email_provider()
    configured = provider.is_configured()
    diag = get_email_config_diagnostics()
    if configured:
        return VerificationChannelStatusResponse(
            configured=True,
            enabled=True,
            provider=provider.name,
            missing_variables=[],
            message='Email OTP verification service is active.',
        )
    return VerificationChannelStatusResponse(
        configured=False,
        enabled=True,
        provider=provider.name,
        missing_variables=list(diag['missing_variables']),  # type: ignore[arg-type]
        message=str(diag['message']),
    )


@router.get('/sms-status', response_model=VerificationChannelStatusResponse)
def sms_status() -> VerificationChannelStatusResponse:
    return VerificationChannelStatusResponse(
        configured=False,
        enabled=False,
        provider='twilio_verify',
        message='Mobile SMS OTP is disabled in the active phase; Email OTP verification is active.',
    )


@router.get('/username/check', response_model=UsernameCheckResponse)
def check_username(
    username: str = Query(min_length=1, max_length=40),
    full_name: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
) -> UsernameCheckResponse:
    try:
        cleaned = validate_username_format(username)
    except ValueError as exc:
        suggestions = suggest_available_usernames(full_name or username, db)
        return UsernameCheckResponse(username=username.strip(), available=False, reason=str(exc), suggestions=suggestions)

    normalized = normalize_username(cleaned)
    existing = db.scalar(select(User.id).where(User.username_normalized == normalized))
    if existing:
        suggestions = suggest_available_usernames(cleaned, db)
        return UsernameCheckResponse(
            username=cleaned,
            available=False,
            reason='This username is already taken. Please choose another username.',
            suggestions=suggestions,
        )
    return UsernameCheckResponse(username=cleaned, available=True, suggestions=[])


@router.post('/email/send-otp', response_model=SendEmailOtpResponse)
def send_email_otp(payload: SendEmailOtpRequest, request: Request, db: Session = Depends(get_db)) -> SendEmailOtpResponse:
    email_norm = normalize_email(str(payload.email))
    ip = _client_ip(request)

    if payload.purpose == 'register':
        if payload.username:
            try:
                cleaned_u = validate_username_format(payload.username)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from None
            if db.scalar(select(User.id).where(User.username_normalized == normalize_username(cleaned_u))):
                raise HTTPException(status_code=409, detail='This username is already taken. Please choose another username.')
        if db.scalar(select(User.id).where(User.email_normalized == email_norm)):
            raise HTTPException(status_code=409, detail='This email address is already registered. Please sign in instead.')
    elif payload.purpose == 'change_email':
        if db.scalar(select(User.id).where(User.email_normalized == email_norm)):
            raise HTTPException(status_code=409, detail='This email address is already associated with another account.')

    email_provider = get_email_provider()
    if not email_provider.is_configured():
        diag = get_email_config_diagnostics()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(diag['message']),
        )

    allowed_ip, retry_ip = rate_limiter.check_and_record(f'email-otp-ip:{ip}', max_requests=10, window_seconds=900)
    if not allowed_ip:
        raise HTTPException(status_code=429, detail=f'Too many verification requests. Please try again in {retry_ip}s.')

    allowed_email, retry_email = rate_limiter.check_and_record(f'email-otp-addr:{email_norm}', max_requests=5, window_seconds=900)
    if not allowed_email:
        raise HTTPException(status_code=429, detail=f'Too many OTP requests for this email. Please try again in {retry_email}s.')

    now = datetime.now(timezone.utc)
    # Periodic cleanup of stale expired OTP attempts (>24h old)
    db.execute(delete(EmailVerification).where(EmailVerification.expires_at < (now - timedelta(hours=24))))

    verification: EmailVerification | None = None
    if payload.attempt_id:
        verification = db.scalar(
            select(EmailVerification).where(
                EmailVerification.attempt_id == payload.attempt_id,
                EmailVerification.email_normalized == email_norm,
                EmailVerification.purpose == payload.purpose,
                EmailVerification.used_at.is_(None),
            )
        )
        if verification:
            elapsed = (now - as_utc(verification.last_sent_at)).total_seconds()
            if elapsed < OTP_RESEND_COOLDOWN_SECONDS:
                wait_s = max(1, int(OTP_RESEND_COOLDOWN_SECONDS - elapsed))
                raise HTTPException(status_code=429, detail=f'Please wait {wait_s} seconds before requesting another verification code.')

    attempt_id = verification.attempt_id if verification else token_urlsafe(24)
    otp_code = f'{randbelow(1_000_000):06d}'
    otp_hash = _hash_email_otp(attempt_id, email_norm, otp_code)

    # Anti-enumeration on password reset: only send email if active user exists, always return generic response
    should_send = True
    recipient_name = payload.full_name
    if payload.purpose == 'reset_password':
        existing_user = db.scalar(select(User).where(User.email_normalized == email_norm, User.is_active.is_(True)))
        if existing_user is None:
            should_send = False
        else:
            recipient_name = existing_user.full_name

    if should_send:
        subject, html_body, text_body = build_otp_email(otp_code, payload.purpose, recipient_name, EMAIL_OTP_EXPIRY_MINUTES)
        send_res = email_provider.send_email(email_norm, subject, html_body, text_body)
        if not send_res.sent:
            db.rollback()
            err_status = status.HTTP_502_BAD_GATEWAY
            if send_res.error_code in {'provider_unconfigured', 'provider_unavailable', 'provider_timeout'}:
                err_status = status.HTTP_503_SERVICE_UNAVAILABLE
            elif send_res.error_code == 'provider_rate_limited':
                err_status = status.HTTP_429_TOO_MANY_REQUESTS
            elif send_res.error_code == 'invalid_recipient':
                err_status = status.HTTP_422_UNPROCESSABLE_ENTITY
            raise HTTPException(
                status_code=err_status,
                detail=send_res.error or 'Verification email could not be delivered.',
            )

    if verification is None:
        verification = EmailVerification(
            attempt_id=attempt_id,
            purpose=payload.purpose,
            email_normalized=email_norm,
            otp_hash=otp_hash,
            attempts=0,
            send_count=1,
            last_sent_at=now,
            expires_at=now + timedelta(minutes=EMAIL_OTP_EXPIRY_MINUTES),
            ip_address=ip,
        )
        db.add(verification)
    else:
        verification.otp_hash = otp_hash
        verification.send_count += 1
        verification.attempts = 0
        verification.last_sent_at = now
        verification.expires_at = now + timedelta(minutes=EMAIL_OTP_EXPIRY_MINUTES)
        verification.verified_at = None
        verification.proof_token_hash = None

    db.add(AuditLog(event='email_otp_sent', detail=f'{payload.purpose} requested', ip_address=ip))
    db.commit()

    return SendEmailOtpResponse(
        attempt_id=attempt_id,
        email_normalized=email_norm,
        expires_in_seconds=EMAIL_OTP_EXPIRY_MINUTES * 60,
        resend_cooldown_seconds=OTP_RESEND_COOLDOWN_SECONDS,
        message=(
            'If an account matches this email address, a 6-digit verification code has been sent.'
            if payload.purpose == 'reset_password'
            else f'A 6-digit verification code has been sent to {email_norm}.'
        ),
    )


@router.post('/email/verify-otp', response_model=VerifyOtpResponse)
def verify_email_otp(payload: VerifyEmailOtpRequest, request: Request, db: Session = Depends(get_db)) -> VerifyOtpResponse:
    email_norm = normalize_email(str(payload.email))
    ip = _client_ip(request)
    code = ''.join(ch for ch in payload.code.strip() if ch.isdigit())
    if len(code) != 6:
        raise HTTPException(status_code=422, detail='Enter the 6-digit verification code sent to your email.')

    verification = db.scalar(
        select(EmailVerification).where(
            EmailVerification.attempt_id == payload.attempt_id,
            EmailVerification.email_normalized == email_norm,
            EmailVerification.purpose == payload.purpose,
        )
    )
    if not verification or verification.used_at is not None:
        raise HTTPException(status_code=400, detail='Verification session is invalid or already used. Request a new code.')

    now = datetime.now(timezone.utc)
    if as_utc(verification.expires_at) < now:
        raise HTTPException(status_code=400, detail='Verification code has expired. Please request a new code.')

    if verification.attempts >= OTP_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail='Maximum verification attempts exceeded. Request a new code.')

    verification.attempts += 1
    db.commit()

    expected_hash = _hash_email_otp(verification.attempt_id, email_norm, code)
    if not compare_digest(verification.otp_hash, expected_hash):
        remaining = max(0, OTP_MAX_ATTEMPTS - verification.attempts)
        db.add(AuditLog(event='email_otp_verify_failed', detail=payload.purpose, ip_address=ip))
        db.commit()
        raise HTTPException(
            status_code=400,
            detail=f'Invalid verification code. {remaining} attempt(s) remaining.' if remaining else 'Maximum verification attempts exceeded. Request a new code.',
        )

    proof = token_urlsafe(32)
    verification.verified_at = now
    verification.proof_token_hash = hash_token(proof)
    verification.expires_at = now + timedelta(minutes=PROOF_EXPIRY_MINUTES)
    db.add(AuditLog(event='email_otp_verified', detail=payload.purpose, ip_address=ip))
    db.commit()

    return VerifyOtpResponse(
        verified=True,
        attempt_id=verification.attempt_id,
        verification_proof=proof,
        expires_in_seconds=PROOF_EXPIRY_MINUTES * 60,
        message='Email verified successfully. Finalizing account creation.',
    )


@router.post('/phone/send-otp')
def send_phone_otp_disabled(_payload: SendOtpRequest) -> None:
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail='Mobile SMS verification is currently disabled. Please use Email OTP verification.',
    )


@router.post('/phone/verify-otp')
def verify_phone_otp_disabled(_payload: VerifyOtpRequest) -> None:
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail='Mobile SMS verification is currently disabled. Please use Email OTP verification.',
    )


@router.post('/register', response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    ip = _client_ip(request)
    username_clean = validate_username_format(payload.username)
    username_norm = normalize_username(username_clean)
    email_norm = normalize_email(str(payload.email))
    country_code = payload.country.upper()
    if country_code not in COUNTRY_MAP:
        raise HTTPException(status_code=422, detail=f'Unsupported country code: {country_code}')

    phone_e164: str | None = None
    if payload.phone and payload.phone.strip():
        try:
            phone_e164 = normalize_phone(payload.phone, country_code=payload.country_code, region=country_code)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None

    now = datetime.now(timezone.utc)
    verification = db.scalar(
        select(EmailVerification).where(
            EmailVerification.attempt_id == payload.attempt_id,
            EmailVerification.email_normalized == email_norm,
            EmailVerification.purpose == 'register',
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
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='Valid, unexpired email OTP verification is required before creating an account.',
        )

    if db.scalar(select(User.id).where(User.username_normalized == username_norm)):
        raise HTTPException(status_code=409, detail='This username is already taken. Please choose another username.')
    if db.scalar(select(User.id).where(User.email_normalized == email_norm)):
        raise HTTPException(status_code=409, detail='An account with this email address already exists. Please sign in instead.')
    if phone_e164 and db.scalar(select(User.id).where(User.phone_normalized == phone_e164)):
        raise HTTPException(status_code=409, detail='This mobile number is already associated with an account.')

    verification.used_at = now
    user = User(
        full_name=payload.full_name.strip(),
        email=email_norm,
        email_normalized=email_norm,
        phone=phone_e164,
        phone_normalized=phone_e164,
        country=country_code,
        country_code=payload.country_code.strip() if payload.country_code else COUNTRY_MAP[country_code].dial_code,
        currency=suggest_currency_for_country(country_code),
        username=username_clean,
        username_normalized=username_norm,
        password_hash=hash_password(payload.password),
        email_verified=True,
        phone_verified=False,
    )
    db.add(user)
    db.flush()

    db.add(UserPreference(user_id=user.id))
    db.add(AuditLog(user_id=user.id, event='account_registered', detail='Created with verified email OTP', ip_address=ip))
    db.add(
        Notification(
            user_id=user.id,
            category='account',
            title='Welcome to Crypto Vision',
            message='Your email address is verified. Create your first portfolio to begin tracking performance and risk.',
        )
    )

    access, refresh, _ = issue_session(user, db, request.headers.get('user-agent'), ip)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='This email or username is already in use.') from None

    settings = get_settings()
    include_tokens = request.headers.get('x-auth-mode', '').lower() == 'bearer'
    csrf_token = set_auth_cookies(response, access, refresh, remember_me=True)
    return AuthSessionResponse(
        user=_public_user(user, db),
        tokens=AuthTokens(access_token=access, refresh_token=refresh, expires_in=settings.access_token_minutes * 60) if include_tokens else None,
        csrf_token=csrf_token,
        token_type='bearer' if include_tokens else 'cookie',
        expires_in=settings.access_token_minutes * 60,
        message='Account created and authenticated.',
    )


@router.post('/login', response_model=AuthSessionResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    ip = _client_ip(request)
    email_norm = normalize_email(str(payload.email))
    allowed_ip, retry_ip = rate_limiter.check_and_record(f'login-ip:{ip}', max_requests=25, window_seconds=300)
    if not allowed_ip:
        raise HTTPException(status_code=429, detail=f'Too many login attempts. Try again in {retry_ip}s.')

    user = db.scalar(select(User).where(User.email_normalized == email_norm))
    now = datetime.now(timezone.utc)

    if user and user.locked_until and as_utc(user.locked_until) > now:
        raise HTTPException(status_code=429, detail='Account temporarily locked after repeated failed attempts. Try again later.')

    valid = (
        user is not None
        and user.is_active
        and verify_password(payload.password, user.password_hash)
    )

    if not valid:
        if user is not None:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= 5:
                user.locked_until = now + timedelta(minutes=15)
                user.failed_login_attempts = 0
            db.add(AuditLog(user_id=user.id, event='login_failed', detail='Credential mismatch', ip_address=ip))
            db.commit()
        raise HTTPException(status_code=401, detail='Email or password is incorrect.')

    if not user.email_verified:
        raise HTTPException(
            status_code=403,
            detail='Email verification is required before signing in. Please verify your email address first.',
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    access, refresh, _ = issue_session(user, db, request.headers.get('user-agent'), ip)
    db.add(AuditLog(user_id=user.id, event='login_success', ip_address=ip))
    db.commit()

    settings = get_settings()
    include_tokens = request.headers.get('x-auth-mode', '').lower() == 'bearer'
    csrf_token = set_auth_cookies(response, access, refresh, remember_me=payload.remember_me)
    return AuthSessionResponse(
        user=_public_user(user, db),
        tokens=AuthTokens(access_token=access, refresh_token=refresh, expires_in=settings.access_token_minutes * 60) if include_tokens else None,
        csrf_token=csrf_token,
        token_type='bearer' if include_tokens else 'cookie',
        expires_in=settings.access_token_minutes * 60,
        message='Signed in successfully.',
    )


@router.post('/refresh', response_model=AuthSessionResponse)
def refresh(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = None,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    raw_refresh = (payload.refresh_token if payload else None) or request.cookies.get(REFRESH_COOKIE)
    if not raw_refresh:
        raise HTTPException(status_code=401, detail='Refresh token missing.')

    user, access, new_refresh, _ = rotate_session_tokens(raw_refresh, db)
    db.commit()

    settings = get_settings()
    include_tokens = request.headers.get('x-auth-mode', '').lower() == 'bearer'
    csrf_token = set_auth_cookies(response, access, new_refresh, remember_me=True)
    return AuthSessionResponse(
        user=_public_user(user, db),
        tokens=AuthTokens(access_token=access, refresh_token=new_refresh, expires_in=settings.access_token_minutes * 60) if include_tokens else None,
        csrf_token=csrf_token,
        token_type='bearer' if include_tokens else 'cookie',
        expires_in=settings.access_token_minutes * 60,
        message='Session refreshed.',
    )


@router.post('/logout', status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    payload: LogoutRequest | None = None,
    current: tuple[User, UserSession] = Depends(get_current_session_and_user),
    db: Session = Depends(get_db),
) -> None:
    current_user, current_session = current
    current_session.revoked_at = datetime.now(timezone.utc)

    raw_refresh = (payload.refresh_token if payload else None) or request.cookies.get(REFRESH_COOKIE)
    if raw_refresh:
        from jose import JWTError, jwt
        try:
            claims = jwt.decode(raw_refresh, get_settings().jwt_secret_key, algorithms=['HS256'])
            other = db.get(UserSession, claims.get('sid')) if claims.get('sid') else None
            if other and other.user_id == current_user.id:
                other.revoked_at = datetime.now(timezone.utc)
        except JWTError as exc:
            logger.debug('Ignored malformed refresh token during logout: %s', type(exc).__name__)

    db.add(AuditLog(user_id=current_user.id, event='logout', ip_address=_client_ip(request)))
    db.commit()
    clear_auth_cookies(response)


@router.post('/reset-password-email')
def reset_password_with_email_otp(
    payload: ResetPasswordWithEmailOtpRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    now = datetime.now(timezone.utc)
    email_norm = normalize_email(str(payload.email))
    verification = db.scalar(
        select(EmailVerification).where(
            EmailVerification.attempt_id == payload.attempt_id,
            EmailVerification.email_normalized == email_norm,
            EmailVerification.purpose == 'reset_password',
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
        raise HTTPException(status_code=403, detail='Valid email OTP verification is required to reset your password.')

    user = db.scalar(select(User).where(User.email_normalized == email_norm, User.is_active.is_(True)))
    if not user:
        raise HTTPException(status_code=404, detail='No active account found for this email address.')

    verification.used_at = now
    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    for session in user.sessions:
        if session.revoked_at is None:
            session.revoked_at = now
    db.add(AuditLog(user_id=user.id, event='password_reset_email_otp', ip_address=_client_ip(request)))
    db.add(Notification(user_id=user.id, category='security', title='Password changed', message='Your account password was reset via verified email OTP.'))
    db.commit()
    return {'message': 'Password reset successful. You can now sign in.'}


@router.post('/change-password')
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current: tuple[User, UserSession] = Depends(get_current_session_and_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user, current_session = current
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail='Current password is incorrect.')
    now = datetime.now(timezone.utc)
    user.password_hash = hash_password(payload.new_password)
    if payload.revoke_other_sessions:
        for session in db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))).all():
            if session.id != current_session.id:
                session.revoked_at = now
    db.add(AuditLog(user_id=user.id, event='password_changed', ip_address=_client_ip(request)))
    db.add(Notification(user_id=user.id, category='security', title='Password updated', message='Your account password was changed.'))
    db.commit()
    return {'message': 'Password updated successfully.'}


@router.get('/sessions', response_model=list[SessionItemResponse])
def list_sessions(
    current: tuple[User, UserSession] = Depends(get_current_session_and_user),
    db: Session = Depends(get_db),
) -> list[SessionItemResponse]:
    user, current_session = current
    now = datetime.now(timezone.utc)
    sessions = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None), UserSession.expires_at > now)
        .order_by(UserSession.created_at.desc())
    ).all()
    return [
        SessionItemResponse(
            id=item.id,
            user_agent=item.user_agent,
            ip_address=item.ip_address,
            created_at=item.created_at,
            last_used_at=item.last_used_at,
            expires_at=item.expires_at,
            is_current=(item.id == current_session.id),
        )
        for item in sessions
    ]


@router.delete('/sessions/{session_id}', status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: str,
    current: tuple[User, UserSession] = Depends(get_current_session_and_user),
    db: Session = Depends(get_db),
) -> None:
    user, _ = current
    session = db.get(UserSession, session_id)
    if not session or session.user_id != user.id:
        raise HTTPException(status_code=404, detail='Session not found.')
    session.revoked_at = datetime.now(timezone.utc)
    db.add(AuditLog(user_id=user.id, event='session_revoked', detail=session.id))
    db.commit()


@router.post('/sessions/logout-others')
def logout_other_sessions(
    current: tuple[User, UserSession] = Depends(get_current_session_and_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    user, current_session = current
    now = datetime.now(timezone.utc)
    revoked = 0
    for session in db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))).all():
        if session.id != current_session.id:
            session.revoked_at = now
            revoked += 1
    db.add(AuditLog(user_id=user.id, event='other_sessions_revoked', detail=f'count={revoked}'))
    db.commit()
    return {'revoked_count': revoked}


@router.get('/session-status')
def session_status(request: Request, db: Session = Depends(get_db)) -> dict[str, object]:
    from jose import JWTError, jwt

    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        return {'authenticated': False, 'user': None}
    try:
        payload = jwt.decode(token, get_settings().jwt_secret_key, algorithms=['HS256'])
        if payload.get('type') != 'access' or not payload.get('sub') or not payload.get('sid'):
            return {'authenticated': False, 'user': None}
        user = db.get(User, payload['sub'])
        session = db.get(UserSession, payload['sid'])
        if not user or not user.is_active or not session or session.user_id != user.id or session.revoked_at or as_utc(session.expires_at) < datetime.now(timezone.utc):
            return {'authenticated': False, 'user': None}
        return {'authenticated': True, 'user': _public_user(user, db)}
    except (JWTError, ValueError):
        return {'authenticated': False, 'user': None}


@router.get('/me', response_model=UserResponse, tags=['users'])
def me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserResponse:
    return _public_user(current_user, db)

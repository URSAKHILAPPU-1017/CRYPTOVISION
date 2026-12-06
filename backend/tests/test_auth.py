from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re
import tempfile

TEST_DB = Path(tempfile.gettempdir()) / 'cryptovision-email-auth-test.db'
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ['DATABASE_URL'] = f'sqlite:///{TEST_DB.as_posix()}'
os.environ['JWT_SECRET_KEY'] = 'test-secret-key-for-email-auth-suite-32-chars'
os.environ['EMAIL_API_KEY'] = ''

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.rate_limit import rate_limiter
from app.integrations.email import EmailSendResult, EmailService, set_email_provider_for_testing
from app.main import app
from app.models import EmailVerification, User

get_settings.cache_clear()
Base.metadata.create_all(bind=engine)


class FakeEmailTransport:
    name = 'test_email'

    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []

    def is_configured(self) -> bool:
        return True

    def send_email(self, to_email: str, subject: str, html_body: str, text_body: str = '') -> EmailSendResult:
        self.sent.append({'to': to_email, 'subject': subject, 'html': html_body, 'text': text_body})
        return EmailSendResult(sent=True, provider=self.name)

    def last_otp(self, to_email: str) -> str:
        for msg in reversed(self.sent):
            if msg['to'] == to_email:
                match = re.search(r'\b(\d{6})\b', msg['text'])
                if match:
                    return match.group(1)
        raise AssertionError(f'No 6-digit OTP found for {to_email}')


def _complete_email_otp(client: TestClient, transport: FakeEmailTransport, email: str, purpose: str = 'register') -> tuple[str, str]:
    send_res = client.post('/api/v1/auth/email/send-otp', json={'email': email, 'full_name': 'Test User', 'purpose': purpose})
    assert send_res.status_code == 200, send_res.text
    assert 'otp' not in send_res.text.lower() or 'has been sent' in send_res.text.lower()
    attempt_id = send_res.json()['attempt_id']
    code = transport.last_otp(email)
    # Never expose raw OTP in API response
    assert code not in send_res.text

    verify_res = client.post(
        '/api/v1/auth/email/verify-otp',
        json={'attempt_id': attempt_id, 'email': email, 'code': code, 'purpose': purpose},
    )
    assert verify_res.status_code == 200, verify_res.text
    return attempt_id, verify_res.json()['verification_proof']


def test_unconfigured_email_honestly_reports_503_and_sms_is_disabled() -> None:
    rate_limiter.reset()
    set_email_provider_for_testing(None)
    client = TestClient(app)

    em_status = client.get('/api/v1/auth/email-status')
    assert em_status.status_code == 200
    assert em_status.json()['configured'] is False

    sms_status = client.get('/api/v1/auth/sms-status')
    assert sms_status.status_code == 200
    assert sms_status.json()['enabled'] is False

    send_res = client.post('/api/v1/auth/email/send-otp', json={'email': 'nouser@example.com', 'purpose': 'register'})
    assert send_res.status_code == 503

    sms_res = client.post('/api/v1/auth/phone/send-otp', json={'phone': '+919876543210', 'purpose': 'register'})
    assert sms_res.status_code == 503


def test_registration_blocked_without_verified_email_otp() -> None:
    rate_limiter.reset()
    client = TestClient(app)
    res = client.post(
        '/api/v1/auth/register',
        json={
            'full_name': 'Blocked User',
            'email': 'blocked@example.com',
            'country': 'IN',
            'username': 'blocked_user',
            'password': 'StrongPassword1!',
            'confirm_password': 'StrongPassword1!',
            'agree_to_terms': True,
            'attempt_id': 'fake_attempt_1234',
            'verification_proof': 'fake_proof_1234567890',
        },
    )
    assert res.status_code == 403


def test_email_otp_errors_expiry_cooldown_attempt_limit_and_registration() -> None:
    rate_limiter.reset()
    transport = FakeEmailTransport()
    set_email_provider_for_testing(transport)
    client = TestClient(app)

    # Send OTP
    send_res = client.post(
        '/api/v1/auth/email/send-otp',
        json={'email': 'akhil@example.com', 'full_name': 'Akhil Appu', 'username': 'Akhil_Appu', 'purpose': 'register'},
    )
    assert send_res.status_code == 200
    attempt_id = send_res.json()['attempt_id']
    real_code = transport.last_otp('akhil@example.com')

    # Resend cooldown enforced
    cooldown_res = client.post(
        '/api/v1/auth/email/send-otp',
        json={'email': 'akhil@example.com', 'attempt_id': attempt_id, 'purpose': 'register'},
    )
    assert cooldown_res.status_code == 429

    # Wrong OTP rejected
    bad_code = '000000' if real_code != '000000' else '111111'
    wrong = client.post(
        '/api/v1/auth/email/verify-otp',
        json={'attempt_id': attempt_id, 'email': 'akhil@example.com', 'code': bad_code, 'purpose': 'register'},
    )
    assert wrong.status_code == 400

    # Correct OTP succeeds
    good = client.post(
        '/api/v1/auth/email/verify-otp',
        json={'attempt_id': attempt_id, 'email': 'akhil@example.com', 'code': real_code, 'purpose': 'register'},
    )
    assert good.status_code == 200
    proof = good.json()['verification_proof']

    # Register completes without phone, sets HttpOnly cookies, hides tokens from default JSON
    reg = client.post(
        '/api/v1/auth/register',
        json={
            'full_name': 'Akhil Appu',
            'email': 'akhil@example.com',
            'country': 'IN',
            'username': 'Akhil_Appu',
            'password': 'StrongPassword1!',
            'confirm_password': 'StrongPassword1!',
            'agree_to_terms': True,
            'attempt_id': attempt_id,
            'verification_proof': proof,
        },
    )
    assert reg.status_code == 201, reg.text
    body = reg.json()
    assert body['user']['email'] == 'akhil@example.com'
    assert body['user']['phone'] is None
    assert body['user']['currency'] == 'INR'
    assert body['user']['email_verified'] is True
    assert body['tokens'] is None
    assert body['token_type'] == 'cookie'
    assert 'cv_access_token' in client.cookies

    # Reusing same verification proof is rejected
    reuse = client.post(
        '/api/v1/auth/register',
        json={
            'full_name': 'Akhil Appu 2',
            'email': 'akhil@example.com',
            'country': 'IN',
            'username': 'akhil_2',
            'password': 'StrongPassword1!',
            'confirm_password': 'StrongPassword1!',
            'agree_to_terms': True,
            'attempt_id': attempt_id,
            'verification_proof': proof,
        },
    )
    assert reuse.status_code == 403

    # Duplicate email rejected at OTP step
    dup_email = client.post('/api/v1/auth/email/send-otp', json={'email': 'akhil@example.com', 'purpose': 'register'})
    assert dup_email.status_code == 409

    # Logout requires CSRF
    assert client.post('/api/v1/auth/logout', json={}).status_code == 403
    csrf = client.cookies.get('cv_csrf_token')
    assert client.post('/api/v1/auth/logout', json={}, headers={'X-CSRF-Token': csrf}).status_code == 204
    assert client.get('/api/v1/users/me').status_code == 401
    set_email_provider_for_testing(None)


def test_expired_and_max_attempts_otp_rejected() -> None:
    rate_limiter.reset()
    transport = FakeEmailTransport()
    set_email_provider_for_testing(transport)
    client = TestClient(app)

    send_res = client.post('/api/v1/auth/email/send-otp', json={'email': 'expiry@example.com', 'purpose': 'register'})
    assert send_res.status_code == 200
    att = send_res.json()['attempt_id']

    with SessionLocal() as db:
        row = db.scalar(select(EmailVerification).where(EmailVerification.attempt_id == att))
        assert row is not None
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

    exp_res = client.post(
        '/api/v1/auth/email/verify-otp',
        json={'attempt_id': att, 'email': 'expiry@example.com', 'code': transport.last_otp('expiry@example.com'), 'purpose': 'register'},
    )
    assert exp_res.status_code == 400
    assert 'expired' in exp_res.json()['detail'].lower()

    # Attempt limit
    send2 = client.post('/api/v1/auth/email/send-otp', json={'email': 'limit@example.com', 'purpose': 'register'})
    att2 = send2.json()['attempt_id']
    for _ in range(5):
        client.post('/api/v1/auth/email/verify-otp', json={'attempt_id': att2, 'email': 'limit@example.com', 'code': '999999', 'purpose': 'register'})
    locked = client.post('/api/v1/auth/email/verify-otp', json={'attempt_id': att2, 'email': 'limit@example.com', 'code': '999999', 'purpose': 'register'})
    assert locked.status_code == 429
    set_email_provider_for_testing(None)


def test_login_refresh_rotation_password_reset_and_multi_user() -> None:
    rate_limiter.reset()
    transport = FakeEmailTransport()
    set_email_provider_for_testing(transport)
    client = TestClient(app)

    # Unknown user & wrong password fail
    assert client.post('/api/v1/auth/login', json={'email': 'nobody@example.com', 'password': 'StrongPassword1!'}).status_code == 401
    assert client.post('/api/v1/auth/login', json={'email': 'akhil@example.com', 'password': 'WrongPassword1!'}).status_code == 401

    # Valid email + password login
    login = client.post(
        '/api/v1/auth/login',
        json={'email': 'akhil@example.com', 'password': 'StrongPassword1!', 'remember_me': True},
        headers={'X-Auth-Mode': 'bearer'},
    )
    assert login.status_code == 200
    old_refresh = login.json()['tokens']['refresh_token']

    ref = client.post('/api/v1/auth/refresh', json={'refresh_token': old_refresh}, headers={'X-Auth-Mode': 'bearer'})
    assert ref.status_code == 200
    new_refresh = ref.json()['tokens']['refresh_token']
    assert new_refresh != old_refresh
    assert client.post('/api/v1/auth/refresh', json={'refresh_token': old_refresh}).status_code == 401

    # Password reset via Email OTP
    att_r, proof_r = _complete_email_otp(client, transport, 'akhil@example.com', purpose='reset_password')
    rst = client.post(
        '/api/v1/auth/reset-password-email',
        json={
            'email': 'akhil@example.com',
            'attempt_id': att_r,
            'verification_proof': proof_r,
            'new_password': 'NewStrongPassword2!',
            'confirm_password': 'NewStrongPassword2!',
        },
    )
    assert rst.status_code == 200
    assert client.post('/api/v1/auth/login', json={'email': 'akhil@example.com', 'password': 'NewStrongPassword2!'}).status_code == 200

    # Second user without phone number registers cleanly with distinct UUID
    att2, proof2 = _complete_email_otp(client, transport, 'second@example.com', purpose='register')
    reg2 = client.post(
        '/api/v1/auth/register',
        json={
            'full_name': 'Second User',
            'email': 'second@example.com',
            'country': 'US',
            'username': 'second_user',
            'password': 'StrongPassword1!',
            'confirm_password': 'StrongPassword1!',
            'agree_to_terms': True,
            'attempt_id': att2,
            'verification_proof': proof2,
        },
    )
    assert reg2.status_code == 201
    with SessionLocal() as db:
        users = db.scalars(select(User)).all()
        assert len(users) >= 2
        assert len({u.id for u in users}) == len(users)
    set_email_provider_for_testing(None)


def test_send_email_otp_rejects_reserved_username_with_422_and_handles_provider_failure() -> None:
    rate_limiter.reset()

    class RejectingEmailTransport:
        name = 'resend'

        def is_configured(self) -> bool:
            return True

        def send_email(self, to_email: str, subject: str, html_body: str, text_body: str = '') -> EmailSendResult:
            return EmailSendResult(
                sent=False,
                provider='resend',
                error_code='unverified_sender_domain',
                error='Verification email could not be sent because the sender domain is not verified with the email provider.',
            )

    set_email_provider_for_testing(RejectingEmailTransport())
    client = TestClient(app)

    bad_uname = client.post(
        '/api/v1/auth/email/send-otp',
        json={'email': 'baduser@example.com', 'username': 'admin', 'purpose': 'register'},
    )
    assert bad_uname.status_code == 422

    rejected = client.post(
        '/api/v1/auth/email/send-otp',
        json={'email': 'domainerr@example.com', 'username': 'valid_user_99', 'purpose': 'register'},
    )
    assert rejected.status_code == 502
    assert 'not verified' in rejected.json()['detail'].lower()
    set_email_provider_for_testing(None)


def test_email_service_unconfigured_returns_structured_error() -> None:
    svc = EmailService()
    res = svc.send_email('nobody@example.com', 'Test', '<p>Hi</p>', 'Hi')
    assert res.sent is False
    assert res.error_code == 'provider_unconfigured'

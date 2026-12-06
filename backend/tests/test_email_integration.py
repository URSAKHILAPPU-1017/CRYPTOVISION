import os
from pathlib import Path
import smtplib
import tempfile
from unittest.mock import MagicMock, patch

TEST_DB = Path(tempfile.gettempdir()) / 'cryptovision-email-unit-test.db'
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ['DATABASE_URL'] = f'sqlite:///{TEST_DB.as_posix()}'
os.environ['JWT_SECRET_KEY'] = 'test-secret-key-for-email-unit-suite-32-chars'

from fastapi.testclient import TestClient
import httpx

from app.core.config import Settings, get_email_config_diagnostics, get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.integrations.email import EmailService, build_otp_email
from app.main import app
from app.models import User

get_settings.cache_clear()
Base.metadata.create_all(bind=engine)


def test_email_config_diagnostics_for_resend_smtp_and_invalid() -> None:
    s_resend_missing = Settings(email_provider='resend', email_api_key=None, email_from_address='no-reply@cryptovision.app')
    d1 = get_email_config_diagnostics(s_resend_missing)
    assert d1['configured'] is False
    assert 'EMAIL_API_KEY' in d1['missing_variables']

    s_smtp_missing = Settings(email_provider='smtp', smtp_host=None, smtp_username=None, smtp_password=None)
    d2 = get_email_config_diagnostics(s_smtp_missing)
    assert d2['configured'] is False
    assert 'SMTP_HOST' in d2['missing_variables']
    assert 'SMTP_USERNAME' in d2['missing_variables']
    assert 'SMTP_PASSWORD' in d2['missing_variables']

    s_unsupported = Settings(email_provider='unknown_mailer')
    d3 = get_email_config_diagnostics(s_unsupported)
    assert d3['configured'] is False

    s_ok = Settings(email_provider='resend', email_api_key='re_test_123', email_from_address='no-reply@cryptovision.app')
    d4 = get_email_config_diagnostics(s_ok)
    assert d4['configured'] is True
    assert d4['missing_variables'] == []


def test_build_otp_email_branding_and_safety() -> None:
    subject, html_body, text_body = build_otp_email('482910', 'register', 'Akhil', expires_minutes=5)
    assert 'CRYPTO VISION' in subject
    assert 'See the Market. Understand the Risk. Invest with Intelligence.' in html_body
    assert '482910' in html_body and '482910' in text_body
    assert '5 minutes' in html_body
    assert 'Security warning' in html_body
    assert 'Automated verification message' in html_body


def test_resend_provider_responses_and_transient_retry(monkeypatch) -> None:
    monkeypatch.setenv('EMAIL_PROVIDER', 'resend')
    monkeypatch.setenv('EMAIL_API_KEY', 're_test_key')
    monkeypatch.setenv('EMAIL_FROM_ADDRESS', 'onboarding@resend.dev')
    get_settings.cache_clear()
    svc = EmailService()

    # 1. Transient 503 then 200 retry succeeds
    resp_503 = MagicMock(status_code=503, headers={})
    resp_200 = MagicMock(status_code=200, headers={'content-type': 'application/json'})
    resp_200.json.return_value = {'id': 'em_123'}
    with patch('app.integrations.email.time.sleep'), patch('httpx.Client.post', side_effect=[resp_503, resp_200]) as mock_post:
        res = svc.send_email('user@example.com', 'Subj', '<p>Body</p>', 'Body')
        assert res.sent is True
        assert res.message_id == 'em_123'
        assert mock_post.call_count == 2

    # 2. 401 Auth failure does NOT retry
    resp_401 = MagicMock(status_code=401, headers={})
    with patch('httpx.Client.post', return_value=resp_401) as mock_post:
        res = svc.send_email('user@example.com', 'Subj', '<p>Body</p>', 'Body')
        assert res.sent is False
        assert res.error_code == 'provider_auth_failed'
        assert mock_post.call_count == 1

    # 3. 403 Unverified domain does NOT retry
    resp_403 = MagicMock(status_code=403, headers={'content-type': 'application/json'})
    resp_403.json.return_value = {'message': 'The cryptovision.app domain is not verified.'}
    with patch('httpx.Client.post', return_value=resp_403) as mock_post:
        res = svc.send_email('user@example.com', 'Subj', '<p>Body</p>', 'Body')
        assert res.sent is False
        assert res.error_code == 'unverified_sender_domain'
        assert mock_post.call_count == 1

    # 4. Timeout retries and returns provider_timeout
    with patch('app.integrations.email.time.sleep'), patch('httpx.Client.post', side_effect=httpx.TimeoutException('timed out')):
        res = svc.send_email('user@example.com', 'Subj', '<p>Body</p>', 'Body')
        assert res.sent is False
        assert res.error_code == 'provider_timeout'

    get_settings.cache_clear()


def test_smtp_provider_starttls_ssl_and_errors(monkeypatch) -> None:
    monkeypatch.setenv('EMAIL_PROVIDER', 'smtp')
    monkeypatch.setenv('SMTP_HOST', 'smtp.example.com')
    monkeypatch.setenv('SMTP_PORT', '587')
    monkeypatch.setenv('SMTP_USERNAME', 'sender@example.com')
    monkeypatch.setenv('SMTP_PASSWORD', 'app-pass')
    monkeypatch.setenv('EMAIL_FROM_ADDRESS', 'sender@example.com')
    get_settings.cache_clear()
    svc = EmailService()

    with patch('smtplib.SMTP') as mock_smtp:
        instance = mock_smtp.return_value.__enter__.return_value
        res = svc.send_email('user@example.com', 'Subj', '<p>Body</p>', 'Body')
        assert res.sent is True
        instance.starttls.assert_called_once()
        instance.login.assert_called_once()
        instance.send_message.assert_called_once()

    with patch('smtplib.SMTP') as mock_smtp:
        instance = mock_smtp.return_value.__enter__.return_value
        instance.login.side_effect = smtplib.SMTPAuthenticationError(535, b'Bad credentials')
        res = svc.send_email('user@example.com', 'Subj', '<p>Body</p>', 'Body')
        assert res.sent is False
        assert res.error_code == 'provider_auth_failed'

    monkeypatch.setenv('SMTP_PORT', '465')
    get_settings.cache_clear()
    svc_ssl = EmailService()
    with patch('smtplib.SMTP_SSL') as mock_ssl:
        res = svc_ssl.send_email('user@example.com', 'Subj', '<p>Body</p>', 'Body')
        assert res.sent is True
        mock_ssl.assert_called_once()

    get_settings.cache_clear()


def test_unverified_account_cannot_login(monkeypatch) -> None:
    monkeypatch.setenv('EMAIL_API_KEY', '')
    get_settings.cache_clear()
    with SessionLocal() as db:
        u = User(
            full_name='Unverified Account',
            email='unverified_login@example.com',
            email_normalized='unverified_login@example.com',
            country='US',
            currency='USD',
            username='unverified_login_u',
            username_normalized='unverified_login_u',
            password_hash=hash_password('StrongPassword1!'),
            email_verified=False,
            phone_verified=False,
        )
        db.add(u)
        db.commit()

    client = TestClient(app)
    res = client.post('/api/v1/auth/login', json={'email': 'unverified_login@example.com', 'password': 'StrongPassword1!'})
    assert res.status_code == 403
    assert 'verification' in res.json()['detail'].lower()

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import os
from pathlib import Path
import re
import tempfile

TEST_DB = Path(tempfile.gettempdir()) / 'cryptovision-platform-email-test.db'
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ['DATABASE_URL'] = f'sqlite:///{TEST_DB.as_posix()}'
os.environ['JWT_SECRET_KEY'] = 'test-secret-key-for-platform-suite-32-chars'

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.rate_limit import rate_limiter
from app.integrations.email import EmailSendResult, set_email_provider_for_testing
from app.main import app
from app.models import ExchangeRate, MarketSnapshot, PriceHistory

get_settings.cache_clear()
Base.metadata.create_all(bind=engine)


class StubEmailTransport:
    name = 'test_email'

    def __init__(self) -> None:
        self.codes: dict[str, str] = {}

    def is_configured(self) -> bool:
        return True

    def send_email(self, to_email: str, subject: str, html_body: str, text_body: str = '') -> EmailSendResult:
        m = re.search(r'\b(\d{6})\b', text_body)
        if m:
            self.codes[to_email] = m.group(1)
        return EmailSendResult(sent=True, provider=self.name)


def _register_user(client: TestClient, email_transport: StubEmailTransport, email: str, username: str, country: str = 'US') -> dict:
    send = client.post('/api/v1/auth/email/send-otp', json={'email': email, 'full_name': username, 'purpose': 'register'})
    assert send.status_code == 200
    att = send.json()['attempt_id']
    ver = client.post('/api/v1/auth/email/verify-otp', json={'attempt_id': att, 'email': email, 'code': email_transport.codes[email], 'purpose': 'register'})
    assert ver.status_code == 200
    reg = client.post(
        '/api/v1/auth/register',
        json={
            'full_name': username,
            'email': email,
            'country': country,
            'username': username,
            'password': 'StrongPassword1!',
            'confirm_password': 'StrongPassword1!',
            'agree_to_terms': True,
            'attempt_id': att,
            'verification_proof': ver.json()['verification_proof'],
        },
        headers={'X-Auth-Mode': 'bearer'},
    )
    assert reg.status_code == 201, reg.text
    return reg.json()


def _seed_market_and_history() -> None:
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        db.merge(ExchangeRate(base_currency='USD', target_currency='INR', rate=Decimal('85.00'), source='test_fx', fetched_at=now))
        db.merge(MarketSnapshot(
            asset_id='bitcoin', symbol='BTC', name='Bitcoin', price_usd=Decimal('60000'),
            change_24h_pct=2.5, high_24h_usd=Decimal('61000'), low_24h_usd=Decimal('58000'),
            market_cap_usd=Decimal('1200000000000'), volume_24h_usd=Decimal('25000000000'),
            market_cap_rank=1, source='coingecko', fetched_at=now,
        ))
        db.merge(MarketSnapshot(
            asset_id='ethereum', symbol='ETH', name='Ethereum', price_usd=Decimal('3000'),
            change_24h_pct=1.2, high_24h_usd=Decimal('3100'), low_24h_usd=Decimal('2900'),
            market_cap_usd=Decimal('360000000000'), volume_24h_usd=Decimal('12000000000'),
            market_cap_rank=2, source='coingecko', fetched_at=now,
        ))
        for i in range(90):
            ts = now - timedelta(days=(89 - i))
            btc_p = Decimal(str(50000 + i * 110 + ((i % 5) - 2) * 350))
            eth_p = Decimal(str(2500 + i * 5 + ((i % 4) - 1) * 30))
            db.add(PriceHistory(asset_id='bitcoin', vs_currency='usd', timestamp=ts, price=btc_p))
            db.add(PriceHistory(asset_id='ethereum', vs_currency='usd', timestamp=ts, price=eth_p))
        db.commit()


def test_multi_user_portfolio_isolation_risk_optimizer_ml_alerts_and_pdf() -> None:
    rate_limiter.reset()
    transport = StubEmailTransport()
    set_email_provider_for_testing(transport)
    _seed_market_and_history()

    client_a = TestClient(app)
    client_b = TestClient(app)

    user_a = _register_user(client_a, transport, 'alice@example.com', 'alice_alpha')
    user_b = _register_user(client_b, transport, 'bob@example.com', 'bob_beta')
    headers_a = {'Authorization': f"Bearer {user_a['tokens']['access_token']}"}
    headers_b = {'Authorization': f"Bearer {user_b['tokens']['access_token']}"}

    p_res = client_a.post('/api/v1/portfolios', json={'name': 'Core Holdings'}, headers=headers_a)
    assert p_res.status_code == 201
    pid = p_res.json()['id']

    tx1 = client_a.post('/api/v1/transactions', json={
        'portfolio_id': pid, 'asset_id': 'bitcoin', 'asset_symbol': 'BTC', 'asset_name': 'Bitcoin',
        'transaction_type': 'buy', 'quantity': '1.0', 'unit_price': '50000', 'fee': '50', 'quote_currency': 'USD',
    }, headers=headers_a)
    assert tx1.status_code == 201

    tx2 = client_a.post('/api/v1/transactions', json={
        'portfolio_id': pid, 'asset_id': 'ethereum', 'asset_symbol': 'ETH', 'asset_name': 'Ethereum',
        'transaction_type': 'buy', 'quantity': '10.0', 'unit_price': '2500', 'fee': '25', 'quote_currency': 'USD',
    }, headers=headers_a)
    assert tx2.status_code == 201

    bad_sell = client_a.post('/api/v1/transactions', json={
        'portfolio_id': pid, 'asset_id': 'bitcoin', 'transaction_type': 'sell',
        'quantity': '5.0', 'unit_price': '60000', 'fee': '0', 'quote_currency': 'USD',
    }, headers=headers_a)
    assert bad_sell.status_code == 422

    sum_usd = client_a.get(f'/api/v1/portfolios/{pid}/summary', headers=headers_a)
    assert sum_usd.status_code == 200
    assert sum_usd.json()['total_value'] == 90000.0

    sum_inr = client_a.get(f'/api/v1/portfolios/{pid}/summary?currency=INR', headers=headers_a)
    assert sum_inr.status_code == 200
    assert sum_inr.json()['total_value'] == 90000.0 * 85.0

    assert client_b.get(f'/api/v1/portfolios/{pid}/summary', headers=headers_b).status_code == 404
    assert client_b.delete(f'/api/v1/portfolios/{pid}', headers=headers_b).status_code == 404
    assert client_b.post(f'/api/v1/intelligence/risk/{pid}', headers=headers_b).status_code == 404

    risk = client_a.post(f'/api/v1/intelligence/risk/{pid}', json={'window_days': 90}, headers=headers_a)
    assert risk.status_code == 200
    assert risk.json()['status'] == 'computed'
    assert risk.json()['metrics']['sharpe_ratio'] is not None

    opt = client_a.post(f'/api/v1/intelligence/optimize/{pid}', json={'objective': 'max_sharpe'}, headers=headers_a)
    assert opt.status_code == 200
    assert opt.json()['status'] == 'computed'

    pred = client_a.get('/api/v1/intelligence/predict/bitcoin?horizon_days=7&model=xgboost', headers=headers_a)
    assert pred.status_code == 200
    assert pred.json()['status'] == 'computed'

    doc = client_a.get(f'/api/v1/intelligence/doctor/{pid}', headers=headers_a)
    assert doc.status_code == 200

    ans = client_a.post('/api/v1/intelligence/assistant', json={'question': 'What is my portfolio risk and allocation?', 'portfolio_id': pid}, headers=headers_a)
    assert ans.status_code == 200
    assert 'get_portfolio_summary' in ans.json()['tools_used']
    assert 'id' in ans.json()

    hist_a = client_a.get('/api/v1/intelligence/assistant/history', headers=headers_a)
    assert hist_a.status_code == 200
    assert len(hist_a.json()) == 1
    assert hist_a.json()[0]['question'] == 'What is my portfolio risk and allocation?'

    hist_b = client_b.get('/api/v1/intelligence/assistant/history', headers=headers_b)
    assert hist_b.status_code == 200
    assert hist_b.json() == []

    del_hist = client_a.delete('/api/v1/intelligence/assistant/history', headers=headers_a)
    assert del_hist.status_code == 204
    assert client_a.get('/api/v1/intelligence/assistant/history', headers=headers_a).json() == []

    al = client_a.post('/api/v1/alerts', json={
        'asset_id': 'bitcoin', 'symbol': 'BTC', 'alert_type': 'price_above', 'threshold_value': '50000', 'currency': 'USD',
    }, headers=headers_a)
    assert al.status_code == 201
    ev = client_a.post('/api/v1/alerts/evaluate', headers=headers_a)
    assert ev.status_code == 200
    assert ev.json()['triggered_count'] == 1

    pdf = client_a.post(f'/api/v1/intelligence/reports/{pid}/pdf', headers=headers_a)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b'%PDF')

    tx_id = tx2.json()['id']
    assert client_b.put(f'/api/v1/transactions/{tx_id}', json={'quantity': '12'}, headers=headers_b).status_code == 404
    assert client_a.put(f'/api/v1/transactions/{tx_id}', json={'quantity': '12'}, headers=headers_a).status_code == 200
    assert client_a.get(f'/api/v1/portfolios/{pid}/summary', headers=headers_a).json()['total_value'] == 96000.0

    health = client_a.get('/api/v1/health')
    assert health.status_code == 200
    assert health.json()['status'] == 'ok'
    assert 'alembic_revision' in health.json()

    root_health = client_a.get('/api/health')
    assert root_health.status_code == 200
    assert root_health.json()['app_running'] is True

    ver_health = client_a.get('/api/health/version')
    assert ver_health.status_code == 200
    assert ver_health.json()['version'] == '1.0.0'

    db_health = client_a.get('/api/health/database')
    assert db_health.status_code == 200
    assert db_health.json()['status'] == 'connected'
    assert db_health.json()['connected'] is True

    assert client_a.post('/api/v1/cron/evaluate-alerts').status_code == 401
    monkeypatch_secret = 'test-cron-secret-value-12345'
    os.environ['CRON_SECRET'] = monkeypatch_secret
    get_settings.cache_clear()
    try:
        assert client_a.post('/api/v1/cron/evaluate-alerts', headers={'Authorization': 'Bearer wrong'}).status_code == 401
        cron_ok = client_a.post('/api/v1/cron/evaluate-alerts', headers={'Authorization': f'Bearer {monkeypatch_secret}'})
        assert cron_ok.status_code == 200
        assert cron_ok.json()['status'] == 'ok'
    finally:
        os.environ.pop('CRON_SECRET', None)
        get_settings.cache_clear()

    set_email_provider_for_testing(None)


def test_postgresql_database_url_parsing_ssl_and_serverless_pool(monkeypatch):
    from sqlalchemy.pool import NullPool
    from app.core.config import Settings, build_postgres_url
    from app.core.database import build_engine

    special_pw = 'p@ss:w/o%rd#123!+'
    built = build_postgres_url(
        host='ep-cool-pooler.ap-southeast-1.aws.neon.tech',
        port=5432,
        database='neondb',
        username='neondb_owner',
        password=special_pw,
    )
    cfg = Settings(_env_file=None, database_url=built.render_as_string(hide_password=False))
    parsed = cfg.sqlalchemy_url
    assert parsed.get_backend_name() == 'postgresql'
    assert parsed.host == 'ep-cool-pooler.ap-southeast-1.aws.neon.tech'
    assert parsed.password == special_pw
    assert cfg.db_config_issues == []

    missing_cfg = Settings(_env_file=None, database_url=None)
    assert missing_cfg.db_config_issues == ['DATABASE_URL (missing or placeholder)']
    assert missing_cfg.is_sqlite is False

    prod_sqlite_cfg = Settings(_env_file=None, environment='production', database_url='sqlite:///./crypto_vision.db')
    assert any('not permitted in production' in issue for issue in prod_sqlite_cfg.db_config_issues)

    monkeypatch.setenv('VERCEL', '1')
    serverless_cfg = Settings(_env_file=None, database_url=built.render_as_string(hide_password=False))
    assert serverless_cfg.use_null_pool is True
    serverless_engine = build_engine(built)
    # Local build_engine reads global settings unless DB_POOL_MODE/VERCEL triggers NullPool; verify NullPool mode via build_engine when cached settings cleared
    get_settings.cache_clear()
    try:
        serverless_engine.dispose()
        vercel_engine = build_engine(built)
        assert isinstance(vercel_engine.pool, NullPool)
        vercel_engine.dispose()
    finally:
        monkeypatch.delenv('VERCEL', raising=False)
        get_settings.cache_clear()

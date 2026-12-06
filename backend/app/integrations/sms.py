from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class SmsSendResult:
    delivered: bool
    provider: str
    provider_sid: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class SmsCheckResult:
    valid: bool
    provider: str
    status: str
    error: str | None = None


class SmsVerificationProvider(Protocol):
    name: str

    def is_configured(self) -> bool: ...

    def send_otp(self, phone_e164: str) -> SmsSendResult: ...

    def verify_otp(self, phone_e164: str, code: str) -> SmsCheckResult: ...


class TwilioVerifyProvider:
    name = 'twilio_verify'

    def __init__(self, settings: Settings) -> None:
        self.account_sid = settings.twilio_account_sid
        self.auth_token = settings.twilio_auth_token
        self.service_sid = settings.twilio_verify_service_sid

    def is_configured(self) -> bool:
        return bool(self.account_sid and self.auth_token and self.service_sid)

    def send_otp(self, phone_e164: str) -> SmsSendResult:
        if not self.is_configured():
            return SmsSendResult(
                delivered=False,
                provider=self.name,
                error='SMS verification service is not configured. Configure TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_VERIFY_SERVICE_SID.',
            )
        url = f'https://verify.twilio.com/v2/Services/{self.service_sid}/Verifications'
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.post(
                    url,
                    auth=(self.account_sid or '', self.auth_token or ''),
                    data={'To': phone_e164, 'Channel': 'sms'},
                )
            if response.status_code >= 400:
                payload = response.json() if response.headers.get('content-type', '').startswith('application/json') else {}
                return SmsSendResult(
                    delivered=False,
                    provider=self.name,
                    error=payload.get('message') or f'SMS provider returned HTTP {response.status_code}.',
                )
            data = response.json()
            return SmsSendResult(delivered=True, provider=self.name, provider_sid=data.get('sid'))
        except httpx.HTTPError as exc:
            return SmsSendResult(delivered=False, provider=self.name, error=f'SMS provider network error: {exc}')

    def verify_otp(self, phone_e164: str, code: str) -> SmsCheckResult:
        if not self.is_configured():
            return SmsCheckResult(
                valid=False,
                provider=self.name,
                status='unconfigured',
                error='SMS verification service is not configured.',
            )
        url = f'https://verify.twilio.com/v2/Services/{self.service_sid}/VerificationCheck'
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.post(
                    url,
                    auth=(self.account_sid or '', self.auth_token or ''),
                    data={'To': phone_e164, 'Code': code},
                )
            if response.status_code >= 400:
                payload = response.json() if response.headers.get('content-type', '').startswith('application/json') else {}
                return SmsCheckResult(
                    valid=False,
                    provider=self.name,
                    status='error',
                    error=payload.get('message') or f'OTP check failed with HTTP {response.status_code}.',
                )
            data = response.json()
            status = str(data.get('status', 'pending'))
            return SmsCheckResult(valid=(status == 'approved'), provider=self.name, status=status)
        except httpx.HTTPError as exc:
            return SmsCheckResult(valid=False, provider=self.name, status='error', error=f'SMS verification network error: {exc}')


_provider_override: SmsVerificationProvider | None = None


def set_sms_provider_for_testing(provider: SmsVerificationProvider | None) -> None:
    global _provider_override
    _provider_override = provider


def get_sms_provider() -> SmsVerificationProvider:
    if _provider_override is not None:
        return _provider_override
    settings = get_settings()
    return TwilioVerifyProvider(settings)

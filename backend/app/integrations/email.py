from dataclasses import dataclass
from email.message import EmailMessage
import html
import smtplib
import socket
import time
from typing import Protocol

import httpx

from app.core.config import get_email_config_diagnostics, get_settings
from app.core.logging_config import get_logger

logger = get_logger('email')


@dataclass(frozen=True)
class EmailSendResult:
    sent: bool
    provider: str
    error_code: str | None = None
    error: str | None = None
    message_id: str | None = None


class EmailDeliveryProvider(Protocol):
    name: str

    def is_configured(self) -> bool: ...

    def send_email(self, to_email: str, subject: str, html_body: str, text_body: str = '') -> EmailSendResult: ...


def build_otp_email(code: str, purpose: str, recipient_name: str | None = None, expires_minutes: int = 5) -> tuple[str, str, str]:
    safe_name = html.escape((recipient_name or 'Investor').strip() or 'Investor')
    safe_code = html.escape(code)
    purpose_title = {
        'register': 'Verify your CRYPTO VISION account',
        'reset_password': 'Reset your CRYPTO VISION password',
        'change_email': 'Confirm your new CRYPTO VISION email',
    }.get(purpose, 'CRYPTO VISION verification code')

    welcome_line = (
        'Welcome to CRYPTO VISION. Use the six-digit verification code below to verify your email address and activate your workspace:'
        if purpose == 'register'
        else f'Hello {safe_name}, enter the six-digit verification code below to continue:'
    )

    subject = f'{purpose_title} — Verification Code'
    text_body = (
        'CRYPTO VISION — See the Market. Understand the Risk. Invest with Intelligence.\n\n'
        f'Hello {recipient_name or "Investor"},\n\n'
        f'Your verification code is: {code}\n'
        f'This code is required to verify your account and expires in {expires_minutes} minutes.\n\n'
        'Security warning: Never share this code with anyone. CRYPTO VISION will never ask you for your verification code.\n\n'
        '© 2026 CRYPTO VISION · Automated account security notice.\n'
    )
    html_body = f"""<!doctype html>
<html>
  <body style="margin:0;padding:24px;background:#080A12;font-family:Arial,Helvetica,sans-serif;color:#F8FAFC;">
    <table width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;margin:0 auto;background:#151B2A;border:1px solid #293247;border-radius:12px;overflow:hidden;">
      <tr>
        <td style="padding:24px 28px;border-bottom:1px solid #293247;background:#101421;">
          <div style="font-size:13px;letter-spacing:2px;color:#A78BFA;font-weight:700;">CRYPTO VISION</div>
          <div style="font-size:11px;color:#94A3B8;margin-top:4px;">See the Market. Understand the Risk. Invest with Intelligence.</div>
        </td>
      </tr>
      <tr>
        <td style="padding:28px;">
          <h2 style="margin:0 0 12px;font-size:20px;color:#F8FAFC;">{purpose_title}</h2>
          <p style="margin:0 0 18px;font-size:14px;line-height:1.6;color:#CBD5E1;">Hello {safe_name},</p>
          <p style="margin:0 0 18px;font-size:14px;line-height:1.6;color:#94A3B8;">{welcome_line}</p>
          <div style="margin:22px 0;padding:18px;text-align:center;background:#080A12;border:1px solid #8B5CF6;border-radius:10px;">
            <span style="font-family:'Courier New',monospace;font-size:34px;letter-spacing:8px;font-weight:700;color:#F8FAFC;">{safe_code}</span>
          </div>
          <p style="margin:0 0 14px;font-size:13px;color:#CBD5E1;">This code expires in <strong>{expires_minutes} minutes</strong> and can only be used once.</p>
          <div style="margin-top:20px;padding:12px 14px;background:rgba(239,68,68,0.1);border:1px solid rgba(239,68,68,0.35);border-radius:8px;font-size:12px;line-height:1.5;color:#FCA5A5;">
            <strong>Security warning:</strong> Never share this verification code with anyone. CRYPTO VISION support will never request this code.
          </div>
        </td>
      </tr>
      <tr>
        <td style="padding:16px 28px;border-top:1px solid #293247;background:#101421;font-size:11px;color:#64748B;line-height:1.5;">
          © 2026 CRYPTO VISION · Automated verification message. If you did not request this code, safely ignore this email.
        </td>
      </tr>
    </table>
  </body>
</html>"""
    return subject, html_body, text_body


class EmailService:
    def __init__(self) -> None:
        settings = get_settings()
        self.provider = (settings.email_provider or 'resend').lower().strip()
        self.api_key = settings.effective_email_api_key
        self.sender = settings.effective_email_sender
        self.sender_address = settings.effective_sender_address
        self.settings = settings

    @property
    def name(self) -> str:
        return self.provider

    def is_configured(self) -> bool:
        return self.settings.email_configured

    def check_connectivity(self) -> tuple[bool, str]:
        diag = get_email_config_diagnostics(self.settings)
        if not diag['configured']:
            return False, str(diag['message'])

        if self.provider == 'resend':
            try:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.get(
                        'https://api.resend.com/domains',
                        headers={'Authorization': f'Bearer {self.api_key}'},
                    )
                if resp.status_code == 200:
                    domains = resp.json().get('data', [])
                    verified = [d.get('name') for d in domains if d.get('status') == 'verified']
                    return True, f'Resend API reachable and authenticated (verified domains: {verified or "sandbox onboarding@resend.dev only"}).'
                if resp.status_code == 401:
                    return False, 'Resend API rejected EMAIL_API_KEY (HTTP 401 Unauthorized).'
                if resp.status_code == 403:
                    return True, 'Resend API key authenticated (send-only restricted key).'
                return False, f'Resend API returned HTTP {resp.status_code}.'
            except httpx.HTTPError as exc:
                return False, f'Resend API unreachable: {type(exc).__name__}'

        if self.provider == 'smtp':
            try:
                host = self.settings.smtp_host or ''
                port = self.settings.smtp_port
                username = self.settings.smtp_username or self.sender_address
                password = self.settings.smtp_password or self.api_key or ''
                if port == 465:
                    with smtplib.SMTP_SSL(host, port, timeout=10) as server:
                        if username and password:
                            server.login(username, password)
                else:
                    with smtplib.SMTP(host, port, timeout=10) as server:
                        server.ehlo()
                        if self.settings.smtp_use_tls:
                            server.starttls()
                            server.ehlo()
                        if username and password:
                            server.login(username, password)
                return True, f'SMTP server {host}:{port} reachable and authenticated.'
            except smtplib.SMTPAuthenticationError:
                return False, 'SMTP authentication failed. Check SMTP_USERNAME and SMTP_PASSWORD.'
            except Exception as exc:
                return False, f'SMTP connection check failed: {type(exc).__name__}'

        return False, f'Unsupported provider: {self.provider}'

    def _send_via_resend(self, to_email: str, subject: str, html_body: str, text_body: str) -> EmailSendResult:
        max_attempts = 3
        for attempt in range(max_attempts):
            try:
                with httpx.Client(timeout=12.0) as client:
                    response = client.post(
                        'https://api.resend.com/emails',
                        headers={'Authorization': f'Bearer {self.api_key}'},
                        json={
                            'from': self.sender,
                            'to': [to_email],
                            'subject': subject,
                            'html': html_body,
                            'text': text_body or None,
                        },
                    )
                if response.status_code in (200, 201):
                    data = response.json() if 'application/json' in response.headers.get('content-type', '') else {}
                    return EmailSendResult(sent=True, provider='resend', message_id=data.get('id'))
                if response.status_code == 401:
                    logger.warning('Resend authentication rejected (HTTP 401)')
                    return EmailSendResult(
                        sent=False,
                        provider='resend',
                        error_code='provider_auth_failed',
                        error='Email provider authentication failed. Check EMAIL_API_KEY configuration.',
                    )
                if response.status_code == 403:
                    payload = response.json() if 'application/json' in response.headers.get('content-type', '') else {}
                    msg = str(payload.get('message') or '')
                    logger.warning('Resend rejected sender/domain (HTTP 403): %s', msg)
                    return EmailSendResult(
                        sent=False,
                        provider='resend',
                        error_code='unverified_sender_domain',
                        error='Verification email could not be sent because the sender domain is not verified with Resend.',
                    )
                if response.status_code == 429:
                    logger.warning('Resend rate limit reached (HTTP 429)')
                    return EmailSendResult(
                        sent=False,
                        provider='resend',
                        error_code='provider_rate_limited',
                        error='Email service rate limit reached. Please wait a moment and try again.',
                    )
                if response.status_code in (502, 503, 504) and attempt < max_attempts - 1:
                    time.sleep(0.5 * (2 ** attempt))
                    continue

                payload = response.json() if 'application/json' in response.headers.get('content-type', '') else {}
                msg = str(payload.get('message') or f'HTTP {response.status_code}')
                logger.warning('Resend API rejected delivery (HTTP %s): %s', response.status_code, msg)
                return EmailSendResult(
                    sent=False,
                    provider='resend',
                    error_code='delivery_rejected',
                    error='Verification email could not be delivered by the email provider.',
                )
            except httpx.TimeoutException:
                logger.warning('Resend API request timed out (attempt %d/%d)', attempt + 1, max_attempts)
                if attempt < max_attempts - 1:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                return EmailSendResult(
                    sent=False,
                    provider='resend',
                    error_code='provider_timeout',
                    error='Email service timed out. Please try again in a moment.',
                )
            except httpx.ConnectError:
                logger.warning('Resend API connection error (attempt %d/%d)', attempt + 1, max_attempts)
                if attempt < max_attempts - 1:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                return EmailSendResult(
                    sent=False,
                    provider='resend',
                    error_code='provider_unavailable',
                    error='Email service is temporarily unavailable.',
                )
            except httpx.HTTPError as exc:
                logger.warning('Resend network error: %s', type(exc).__name__)
                return EmailSendResult(
                    sent=False,
                    provider='resend',
                    error_code='provider_unavailable',
                    error='Email service is temporarily unavailable.',
                )
        return EmailSendResult(sent=False, provider='resend', error_code='provider_unavailable', error='Email service is temporarily unavailable.')

    def _send_via_smtp(self, to_email: str, subject: str, html_body: str, text_body: str) -> EmailSendResult:
        msg = EmailMessage()
        msg['Subject'] = subject
        msg['From'] = self.sender
        msg['To'] = to_email
        msg.set_content(text_body or 'Please view this email in an HTML-capable client.')
        msg.add_alternative(html_body, subtype='html')

        host = self.settings.smtp_host or ''
        port = self.settings.smtp_port
        username = self.settings.smtp_username or self.sender_address
        password = self.settings.smtp_password or self.api_key or ''

        max_attempts = 2
        for attempt in range(max_attempts):
            try:
                if port == 465:
                    with smtplib.SMTP_SSL(host, port, timeout=12) as server:
                        if username and password:
                            server.login(username, password)
                        server.send_message(msg)
                else:
                    with smtplib.SMTP(host, port, timeout=12) as server:
                        server.ehlo()
                        if self.settings.smtp_use_tls:
                            server.starttls()
                            server.ehlo()
                        if username and password:
                            server.login(username, password)
                        server.send_message(msg)
                return EmailSendResult(sent=True, provider='smtp')
            except smtplib.SMTPAuthenticationError:
                logger.warning('SMTP authentication failed for host %s', self.settings.smtp_host)
                return EmailSendResult(
                    sent=False,
                    provider='smtp',
                    error_code='provider_auth_failed',
                    error='Email provider authentication failed. Check SMTP_USERNAME and SMTP_PASSWORD.',
                )
            except smtplib.SMTPRecipientsRefused:
                logger.warning('SMTP rejected recipient address')
                return EmailSendResult(
                    sent=False,
                    provider='smtp',
                    error_code='invalid_recipient',
                    error='This email address could not accept verification mail.',
                )
            except (socket.timeout, TimeoutError, smtplib.SMTPServerDisconnected):
                logger.warning('SMTP transient error to %s:%s (attempt %d/%d)', host, port, attempt + 1, max_attempts)
                if attempt < max_attempts - 1:
                    time.sleep(0.5)
                    continue
                return EmailSendResult(
                    sent=False,
                    provider='smtp',
                    error_code='provider_timeout',
                    error='Email service timed out. Please try again in a moment.',
                )
            except smtplib.SMTPException as exc:
                logger.warning('SMTP delivery error: %s', type(exc).__name__)
                return EmailSendResult(
                    sent=False,
                    provider='smtp',
                    error_code='delivery_rejected',
                    error='Verification email could not be delivered.',
                )
            except OSError as exc:
                logger.warning('SMTP network connection error: %s', type(exc).__name__)
                return EmailSendResult(
                    sent=False,
                    provider='smtp',
                    error_code='provider_unavailable',
                    error='Email service is temporarily unavailable.',
                )
        return EmailSendResult(sent=False, provider='smtp', error_code='provider_unavailable', error='Email service is temporarily unavailable.')

    def send_email(self, to_email: str, subject: str, html_body: str, text_body: str = '') -> EmailSendResult:
        diag = get_email_config_diagnostics(self.settings)
        if not diag['configured']:
            return EmailSendResult(
                sent=False,
                provider=self.provider,
                error_code='provider_unconfigured',
                error=str(diag['message']),
            )
        if self.provider == 'resend':
            return self._send_via_resend(to_email, subject, html_body, text_body)
        if self.provider == 'smtp':
            return self._send_via_smtp(to_email, subject, html_body, text_body)
        return EmailSendResult(
            sent=False,
            provider=self.provider,
            error_code='provider_unconfigured',
            error=f'Unsupported email provider configured: {self.provider}',
        )


_email_provider_override: EmailDeliveryProvider | None = None


def set_email_provider_for_testing(provider: EmailDeliveryProvider | None) -> None:
    global _email_provider_override
    _email_provider_override = provider


def get_email_provider() -> EmailDeliveryProvider:
    if _email_provider_override is not None:
        return _email_provider_override
    return EmailService()

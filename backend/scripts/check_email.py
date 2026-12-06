"""Diagnose Crypto Vision email configuration, check provider connectivity, and optionally send a test email.

Usage (from backend/):
    .\.venv\Scripts\python.exe scripts\check_email.py
    .\.venv\Scripts\python.exe scripts\check_email.py --send-test you@example.com
"""
import argparse
from pathlib import Path
from secrets import randbelow
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_email_config_diagnostics, get_settings
from app.integrations.email import EmailService, build_otp_email


def main() -> int:
    parser = argparse.ArgumentParser(description='Crypto Vision Email Configuration Diagnostic')
    parser.add_argument('--send-test', metavar='EMAIL', help='Send an actual test OTP email to this address')
    args = parser.parse_args()

    settings = get_settings()
    diag = get_email_config_diagnostics(settings)

    print('--- Crypto Vision Email Diagnostic ---')
    print('Environment files found:', diag['env_files_loaded'] or 'None (.env missing)')
    print('Selected EMAIL_PROVIDER:', diag['provider'])
    print('Sender identity:', diag['sender'])
    print('Missing variables:', diag['missing_variables'] or 'None')
    print('Configuration status:', 'CONFIGURED' if diag['configured'] else 'BLOCKED (incomplete)')

    if not diag['configured']:
        print('Details:', diag['message'])
        return 2

    service = EmailService()
    reachable, conn_msg = service.check_connectivity()
    print('Provider connectivity:', 'PASS' if reachable else 'FAIL', '-', conn_msg)
    if not reachable:
        return 1

    if args.send_test:
        test_code = f'{randbelow(1_000_000):06d}'
        subject, html_body, text_body = build_otp_email(test_code, 'register', 'Diagnostic Test', expires_minutes=5)
        res = service.send_email(args.send_test.strip(), subject, html_body, text_body)
        if res.sent:
            print(f'PASS: Test verification email accepted by {res.provider} for {args.send_test.strip()} (message_id={res.message_id}).')
            return 0
        print(f'FAIL: Provider rejected test email ({res.error_code}): {res.error}')
        return 1

    return 0


if __name__ == '__main__':
    sys.exit(main())

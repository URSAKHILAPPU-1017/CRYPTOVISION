import logging
import re

_SECRET_PATTERNS = [
    re.compile(r'(postgresql(?:\+\w+)?://[^:]+:)[^@]+(@)', re.IGNORECASE),
    re.compile(r'(Bearer\s+)[A-Za-z0-9\-_\.]+', re.IGNORECASE),
    re.compile(r'(password|secret|token|api_key)\s*[=:]\s*\S+', re.IGNORECASE),
]


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        redacted = msg
        for pat in _SECRET_PATTERNS:
            redacted = pat.sub(lambda m: f'{m.group(1)}***REDACTED***{m.group(2) if m.lastindex and m.lastindex >= 2 else ""}', redacted)
        if redacted != msg:
            record.msg = redacted
            record.args = ()
        return True


def configure_logging() -> None:
    root = logging.getLogger('cryptovision')
    if not root.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter('%(asctime)s %(levelname)s [%(name)s] %(message)s')
        handler.setFormatter(formatter)
        handler.addFilter(RedactingFilter())
        root.addHandler(handler)
    root.setLevel(logging.INFO)


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(f'cryptovision.{name}')

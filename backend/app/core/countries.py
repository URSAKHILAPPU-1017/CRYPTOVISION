from dataclasses import dataclass


@dataclass(frozen=True)
class CountryMeta:
    code: str
    name: str
    dial_code: str
    currency: str
    currency_symbol: str


SUPPORTED_COUNTRIES: list[CountryMeta] = [
    CountryMeta('IN', 'India', '+91', 'INR', '₹'),
    CountryMeta('US', 'United States', '+1', 'USD', '$'),
    CountryMeta('GB', 'United Kingdom', '+44', 'GBP', '£'),
    CountryMeta('DE', 'Germany', '+49', 'EUR', '€'),
    CountryMeta('FR', 'France', '+33', 'EUR', '€'),
    CountryMeta('NL', 'Netherlands', '+31', 'EUR', '€'),
    CountryMeta('ES', 'Spain', '+34', 'EUR', '€'),
    CountryMeta('IT', 'Italy', '+39', 'EUR', '€'),
    CountryMeta('IE', 'Ireland', '+353', 'EUR', '€'),
    CountryMeta('JP', 'Japan', '+81', 'JPY', '¥'),
    CountryMeta('AE', 'United Arab Emirates', '+971', 'AED', 'د.إ'),
    CountryMeta('CA', 'Canada', '+1', 'CAD', 'CA$'),
    CountryMeta('AU', 'Australia', '+61', 'AUD', 'A$'),
    CountryMeta('SG', 'Singapore', '+65', 'SGD', 'S$'),
    CountryMeta('CH', 'Switzerland', '+41', 'CHF', 'CHF'),
]

COUNTRY_MAP: dict[str, CountryMeta] = {item.code: item for item in SUPPORTED_COUNTRIES}

SUPPORTED_CURRENCIES: dict[str, dict[str, str | int]] = {
    'USD': {'name': 'US Dollar', 'symbol': '$', 'decimals': 2},
    'INR': {'name': 'Indian Rupee', 'symbol': '₹', 'decimals': 2},
    'GBP': {'name': 'British Pound', 'symbol': '£', 'decimals': 2},
    'EUR': {'name': 'Euro', 'symbol': '€', 'decimals': 2},
    'JPY': {'name': 'Japanese Yen', 'symbol': '¥', 'decimals': 0},
    'AED': {'name': 'UAE Dirham', 'symbol': 'AED ', 'decimals': 2},
    'CAD': {'name': 'Canadian Dollar', 'symbol': 'CA$', 'decimals': 2},
    'AUD': {'name': 'Australian Dollar', 'symbol': 'A$', 'decimals': 2},
    'SGD': {'name': 'Singapore Dollar', 'symbol': 'S$', 'decimals': 2},
    'CHF': {'name': 'Swiss Franc', 'symbol': 'CHF ', 'decimals': 2},
}


def suggest_currency_for_country(country_code: str) -> str:
    meta = COUNTRY_MAP.get(country_code.upper())
    return meta.currency if meta else 'USD'

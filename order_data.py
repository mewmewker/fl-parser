import re
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

AMOUNT = r"\d{1,3}(?:[ \u00a0\u202f,.]\d{3})+(?:[,.]\d{1,2})?|\d+(?:[,.]\d{1,2})?"
BUDGET_RANGE = re.compile(
    rf"(?P<first>{AMOUNT})(?:\s*[^\d\s–—-]*\s*(?:[–—-]|\bдо\b|\bto\b)\s*"
    rf"[^\d\s]*?\s*(?P<second>{AMOUNT}))?",
    re.IGNORECASE,
)
CURRENCIES = {
    "RUB": ("₽", "руб", "р", "RUR"),
    "EUR": ("€",),
    "GBP": ("£",),
    "CAD": ("CA$", "C$"),
    "AUD": ("AU$", "A$"),
    "USD": ("US$", "$"),
    "UAH": ("₴", "грн"),
    "KZT": ("₸", "тг"),
    "INR": ("₹",),
    "JPY": ("¥",),
}
ISO_CODES = set(CURRENCIES) | set(
    "AED ARS BDT BRL BYN CHF CLP CNY COP CZK DKK EGP HKD HUF IDR ILS IQD ISK KRW KWD "
    "MAD MXN MYR NGN NOK NZD OMR PEN PHP PKR PLN QAR RON RSD SAR SEK SGD THB TRY TWD UYU VND ZAR".split()
)
LETTER = r"[^\W\d_]"


def parse_budget(value):
    value = value or ""
    codes = re.findall(rf"(?<!{LETTER})[A-Z]{{3}}(?!{LETTER})", value.upper())
    currency = next((code for code in codes if code in ISO_CODES), None)
    if currency is None:
        currency = next(
            (code for code, aliases in CURRENCIES.items()
             if any(re.search(rf"(?<!{LETTER}){re.escape(alias)}(?!{LETTER})", value, re.IGNORECASE)
                    if alias.isalpha() else alias.casefold() in value.casefold()
                    for alias in aliases)),
            None,
        )
    match = BUDGET_RANGE.search(value)
    if not match:
        return None, None, currency

    def amount(raw):
        digits = re.sub(r"\s+", "", raw)
        decimal = re.search(r"[,.](\d{1,2})$", digits)
        if decimal:
            whole = re.sub(r"[,.]", "", digits[:decimal.start()])
            return float(f"{whole}.{decimal[1]}")
        return float(re.sub(r"[,.]", "", digits))

    bounds = [amount(part) for part in match.groups() if part]
    if max(bounds) > 999_999_999:
        return None, None, currency
    return min(bounds), max(bounds), currency


def clean_url(value):
    value = value.strip()
    if any(ord(char) < 32 for char in value) or "\\" in value:
        return None
    try:
        parts = urlsplit(value)
        if (parts.scheme in {"http", "https"} and parts.hostname and not parts.username
                and parts.password is None):
            return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path, parts.query, ""))
    except ValueError:
        return None
    return None


def url_key(value):
    url = clean_url(value)
    if not url:
        return None
    parts = urlsplit(url)
    return parts.netloc.removeprefix("www.") + parts.path.rstrip("/")


def search_text(title, description, category):
    return " ".join(field for field in (title, description, category) if field).casefold()


def as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

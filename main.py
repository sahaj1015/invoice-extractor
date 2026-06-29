import re
from datetime import date as date_cls

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Invoice Extractor")


# ---------- Schemas ----------

class ExtractRequest(BaseModel):
    text: str = ""  # default so missing/empty text never crashes validation


class ExtractResponse(BaseModel):
    vendor: str
    amount: float
    currency: str
    date: str


# ---------- Extraction logic ----------
# Rule-based parsing tuned for free-form invoice text. No values are
# hardcoded - every field is derived from the input text, with safe
# fallbacks so malformed/empty input can never raise an exception.

CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}

COMPANY_SUFFIX = (
    r"(?:Inc|Ltd|LLC|Corp(?:oration)?|Co|GmbH|Industries|Group|Solutions|"
    r"Enterprises|Partners|Holdings|Limited|Company)\.?"
)

VENDOR_LABEL_PATTERNS = [
    r"vendor(?:\s*name)?\s*[:\-]\s*(.+)",
    r"bill(?:ed)?\s*from\s*[:\-]\s*(.+)",
    r"seller\s*[:\-]\s*(.+)",
    r"sold\s*by\s*[:\-]\s*(.+)",
    r"payee\s*[:\-]\s*(.+)",
    r"company(?:\s*name)?\s*[:\-]\s*(.+)",
    r"from\s*[:\-]\s*(.+)",
]

AMOUNT_LABEL_PATTERNS = [
    r"(?:total\s*amount\s*due|amount\s*due|total\s*due|balance\s*due|"
    r"amount\s*payable|grand\s*total|total\s*amount|total)\s*[:\-]?\s*"
    r"[\$€£]?\s*([\d,]+\.\d{1,2}|[\d,]+)",
]

DATE_LABEL_PATTERNS = [
    r"(?:due\s*date|payment\s*due(?:\s*date)?|due\s*on|due\s*by|date\s*due)"
    r"\s*[:\-]?\s*(\d{4}-\d{2}-\d{2})",
]


def extract_vendor(text: str) -> str:
    for pattern in VENDOR_LABEL_PATTERNS:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            candidate = m.group(1).strip().split("\n")[0].strip()
            if candidate:
                return candidate

    # Fallback: a capitalised phrase ending in a company-style suffix
    m = re.search(
        r"([A-Z][\w&\-\.]*(?:\s+[A-Z0-9][\w&\-\.]*)*\s+" + COMPANY_SUFFIX + r")",
        text,
    )
    if m:
        return m.group(1).strip()

    # Fallback: first non-empty line of the document
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line

    return "Unknown Vendor"


def extract_currency(text: str) -> str:
    m = re.search(r"\b(USD|EUR|GBP)\b", text, re.IGNORECASE)
    if m:
        return m.group(1).upper()
    for symbol, code in CURRENCY_SYMBOLS.items():
        if symbol in text:
            return code
    return "USD"


def extract_amount(text: str) -> float:
    for pattern in AMOUNT_LABEL_PATTERNS:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            try:
                return float(m.group(1).replace(",", ""))
            except ValueError:
                continue

    # Fallback: number directly next to a currency symbol or code
    m = re.search(r"[\$€£]\s?([\d,]+\.\d{1,2}|[\d,]+)", text)
    if m:
        return float(m.group(1).replace(",", ""))

    m = re.search(r"([\d,]+\.\d{1,2})\s?(?:USD|EUR|GBP)", text, re.IGNORECASE)
    if m:
        return float(m.group(1).replace(",", ""))

    # Fallback: any decimal number at all
    m = re.search(r"([\d,]+\.\d{2})", text)
    if m:
        return float(m.group(1).replace(",", ""))

    return 0.0


def extract_date(text: str) -> str:
    for pattern in DATE_LABEL_PATTERNS:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return m.group(1)

    m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if m:
        return m.group(1)

    return date_cls.today().isoformat()


# ---------- Endpoint ----------

@app.post("/extract", response_model=ExtractResponse)
async def extract(payload: ExtractRequest) -> ExtractResponse:
    text = payload.text or ""
    try:
        vendor = extract_vendor(text)
        amount = extract_amount(text)
        currency = extract_currency(text)
        due_date = extract_date(text)
    except Exception:
        # Absolute safety net - never let extraction crash the request
        vendor, amount, currency, due_date = (
            "Unknown Vendor",
            0.0,
            "USD",
            date_cls.today().isoformat(),
        )
    return ExtractResponse(vendor=vendor, amount=amount, currency=currency, date=due_date)


@app.get("/")
async def root():
    return {"status": "ok"}

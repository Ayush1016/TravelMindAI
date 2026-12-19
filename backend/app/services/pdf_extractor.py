import re
from typing import Any
import pymupdf


PNR_PATTERN = re.compile(
    r"(?:confirmation|booking|pnr|reference|ref)\s*(?:code|no|number|#|:)?\s*[:#-]?\s*([A-Z0-9]{5,12})",
    re.IGNORECASE,
)
AMOUNT_PATTERN = re.compile(
    r"(?:total|amount|paid|fare|price)\s*[:\-]?\s*((?:USD|EUR|GBP|INR|\$|€|£|₹)\s*\d[\d,]*(?:\.\d{2})?|\d[\d,]*(?:\.\d{2})?\s*(?:USD|EUR|GBP|INR))",
    re.IGNORECASE,
)
DATE_PATTERN = re.compile(
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}|\d{2}/\d{2}/\d{4})",
    re.IGNORECASE,
)
NAME_PATTERN = re.compile(
    r"(?:passenger|guest|traveler|name)\s*[:\-]\s*([A-Za-z][A-Za-z\s.'-]{2,50})",
    re.IGNORECASE,
)


def extract_confirmation_from_pdf(pdf_bytes: bytes, filename: str) -> dict[str, Any]:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        full_text = "\n".join(page.get_text("text") for page in doc)
    finally:
        doc.close()

    lowered = full_text.lower()
    if any(k in lowered for k in ("flight", "airline", "boarding", "pnr", "iata")):
        doc_type = "flight_ticket"
    elif any(k in lowered for k in ("hotel", "check-in", "check-out", "room", "reservation")):
        doc_type = "hotel_confirmation"
    elif any(k in lowered for k in ("train", "rail", "coach", "berth")):
        doc_type = "train_ticket"
    else:
        doc_type = "travel_document"

    pnr_match = PNR_PATTERN.search(full_text)
    amount_match = AMOUNT_PATTERN.search(full_text)
    date_match = DATE_PATTERN.search(full_text)
    name_match = NAME_PATTERN.search(full_text)

    confirmation_code = pnr_match.group(1).upper() if pnr_match else "NOT_FOUND"
    total_amount = amount_match.group(1).strip() if amount_match else "NOT_FOUND"
    travel_date = date_match.group(1).strip() if date_match else "NOT_FOUND"
    passenger = name_match.group(1).strip().splitlines()[0] if name_match else "NOT_FOUND"

    return {
        "filename": filename,
        "doc_type": doc_type,
        "confirmation_code": confirmation_code,
        "passenger_or_guest": passenger,
        "travel_date": travel_date,
        "total_amount": total_amount,
        "raw_text_preview": full_text[:800].strip(),
        "extracted_fields": {
            "page_count_hint": len(full_text.splitlines()),
            "doc_type": doc_type,
            "confirmation_code": confirmation_code,
            "passenger_or_guest": passenger,
            "travel_date": travel_date,
            "total_amount": total_amount,
        },
    }

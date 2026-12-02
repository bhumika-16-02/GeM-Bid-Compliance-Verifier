
import sys
import fitz
from app.ai.llm import ask_json

ALLOWED_TYPES = [
    "PAN", "GST", "UDYAM", "OEM",
    "LOCAL_CONTENT", "BLACKLIST", "OTHER"
]

ALLOWED_OPERATORS = [
    "exists", "equals", "greater_than",
    "greater_than_or_equal", "less_than",
    "less_than_or_equal", "contains",
    "one_of", "not_blacklisted", "manual_review"
]

SYSTEM = (
    "You are an assistant for government procurement officers. "
    "Extract bidder eligibility requirements from tender documents. "
    "Return only valid JSON. Never invent requirements."
)


def read_pdf_text(source):
    if isinstance(source, (bytes, bytearray)):
        doc = fitz.open(stream=source, filetype="pdf")
    else:
        doc = fitz.open(source)

    pages = []
    for number, page in enumerate(doc, start=1):
        pages.append(f"[Page {number}]\n{page.get_text()}")

    doc.close()
    return "\n".join(pages)


def build_prompt(text):
    return f"""
Read the tender and extract all bidder eligibility and document requirements.

Return JSON in exactly this structure:
{{
  "title": "Tender title",
  "requirements": [
    {{
      "text": "Clear requirement sentence",
      "type": "LOCAL_CONTENT",
      "field": "local_content_percent",
      "operator": "greater_than_or_equal",
      "expected_value": 50,
      "mandatory": true,
      "weight": 1,
      "evidence_required": "Local content certificate",
      "source_pages": [2]
    }}
  ]
}}

Allowed types: {", ".join(ALLOWED_TYPES)}
Allowed operators: {", ".join(ALLOWED_OPERATORS)}

Rules:
- Extract only bidder eligibility and document requirements.
- Skip delivery, payment and other commercial terms.
- Use the exact threshold/value stated in the tender.
- Use field names that can be matched to extracted bidder document fields.
- Use manual_review if the requirement cannot be expressed safely as a comparison.
- Use not_blacklisted for debarment or blacklist requirements.
- Use exists when a document or field must simply be provided.
- mandatory must be a JSON boolean.
- weight must be a positive number. Use 1 if no importance is specified.
- source_pages must contain page numbers where the requirement appears.
- Never invent requirements or thresholds.
- If a requirement is unclear, use manual_review.

TENDER TEXT:
{text}
"""


def extract_tender(source, tender_id="T-001"):
    text = read_pdf_text(source)

    if not text.strip():
        raise ValueError(
            "No text found in this PDF. It may be a scanned image."
        )

    raw = ask_json(build_prompt(text), system=SYSTEM)

    requirements = []

    for index, item in enumerate(raw.get("requirements", []), start=1):
        req_type = str(item.get("type", "OTHER")).upper()
        if req_type not in ALLOWED_TYPES:
            req_type = "OTHER"

        operator = str(item.get("operator", "manual_review")).lower()
        if operator not in ALLOWED_OPERATORS:
            operator = "manual_review"

        mandatory = item.get("mandatory", True)
        if isinstance(mandatory, str):
            mandatory = mandatory.strip().lower() not in (
                "false", "no", "0", "optional"
            )
        else:
            mandatory = bool(mandatory)

        try:
            weight = float(item.get("weight", 1))
            if weight <= 0:
                weight = 1
        except (TypeError, ValueError):
            weight = 1

        requirements.append({
            "id": f"R{index}",
            "text": str(item.get("text", "")).strip(),
            "type": req_type,
            "field": str(item.get("field", "")).strip().lower(),
            "operator": operator,
            "expected_value": item.get("expected_value"),
            "mandatory": mandatory,
            "weight": weight,
            "evidence_required": str(
                item.get("evidence_required", "")
            ),
            "source_pages": item.get("source_pages", []),
        })

    return {
        "tender_id": tender_id,
        "title": raw.get("title", "Untitled tender"),
        "requirements": requirements,
    }


if __name__ == "__main__":
    import json

    path = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "../data/demo_docs/tender.pdf"
    )
    print(json.dumps(extract_tender(path), indent=2))

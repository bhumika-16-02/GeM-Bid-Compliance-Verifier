
import json
from pathlib import Path

from app.ai.explain import build_report

DEBARRED_FILE = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "mock_debarred.json"
)


def _field(bidder, doc_type, name):
    for doc in bidder.get("documents", []):
        if doc.get("doc_type") == doc_type:
            return doc.get("fields", {}).get(name)
    return None


def is_debarred(bidder):
    """Prototype blacklist lookup using the local mock list."""
    try:
        data = json.loads(
            DEBARRED_FILE.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        return None

    listed = {
        str(value).strip().upper()
        for value in data.get("debarred", [])
    }

    identifiers = {
        str(_field(bidder, "GST", "gstin") or "").strip().upper(),
        str(_field(bidder, "PAN", "pan_number") or "").strip().upper(),
    }
    identifiers.discard("")

    if not identifiers:
        return None

    return bool(listed & identifiers)


def engine_inputs(bidder):
    """Flatten all extracted document fields for the rules engine."""
    bidder_data = {}

    for document in bidder.get("documents", []):
        for name, value in document.get("fields", {}).items():
            bidder_data[name.strip().lower()] = value

    bidder_data["blacklist_status"] = is_debarred(bidder)

    return bidder_data


def full_report(bidder, tender, use_ai=True):
    from app.rules.engine import calculate_compliance

    requirements = tender.get("requirements", [])

    if not requirements:
        return {"error": "Tender has no extracted requirements"}

    bidder_data = engine_inputs(bidder)

    result = calculate_compliance(
        tender_requirements=requirements,
        bidder_data=bidder_data,
    )

    return build_report(
        bidder,
        tender,
        result,
        use_ai=use_ai,
    )

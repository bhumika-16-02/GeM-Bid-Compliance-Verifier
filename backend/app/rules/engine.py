
import re


def is_empty(value):
    """Check whether an extracted field has a usable value."""
    return value is None or (
        isinstance(value, str)
        and value.strip().lower() in ("", "none", "null", "n/a", "not available")
    )


def parse_bool(value):
    """Convert common text representations into True or False."""
    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        value = value.strip().lower()
        if value in ("true", "yes", "1", "blacklisted", "debarred"):
            return True
        if value in ("false", "no", "0", "clear", "not blacklisted", "not debarred"):
            return False

    return None


def normalize_number(value):
    """Convert numbers and common Indian currency units into numbers."""
    if value is None:
        return None

    text = str(value).lower().replace(",", "").replace("₹", "").strip()

    multiplier = 1
    if "crore" in text or "cr" in text:
        multiplier = 10_000_000
    elif "lakh" in text or "lac" in text:
        multiplier = 100_000
    elif "million" in text:
        multiplier = 1_000_000

    match = re.search(r"-?\d+(?:\.\d+)?", text)

    if not match:
        return None

    return float(match.group()) * multiplier


def normalize_mandatory(value):
    """Avoid treating the string 'false' as True."""
    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() not in ("false", "no", "0", "optional")

    return True if value is None else bool(value)


def resolve_field(requirement, bidder_data):
    """Resolve tender field names to the actual extracted document fields."""

    field = str(requirement.get("field", "")).strip().lower()
    doc_type = str(requirement.get("type", "")).strip().upper()
    text = str(requirement.get("text", "")).lower()

    # Use the originally requested field if it contains usable data.
    if field in bidder_data and not is_empty(bidder_data[field]):
        return field

    # Fallback mappings based on the document type.
    aliases = {
        "PAN": ["pan_number"],
        "GST": ["gstin"],
        "UDYAM": ["udyam_number"],
        "OEM": ["authorized_for", "oem_name"],
        "LOCAL_CONTENT": ["local_content_percent"],
        "BLACKLIST": ["blacklist_status"],
    }

    # Infer the document type from the requirement text if needed.
    if not doc_type or doc_type == "OTHER":
        if "pan" in text:
            doc_type = "PAN"
        elif "gst" in text:
            doc_type = "GST"
        elif "udyam" in text or "msme" in text:
            doc_type = "UDYAM"
        elif "oem" in text or "authorization" in text:
            doc_type = "OEM"
        elif "local content" in text:
            doc_type = "LOCAL_CONTENT"
        elif "blacklist" in text or "debarred" in text:
            doc_type = "BLACKLIST"

    for candidate in aliases.get(doc_type, []):
        if candidate in bidder_data and not is_empty(bidder_data[candidate]):
            return candidate

    return field


def evaluate_requirement(requirement, bidder_data):
    """Evaluate one tender requirement against extracted bidder information."""

    field = resolve_field(requirement, bidder_data)
    operator = str(
        requirement.get("operator", "manual_review")
    ).strip().lower()

    expected = requirement.get("expected_value")

    if operator == "manual_review":
        return "REVIEW", None

    if not field or field not in bidder_data:
        return "REVIEW", None

    actual = bidder_data[field]

    if is_empty(actual):
        return "REVIEW", actual

    if operator == "exists":
        return "PASS", actual

    if operator == "not_blacklisted":
        value = parse_bool(actual)

        if value is None:
            return "REVIEW", actual

        return ("FAIL" if value else "PASS"), actual

    if operator in (
        "greater_than",
        "greater_than_or_equal",
        "less_than",
        "less_than_or_equal",
    ):
        actual_num = normalize_number(actual)
        expected_num = normalize_number(expected)

        if actual_num is None or expected_num is None:
            return "REVIEW", actual

        comparisons = {
            "greater_than": actual_num > expected_num,
            "greater_than_or_equal": actual_num >= expected_num,
            "less_than": actual_num < expected_num,
            "less_than_or_equal": actual_num <= expected_num,
        }

        return ("PASS" if comparisons[operator] else "FAIL"), actual

    if expected is None:
        return "REVIEW", actual

    if operator == "equals":
        passed = (
            str(actual).strip().casefold()
            == str(expected).strip().casefold()
        )

    elif operator == "contains":
        passed = str(expected).casefold() in str(actual).casefold()

    elif operator == "one_of":
        options = expected if isinstance(expected, list) else [expected]

        passed = str(actual).strip().casefold() in [
            str(option).strip().casefold()
            for option in options
        ]

    else:
        return "REVIEW", actual

    return ("PASS" if passed else "FAIL"), actual



def calculate_compliance(tender_requirements, bidder_data):
    """
    Compare extracted bidder information with requirements from the tender.

    Returns an overall score, risk level, individual check results,
    and detailed evidence for the report.
    """

    check_details = []
    checks = {}

    total_weight = 0
    earned_weight = 0
    mandatory_failed = False
    failed_checks = []

    for index, requirement in enumerate(tender_requirements, start=1):
        requirement_id = requirement.get("id", f"R{index}")
        requirement_text = requirement.get("text", f"Requirement {index}")

        mandatory = normalize_mandatory(
            requirement.get("mandatory", True)
        )

        try:
            weight = float(requirement.get("weight", 1))
            if weight <= 0:
                weight = 1
        except (TypeError, ValueError):
            weight = 1

        status, actual = evaluate_requirement(requirement, bidder_data)

        total_weight += weight

        if status == "PASS":
            earned_weight += weight

        if status == "FAIL":
            failed_checks.append(requirement_id)

            if mandatory:
                mandatory_failed = True

        checks[requirement_id] = status == "PASS"

        check_details.append({
            "requirement_id": requirement_id,
            "requirement": requirement_text,
            "field": resolve_field(requirement, bidder_data),
            "type": requirement.get("type", "OTHER"),
            "status": status,
            "mandatory": mandatory,
            "weight": weight,
            "actual_value": actual,
            "expected_value": requirement.get("expected_value"),
            "evidence_required": requirement.get("evidence_required", ""),
            "source_pages": requirement.get("source_pages", []),
        })

    score = round(
        (earned_weight / total_weight) * 100, 2
    ) if total_weight else 0

    
    
    if score > 80:
        risk = "LOW"
    elif score < 40:
        risk = "HIGH"
    else:
        risk = "MEDIUM"



    return {
        "checks": checks,
        "check_details": check_details,
        "score": score,
        "risk": risk,
        "failed_checks": failed_checks,
    }

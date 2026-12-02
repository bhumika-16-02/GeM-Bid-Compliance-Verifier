
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlmodel import Session

from app.routes.tender import router as tender_router
from app.routes.bidder import router as bidder_router

from app.ai.pipeline import full_report
from app.ai.store import (
    get_bidder,
    get_tender,
    save_compliance_report,
    save_officer_decision,
)

from app.models import (
    Bidder,
    create_db_and_tables,
    get_session,
)

from app.rules.engine import calculate_compliance


app = FastAPI(
    title="GeM Compliance Verification API",
    version="1.0.0",
)

app.include_router(tender_router)
app.include_router(bidder_router)


class BidderCreate(BaseModel):
    name: str
    pan: str | None = None
    gst: str | None = None
    udyam: str | None = None
    oem: str | None = None
    local_content: float | None = None
    blacklist_status: bool = False


class ComplianceRequest(BaseModel):
    bidder_id: str


class DecisionRequest(BaseModel):
    bidder_id: str
    decision: str
    reason: str | None = None


@app.on_event("startup")
def on_startup():
    create_db_and_tables()


@app.get("/")
def root():
    return {"message": "GeM Compliance Verification API is running"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/bidders")
def create_bidder(
    bidder_data: BidderCreate,
    session: Session = Depends(get_session),
):
    bidder = Bidder(
        name=bidder_data.name,
        pan=bidder_data.pan,
        gst=bidder_data.gst,
        udyam=bidder_data.udyam,
        oem=bidder_data.oem,
        local_content=bidder_data.local_content,
        blacklist_status=bidder_data.blacklist_status,
    )

    session.add(bidder)
    session.commit()
    session.refresh(bidder)

    return bidder


@app.post("/compliance/check")
def compliance_check(request: ComplianceRequest):
    bidder = get_bidder(request.bidder_id)

    if not bidder:
        return {"error": "Bidder not found"}

    tender = get_tender(bidder.get("tender_id"))

    if not tender:
        return {"error": "Upload a tender first"}

    report = full_report(bidder, tender)

    if isinstance(report, dict) and "error" not in report:
        save_compliance_report(request.bidder_id, report)

    return report


@app.get("/report/{bidder_id}")
def get_report(
    bidder_id: str,
    use_ai: bool = True,
    session: Session = Depends(get_session),
):
    stored = get_bidder(bidder_id)

    if stored:
        tender = get_tender(stored.get("tender_id"))

        if not tender:
            return {"error": "Upload a tender first"}

        report = full_report(stored, tender, use_ai=use_ai)

        if isinstance(report, dict) and "error" not in report:
            save_compliance_report(bidder_id, report)

        return report

    if not bidder_id.isdigit():
        return {"error": "Bidder not found"}

    bidder = session.get(Bidder, int(bidder_id))

    if not bidder:
        return {"error": "Bidder not found"}

    result = calculate_compliance(
        pan=bidder.pan,
        gst=bidder.gst,
        udyam=bidder.udyam,
        oem=bidder.oem,
        local_content=bidder.local_content,
        blacklist_status=bidder.blacklist_status,
    )

    requirement_text = {
        "PAN": "Valid PAN card of the bidder",
        "GST": "Valid GST registration certificate",
        "Udyam": "Udyam (MSME) registration certificate",
        "OEM": "OEM authorization letter",
        "Local Content": "Local content of at least 50%",
        "Blacklist": "Bidder must not be debarred or blacklisted",
    }

    requirement_ids = {
        "PAN": "R1",
        "GST": "R2",
        "Udyam": "R3",
        "OEM": "R4",
        "Local Content": "R5",
        "Blacklist": "R6",
    }

    checks = []

    for requirement, passed in result["checks"].items():
        checks.append({
            "requirement_id": requirement_ids[requirement],
            "requirement": requirement_text[requirement],
            "status": "PASS" if passed else "FAIL",
            "evidence": (
                "Requirement satisfied"
                if passed
                else "Requirement not satisfied"
            ),
            "source": "backend verification",
            "rule": requirement.upper().replace(" ", "_"),
        })

    if result["risk"] == "LOW":
        recommendation = "APPROVE"
    elif result["risk"] == "MEDIUM":
        recommendation = "REVIEW"
    else:
        recommendation = "REJECT"

    passed_count = sum(result["checks"].values())
    total_count = len(result["checks"])

    report = {
        "bidder_id": f"B-{bidder.id:03d}",
        "tender_id": "T-001",
        "score": result["score"],
        "risk": result["risk"],
        "recommendation": recommendation,
        "summary": (
            f"{passed_count} of {total_count} requirements passed. "
            f"Risk level is {result['risk']}."
        ),
        "checks": checks,
    }

    save_compliance_report(bidder_id, report)

    return report


@app.post("/decision")
def submit_decision(request: DecisionRequest):
    bidder_id = request.bidder_id.strip()

    if not get_bidder(bidder_id):
        return {"error": "Bidder not found"}

    decision = request.decision.strip().upper()

    if decision not in {"APPROVE", "REJECT", "REVIEW"}:
        return {
            "error": "Decision must be APPROVE, REJECT, or REVIEW"
        }

    save_officer_decision(
        bidder_id=bidder_id,
        decision=decision,
        reason=request.reason,
    )

    return {
        "ok": True,
        "bidder_id": bidder_id,
        "decision": decision,
        "reason": request.reason,
        "message": "Officer decision saved successfully",
    }

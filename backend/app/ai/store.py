
import json

from sqlmodel import Session, select, delete

from app.models import (
    engine,
    UploadedTender,
    TenderRequirement,
    UploadedBidder,
    UploadedDocument,
    ComplianceReportRecord,
    OfficerDecision,
    AuditLog,
)


def save_tender(tender):
    with Session(engine) as session:
        record = session.exec(
            select(UploadedTender).where(
                UploadedTender.tender_id == tender["tender_id"]
            )
        ).first()

        if record is None:
            record = UploadedTender(
                tender_id=tender["tender_id"],
                filename=tender.get("filename", ""),
                title=tender.get("title"),
            )
            session.add(record)
        else:
            record.filename = tender.get("filename", record.filename)
            record.title = tender.get("title")

        session.exec(
            delete(TenderRequirement).where(
                TenderRequirement.tender_id == tender["tender_id"]
            )
        )

        for requirement in tender.get("requirements", []):
            session.add(
                TenderRequirement(
                    tender_id=tender["tender_id"],
                    requirement_id=str(requirement.get("id", "")),
                    payload_json=json.dumps(requirement, default=str),
                )
            )

        session.commit()

    return tender


def get_tender(tender_id=None):
    with Session(engine) as session:
        if tender_id:
            record = session.exec(
                select(UploadedTender).where(
                    UploadedTender.tender_id == tender_id
                )
            ).first()
        else:
            record = session.exec(
                select(UploadedTender).order_by(
                    UploadedTender.id.desc()
                )
            ).first()

        if record is None:
            return None

        requirements = session.exec(
            select(TenderRequirement).where(
                TenderRequirement.tender_id == record.tender_id
            )
        ).all()

        return {
            "tender_id": record.tender_id,
            "title": record.title,
            "filename": record.filename,
            "requirements": [
                json.loads(item.payload_json)
                for item in requirements
            ],
        }


def next_bidder_id():
    with Session(engine) as session:
        records = session.exec(select(UploadedBidder)).all()

        numbers = []
        for record in records:
            try:
                numbers.append(int(record.bidder_id.split("-")[-1]))
            except (ValueError, IndexError):
                continue

        return f"B-{max(numbers, default=0) + 1:03d}"


def save_bidder(bidder):
    with Session(engine) as session:
        record = session.exec(
            select(UploadedBidder).where(
                UploadedBidder.bidder_id == bidder["bidder_id"]
            )
        ).first()

        if record is None:
            record = UploadedBidder(
                bidder_id=bidder["bidder_id"],
                tender_id=bidder.get("tender_id", ""),
                company_name=bidder.get(
                    "company_name", "Unknown bidder"
                ),
            )
            session.add(record)
        else:
            record.tender_id = bidder.get(
                "tender_id", record.tender_id
            )
            record.company_name = bidder.get(
                "company_name", record.company_name
            )

        session.exec(
            delete(UploadedDocument).where(
                UploadedDocument.bidder_id == bidder["bidder_id"]
            )
        )

        for document in bidder.get("documents", []):
            session.add(
                UploadedDocument(
                    bidder_id=bidder["bidder_id"],
                    doc_type=document.get("doc_type", "OTHER"),
                    source_file=document.get("source_file", ""),
                    confidence=document.get("confidence", 0),
                    fields_json=json.dumps(
                        document.get("fields", {}),
                        default=str,
                    ),
                )
            )

        session.commit()

    return bidder


def get_bidder(bidder_id):
    with Session(engine) as session:
        record = session.exec(
            select(UploadedBidder).where(
                UploadedBidder.bidder_id == bidder_id
            )
        ).first()

        if record is None:
            return None

        documents = session.exec(
            select(UploadedDocument).where(
                UploadedDocument.bidder_id == bidder_id
            )
        ).all()

        return {
            "bidder_id": record.bidder_id,
            "tender_id": record.tender_id,
            "company_name": record.company_name,
            "documents": [
                {
                    "doc_type": doc.doc_type,
                    "source_file": doc.source_file,
                    "confidence": doc.confidence,
                    "fields": json.loads(doc.fields_json),
                }
                for doc in documents
            ],
        }


def update_documents(bidder_id, documents):
    bidder = get_bidder(bidder_id)

    if bidder is None:
        return None

    bidder["documents"] = documents
    return save_bidder(bidder)


def save_compliance_report(bidder_id, report):
    with Session(engine) as session:
        session.add(
            ComplianceReportRecord(
                bidder_id=bidder_id,
                report_json=json.dumps(report, default=str),
            )
        )
        session.commit()


def save_officer_decision(bidder_id, decision, reason=None):
    with Session(engine) as session:
        session.add(
            OfficerDecision(
                bidder_id=bidder_id,
                decision=decision,
                reason=reason,
            )
        )

        session.add(
            AuditLog(
                action="OFFICER_DECISION",
                details=json.dumps({
                    "bidder_id": bidder_id,
                    "decision": decision,
                    "reason": reason,
                }),
            )
        )

        session.commit()

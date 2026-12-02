
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from app.ai.extract_bidder import extract_bidder
from app.ai.store import (
    get_tender,
    next_bidder_id,
    save_bidder,
    update_documents,
)

router = APIRouter(prefix="/bidder", tags=["Bidder"])


class BidderFieldsUpdate(BaseModel):
    documents: list[dict]


@router.put("/{bidder_id}/fields")
async def update_bidder_fields(bidder_id: str, data: BidderFieldsUpdate):
    updated = update_documents(bidder_id, data.documents)

    if updated is None:
        raise HTTPException(status_code=404, detail="Bidder not found")

    return {
        "ok": True,
        "bidder_id": bidder_id,
        "documents": updated["documents"],
    }


@router.post("/upload")
async def upload_bidder_documents(
    tender_id: str = Form(...),
    files: list[UploadFile] = File(...),
    doc_types: list[str] = Form(...),
):
    tender = get_tender(tender_id)

    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")

    if len(files) != len(doc_types):
        raise HTTPException(
            status_code=400,
            detail="Each uploaded file must have a document type",
        )

    requirements = tender.get("requirements", [])

    if not requirements:
        raise HTTPException(
            status_code=400,
            detail="Tender has no extracted requirements",
        )

    to_extract = []
    accepted_types = []

    for uploaded_file, doc_type in zip(files, doc_types):
        if not uploaded_file.filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=400,
                detail=f"{uploaded_file.filename}: only PDF files are supported",
            )

        contents = await uploaded_file.read()

        if not contents:
            raise HTTPException(
                status_code=400,
                detail=f"{uploaded_file.filename} is empty",
            )

        to_extract.append((uploaded_file.filename, contents))
        accepted_types.append(doc_type.strip().upper())

    if not to_extract:
        raise HTTPException(
            status_code=400,
            detail="Upload at least one bidder document",
        )

    bidder = extract_bidder(
        to_extract,
        bidder_id=next_bidder_id(),
        tender_requirements=requirements,
        doc_type_hints=accepted_types,
    )

    bidder["tender_id"] = tender_id

    return save_bidder(bidder)

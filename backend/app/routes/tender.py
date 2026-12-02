
import fitz

from fastapi import APIRouter, File, UploadFile, HTTPException

from app.ai.extract_tender import extract_tender
from app.ai.store import save_tender


router = APIRouter(prefix="/tender", tags=["Tender"])


@router.post("/upload")
async def upload_tender(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a PDF tender document",
        )

    contents = await file.read()

    try:
        document = fitz.open(stream=contents, filetype="pdf")
        text = "\n".join(page.get_text() for page in document)
        document.close()

        if not text.strip():
            raise HTTPException(
                status_code=400,
                detail="The PDF contains no readable text",
            )

        tender = extract_tender(contents)
        tender["filename"] = file.filename

        return save_tender(tender)

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Unable to process tender PDF: {str(exc)}",
        )

import json
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import ExtractedDocument, User
from app.schemas import ExtractedDocumentOut
from app.services.pdf_extractor import extract_confirmation_from_pdf


router = APIRouter(prefix="/api/documents", tags=["documents"])


def _extract_and_persist_document(
    db: Session,
    user_id: int,
    content: bytes,
    filename: str,
) -> ExtractedDocumentOut:
    try:
        parsed = extract_confirmation_from_pdf(content, filename)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Failed to parse PDF: {exc}",
        ) from exc

    record = ExtractedDocument(
        user_id=user_id,
        filename=parsed["filename"],
        doc_type=parsed["doc_type"],
        confirmation_code=parsed["confirmation_code"],
        passenger_or_guest=parsed["passenger_or_guest"],
        travel_date=parsed["travel_date"],
        total_amount=parsed["total_amount"],
        raw_text_preview=parsed["raw_text_preview"],
        extracted_json=json.dumps(parsed["extracted_fields"]),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return ExtractedDocumentOut.model_validate(record)


@router.get("", response_model=list[ExtractedDocumentOut])
def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(ExtractedDocument)
        .filter(ExtractedDocument.user_id == current_user.id)
        .order_by(ExtractedDocument.created_at.desc())
        .all()
    )


@router.post("/extract", response_model=ExtractedDocumentOut, status_code=status.HTTP_201_CREATED)
async def extract_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are supported for ticket/hotel extraction.",
        )

    content = await file.read()
    if len(content) == 0 or len(content) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PDF file must be non-empty and under 10 MB.",
        )

    return await run_in_threadpool(_extract_and_persist_document, db, current_user.id, content, file.filename)

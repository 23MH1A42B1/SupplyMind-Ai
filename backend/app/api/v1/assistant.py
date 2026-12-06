from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_module_access
from app.core.database import get_db
from app.models import ChatMessage, ChatSession, Document, User
from app.services.audit_service import record_audit_log
from app.services.copilot_service import answer_copilot_question
from app.services.rag_service import ingest_uploaded_document

router = APIRouter(tags=["SupplyMind Copilot & RAG"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=2000)
    session_id: Optional[int] = None


@router.post("/assistant/chat")
async def chat_with_copilot(
    payload: ChatRequest,
    user: User = Depends(require_module_access("assistant")),
    db: Session = Depends(get_db),
):
    session: Optional[ChatSession] = None
    if payload.session_id:
        session = (
            db.query(ChatSession)
            .filter(ChatSession.id == payload.session_id, ChatSession.user_id == user.id)
            .first()
        )
    if not session:
        session = ChatSession(
            user_id=user.id,
            title=payload.message.strip()[:80],
        )
        db.add(session)
        db.flush()

    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=payload.message.strip(),
        sources=[],
        tools_used=[],
    )
    db.add(user_msg)
    db.flush()

    result = await answer_copilot_question(db, user, payload.message.strip())

    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=result["answer"],
        sources=result["sources"],
        tools_used=result["tools_used"],
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(session)

    return {
        "session_id": session.id,
        "title": session.title,
        "answer": result["answer"],
        "llm_mode": result["llm_mode"],
        "tools_used": result["tools_used"],
        "sources": result["sources"],
    }


@router.get("/assistant/conversations")
def list_conversations(
    user: User = Depends(require_module_access("assistant")),
    db: Session = Depends(get_db),
):
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(30)
        .all()
    )
    return [
        {
            "id": s.id,
            "title": s.title,
            "message_count": len(s.messages),
            "updated_at": s.updated_at.isoformat(),
        }
        for s in sessions
    ]


@router.get("/assistant/conversations/{session_id}")
def get_conversation(
    session_id: int,
    user: User = Depends(require_module_access("assistant")),
    db: Session = Depends(get_db),
):
    s = (
        db.query(ChatSession)
        .filter(ChatSession.id == session_id, ChatSession.user_id == user.id)
        .first()
    )
    if not s:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {
        "id": s.id,
        "title": s.title,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "sources": m.sources,
                "tools_used": m.tools_used,
                "created_at": m.created_at.isoformat(),
            }
            for m in s.messages
        ],
    }


@router.delete("/assistant/conversations/{session_id}")
def delete_conversation(
    session_id: int,
    user: User = Depends(require_module_access("assistant")),
    db: Session = Depends(get_db),
):
    s = (
        db.query(ChatSession)
        .filter(ChatSession.id == session_id, ChatSession.user_id == user.id)
        .first()
    )
    if not s:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(s)
    db.commit()
    return {"message": "Conversation deleted."}


@router.post("/documents/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    user: User = Depends(require_module_access("assistant")),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    try:
        doc = ingest_uploaded_document(
            db=db,
            original_filename=file.filename or "document.txt",
            raw_bytes=raw_bytes,
            uploaded_by_id=user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    record_audit_log(
        db,
        action="document.upload",
        entity_type="document",
        entity_id=str(doc.id),
        user_id=user.id,
        details={"filename": doc.original_filename, "injection_flagged": doc.prompt_injection_flagged},
    )
    db.commit()
    return {
        "id": doc.id,
        "filename": doc.original_filename,
        "file_type": doc.file_type,
        "file_size_bytes": doc.file_size_bytes,
        "chunk_count": doc.chunk_count,
        "status": doc.status,
        "prompt_injection_flagged": doc.prompt_injection_flagged,
        "created_at": doc.created_at.isoformat(),
    }


@router.get("/documents")
def list_documents(
    _: User = Depends(require_module_access("assistant")),
    db: Session = Depends(get_db),
):
    docs = db.query(Document).order_by(Document.created_at.desc()).all()
    return [
        {
            "id": d.id,
            "filename": d.original_filename,
            "file_type": d.file_type,
            "file_size_bytes": d.file_size_bytes,
            "chunk_count": d.chunk_count,
            "status": d.status,
            "prompt_injection_flagged": d.prompt_injection_flagged,
            "created_at": d.created_at.isoformat(),
        }
        for d in docs
    ]


@router.delete("/documents/{doc_id}")
def delete_document(
    doc_id: int,
    user: User = Depends(require_module_access("assistant")),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        Path(doc.storage_path).unlink(missing_ok=True)
    except Exception:
        pass
    record_audit_log(db, "document.delete", "document", str(doc.id), user.id)
    db.delete(doc)
    db.commit()
    return {"message": f"Document {doc.original_filename} deleted."}

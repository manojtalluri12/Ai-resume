import json
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .export_service import generate_docx, generate_pdf
from .llm_service import chat_collect_resume_info, generate_ats_resume, rewrite_ats_resume
from .models import ResumeSession
from .schemas import ChatMessageRequest, RewriteRequest, SessionDetail, SessionSummary

BASE_DIR = Path(__file__).resolve().parent.parent
GENERATED_DIR = BASE_DIR / "generated_files"
GENERATED_DIR.mkdir(parents=True, exist_ok=True)

# Create database tables automatically on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AI Resume Builder Backend API (Gemini + FastAPI)",
    description="Backend API for Chat-First ATS Resume Builder — ready for Render / Railway / Cloud Run",
    version="2.0.0",
)

# Allow Netlify frontend (and local dev) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

WELCOME_MESSAGE = (
    "Hi! I'm your AI Resume Builder powered by Gemini. Tell me about yourself in chat — "
    "your personal details (name, email, phone, LinkedIn/project links), technical skills, "
    "years of experience, and projects. I'll check for any missing ATS pieces, ask follow-up "
    "questions, and then generate your ATS-optimized resume (.docx & .pdf)!"
)


def _serialize_session(session: ResumeSession) -> SessionDetail:
    return SessionDetail(
        id=session.id,
        candidate_name=session.candidate_name,
        status=session.status,
        chat_history=json.loads(session.chat_history or "[]"),
        missing_items=json.loads(session.missing_items or "[]"),
        ready_to_generate=bool(session.ready_to_generate),
        resume_json=json.loads(session.resume_json) if session.resume_json else None,
        feedback_history=json.loads(session.feedback_history or "[]"),
        revision_count=session.revision_count,
        files_ready=bool(
            session.docx_path
            and session.pdf_path
            and Path(session.docx_path).exists()
            and Path(session.pdf_path).exists()
        ),
    )


@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "ai-resume-builder-backend",
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "ai-resume-builder-backend"}


@app.get("/api/sessions", response_model=List[SessionSummary])
def list_sessions(db: Session = Depends(get_db)):
    rows = db.query(ResumeSession).order_by(ResumeSession.updated_at.desc()).limit(25).all()
    return [
        SessionSummary(
            id=r.id,
            candidate_name=r.candidate_name,
            status=r.status,
            revision_count=r.revision_count,
            updated_at=r.updated_at.isoformat() if r.updated_at else None,
        )
        for r in rows
    ]


@app.post("/api/sessions", response_model=SessionDetail)
def create_chat_session(db: Session = Depends(get_db)):
    """Start a new chat session with an AI welcome message."""
    initial_chat = [{"role": "assistant", "content": WELCOME_MESSAGE}]
    session = ResumeSession(
        candidate_name="New Resume Chat",
        status="chatting",
        chat_history=json.dumps(initial_chat),
        missing_items=json.dumps(["Personal details", "Technical skills", "Experience", "Projects"]),
        ready_to_generate=0,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return _serialize_session(session)


@app.get("/api/sessions/{session_id}", response_model=SessionDetail)
def get_session(session_id: int, db: Session = Depends(get_db)):
    session = db.query(ResumeSession).filter(ResumeSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return _serialize_session(session)


@app.post("/api/sessions/{session_id}/chat", response_model=SessionDetail)
def send_chat_message(session_id: int, payload: ChatMessageRequest, db: Session = Depends(get_db)):
    """Step 1 & 2: User chat -> API -> Gemini checks missing pieces -> AI replies."""
    session = db.query(ResumeSession).filter(ResumeSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    chat_history = json.loads(session.chat_history or "[]")
    chat_history.append({"role": "user", "content": payload.message.strip()})

    try:
        result = chat_collect_resume_info(chat_history)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gemini API error: {exc}") from exc

    chat_history.append({"role": "assistant", "content": result["reply"]})
    session.chat_history = json.dumps(chat_history)
    session.missing_items = json.dumps(result["missing_items"])
    session.ready_to_generate = 1 if result["ready_to_generate"] else 0
    if result["candidate_name"]:
        session.candidate_name = result["candidate_name"]
    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    return _serialize_session(session)


@app.post("/api/sessions/{session_id}/generate", response_model=SessionDetail)
def generate_content(session_id: int, db: Session = Depends(get_db)):
    """Step 3: Generate ATS-optimized resume JSON."""
    session = db.query(ResumeSession).filter(ResumeSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    chat_history = json.loads(session.chat_history or "[]")
    if len(chat_history) < 2:
        raise HTTPException(status_code=400, detail="Please chat with the AI and share your details first.")

    try:
        resume_data = generate_ats_resume(chat_history)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gemini generation error: {exc}") from exc

    if resume_data.get("full_name"):
        session.candidate_name = str(resume_data["full_name"]).strip()
    session.resume_json = json.dumps(resume_data)
    session.status = "draft_generated"
    session.revision_count += 1
    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    return _serialize_session(session)


@app.post("/api/sessions/{session_id}/rewrite", response_model=SessionDetail)
def rewrite_resume(session_id: int, payload: RewriteRequest, db: Session = Depends(get_db)):
    """Step 4a: Rewrite resume via Gemini."""
    session = db.query(ResumeSession).filter(ResumeSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.resume_json:
        raise HTTPException(status_code=400, detail="Generate resume content first before rewriting.")

    current_resume = json.loads(session.resume_json)
    try:
        result = rewrite_ats_resume(current_resume, payload.feedback.strip())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gemini rewrite error: {exc}") from exc

    history = json.loads(session.feedback_history or "[]")
    history.append(
        {
            "feedback": payload.feedback.strip(),
            "change_summary": result["change_summary"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )

    session.resume_json = json.dumps(result["resume"])
    session.feedback_history = json.dumps(history)
    session.revision_count += 1
    session.status = "draft_generated"
    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    return _serialize_session(session)


@app.post("/api/sessions/{session_id}/approve", response_model=SessionDetail)
def approve_resume(session_id: int, db: Session = Depends(get_db)):
    """Step 4b: Approve resume."""
    session = db.query(ResumeSession).filter(ResumeSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.resume_json:
        raise HTTPException(status_code=400, detail="No resume draft to approve.")

    session.status = "approved"
    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    return _serialize_session(session)


@app.post("/api/sessions/{session_id}/export", response_model=SessionDetail)
def export_files(session_id: int, db: Session = Depends(get_db)):
    """Step 5: Generate DOCX & PDF files."""
    session = db.query(ResumeSession).filter(ResumeSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.resume_json:
        raise HTTPException(status_code=400, detail="Generate and approve resume content first.")

    resume_data = json.loads(session.resume_json)
    safe_name = "".join(c if c.isalnum() else "_" for c in session.candidate_name).strip("_") or "resume"
    docx_file = GENERATED_DIR / f"{safe_name}_session_{session.id}.docx"
    pdf_file = GENERATED_DIR / f"{safe_name}_session_{session.id}.pdf"

    generate_docx(resume_data, docx_file)
    generate_pdf(resume_data, pdf_file)

    session.docx_path = str(docx_file)
    session.pdf_path = str(pdf_file)
    session.status = "exported"
    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    return _serialize_session(session)


@app.get("/api/sessions/{session_id}/download/{file_type}")
def download_file(session_id: int, file_type: str, db: Session = Depends(get_db)):
    """Download generated DOCX or PDF."""
    session = db.query(ResumeSession).filter(ResumeSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if file_type == "docx":
        path_str = session.docx_path
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif file_type == "pdf":
        path_str = session.pdf_path
        media_type = "application/pdf"
    else:
        raise HTTPException(status_code=400, detail="file_type must be 'docx' or 'pdf'")

    if not path_str or not Path(path_str).exists():
        raise HTTPException(status_code=404, detail="File not generated yet.")

    file_path = Path(path_str)
    return FileResponse(path=str(file_path), media_type=media_type, filename=file_path.name)

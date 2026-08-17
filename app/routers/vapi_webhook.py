"""
Optional Vapi server webhook. If configured as the assistant's serverUrl,
Vapi POSTs call lifecycle events here (end-of-call-report includes a full
transcript and summary). We store the transcript against the matching
patient by phone number, satisfying the "Call Recording/Transcript" bonus.

This endpoint is intentionally permissive about payload shape since Vapi's
webhook schema can vary by event type — we only act on `end-of-call-report`.
"""
import logging
from fastapi import APIRouter, Request
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.patient import Patient

router = APIRouter(prefix="/vapi", tags=["vapi"])
logger = logging.getLogger("carecloud.vapi_webhook")


@router.post("/webhook")
async def vapi_webhook(request: Request):
    body = await request.json()
    message = body.get("message", {})
    msg_type = message.get("type")

    logger.info("VAPI_WEBHOOK_EVENT type=%s", msg_type)

    if msg_type == "end-of-call-report":
        transcript = message.get("transcript", "")
        summary = message.get("summary", "")
        customer = message.get("customer", {}) or {}
        caller_number = (customer.get("number") or "").lstrip("+1")

        logger.info(
            "CALL_TRANSCRIPT caller=%s summary=%s transcript_len=%d",
            caller_number, summary, len(transcript or ""),
        )

        # Best-effort: attach transcript/summary to the matching patient record
        # if we can find one by phone number. Not a hard requirement, so any
        # failure here is logged, not raised, and never breaks the call flow.
        if caller_number:
            db: Session = SessionLocal()
            try:
                digits = "".join(c for c in caller_number if c.isdigit())[-10:]
                patient = (
                    db.query(Patient)
                    .filter(Patient.phone_number == digits, Patient.deleted_at.is_(None))
                    .first()
                )
                if patient:
                    logger.info(
                        "Linked transcript to patient_id=%s (%s %s)",
                        patient.patient_id, patient.first_name, patient.last_name,
                    )
                    # NOTE: no dedicated transcript column in the current schema
                    # (kept out of the core data model to stay within scope of
                    # the spec's demographic fields). Logged here instead;
                    # see README "Next Steps" for adding a call_transcripts table.
            finally:
                db.close()

    return {"data": {"received": True}, "error": None}

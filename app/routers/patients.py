import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_

from app.database import get_db
from app.models.patient import Patient
from app.schemas import PatientCreate, PatientUpdate, PatientOut, Envelope

router = APIRouter(prefix="/patients", tags=["patients"])
logger = logging.getLogger("carecloud.patients")


def _not_deleted(query):
    return query.filter(Patient.deleted_at.is_(None))


@router.get("", response_model=Envelope)
def list_patients(
    last_name: Optional[str] = Query(None),
    date_of_birth: Optional[str] = Query(None),
    phone_number: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    q = _not_deleted(db.query(Patient))
    filters = []
    if last_name:
        filters.append(Patient.last_name.ilike(last_name))
    if date_of_birth:
        filters.append(Patient.date_of_birth == date_of_birth)
    if phone_number:
        digits = "".join(c for c in phone_number if c.isdigit())
        if digits.startswith("1") and len(digits) == 11:
            digits = digits[1:]
        filters.append(Patient.phone_number == digits)
    if filters:
        q = q.filter(and_(*filters))
    results = q.all()
    return Envelope(data=[PatientOut.model_validate(p) for p in results], error=None)


@router.get("/{patient_id}", response_model=Envelope)
def get_patient(patient_id: str, db: Session = Depends(get_db)):
    patient = _not_deleted(db.query(Patient)).filter(Patient.patient_id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return Envelope(data=PatientOut.model_validate(patient), error=None)


@router.post("", response_model=Envelope, status_code=201)
def create_patient(payload: PatientCreate, db: Session = Depends(get_db)):
    # Bonus requirement: duplicate detection by phone number.
    existing = _not_deleted(db.query(Patient)).filter(
        Patient.phone_number == payload.phone_number
    ).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail=(
                f"A patient with this phone number already exists "
                f"(patient_id={existing.patient_id}, name={existing.first_name} {existing.last_name}). "
                f"Use PUT /patients/{existing.patient_id} to update instead."
            ),
        )

    patient = Patient(**payload.model_dump())
    db.add(patient)
    try:
        db.commit()
        db.refresh(patient)
    except Exception:
        db.rollback()
        logger.exception("Failed to write patient record")
        raise HTTPException(status_code=500, detail="Failed to save patient record")

    # Observability: log the final collected payload, per spec.
    logger.info("PATIENT_CREATED %s", PatientOut.model_validate(patient).model_dump_json())
    return Envelope(data=PatientOut.model_validate(patient), error=None)


@router.put("/{patient_id}", response_model=Envelope)
def update_patient(patient_id: str, payload: PatientUpdate, db: Session = Depends(get_db)):
    patient = _not_deleted(db.query(Patient)).filter(Patient.patient_id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(patient, field, value)

    try:
        db.commit()
        db.refresh(patient)
    except Exception:
        db.rollback()
        logger.exception("Failed to update patient record")
        raise HTTPException(status_code=500, detail="Failed to update patient record")

    logger.info("PATIENT_UPDATED %s", PatientOut.model_validate(patient).model_dump_json())
    return Envelope(data=PatientOut.model_validate(patient), error=None)


@router.delete("/{patient_id}", response_model=Envelope)
def delete_patient(patient_id: str, db: Session = Depends(get_db)):
    from datetime import datetime, timezone

    patient = _not_deleted(db.query(Patient)).filter(Patient.patient_id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    patient.deleted_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed to soft-delete patient record")
        raise HTTPException(status_code=500, detail="Failed to delete patient record")

    logger.info("PATIENT_DELETED patient_id=%s", patient_id)
    return Envelope(data={"patient_id": patient_id, "deleted": True}, error=None)

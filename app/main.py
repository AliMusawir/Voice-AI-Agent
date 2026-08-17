import logging
import os
from datetime import date

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.database import Base, engine, SessionLocal
from app.models.patient import Patient
from app.routers import patients, vapi_webhook

# ---------------------------------------------------------------------------
# Logging: conversations / payloads are logged to stdout (captured by Railway
# / Render / any 12-factor host) AND to a rotating local file for local runs.
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("app.log"),
    ],
)
logger = logging.getLogger("carecloud.app")

app = FastAPI(
    title="CareCloud Voice AI Patient Registration API",
    description="REST API backing the voice-based patient registration agent.",
    version="1.0.0",
)

Base.metadata.create_all(bind=engine)
app.include_router(patients.router)
app.include_router(vapi_webhook.router)


# ---------------------------------------------------------------------------
# Consistent { data, error } envelope on ALL error responses too, not just
# happy-path ones.
# ---------------------------------------------------------------------------
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(status_code=exc.status_code, content={"data": None, "error": str(exc.detail)})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    messages = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()]
    return JSONResponse(status_code=422, content={"data": None, "error": "; ".join(messages)})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled server error")
    return JSONResponse(status_code=500, content={"data": None, "error": "Internal server error"})


@app.get("/health")
def health():
    return {"data": {"status": "ok"}, "error": None}


# ---------------------------------------------------------------------------
# Minimal dashboard — bonus requirement. Server-rendered, zero JS build step.
# ---------------------------------------------------------------------------
@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    db = SessionLocal()
    try:
        rows = db.query(Patient).filter(Patient.deleted_at.is_(None)).order_by(Patient.created_at.desc()).all()
    finally:
        db.close()

    rows_html = "".join(
        f"<tr><td>{p.first_name} {p.last_name}</td><td>{p.date_of_birth}</td>"
        f"<td>{p.phone_number}</td><td>{p.email or '-'}</td>"
        f"<td>{p.city}, {p.state} {p.zip_code}</td>"
        f"<td>{p.insurance_provider or '-'}</td>"
        f"<td>{p.created_at:%Y-%m-%d %H:%M} UTC</td>"
        f"<td><code>{p.patient_id}</code></td></tr>"
        for p in rows
    )
    return f"""
    <html>
    <head>
        <title>CareCloud Patients Dashboard</title>
        <style>
            body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; margin: 2rem; background: #f7f8fa; }}
            h1 {{ color: #1a1a2e; }}
            table {{ border-collapse: collapse; width: 100%; background: white; box-shadow: 0 1px 3px rgba(0,0,0,.1); }}
            th, td {{ padding: 10px 14px; text-align: left; border-bottom: 1px solid #eee; font-size: 14px; }}
            th {{ background: #1a1a2e; color: white; position: sticky; top: 0; }}
            tr:hover {{ background: #f0f4ff; }}
            .count {{ color: #666; margin-bottom: 1rem; }}
        </style>
    </head>
    <body>
        <h1>Registered Patients</h1>
        <p class="count">{len(rows)} patient(s) on record</p>
        <table>
            <tr><th>Name</th><th>DOB</th><th>Phone</th><th>Email</th><th>Address</th><th>Insurance</th><th>Registered</th><th>Patient ID</th></tr>
            {rows_html}
        </table>
    </body>
    </html>
    """


# ---------------------------------------------------------------------------
# Seed data — optional, per spec. Only runs if the table is empty so it never
# clobbers real data across restarts.
# ---------------------------------------------------------------------------
def seed_if_empty():
    db = SessionLocal()
    try:
        if db.query(Patient).count() > 0:
            return
        db.add_all([
            Patient(
                first_name="Jane", last_name="Doe",
                date_of_birth=date(1990, 4, 12), sex="Female",
                phone_number="5551234567", email="jane.doe@example.com",
                address_line_1="123 Main St", city="Austin", state="TX", zip_code="78701",
                insurance_provider="Blue Cross Blue Shield", insurance_member_id="BCBS12345",
                preferred_language="English",
            ),
            Patient(
                first_name="Carlos", last_name="Martinez",
                date_of_birth=date(1985, 11, 3), sex="Male",
                phone_number="5559876543", email="carlos.martinez@example.com",
                address_line_1="456 Oak Ave", address_line_2="Apt 3B",
                city="Miami", state="FL", zip_code="33101",
                preferred_language="Spanish",
            ),
        ])
        db.commit()
        logger.info("Seed data inserted (2 demo patients).")
    finally:
        db.close()


seed_if_empty()

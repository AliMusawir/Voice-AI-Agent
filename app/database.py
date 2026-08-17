"""
Database configuration.

Uses SQLite by default (file-based, survives restarts, zero setup) — a deliberate
trade-off for the 3-hour time constraint. Swapping to Postgres later is a one-line
change to DATABASE_URL since we use SQLAlchemy's ORM rather than raw SQLite calls.
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./patients.db")

# check_same_thread=False is required for SQLite when used with FastAPI's
# threaded request handling. Not needed / not passed for Postgres.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

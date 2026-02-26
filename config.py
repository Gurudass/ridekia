import os

class Config:
    # ── Security ──────────────────────────────────────────────────
    # For local dev this is fine. For production, load from env:
    #   export SECRET_KEY="your-random-secret"
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-local-secret-change-in-prod")

    # ── Database ──────────────────────────────────────────────────
    # SQLite works for local. Swap with PostgreSQL URI for production.
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///database.db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # ── QR Code base URL ─────────────────────────────────────────
    # Change this to your machine's local IP if testing from phone.
    # e.g. "http://192.168.1.5:5000"
    # Leave as localhost for browser-only testing.
    QR_BASE_URL = os.environ.get("QR_BASE_URL", "http://localhost:5000")
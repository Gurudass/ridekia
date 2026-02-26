"""
migrate_role.py
Run once to add the 'role' column to the existing user table
and create any missing SaaS tables (venue, parking_zone, parking_slot, booking).
"""
import sqlite3
import os

DB_PATH = os.path.join("instance", "database.db")

if not os.path.exists(DB_PATH):
    print(f"ERROR: DB not found at {DB_PATH}")
    exit(1)

print(f"Using DB: {DB_PATH}")
conn = sqlite3.connect(DB_PATH)
cur  = conn.cursor()

# ── 1. Add user.role if missing ──────────────────────────────
cur.execute("PRAGMA table_info(user)")
existing_cols = [row[1] for row in cur.fetchall()]
print("user columns:", existing_cols)

if "role" not in existing_cols:
    cur.execute("ALTER TABLE user ADD COLUMN role VARCHAR(20) DEFAULT 'user'")
    conn.commit()
    print("✅  Added user.role")
else:
    print("ℹ️   user.role already present")

# ── 2. Let SQLAlchemy create new tables ──────────────────────
conn.close()

from app import create_app
app = create_app()
with app.app_context():
    from app.extensions import db
    db.create_all()
    print("✅  All SaaS tables created (venue, parking_zone, parking_slot, booking)")

print("\nMigration complete — restart run.py")

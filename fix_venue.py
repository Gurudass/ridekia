"""
Run this once to add new columns to the booking table and activate all venues.
"""
import sqlite3, os

DB_PATH = os.path.join("instance", "database.db")
conn = sqlite3.connect(DB_PATH)
cur  = conn.cursor()

# Check booking columns
cur.execute("PRAGMA table_info(booking)")
cols = [row[1] for row in cur.fetchall()]
print("booking columns:", cols)

if "base_amount" not in cols:
    cur.execute("ALTER TABLE booking ADD COLUMN base_amount REAL DEFAULT 0.0")
    conn.commit()
    print("✅  Added base_amount to booking")
else:
    print("ℹ️   base_amount already exists")

conn.close()

# Activate all venues
from app import create_app
app = create_app()
with app.app_context():
    from app.models import Venue
    from app.extensions import db
    for v in Venue.query.all():
        v.is_active = True
    db.session.commit()
    for v in Venue.query.all():
        print(f"✅  Venue [{v.id}] '{v.name}' | city={v.city} | active={v.is_active} | zones={len(v.zones)}")

print("\nAll fixes applied. Restart run.py if it's running.")

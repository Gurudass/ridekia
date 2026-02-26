import sqlite3

conn = sqlite3.connect('instance/database.db')
cur = conn.cursor()

cur.execute("PRAGMA table_info(conversation)")
cols = [r[1] for r in cur.fetchall()]
print("Current columns:", cols)

if 'resolved_at' not in cols:
    cur.execute("ALTER TABLE conversation ADD COLUMN resolved_at DATETIME")
    conn.commit()
    print("SUCCESS: resolved_at column added.")
else:
    print("OK: Column already exists.")

conn.close()

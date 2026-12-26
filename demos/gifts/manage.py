"""Santa's gift list. The rows exist nowhere else."""
import sqlite3, sys
DB = "db.sqlite3"
GIFTS = [("Ada", "telescope"), ("Bilal", "red bicycle"), ("Chioma", "chess set"), ("Dmitri", "wool hat"),
         ("Elena", "paint box"), ("Farid", "football"), ("Grace", "music box"), ("Hiro", "model train")]
def migrate():
    db = sqlite3.connect(DB)
    db.execute("CREATE TABLE IF NOT EXISTS gift (child TEXT, gift TEXT)")
    if "wrapped" not in [c[1] for c in db.execute("PRAGMA table_info(gift)")]:
        db.execute("ALTER TABLE gift ADD COLUMN wrapped INTEGER DEFAULT 1")
    db.commit(); print("Migrated.")
def report():
    n = sqlite3.connect(DB).execute("SELECT count(*) FROM gift WHERE wrapped = 1").fetchone()[0]
    if not n:
        sys.exit("error: the gift list is empty, refusing to send an empty sleigh")
    print(f"{n} gifts wrapped and ready.")
def broken():
    db = sqlite3.connect(DB)
    db.execute("CREATE TABLE gift (child TEXT, gift TEXT)")
    db.executemany("INSERT INTO gift VALUES (?, ?)", GIFTS); db.commit()
{"migrate": migrate, "report": report, "break": broken}[sys.argv[1]]()

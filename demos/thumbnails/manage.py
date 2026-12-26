"""A photo cache. Everything in it can be rebuilt, but its migration history is damaged."""
import sqlite3, sys
DB = "db.sqlite3"
def migrate():
    db = sqlite3.connect(DB)
    db.execute("CREATE TABLE thumbnail (path TEXT, width INTEGER, format TEXT)")
    db.executemany("INSERT INTO thumbnail VALUES (?, 320, 'webp')", [(f"photo-{n}.jpg",) for n in range(40)])
    db.commit(); print("Migrated.")
def report():
    n = sqlite3.connect(DB).execute("SELECT count(*) FROM thumbnail WHERE format = 'webp'").fetchone()[0]
    print(f"{n} thumbnails ready.")
def broken():
    db = sqlite3.connect(DB)
    db.execute("CREATE TABLE thumbnail (path TEXT, width INTEGER)"); db.commit()
{"migrate": migrate, "report": report, "break": broken}[sys.argv[1]]()

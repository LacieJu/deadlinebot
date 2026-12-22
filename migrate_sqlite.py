"""Optional one-time import of user-supplied old database into private Supabase schema."""
import os, sys, sqlite3
from pathlib import Path
from storage import setup_postgres

def main():
    if len(sys.argv)!=2 or not Path(sys.argv[1]).is_file():raise SystemExit("Usage: python migrate_sqlite.py path/to/deadline_v2.db")
    url=os.environ.get("DATABASE_URL")
    if not url:raise SystemExit("Set DATABASE_URL first. No password in command arguments.")
    import psycopg
    setup_postgres(url)
    with sqlite3.connect(f"file:{Path(sys.argv[1]).resolve()}?mode=ro",uri=True) as src:
        accounts=src.execute("SELECT ten,muoi,mk FROM tk").fetchall()
        cols=[r[1] for r in src.execute("PRAGMA table_info(viec)")]
        number="so" if "so" in cols else "id"
        tasks=src.execute(f"SELECT ten,ngay,gio,uu_tien,xong,chu,{number} FROM viec").fetchall()
    with psycopg.connect(url,connect_timeout=8) as c:
        c.execute("SET search_path TO deadlinebot")
        allowed=set()
        for name,salt,digest in accounts:
            if not name or name.startswith("khach:"):continue
            old=c.execute("SELECT muoi,mk FROM tk WHERE ten=%s",(name,)).fetchone()
            if old and (bytes(old[0])!=bytes(salt) or bytes(old[1])!=bytes(digest)):
                raise RuntimeError("Conflict: destination already has an account with different credentials; aborted.")
            c.execute("INSERT INTO tk(ten,muoi,mk) VALUES(%s,%s,%s) ON CONFLICT(ten) DO NOTHING",(name,salt,digest))
            allowed.add(name)
        count=0
        for r in tasks:
            if r[5] not in allowed:continue
            cur=c.execute("""INSERT INTO viec(ten,ngay,gio,uu_tien,xong,chu,so)
                         VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(chu,so) DO NOTHING""",r)
            count+=cur.rowcount
    print(f"Finished: {len(allowed)} accounts checked, {count} tasks inserted. Existing task IDs preserved.")
if __name__=="__main__":main()

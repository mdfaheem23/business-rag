from psycopg.types.json import Jsonb
from business_rag.backend.db import make_pool

class Ledger:
    def __init__(self,pool=None):
        self.pool = pool or make_pool()
        self.execute(
            """CREATE TABLE IF NOT EXISTS queries(
            id BIGSERIAL PRIMARY KEY,
            ts TIMESTAMPTZ DEFAULT now(),
            user_id TEXT,
            access TEXT,
            question TEXT,
            answer TEXT,
            sources JSONB
            )"""
        )
        self.execute(
            """CREATE TABLE IF NOT EXISTS users(
            id BIGSERIAL PRIMARY KEY,
            name TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL
            )"""
        )

    # borrow a connection from the pool for one statement, then give it back
    def execute(self,query,params=None):
        with self.pool.connection() as conn:
            cur = conn.execute(query,params)
            return cur.fetchall() if cur.description else None   # rows only for statements that return them

    def get_user(self,name):
        rows = self.execute("SELECT id, password_hash, role FROM users WHERE name=%s",(name,))
        return rows[0] if rows else None   # {"id", "password_hash", "role"}

    def create_user(self,name,password_hash,role):
        self.execute("INSERT INTO users (name, password_hash, role) VALUES(%s,%s,%s)",(name,password_hash,role))

    def upsert_user(self,name,password_hash,role):
        """Create the user, or reset its password and role if it exists. Returns its id."""
        rows = self.execute(
            """INSERT INTO users (name, password_hash, role) VALUES(%s,%s,%s)
               ON CONFLICT (name) DO UPDATE SET password_hash=EXCLUDED.password_hash, role=EXCLUDED.role
               RETURNING id""",(name,password_hash,role))
        return rows[0]["id"]

    def log(self,user_id,access,question,answer,sources):
        self.execute(
            "INSERT INTO queries (user_id, access, question, answer, sources) VALUES(%s,%s,%s,%s,%s)",
            (user_id,access,question,answer,Jsonb(sources)),
        )
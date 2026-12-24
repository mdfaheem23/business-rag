import os
import psycopg
from psycopg.types.json import Jsonb

class Ledger:
    def __init__(self,dsn=os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/business_rag")):
        self.conn = psycopg.connect(dsn,autocommit=True)
        self.conn.execute(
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
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS users(
            id BIGSERIAL PRIMARY KEY,
            name TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL
            )"""
        )

    def get_user(self,name):
        row = self.conn.execute("SELECT id, password_hash, role FROM users WHERE name=%s",(name,)).fetchone()
        return {"id":row[0],"password_hash":row[1],"role":row[2]} if row else None

    def create_user(self,name,password_hash,role):
        self.conn.execute("INSERT INTO users (name, password_hash, role) VALUES(%s,%s,%s)",(name,password_hash,role))

    def log(self,user_id,access,question,answer,sources):
        self.conn.execute(
            "INSERT INTO queries (user_id, access, question, answer, sources) VALUES(%s,%s,%s,%s,%s)",
            (user_id,access,question,answer,Jsonb(sources)),
        )
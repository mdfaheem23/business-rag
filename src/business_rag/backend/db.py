import os
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/business_rag")


def make_pool():
    """A pool of Postgres connections, shared by the ledger and conversation memory.

    Hosted databases like Neon close idle connections when they go to sleep. Instead of
    keeping one connection forever, the pool checks each connection before handing it
    out and opens a new one if the old one was closed.
    """
    return ConnectionPool(
        DATABASE_URL,
        min_size=0,                            # no connections kept while idle, so Neon can sleep
        max_size=5,
        max_idle=240,                          # close idle connections after 4 min (Neon sleeps at ~5)
        check=ConnectionPool.check_connection, # test a connection before use; replace it if dead
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        open=True,
    )

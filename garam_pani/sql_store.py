"""SQLite/PostgreSQL store with optimistic version locking."""
from __future__ import annotations

import json
import os
from sqlalchemy import Column, Integer, MetaData, String, Table, Text, create_engine, select, update
from sqlalchemy.exc import IntegrityError

from .api import Conflict, _empty_record


class SqlStore:
    """One independent record per hostel, protected by optimistic version writes."""

    def __init__(self, database_url: str | None = None):
        url = database_url or os.environ.get("DATABASE_URL") or "sqlite:///garam_pani.db"
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, connect_args=connect_args, future=True)
        self.metadata = MetaData()
        self.rosters = Table(
            "rosters",
            self.metadata,
            Column("pk", String(128), primary_key=True),
            Column("version", Integer, nullable=False),
            Column("payload", Text, nullable=False),
        )
        self.metadata.create_all(self.engine)

    def read(self, hostel_id: str) -> dict:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(self.rosters.c.payload).where(self.rosters.c.pk == hostel_id)
            ).first()
            if not row:
                return _empty_record()
            return json.loads(row[0])

    def write(self, hostel_id: str, expected: int, record: dict) -> None:
        payload = json.dumps(record)
        with self.engine.begin() as conn:
            if expected == 0:
                try:
                    conn.execute(
                        self.rosters.insert().values(
                            pk=hostel_id,
                            version=record["version"],
                            payload=payload,
                        )
                    )
                except IntegrityError as exc:
                    raise Conflict("Roster changed; reload and preview again.") from exc
            else:
                res = conn.execute(
                    update(self.rosters)
                    .where(self.rosters.c.pk == hostel_id, self.rosters.c.version == expected)
                    .values(version=record["version"], payload=payload)
                )
                if res.rowcount != 1:
                    raise Conflict("Roster changed; reload and preview again.")

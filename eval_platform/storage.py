"""Store immutable source documents. A batch is committed as one transaction."""
import json
import sqlite3
from contextlib import closing

from .core import Invalid, describe, normalize, parse


class Store:
    def __init__(self, path):
        self.path = path
        with closing(self._open()) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS runs (
                    suite TEXT NOT NULL,
                    version TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    source TEXT NOT NULL,
                    PRIMARY KEY (suite, version)
                )
            """)

    def _open(self):
        return sqlite3.connect(self.path)

    def add(self, docs):
        if not isinstance(docs, list):
            docs = [docs]
        if not 1 <= len(docs) <= 32:
            raise Invalid("每次导入 1 到 32 个文件")
        items = []
        with closing(self._open()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for doc in docs:
                desc = describe(normalize(doc))
                key = (desc["suite"], desc["version"])
                row = db.execute("SELECT sha256 FROM runs WHERE suite=? AND version=?", key)
                old = row.fetchone()
                if old and old[0] != desc["sha256"]:
                    raise Invalid(f"{key[0]} / {key[1]} 已存在不同内容，请更改版本名。整批未写入。")
                if not old:
                    db.execute("INSERT INTO runs VALUES (?,?,?,?,?)", (
                        *key, desc["sha256"], json.dumps(desc, ensure_ascii=False),
                        json.dumps(doc, ensure_ascii=False, separators=(",", ":")),
                    ))
                items.append(desc)
        return items

    def runs(self):
        with closing(self._open()) as db:
            rows = db.execute("SELECT summary FROM runs ORDER BY rowid")
            return [json.loads(r[0]) for r in rows]

    def source(self, suite, version):
        with closing(self._open()) as db:
            result = db.execute("SELECT source FROM runs WHERE suite=? AND version=?",
                                (suite, version)).fetchone()
            if result is None:
                raise Invalid("找不到指定的版本")
            return result[0].encode("utf-8")

    def get(self, suite, version):
        return normalize(json.loads(self.source(suite, version)))

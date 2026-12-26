import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.update(TIKTOKEN_CACHE_DIR=str(ROOT/'data/tokens'), HF_HUB_OFFLINE='1',
                  HF_HUB_DISABLE_TELEMETRY='1')


def runtime():
    from engine import Runtime
    return Runtime(ROOT/'data/potion', ROOT/'data/rank.so')


def check(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 64000 or '\0' in text:
        raise ValueError("Use 1 to 64000 characters of plain text.")
    return text.strip()


class Store:
    def __init__(self, home, space):
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = home / (space + '.sqlite3')
        self.rt = None
        self.index = None
        self.version = None
        self.db = sqlite3.connect(self.path, timeout=10)
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.execute("""CREATE TABLE IF NOT EXISTS turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT, stamp TEXT DEFAULT CURRENT_TIMESTAMP,
            prompt TEXT NOT NULL, answer TEXT)""")

    def save(self, prompt, answer=None):
        with self.db:
            return self.db.execute("INSERT INTO turns(prompt,answer) VALUES (?,?)",
                                   (check(prompt), check(answer) if answer else None)).lastrowid

    def forget(self, number):
        with self.db:
            return self.db.execute("DELETE FROM turns WHERE id=?", (number,)).rowcount

    def close(self):
        if self.index:
            self.index.close()
        self.db.close()

    def recall(self, query):
        from packing import EvidenceMemory
        query = check(query)
        # External commits change data_version. Own writes increment total_changes.
        version = self.db.execute("PRAGMA data_version").fetchone()[0], self.db.total_changes
        if version != self.version:
            if self.index:
                self.index.close()
                self.index = None
            rows = self.db.execute("SELECT id, stamp, prompt, answer FROM turns ORDER BY id DESC").fetchall()
            self.ids = [r[0] for r in rows]
            if rows:
                self.rt = self.rt or runtime()
                sessions = []
                for _, _, prompt, answer in rows:
                    turns = [dict(role='user', content=prompt)]
                    if answer:
                        turns.append(dict(role='assistant', content=answer))
                    sessions.append(turns)
                self.index = EvidenceMemory(self.rt, sessions, [r[1]+' UTC' for r in rows])
            self.version = version
        if not self.index:
            return []
        passages, _ = self.index.search_evidence(query, budget=950)
        return [dict(id=self.ids[i-1], excerpt=text.strip()) for i, text in passages]

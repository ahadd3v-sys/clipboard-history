"""SQLite-backed history store for the clipboard manager."""
import hashlib
import os
import sqlite3
import time

DATA_DIR = os.path.expanduser("~/.local/share/clipboard-manager")
IMAGES_DIR = os.path.join(DATA_DIR, "images")
DB_PATH = os.path.join(DATA_DIR, "history.db")

MAX_UNPINNED_ITEMS = 200
MAX_TEXT_PREVIEW = 300


def ensure_dirs():
    os.makedirs(IMAGES_DIR, exist_ok=True)


def connect():
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,          -- 'text' or 'image'
            text TEXT,                   -- full text content, NULL for images
            image_path TEXT,             -- path to PNG on disk, NULL for text
            content_hash TEXT NOT NULL,  -- dedupe key
            pinned INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_content_hash ON items(content_hash)"
    )
    conn.commit()
    return conn


def hash_text(text):
    return "text:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_bytes(data):
    return "image:" + hashlib.sha256(data).hexdigest()


class HistoryStore:
    def __init__(self):
        self.conn = connect()

    def close(self):
        self.conn.close()

    def add_text(self, text):
        text = text.strip("\n")
        if not text.strip():
            return None
        content_hash = hash_text(text)
        return self._upsert(kind="text", text=text, image_path=None, content_hash=content_hash)

    def add_image(self, png_bytes):
        content_hash = hash_bytes(png_bytes)
        filename = content_hash.split(":", 1)[1] + ".png"
        path = os.path.join(IMAGES_DIR, filename)
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(png_bytes)
        return self._upsert(kind="image", text=None, image_path=path, content_hash=content_hash)

    def _upsert(self, kind, text, image_path, content_hash):
        now = time.time()
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM items WHERE content_hash = ?", (content_hash,))
        row = cur.fetchone()
        if row:
            item_id = row[0]
            cur.execute("UPDATE items SET updated_at = ? WHERE id = ?", (now, item_id))
        else:
            cur.execute(
                """INSERT INTO items (kind, text, image_path, content_hash, pinned, created_at, updated_at)
                   VALUES (?, ?, ?, ?, 0, ?, ?)""",
                (kind, text, image_path, content_hash, now, now),
            )
            item_id = cur.lastrowid
        self.conn.commit()
        self._prune()
        return item_id

    def latest(self):
        cur = self.conn.cursor()
        cur.execute("SELECT id, kind, text, image_path FROM items ORDER BY updated_at DESC LIMIT 1")
        return cur.fetchone()

    def list_items(self):
        cur = self.conn.cursor()
        cur.execute(
            """SELECT id, kind, text, image_path, pinned, updated_at FROM items
               ORDER BY pinned DESC, updated_at DESC"""
        )
        return cur.fetchall()

    def get_item(self, item_id):
        cur = self.conn.cursor()
        cur.execute("SELECT id, kind, text, image_path, pinned FROM items WHERE id = ?", (item_id,))
        return cur.fetchone()

    def set_pinned(self, item_id, pinned):
        self.conn.execute("UPDATE items SET pinned = ? WHERE id = ?", (1 if pinned else 0, item_id))
        self.conn.commit()

    def delete_item(self, item_id):
        row = self.get_item(item_id)
        if row and row[1] == "image" and row[3] and os.path.exists(row[3]):
            try:
                os.remove(row[3])
            except OSError:
                pass
        self.conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        self.conn.commit()

    def clear_unpinned(self):
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM items WHERE pinned = 0")
        for (item_id,) in cur.fetchall():
            self.delete_item(item_id)

    def _prune(self):
        cur = self.conn.cursor()
        cur.execute(
            "SELECT id FROM items WHERE pinned = 0 ORDER BY updated_at DESC LIMIT -1 OFFSET ?",
            (MAX_UNPINNED_ITEMS,),
        )
        old_ids = [r[0] for r in cur.fetchall()]
        for item_id in old_ids:
            self.delete_item(item_id)

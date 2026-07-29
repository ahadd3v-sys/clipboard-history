"""SQLite-backed history store for the clipboard manager."""
import hashlib
import os
import sqlite3
import time

from . import config

DATA_DIR = os.path.expanduser("~/.local/share/clipboard-manager")
IMAGES_DIR = os.path.join(DATA_DIR, "images")
DB_PATH = os.path.join(DATA_DIR, "history.db")

MAX_TEXT_PREVIEW = 300   # display truncation only; storage keeps the full text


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
    _migrate(conn)
    conn.commit()
    return conn


def _migrate(conn):
    """Add size_bytes to databases created before the storage caps existed."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(items)")}
    if "size_bytes" in columns:
        return
    conn.execute("ALTER TABLE items ADD COLUMN size_bytes INTEGER NOT NULL DEFAULT 0")
    for item_id, kind, text, image_path in conn.execute(
        "SELECT id, kind, text, image_path FROM items"
    ).fetchall():
        conn.execute(
            "UPDATE items SET size_bytes = ? WHERE id = ?",
            (_measure(kind, text, image_path), item_id),
        )


def _measure(kind, text, image_path):
    if kind == "image":
        try:
            return os.path.getsize(image_path) if image_path else 0
        except OSError:
            return 0
    return len((text or "").encode("utf-8"))


def hash_text(text):
    return "text:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_bytes(data):
    return "image:" + hashlib.sha256(data).hexdigest()


class HistoryStore:
    def __init__(self):
        self.conn = connect()
        settings = config.load()
        self.max_entries = settings["max_entries"]
        self.max_item_bytes = settings["max_item_bytes"]
        self.max_total_bytes = settings["max_total_bytes"]

    def close(self):
        self.conn.close()

    def add_text(self, text):
        text = text.strip("\n")
        if not text.strip():
            return None
        size = len(text.encode("utf-8"))
        if size > self.max_item_bytes:
            return None
        content_hash = hash_text(text)
        return self._upsert(kind="text", text=text, image_path=None,
                            content_hash=content_hash, size=size)

    def add_image(self, png_bytes):
        # Checked before writing, so an oversized image never touches the disk.
        if len(png_bytes) > self.max_item_bytes:
            return None
        content_hash = hash_bytes(png_bytes)
        filename = content_hash.split(":", 1)[1] + ".png"
        path = os.path.join(IMAGES_DIR, filename)
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(png_bytes)
        return self._upsert(kind="image", text=None, image_path=path,
                            content_hash=content_hash, size=len(png_bytes))

    def _upsert(self, kind, text, image_path, content_hash, size):
        now = time.time()
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM items WHERE content_hash = ?", (content_hash,))
        row = cur.fetchone()
        if row:
            item_id = row[0]
            cur.execute("UPDATE items SET updated_at = ? WHERE id = ?", (now, item_id))
        else:
            cur.execute(
                """INSERT INTO items (kind, text, image_path, content_hash, pinned,
                                     created_at, updated_at, size_bytes)
                   VALUES (?, ?, ?, ?, 0, ?, ?, ?)""",
                (kind, text, image_path, content_hash, now, now, size),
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
        self._prune_by_count()
        self._prune_by_size()

    def _prune_by_count(self):
        cur = self.conn.cursor()
        cur.execute(
            "SELECT id FROM items WHERE pinned = 0 ORDER BY updated_at DESC LIMIT -1 OFFSET ?",
            (self.max_entries,),
        )
        for (item_id,) in cur.fetchall():
            self.delete_item(item_id)

    def _prune_by_size(self):
        """Drop oldest unpinned entries until the store fits the byte budget.

        The count cap alone does not bound disk use: 200 screenshots that each
        pass max_item_bytes can still add up to hundreds of megabytes.
        """
        cur = self.conn.cursor()
        total = cur.execute("SELECT COALESCE(SUM(size_bytes), 0) FROM items").fetchone()[0]
        if total <= self.max_total_bytes:
            return
        cur.execute(
            "SELECT id, size_bytes FROM items WHERE pinned = 0 ORDER BY updated_at ASC"
        )
        # Pinned entries are never deleted, so this can finish still over
        # budget. That is deliberate: pinning is an explicit keep-forever.
        for item_id, size in cur.fetchall():
            if total <= self.max_total_bytes:
                return
            self.delete_item(item_id)
            total -= size

"""
📚 පිරිවෙන් AI දැනුම් පද්ධතිය සහ සහායකයා — v5.0 Ultimate
Streamlit + SQLite(FTS5) + Original PDF BLOB + Live Search + Gemini Analysis
════════════════════════════════════════════════════════════════════
✅ මුල් PDF ගොනුව BLOB ලෙස සුරැකීම + ඇප් එකෙන් කියවීම + Download
✅ අකුරක් ගැහුවම (Single-char) අදාළ හැම මූලාශ්‍රයක්ම ක්ෂණිකව පෙන්වීම
✅ Instant Live Search (Client-side + Server-side)
✅ Gemini විශ්ලේෂණය (සාරාංශ, ප්‍රශ්න, Q&A) + Local Fallback
✅ Google Sheets Auto-Sync + Public/Private + CSV fallback
✅ දත්ත CSV / JSON / SQLite DB Export
✅ Voice In/Out + Tools + GitHub Auto-Backup
"""
import streamlit as st
import streamlit.components.v1 as components
import sqlite3
import json
import re
import os
import io
import base64
import hashlib
import ast
import operator
from datetime import datetime, date
import pandas as pd
import requests

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except Exception:
    HAS_BS4 = False
try:
    import fitz  # PyMuPDF
    HAS_FITZ = True
except Exception:
    HAS_FITZ = False
try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except Exception:
    HAS_PDFPLUMBER = False
try:
    from gtts import gTTS
    HAS_TTS = True
except Exception:
    HAS_TTS = False
try:
    import speech_recognition as sr
    HAS_SR = True
except Exception:
    HAS_SR = False
try:
    import pytesseract
    from PIL import Image
    HAS_OCR = True
except Exception:
    HAS_OCR = False


# ═══════════════════════════════════════════════
# CONFIG
# ═══════════════════════════════════════════════
DB_PATH = os.environ.get("PIRIVENA_DB_PATH", "pirivena.db")
FTS_ENABLED = True
MAX_PDF_PREVIEW_BYTES = 15 * 1024 * 1024  # 15MB preview limit

CATEGORIES = {
    "circular": "📜 චක්‍රලේඛ",
    "syllabus": "📘 විෂය නිර්දේශ",
    "teacher":  "🧑‍🏫 ගුරු මාර්ගෝපදේශ",
    "notice":   "📢 නිවේදන",
    "exam":     "📝 විභාග",
    "other":    "📦 වෙනත්",
}

UA = {"User-Agent": "Mozilla/5.0 (compatible; PirivenaAI/5.0)"}

SYSTEM_PROMPT = """ඔබ "පිරිවෙන් AI දැනුම් සහායකයා" — ශ්‍රී ලංකාවේ පිරිවෙන් අධ්‍යාපන පද්ධතිය පිළිබඳ විශේෂඥ AI සහායකයෙකි.

පිළිතුරු සපයන ක්‍රමය:
1. පළමුව "අදාළ ලේඛන" කොටසේ ඇති අභ්‍යන්තර දැනුම් මූලාශ්‍ර පරීක්ෂා කරන්න. අදාළ තොරතුරු එහි ඇත්නම් එය පදනම් කරගෙන පිළිතුරු දෙන්න. එවිට අදාළ මූලාශ්‍ර අංකය [1], [2] ලෙස යෙදන්න.
2. අභ්‍යන්තර මූලාශ්‍රවල නොමැති හෝ නවතම තොරතුරු අවශ්‍ය නම් Google Search භාවිත කරන්න. වෙබ් අඩවියෙන් ලබාගත් තොරතුරු සඳහා අදාළ URL එක සහන් කරන්න.
3. "පුස්තකාලයේ ඇති ලේඛන (මාතෘකා පමණි)" ලැයිස්තුවේ ලේඛනයක් ගැන අහන්නේ නම්, එහි අන්තර්ගතය "අදාළ ලේඛන" කොටසේ නැත්නම් "එම ලේඛනයේ පෙළ මෙහි නොමැත" කියා පැහැදිලිව කියන්න. අනුමාන නොකරන්න.
4. පිළිතුර අවසානයේ "📚 මූලාශ්‍ර" කොටසක් දාන්න — අභ්‍යන්තර: [1] මාතෘකාව · වෙබ්: URL.
5. ගණනය කිරීම් පියවරෙන් පියවර පෙන්වන්න.

භාෂාව: සිංහල. සරල, පැහැදිලි, ව්‍යුහගත (මාතෘකා, බුලට් ලකුණු) ආකාරයෙන් ලියන්න.
නිල පාරිභාෂිත වචන (චක්‍රලේඛ, විෂය නිර්දේශ, පිරිවෙන්, සද්ධර්මාචාර්ය, ධර්මාචාර්ය, විභාග) නිවැරදිව භාවිත කරන්න."""

WELCOME = {
    "role": "assistant",
    "content": (
        "👋 ආයුබෝවන්! මම පිරිවෙන් AI සහායකයා.\n\n"
        "📚 අභ්‍යන්තර දැනුම් ගබඩාව (චක්‍රලේඛ, විෂය නිර්දේශ, PDF, Google Sheets) සහ "
        "🌐 නිල වෙබ් අඩවි සසඳා සිංහලෙන් නිවැරදි පිළිතුරු දෙනවා. සෑම පිළිතුරකටම මූලාශ්‍ර සහිතයි.\n\n"
        "⚡ Gemini නොමැති වුවද Local Search මඟින් දැනුම් ගබඩාවෙන් තොරතුරු ලබා දෙයි.\n"
        "📚 'ලේඛන පුස්තකාලය' පිටුවෙන් මුල් PDF බලන්න / බාගන්න පුළුවන්.\n"
        "ප්‍රශ්නයක් අහන්න 👇"
    ),
}


# ═══════════════════════════════════════════════
# SECRETS
# ═══════════════════════════════════════════════
def _secret(name, default=""):
    try:
        return st.secrets[name]
    except Exception:
        return os.environ.get(name.upper(), default)


def _clean_key(raw):
    if not raw:
        return ""
    s = str(raw).replace("\\n", "").replace("\r", "").replace("\n", "")
    return "".join(s.split()).strip()


ADMIN_USERNAME = str(_secret("admin_username", "admin"))
ADMIN_PASSWORD = str(_secret("admin_password", "pirivena123"))
GEMINI_API_KEY = _clean_key(_secret("gemini_api_key", ""))

GH_TOKEN = str(_secret("github_token", "") or "")
GH_REPO = str(_secret("github_repo", "") or "")
GH_PATH = str(_secret("github_db_path", "pirivena.db") or "pirivena.db")
GH_BRANCH = str(_secret("github_branch", "main") or "main")


def _service_account_info():
    try:
        sa = st.secrets["google_service_account"]
    except Exception:
        return None
    try:
        if isinstance(sa, str):
            info = json.loads(sa)
        else:
            info = json.loads(json.dumps(dict(sa)))
        if "private_key" in info:
            info["private_key"] = info["private_key"].replace("\\n", "\n")
        return info
    except Exception:
        return None


# ═══════════════════════════════════════════════
# DATABASE
# ═══════════════════════════════════════════════
@st.cache_resource(show_spinner=False)
def _db_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
    except Exception:
        pass
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    category TEXT DEFAULT 'other',
    doc_no TEXT DEFAULT '',
    date TEXT DEFAULT '',
    tags TEXT DEFAULT '',
    pdf_url TEXT DEFAULT '',
    source_url TEXT DEFAULT '',
    source TEXT DEFAULT 'manual',
    pdf_blob BLOB,
    pdf_filename TEXT DEFAULT '',
    content_hash TEXT DEFAULT '',
    content_len INTEGER DEFAULT 0,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_documents_category ON documents(category);
CREATE INDEX IF NOT EXISTS idx_documents_created ON documents(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents(content_hash);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sheet_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sheet_id TEXT NOT NULL,
    label TEXT DEFAULT '',
    mode TEXT DEFAULT 'public',
    default_category TEXT DEFAULT '',
    auto_sync INTEGER DEFAULT 1,
    last_sync TEXT DEFAULT '',
    created_at TEXT,
    UNIQUE(sheet_id, mode)
);
"""


def _setup_fts(conn):
    global FTS_ENABLED
    try:
        conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
                title, content, tags,
                content='documents', content_rowid='id'
            )
        """)
        conn.execute("""CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents BEGIN
            INSERT INTO documents_fts(rowid, title, content, tags)
            VALUES (new.id, new.title, new.content, new.tags); END""")
        conn.execute("""CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents BEGIN
            INSERT INTO documents_fts(documents_fts, rowid, title, content, tags)
            VALUES('delete', old.id, old.title, old.content, old.tags); END""")
        conn.execute("""CREATE TRIGGER IF NOT EXISTS documents_au AFTER UPDATE ON documents BEGIN
            INSERT INTO documents_fts(documents_fts, rowid, title, content, tags)
            VALUES('delete', old.id, old.title, old.content, old.tags);
            INSERT INTO documents_fts(rowid, title, content, tags)
            VALUES (new.id, new.title, new.content, new.tags); END""")
        n_doc = conn.execute("SELECT COUNT(*) c FROM documents").fetchone()["c"]
        n_fts = conn.execute("SELECT COUNT(*) c FROM documents_fts").fetchone()["c"]
        if n_doc and not n_fts:
            conn.execute("INSERT INTO documents_fts(documents_fts) VALUES('rebuild')")
        FTS_ENABLED = True
    except Exception:
        FTS_ENABLED = False


def make_hash(title, content):
    s = (str(title or "").strip().lower() + "|" + str(content or "")[:4000].strip())
    return hashlib.sha1(s.encode("utf-8", "ignore")).hexdigest()


def init_db():
    conn = _db_conn()
    try:
        conn.executescript(SCHEMA)
    except sqlite3.OperationalError as e:
        if "duplicate column name" not in str(e).lower():
            raise
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(documents)").fetchall()}
    for col, defn in [
        ("content_hash", "TEXT DEFAULT ''"),
        ("content_len", "INTEGER DEFAULT 0"),
        ("pdf_blob", "BLOB"),
        ("pdf_filename", "TEXT DEFAULT ''"),
    ]:
        if col not in cols:
            try:
                conn.execute(f"ALTER TABLE documents ADD COLUMN {col} {defn}")
            except sqlite3.OperationalError:
                pass
    rows = conn.execute(
        "SELECT id, title, content FROM documents WHERE content_hash='' OR content_hash IS NULL OR content_len=0"
    ).fetchall()
    for r in rows:
        try:
            conn.execute(
                "UPDATE documents SET content_hash=?, content_len=? WHERE id=?",
                (make_hash(r["title"], r["content"]), len(r["content"] or ""), r["id"]),
            )
        except Exception:
            continue
    conn.commit()
    _setup_fts(conn)
    conn.commit()


def db_version():
    row = _db_conn().execute("SELECT value FROM meta WHERE key='version'").fetchone()
    return int(row["value"]) if row else 0


def _mark_dirty():
    try:
        st.session_state["_backup_dirty"] = True
    except Exception:
        pass


def bump_version():
    conn = _db_conn()
    v = db_version() + 1
    conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('version',?)", (str(v),))
    conn.commit()
    _mark_dirty()


def db_count():
    try:
        return _db_conn().execute("SELECT COUNT(*) c FROM documents").fetchone()["c"]
    except Exception:
        return 0


def get_setting(key, default=""):
    row = _db_conn().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key, value):
    conn = _db_conn()
    conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, str(value)))
    conn.commit()


def db_save_document(doc, doc_id=None, skip_duplicates=True):
    conn = _db_conn()
    now = datetime.now().isoformat()
    title = (doc.get("title") or "").strip() or "ලේඛනය"
    content = doc.get("content") or ""
    h = make_hash(title, content)
    pdf_blob = doc.get("pdf_blob")
    pdf_filename = doc.get("pdf_filename", "") or ""
    if doc_id is None and skip_duplicates:
        row = conn.execute("SELECT id FROM documents WHERE content_hash=? LIMIT 1", (h,)).fetchone()
        if row:
            if pdf_blob:
                conn.execute(
                    "UPDATE documents SET pdf_blob=COALESCE(pdf_blob, ?), pdf_filename=CASE WHEN pdf_filename='' THEN ? ELSE pdf_filename END WHERE id=?",
                    (pdf_blob, pdf_filename, row["id"]),
                )
                conn.commit()
                bump_version()
            return row["id"], False
    if doc_id:
        if pdf_blob is not None:
            conn.execute("""UPDATE documents SET title=?, content=?, category=?, doc_no=?, date=?,
                tags=?, pdf_url=?, source_url=?, source=?, pdf_blob=?, pdf_filename=?,
                content_hash=?, content_len=?, updated_at=? WHERE id=?""", (
                title, content, doc.get("category", "other"), doc.get("doc_no", ""),
                doc.get("date", ""), doc.get("tags", ""), doc.get("pdf_url", ""),
                doc.get("source_url", ""), doc.get("source", "manual"), pdf_blob, pdf_filename,
                h, len(content), now, doc_id,
            ))
        else:
            conn.execute("""UPDATE documents SET title=?, content=?, category=?, doc_no=?, date=?,
                tags=?, pdf_url=?, source_url=?, source=?, content_hash=?, content_len=?, updated_at=?
                WHERE id=?""", (
                title, content, doc.get("category", "other"), doc.get("doc_no", ""),
                doc.get("date", ""), doc.get("tags", ""), doc.get("pdf_url", ""),
                doc.get("source_url", ""), doc.get("source", "manual"), h, len(content),
                now, doc_id,
            ))
        conn.commit()
        bump_version()
        return doc_id, True
    cur = conn.execute("""INSERT INTO documents
        (title, content, category, doc_no, date, tags, pdf_url, source_url, source,
         pdf_blob, pdf_filename, content_hash, content_len, created_at, updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
        title, content, doc.get("category", "other"), doc.get("doc_no", ""),
        doc.get("date", ""), doc.get("tags", ""), doc.get("pdf_url", ""),
        doc.get("source_url", ""), doc.get("source", "manual"), pdf_blob, pdf_filename,
        h, len(content), now, now,
    ))
    conn.commit()
    new_id = cur.lastrowid
    bump_version()
    return new_id, True


def db_attach_pdf(doc_id, pdf_bytes, filename):
    conn = _db_conn()
    conn.execute(
        "UPDATE documents SET pdf_blob=?, pdf_filename=?, updated_at=? WHERE id=?",
        (pdf_bytes, filename or f"doc_{doc_id}.pdf", datetime.now().isoformat(), doc_id),
    )
    conn.commit()
    bump_version()


def db_bulk_insert(docs, skip_duplicates=True):
    conn = _db_conn()
    now = datetime.now().isoformat()
    existing = set()
    if skip_duplicates:
        existing = {r["content_hash"] for r in conn.execute(
            "SELECT content_hash FROM documents WHERE content_hash != ''"
        ).fetchall()}
    rows = []
    for d in docs:
        title = (d.get("title") or "").strip() or "ලේඛනය"
        content = d.get("content") or ""
        h = make_hash(title, content)
        if skip_duplicates and h in existing:
            continue
        existing.add(h)
        rows.append((
            title, content, d.get("category", "other"), d.get("doc_no", ""),
            d.get("date", ""), d.get("tags", ""), d.get("pdf_url", ""),
            d.get("source_url", ""), d.get("source", "google_sheet"),
            None, "", h, len(content), now, now,
        ))
    if rows:
        conn.executemany("""INSERT INTO documents
            (title, content, category, doc_no, date, tags, pdf_url, source_url, source,
             pdf_blob, pdf_filename, content_hash, content_len, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
        conn.commit()
        bump_version()
    return len(rows)


def db_delete_document(doc_id):
    conn = _db_conn()
    conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
    conn.commit()
    bump_version()


@st.cache_data(ttl=600, show_spinner=False)
def cached_stats(version):
    conn = _db_conn()
    total = conn.execute("SELECT COUNT(*) c FROM documents").fetchone()["c"]
    rows = conn.execute("SELECT category, COUNT(*) c FROM documents GROUP BY category").fetchall()
    chars = conn.execute("SELECT COALESCE(SUM(content_len),0) c FROM documents").fetchone()["c"]
    with_pdf = conn.execute("SELECT COUNT(*) c FROM documents WHERE pdf_blob IS NOT NULL OR pdf_url != ''").fetchone()["c"]
    return {
        "total": total,
        "by_category": {r["category"]: r["c"] for r in rows},
        "chars": chars,
        "with_pdf": with_pdf,
    }


@st.cache_data(ttl=600, show_spinner=False)
def cached_document(doc_id, version):
    row = _db_conn().execute(
        """SELECT id, title, content, category, doc_no, date, tags, pdf_url, source_url,
                  source, pdf_filename, content_hash, content_len, created_at, updated_at,
                  CASE WHEN pdf_blob IS NOT NULL AND length(pdf_blob) > 0 THEN 1 ELSE 0 END AS has_pdf_blob
           FROM documents WHERE id=?""", (doc_id,)
    ).fetchone()
    return dict(row) if row else None


@st.cache_data(ttl=600, show_spinner=False)
def cached_pdf_blob(doc_id, version):
    row = _db_conn().execute(
        "SELECT pdf_blob, pdf_filename, title FROM documents WHERE id=?", (doc_id,)
    ).fetchone()
    if row and row["pdf_blob"]:
        fname = row["pdf_filename"] or f"doc_{doc_id}.pdf"
        if not fname.lower().endswith(".pdf"):
            fname += ".pdf"
        return bytes(row["pdf_blob"]), fname
    return None, None


@st.cache_data(ttl=600, show_spinner=False)
def cached_catalog(version, limit=600):
    rows = _db_conn().execute(
        "SELECT id, title, category, date FROM documents ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


# ═══════════════════════════════════════════════
# RETRIEVAL (Supports single-char search!)
# ═══════════════════════════════════════════════
STOPWORDS = {
    "මොකද", "මොනවද", "කොහොමද", "කීයද", "කවුද", "කොහෙද", "කවදද", "ගැන",
    "සඳහා", "සහ", "හෝ", "නම්", "යන", "මේ", "ඒ", "මම", "ඔයා", "විස්තර", "කියන්න",
    "දෙන්න", "පෙන්වන්න", "බලන්න", "සියලු", "හැම", "the", "is", "are", "was",
    "were", "a", "an", "of", "to", "in", "on", "at", "for", "and", "or", "what",
    "how", "when", "where", "who", "about", "tell", "me", "give", "show", "list",
    "all", "please",
}


def tokenize(text):
    words = re.findall(r"[\u0D80-\u0DFF\u200D]+|[A-Za-z0-9]+", (text or "").lower())
    return [w for w in dict.fromkeys(words) if w not in STOPWORDS][:15]


def db_search_ids(query, limit=50):
    q = (query or "").strip()
    if not q:
        return []
    conn = _db_conn()
    # ✅ Single or very short query (1-2 chars) → LIKE search across all fields
    if len(q) <= 2:
        like = f"%{q.lower()}%"
        rows = conn.execute(
            """SELECT id,
                      CASE WHEN LOWER(title) LIKE ? THEN 0 ELSE 1 END AS rank
               FROM documents
               WHERE LOWER(title) LIKE ? OR LOWER(content) LIKE ? OR LOWER(tags) LIKE ?
                  OR LOWER(doc_no) LIKE ? OR LOWER(pdf_filename) LIKE ?
               ORDER BY rank, created_at DESC LIMIT ?""",
            (like, like, like, like, like, like, limit),
        ).fetchall()
        return [(r["id"], r["rank"]) for r in rows]

    terms = tokenize(q)
    if FTS_ENABLED and terms:
        fts_q = " OR ".join(f'"{t}"*' if len(t) > 2 else f"{t}*" for t in terms)
        try:
            rows = conn.execute(
                """SELECT rowid AS id, bm25(documents_fts, 8.0, 2.0, 5.0) AS rank
                   FROM documents_fts WHERE documents_fts MATCH ?
                   ORDER BY rank LIMIT ?""", (fts_q, limit)
            ).fetchall()
            if rows:
                return [(r["id"], r["rank"]) for r in rows]
        except sqlite3.OperationalError:
            pass

    # LIKE fallback (guaranteed to find substrings even for Sinhala combos)
    like = f"%{q.lower()}%"
    conds, params = ["(LOWER(title) LIKE ? OR LOWER(content) LIKE ? OR LOWER(tags) LIKE ? OR LOWER(doc_no) LIKE ?)"]
    params += [like, like, like, like]
    for t in terms[:8]:
        lt = f"%{t}%"
        conds.append("(LOWER(title) LIKE ? OR LOWER(content) LIKE ? OR LOWER(tags) LIKE ?)")
        params += [lt, lt, lt]
    rows = conn.execute(
        f"""SELECT id, CASE WHEN LOWER(title) LIKE ? THEN -5.0 ELSE 0.0 END AS rank
            FROM documents WHERE {' OR '.join(conds)}
            ORDER BY rank, created_at DESC LIMIT ?""",
        [like] + params + [limit],
    ).fetchall()
    return [(r["id"], r["rank"]) for r in rows]


def db_get_documents(ids):
    if not ids:
        return []
    ph = ",".join("?" * len(ids))
    rows = _db_conn().execute(
        f"""SELECT id, title, content, category, doc_no, date, tags, pdf_url, source_url,
                   source, pdf_filename, content_len, created_at,
                   CASE WHEN pdf_blob IS NOT NULL AND length(pdf_blob) > 0 THEN 1 ELSE 0 END AS has_pdf_blob
            FROM documents WHERE id IN ({ph})""", list(ids)
    ).fetchall()
    by_id = {r["id"]: dict(r) for r in rows}
    return [by_id[i] for i in ids if i in by_id]


def _recency_score(created_at):
    try:
        dt = datetime.fromisoformat(created_at)
        days = max(0, (datetime.now() - dt).days)
        return max(0.0, 1.0 - days / 365.0)
    except Exception:
        return 0.0


def db_recent_documents(k=8, category=None):
    conn = _db_conn()
    cols = """id, title, content, category, doc_no, date, tags, pdf_url, source_url,
              source, pdf_filename, content_len, created_at,
              CASE WHEN pdf_blob IS NOT NULL AND length(pdf_blob) > 0 THEN 1 ELSE 0 END AS has_pdf_blob"""
    if category:
        rows = conn.execute(
            f"SELECT {cols} FROM documents WHERE category=? ORDER BY created_at DESC LIMIT ?",
            (category, k),
        ).fetchall()
    else:
        rows = conn.execute(
            f"SELECT {cols} FROM documents ORDER BY created_at DESC LIMIT ?", (k,)
        ).fetchall()
    return [dict(r) for r in rows]


def search_documents(query, k=8, category=None):
    results = db_search_ids(query, limit=max(k * 5, 40))
    if not results:
        return db_recent_documents(k, category)
    ids = [i for i, _ in results]
    docs = db_get_documents(ids)
    if category:
        docs = [d for d in docs if d.get("category") == category]
    scores = {i: (-rank if rank else 0.0) for i, rank in results}
    docs.sort(
        key=lambda d: scores.get(d["id"], 0) + 2.0 * _recency_score(d.get("created_at")),
        reverse=True,
    )
    return docs[:k]


def db_count_documents(category=None, search=None):
    conn = _db_conn()
    if search:
        ids = [i for i, _ in db_search_ids(search, limit=500)]
        if not ids:
            return 0
        ph = ",".join("?" * len(ids))
        if category:
            return conn.execute(
                f"SELECT COUNT(*) c FROM documents WHERE id IN ({ph}) AND category=?",
                ids + [category],
            ).fetchone()["c"]
        return conn.execute(
            f"SELECT COUNT(*) c FROM documents WHERE id IN ({ph})", ids
        ).fetchone()["c"]
    if category:
        return conn.execute(
            "SELECT COUNT(*) c FROM documents WHERE category=?", (category,)
        ).fetchone()["c"]
    return conn.execute("SELECT COUNT(*) c FROM documents").fetchone()["c"]


def db_list_documents(category=None, search=None, limit=30, offset=0):
    conn = _db_conn()
    cols = """id, title, category, doc_no, date, tags, source, source_url, pdf_url,
              pdf_filename, created_at, content_len,
              CASE WHEN pdf_blob IS NOT NULL AND length(pdf_blob) > 0 THEN 1 ELSE 0 END AS has_pdf_blob"""
    if search:
        ids = [i for i, _ in db_search_ids(search, limit=500)]
        if not ids:
            return []
        ph = ",".join("?" * len(ids))
        q = f"SELECT {cols} FROM documents WHERE id IN ({ph})"
        params = list(ids)
        if category:
            q += " AND category=?"
            params.append(category)
        q += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params += [limit, offset]
        return [dict(r) for r in conn.execute(q, params).fetchall()]
    q = f"SELECT {cols} FROM documents"
    params = []
    if category:
        q += " WHERE category=?"
        params.append(category)
    q += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    return [dict(r) for r in conn.execute(q, params).fetchall()]


def build_context(query, docs):
    catalog = cached_catalog(db_version(), 300)
    cat_lines, used = [], 0
    for r in catalog:
        line = f"- (ID {r['id']}) {str(r['title'])[:90]}"
        if used + len(line) > 6000:
            break
        cat_lines.append(line)
        used += len(line)
    parts = []
    if cat_lines:
        parts.append("### පුස්තකාලයේ ඇති ලේඛන (මාතෘකා පමණි)\n" + "\n".join(cat_lines))
    if docs:
        budget = max(12000, 52000 - used)
        per = max(1800, min(9000, budget // max(1, len(docs))))
        doc_parts = []
        for i, d in enumerate(docs, 1):
            meta_items = []
            if d.get("doc_no"):
                meta_items.append(f"අංකය: {d['doc_no']}")
            if d.get("date"):
                meta_items.append(f"දිනය: {d['date']}")
            meta_items.append(CATEGORIES.get(d.get("category"), d.get("category") or ""))
            if d.get("has_pdf_blob"):
                meta_items.append("PDF ගොනුව අමුණා ඇත")
            content = (d.get("content") or "").strip()
            doc_parts.append(f"[{i}] {d['title']}\n({' · '.join(meta_items)})\n{content[:per]}")
        parts.append("### අදාළ ලේඛන (සම්පූර්ණ පෙළෙන්)\n\n" + "\n\n".join(doc_parts))
    return "\n\n".join(parts) if parts else "(දැනුම් ගබඩාව හිස්)"


# ═══════════════════════════════════════════════
# LOCAL FALLBACK ANSWER ENGINE
# ═══════════════════════════════════════════════
def extract_relevant_snippets(text, terms, max_len=900):
    if not text:
        return ""
    parts = re.split(r"(?<=[.!?।\n])\s+", text)
    scored = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        low = p.lower()
        sc = sum(low.count(t) * (4 if i < 8 else 1) for i, t in enumerate(terms))
        if sc > 0:
            scored.append((sc, p))
    if not scored:
        return text[:max_len].strip()
    scored.sort(key=lambda x: -x[0])
    out, total = [], 0
    for _, p in scored:
        if total + len(p) > max_len and out:
            break
        out.append(p)
        total += len(p)
    return " ".join(out).strip()


def local_answer(query, docs):
    terms = tokenize(query)
    stats = cached_stats(db_version())
    lines = ["⚡ **Local Search Mode** (Gemini නොමැත / සම්බන්ධ විය නොහැක) — දැනුම් ගබඩාවෙන් සෘජුව සොයාගත් තොරතුරු:\n"]

    if not docs:
        lines.append("### 📭 ගැලපෙන ලේඛන හමු නොවීය")
        lines.append(
            f"දැනට දැනුම් ගබඩාවේ ලේඛන **{stats['total']}**ක් ඇත. "
            "ඇඩ්මින් පැනලයෙන් ලේඛන/PDF/Google Sheets එකතු කරන්න."
        )
        return "\n\n".join(lines)

    lines.append(f"🔎 අදාළ ලේඛන **{len(docs)}**ක් හමුවිය. ප්‍රධාන කරුණු පහතින්:\n")
    for i, d in enumerate(docs[:6], 1):
        cat = CATEGORIES.get(d.get("category"), d.get("category") or "")
        meta = [cat]
        if d.get("doc_no"):
            meta.append(f"අංකය: {d['doc_no']}")
        if d.get("date"):
            meta.append(f"දිනය: {d['date']}")
        if d.get("has_pdf_blob"):
            meta.append("📕 PDF එකතු කර ඇත")
        lines.append(f"### [{i}] {d['title']}")
        lines.append(f"*{' · '.join(meta)}*")
        snippet = extract_relevant_snippets(d.get("content") or "", terms, max_len=750)
        if snippet:
            lines.append(f"> {snippet}")
        if d.get("source_url"):
            lines.append(f"🔗 මූලාශ්‍රය: {d['source_url']}")
        lines.append("")

    lines.append("---")
    lines.append(
        "💡 *සම්පූර්ණ පිළිතුරු සහ විශ්ලේෂණ සඳහා Gemini API key එක Streamlit Secrets හි `gemini_api_key` ලෙස සකසන්න.*"
    )
    return "\n\n".join(lines)


def local_answer_stream(query, docs):
    text = local_answer(query, docs)
    for chunk in text.split(" "):
        yield chunk + " "


# ═══════════════════════════════════════════════
# GEMINI
# ═══════════════════════════════════════════════
FALLBACK_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-flash-latest",
    "gemini-2.0-flash",
]


@st.cache_data(ttl=600, show_spinner=False)
def cached_models(api_key):
    if not api_key:
        return FALLBACK_MODELS
    try:
        r = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            headers={"x-goog-api-key": api_key},
            timeout=20,
        )
        if r.status_code != 200:
            return FALLBACK_MODELS
        names = []
        for m in r.json().get("models", []):
            if "generateContent" not in (m.get("supportedGenerationMethods") or []):
                continue
            name = m.get("name", "").replace("models/", "")
            low = name.lower()
            if any(x in low for x in ["embedding", "aqa", "imagen", "veo", "learnlm", "tts", "image"]):
                continue
            names.append(name)

        def _sort(n):
            low = n.lower()
            if low == "gemini-2.5-flash":
                return (0, 0.0, n)
            if low == "gemini-2.5-flash-lite":
                return (1, 0.0, n)
            if "flash" in low:
                nums = re.findall(r"\d+(?:\.\d+)?", low)
                v = float(nums[0]) if nums else 0.0
                return (2, -v, n)
            if low == "gemini-flash-latest":
                return (3, 0.0, n)
            return (4, 0.0, n)

        names = sorted(set(names), key=_sort)
        return names or FALLBACK_MODELS
    except Exception:
        return FALLBACK_MODELS


def _sse_events(resp):
    for raw in resp.iter_lines(decode_unicode=False):
        if not raw:
            continue
        try:
            line = raw.decode("utf-8", errors="replace").strip()
        except Exception:
            continue
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            data = json.loads(payload)
        except Exception:
            continue
        cand = data.get("candidates", [{}])[0]
        for p in (cand.get("content", {}).get("parts") or []):
            if p.get("text"):
                yield "text", p["text"]
        if cand.get("groundingMetadata"):
            yield "meta", cand["groundingMetadata"]


def stream_gemini(body, api_key):
    last_err = ""
    for model in cached_models(api_key):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
        try:
            with requests.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=body,
                stream=True,
                timeout=300,
            ) as resp:
                resp.encoding = "utf-8"
                if resp.status_code != 200:
                    last_err = f"{model}: HTTP {resp.status_code} — {resp.text[:160]}"
                    continue
                got = False
                for kind, payload in _sse_events(resp):
                    if kind == "text":
                        got = True
                    yield kind, payload
                if got:
                    return
        except Exception as e:
            last_err = f"{model}: {e}"
    raise RuntimeError(last_err or "Gemini වෙත සම්බන්ධ විය නොහැක")


class GroundingAccumulator:
    def __init__(self):
        self.sources = []
        self._seen = set()

    def add(self, uri, title=""):
        if uri and uri not in self._seen:
            self._seen.add(uri)
            self.sources.append({"uri": uri, "title": title or uri})


def stream_answer(query, docs, api_key, use_web, acc):
    context = build_context(query, docs)
    today = datetime.now().strftime("%Y-%m-%d")
    user_text = (
        f"අද දිනය: {today}\n\n"
        f"### දැනුම් ගබඩාව\n{context}\n\n"
        f"### ප්‍රශ්නය\n{query}"
    )
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_text}]}],
        "generationConfig": {"temperature": 0.25, "topP": 0.9, "maxOutputTokens": 8192},
    }
    if use_web:
        body["tools"] = [{"google_search": {}}]

    yielded = False
    try:
        for kind, payload in stream_gemini(body, api_key):
            if kind == "text":
                yielded = True
                yield payload
            elif kind == "meta":
                for ch in payload.get("groundingChunks", []):
                    w = ch.get("web", {})
                    acc.add(w.get("uri"), w.get("title", ""))
    except Exception as e:
        if yielded:
            return
        yield f"⚠️ *Gemini සම්බන්ධතා දෝෂය ({e}) — Local Search වෙත මාරු විය.*\n\n"
        yield local_answer(query, docs)
        return

    if not yielded:
        yield local_answer(query, docs)


def gemini_analyze_text(title, content, mode="summary", extra_question=""):
    """Gemini විශ්ලේෂණය සඳහා helper."""
    if not GEMINI_API_KEY:
        # Local fallback analysis
        text = content or ""
        paras = [p.strip() for p in text.split("\n") if p.strip()]
        return (
            f"⚡ **Local Analysis (Gemini නොමැත)**\n\n"
            f"**මාතෘකාව:** {title}\n"
            f"**අකුරු ගණන:** {len(text):,}\n"
            f"**පේළි/ඡේද:** {len(paras)}\n\n"
            f"**ආරම්භක කොටස:**\n> {text[:1200].strip()}"
        )
    prompts = {
        "summary": f"පහත ලේඛනය සිංහලෙන් කෙටියෙන් සාරාංශ කරන්න. වැදගත් කරුණු බුලට් ලෙස දෙන්න.\n\nමාතෘකාව: {title}\n\n{content[:14000]}",
        "keypoints": f"පහත ලේඛනයේ ප්‍රධාන කරුණු සහ නිගමන සිංහලෙන් බුලට් ලෙස ලබා දෙන්න.\n\nමාතෘකාව: {title}\n\n{content[:14000]}",
        "questions": f"පහත ලේඛනයෙන් බහුවරණ ප්‍රශ්න 5ක් සාදන්න. එක් එක් ප්‍රශ්නයට විකල්ප 4ක් සහ නිවැරදි පිළිතුර දෙන්න.\n\nමාතෘකාව: {title}\n\n{content[:14000]}",
        "custom": f"පහත ලේඛනය පදනම් කරගෙන මෙම ප්‍රශ්නයට සිංහලෙන් පිළිතුරු දෙන්න: {extra_question}\n\nමාතෘකාව: {title}\n\n{content[:14000]}",
    }
    prompt = prompts.get(mode, prompts["summary"])
    body = {
        "systemInstruction": {"parts": [{"text": "ඔබ පිරිවෙන් අධ්‍යාපන ලේඛන විශ්ලේෂණය කරන විශේෂඥයෙකි. සිංහලෙන් පැහැදිලිව පිළිතුරු දෙන්න."}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 4096},
    }
    try:
        out = []
        for kind, payload in stream_gemini(body, GEMINI_API_KEY):
            if kind == "text":
                out.append(payload)
        return "".join(out).strip() or "⚠️ පිළිතුරක් ලැබුණේ නැත."
    except Exception as e:
        return f"⚠️ Gemini විශ්ලේෂණ දෝෂය: {e}\n\n**Local fallback:**\n{content[:1000]}"


def gemini_ping(api_key):
    body = {
        "contents": [{"role": "user", "parts": [{"text": "Reply with OK"}]}],
        "generationConfig": {"maxOutputTokens": 8},
    }
    err = ""
    for model in cached_models(api_key)[:4]:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=body,
                timeout=60,
            )
            if r.status_code == 200:
                return True, model, None
            err = f"{model}: HTTP {r.status_code} — {r.text[:160]}"
        except Exception as e:
            err = f"{model}: {e}"
    return False, None, err


# ═══════════════════════════════════════════════
# VOICE
# ═══════════════════════════════════════════════
def clean_for_tts(text):
    t = re.sub(r"```.*?```", " ", text or "", flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.split(r"📚\s*මූලාශ්‍ර", t)[0]
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"\[[0-9]+\]", " ", t)
    t = re.sub(r"[#*_>`~|]", " ", t)
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", " ", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


@st.cache_data(ttl=3600, max_entries=40, show_spinner=False)
def tts_audio(text):
    if not HAS_TTS:
        return b""
    clean = clean_for_tts(text)[:3500]
    if not clean:
        return b""
    try:
        buf = io.BytesIO()
        gTTS(text=clean, lang="si", slow=False).write_to_fp(buf)
        return buf.getvalue()
    except Exception:
        return b""


def transcribe_gemini(audio_bytes, api_key):
    b64 = base64.b64encode(audio_bytes).decode("ascii")
    body = {
        "contents": [{"role": "user", "parts": [
            {"text": "Transcribe the following audio exactly. Return only the transcript text, no extra words."},
            {"inlineData": {"mimeType": "audio/wav", "data": b64}},
        ]}],
        "generationConfig": {"temperature": 0.0},
    }
    for model in cached_models(api_key)[:4]:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=body,
                timeout=120,
            )
            if r.status_code == 200:
                parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts).strip()
                if text:
                    return text, None
        except Exception:
            continue
    return None, "Gemini transcription fail"


def transcribe_sr(audio_bytes):
    if not HAS_SR:
        return None, "SpeechRecognition install කර නැත"
    try:
        r = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            data = r.record(source)
        return r.recognize_google(data, language="si-LK"), None
    except Exception as e:
        return None, str(e)


def transcribe_audio(audio_bytes, api_key):
    if api_key:
        txt, err = transcribe_gemini(audio_bytes, api_key)
        if txt:
            return txt, None
    return transcribe_sr(audio_bytes)


# ═══════════════════════════════════════════════
# GOOGLE SHEETS
# ═══════════════════════════════════════════════
def extract_sheet_id(text):
    t = (text or "").strip()
    m = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", t)
    if m:
        return m.group(1)
    m2 = re.search(r"[?&]id=([A-Za-z0-9_-]+)", t)
    if m2:
        return m2.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{20,}", t):
        return t
    return None


def fetch_public_sheet(sheet_id):
    try:
        url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
        r = requests.get(url, headers=UA, timeout=120, allow_redirects=True)
        if r.status_code == 200 and r.content[:2] == b"PK":
            try:
                sheets = pd.read_excel(io.BytesIO(r.content), sheet_name=None, engine="openpyxl")
                sheets = {k: v for k, v in sheets.items() if not v.empty}
                if sheets:
                    return sheets, None
            except Exception as e:
                err_xlsx = str(e)
        else:
            err_xlsx = f"HTTP {r.status_code}"
    except Exception as e:
        err_xlsx = str(e)

    # Fallback: gviz CSV
    try:
        csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv"
        r2 = requests.get(csv_url, headers=UA, timeout=60)
        if r2.status_code == 200 and "html" not in (r2.headers.get("Content-Type") or "").lower():
            r2.encoding = "utf-8"
            df = pd.read_csv(io.StringIO(r2.text))
            if not df.empty:
                return {"Sheet1": df}, None
    except Exception:
        pass

    return None, (
        f"Sheet එක public නෑ හෝ කියවිය නොහැක ({err_xlsx}). "
        "Google Sheet → Share → Anyone with the link → Viewer ලෙස share කරන්න."
    )


def fetch_private_sheet(sheet_id):
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except Exception:
        return None, "google-api-python-client / google-auth install කරන්න"
    sa = _service_account_info()
    if not sa:
        return None, "Secrets හි `google_service_account` නෑ"
    try:
        creds = service_account.Credentials.from_service_account_info(
            sa, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"]
        )
        service = build("sheets", "v4", credentials=creds)
        meta = service.spreadsheets().get(spreadsheetId=sheet_id).execute()
        sheets = meta.get("sheets", [])
        if not sheets:
            return None, "Tabs නෑ"
        result = {}
        for sh in sheets:
            title = sh["properties"]["title"]
            try:
                vals = service.spreadsheets().values().get(
                    spreadsheetId=sheet_id, range=title
                ).execute().get("values", [])
                if not vals or len(vals) < 2:
                    continue
                headers = vals[0]
                rows = []
                for row in vals[1:]:
                    row = list(row) + [""] * (len(headers) - len(row))
                    rows.append(row[:len(headers)])
                df = pd.DataFrame(rows, columns=headers)
                if not df.empty:
                    result[title] = df
            except Exception:
                continue
        if not result:
            return None, "දත්ත නෑ"
        return result, None
    except Exception as e:
        return None, str(e)


def fetch_csv_url(url):
    try:
        r = requests.get(url, headers=UA, timeout=60)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}"
        r.encoding = "utf-8"
        df = pd.read_csv(io.StringIO(r.text))
        if df.empty:
            return None, "දත්ත නෑ"
        return {"CSV": df}, None
    except Exception as e:
        return None, str(e)


def fetch_sheets(sheet_id, mode):
    if mode == "private":
        return fetch_private_sheet(sheet_id)
    return fetch_public_sheet(sheet_id)


COL_ALIASES = {
    "title":    ["title", "මාතෘකාව", "name", "නම", "subject", "විෂය", "heading"],
    "content":  ["content", "අන්තර්ගතය", "description", "විස්තර", "details", "text", "body", "විස්තරය"],
    "category": ["category", "ප්‍රවර්ගය", "type", "වර්ගය"],
    "doc_no":   ["docno", "අංකය", "number", "ref", "reference", "refno", "යොමුව"],
    "date":     ["date", "දිනය", "published", "publisheddate"],
    "tags":     ["tags", "ටැග්", "keywords", "tag"],
    "pdf_url":  ["pdfurl", "pdf", "link", "සබැඳිය", "file"],
    "source_url": ["sourceurl", "source_url", "url", "සබැඳිය"],
}


def _norm(s):
    return re.sub(r"[\s_\-]+", "", str(s or "").lower())


def _find_col(df, aliases):
    for a in aliases:
        an = _norm(a)
        for c in df.columns:
            if _norm(c) == an:
                return c
    return None


def match_category(raw):
    s = str(raw or "").strip().lower()
    if not s:
        return "other"
    mapping = {
        "circular": "circular", "චක්‍රලේඛ": "circular",
        "syllabus": "syllabus", "විෂය": "syllabus",
        "teacher": "teacher", "ගුරු": "teacher",
        "notice": "notice", "නිවේදන": "notice",
        "exam": "exam", "විභාග": "exam",
    }
    for k, v in mapping.items():
        if k in s:
            return v
    return "other"


def df_to_docs(df, source="google_sheet", default_category=""):
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    c_title = _find_col(df, COL_ALIASES["title"])
    c_content = _find_col(df, COL_ALIASES["content"])
    c_cat = _find_col(df, COL_ALIASES["category"])
    c_no = _find_col(df, COL_ALIASES["doc_no"])
    c_date = _find_col(df, COL_ALIASES["date"])
    c_tags = _find_col(df, COL_ALIASES["tags"])
    c_pdf = _find_col(df, COL_ALIASES["pdf_url"])
    c_src = _find_col(df, COL_ALIASES["source_url"])
    if not c_title:
        if len(df.columns) == 0:
            return []
        c_title = df.columns[0]
    docs = []
    for _, row in df.iterrows():
        try:
            tr = row.get(c_title)
            if pd.isna(tr):
                continue
            title = str(tr).strip()
            if not title or title.lower() == "nan":
                continue
            content = ""
            if c_content and pd.notna(row.get(c_content)):
                content = str(row[c_content]).strip()
            if not content or content.lower() == "nan":
                parts = []
                for c in df.columns:
                    v = row.get(c)
                    if pd.notna(v) and str(v).strip():
                        parts.append(f"{c}: {v}")
                content = " | ".join(parts)
            if not content.strip():
                content = title
            cat = match_category(row.get(c_cat)) if c_cat else "other"
            if cat == "other" and default_category:
                cat = default_category
            date_val = str(row[c_date]).strip()[:10] if c_date and pd.notna(row.get(c_date)) else ""
            tags = ""
            if c_tags and pd.notna(row.get(c_tags)):
                tags = re.sub(r"[,;|]+", ", ", str(row[c_tags]).strip())
            docs.append({
                "title": title, "content": content, "category": cat,
                "doc_no": str(row[c_no]).strip() if c_no and pd.notna(row.get(c_no)) else "",
                "date": date_val, "tags": tags,
                "pdf_url": str(row[c_pdf]).strip() if c_pdf and pd.notna(row.get(c_pdf)) else "",
                "source_url": str(row[c_src]).strip() if c_src and pd.notna(row.get(c_src)) else "",
                "source": source,
            })
        except Exception:
            continue
    return docs


def db_add_sheet_source(sheet_id, label, mode, default_category, auto_sync=True):
    conn = _db_conn()
    conn.execute("""INSERT OR REPLACE INTO sheet_sources
        (sheet_id, label, mode, default_category, auto_sync, created_at)
        VALUES (?,?,?,?,?,?)""", (
        sheet_id, label, mode, default_category, 1 if auto_sync else 0,
        datetime.now().isoformat(),
    ))
    conn.commit()
    _mark_dirty()


def db_list_sheet_sources():
    return [dict(r) for r in _db_conn().execute("SELECT * FROM sheet_sources ORDER BY id DESC").fetchall()]


def db_delete_sheet_source(sid):
    conn = _db_conn()
    conn.execute("DELETE FROM sheet_sources WHERE id=?", (sid,))
    conn.commit()
    _mark_dirty()


def db_update_sheet_sync(sid, ts):
    conn = _db_conn()
    conn.execute("UPDATE sheet_sources SET last_sync=? WHERE id=?", (ts, sid))
    conn.commit()
    _mark_dirty()


def sync_source(row):
    sheets, err = fetch_sheets(row["sheet_id"], row["mode"])
    if err:
        return 0, err
    total = 0
    for _, df in sheets.items():
        docs = df_to_docs(df, "google_sheet", row.get("default_category") or "")
        if docs:
            total += db_bulk_insert(docs)
    db_update_sheet_sync(row["id"], datetime.now().isoformat())
    return total, None


def sync_all_sources(force=False, stale_hours=6):
    total = 0
    errors = []
    for row in db_list_sheet_sources():
        if not force and stale_hours is not None and row.get("last_sync"):
            try:
                age = (datetime.now() - datetime.fromisoformat(row["last_sync"])).total_seconds()
                if age < stale_hours * 3600:
                    continue
            except Exception:
                pass
        added, err = sync_source(row)
        if err:
            errors.append(f"{row.get('label') or row.get('sheet_id')}: {err}")
        else:
            total += added
    return total, errors


# ═══════════════════════════════════════════════
# EXPORT DATA
# ═══════════════════════════════════════════════
def export_documents_csv(category=None, search=None):
    docs = db_list_documents(category=category, search=search, limit=5000, offset=0)
    if not docs:
        return None
    df = pd.DataFrame(docs)
    return df.to_csv(index=False).encode("utf-8-sig")


def export_documents_json():
    conn = _db_conn()
    rows = conn.execute(
        """SELECT id, title, content, category, doc_no, date, tags, pdf_url, source_url,
                  source, pdf_filename, created_at, updated_at FROM documents ORDER BY id"""
    ).fetchall()
    data = [dict(r) for r in rows]
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


# ═══════════════════════════════════════════════
# GITHUB BACKUP
# ═══════════════════════════════════════════════
def github_enabled():
    return bool(GH_TOKEN and GH_REPO)


def github_download():
    try:
        api = f"https://api.github.com/repos/{GH_REPO}/contents/{GH_PATH}"
        r = requests.get(
            api,
            headers={"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github.raw"},
            params={"ref": GH_BRANCH},
            timeout=60,
        )
        if r.status_code == 200 and r.content.startswith(b"SQLite format 3"):
            return r.content
    except Exception:
        pass
    return None


def github_put_db(message="auto backup"):
    if not github_enabled():
        return False, "GitHub secrets නෑ"
    try:
        conn = _db_conn()
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception:
            pass
        with open(DB_PATH, "rb") as f:
            data = f.read()
    except Exception as e:
        return False, str(e)
    api = f"https://api.github.com/repos/{GH_REPO}/contents/{GH_PATH}"
    headers = {
        "Authorization": f"Bearer {GH_TOKEN}",
        "Accept": "application/vnd.github+json",
    }
    sha = None
    try:
        r = requests.get(api, headers=headers, params={"ref": GH_BRANCH}, timeout=30)
        if r.status_code == 200:
            sha = r.json().get("sha")
    except Exception:
        pass
    payload = {
        "message": f"☁️ {message}",
        "content": base64.b64encode(data).decode("ascii"),
        "branch": GH_BRANCH,
    }
    if sha:
        payload["sha"] = sha
    try:
        r = requests.put(api, headers=headers, json=payload, timeout=120)
        if r.status_code in (200, 201):
            return True, None
        return False, f"HTTP {r.status_code}: {r.text[:200]}"
    except Exception as e:
        return False, str(e)


def restore_db_bytes(data):
    try:
        conn = _db_conn()
        conn.close()
    except Exception:
        pass
    _db_conn.clear()
    for suffix in ("", "-wal", "-shm"):
        p = DB_PATH + suffix
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass
    with open(DB_PATH, "wb") as f:
        f.write(data)
    _db_conn.clear()
    try:
        st.cache_data.clear()
    except Exception:
        pass
    init_db()


# ═══════════════════════════════════════════════
# PDF / WEB
# ═══════════════════════════════════════════════
def extract_pdf_text(file):
    data = file.getvalue()
    pages = 0
    text = ""
    err = None
    if HAS_FITZ:
        try:
            doc = fitz.open(stream=data, filetype="pdf")
            pages = doc.page_count
            chunks = []
            for i, page in enumerate(doc, 1):
                try:
                    t = page.get_text("text") or ""
                except Exception:
                    t = ""
                chunks.append(f"--- පිටුව {i} ---\n{t}")
            doc.close()
            text = "\n\n".join(chunks)
        except Exception as e:
            err = f"PyMuPDF: {e}"
    if len(text.strip()) < 80 and HAS_PDFPLUMBER:
        try:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                pages = len(pdf.pages)
                chunks = []
                for i, page in enumerate(pdf.pages, 1):
                    try:
                        t = page.extract_text() or ""
                    except Exception:
                        t = ""
                    if not t.strip():
                        try:
                            tables = page.extract_tables() or []
                            for tb in tables:
                                t += "\n" + "\n".join(" | ".join(str(c or "") for c in row) for row in tb)
                        except Exception:
                            pass
                    chunks.append(f"--- පිටුව {i} ---\n{t}")
                text = "\n\n".join(chunks)
        except Exception as e:
            err = (err + " · " if err else "") + f"pdfplumber: {e}"
    if len(text.strip()) < 80 and HAS_OCR and HAS_FITZ:
        try:
            doc = fitz.open(stream=data, filetype="pdf")
            chunks = []
            for i, page in enumerate(doc, 1):
                pix = page.get_pixmap(dpi=180)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                try:
                    t = pytesseract.image_to_string(img, lang="sin+eng")
                except Exception:
                    t = pytesseract.image_to_string(img, lang="eng")
                chunks.append(f"--- පිටුව {i} (OCR) ---\n{t}")
            doc.close()
            text = "\n\n".join(chunks)
        except Exception as e:
            err = (err + " · " if err else "") + f"OCR: {e}"
    if len(text.strip()) < 40:
        return f"[PDF ගොනුව: {file.name} — පෙළ උපුටා ගැනීමට OCR අවශ්‍ය විය]", pages, err
    return text.strip(), pages, err


def scrape_url(url):
    try:
        r = requests.get(url, headers=UA, timeout=30)
        r.encoding = r.apparent_encoding or "utf-8"
        if r.status_code != 200:
            return None, None, f"HTTP {r.status_code}"
        if HAS_BS4:
            soup = BeautifulSoup(r.text, "html.parser")
            title = soup.title.string.strip() if soup.title and soup.title.string else url
            for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
                tag.decompose()
            text = soup.get_text(separator="\n", strip=True)
        else:
            title = url
            text = r.text
        text = re.sub(r"\n{3,}", "\n\n", text)[:80000]
        return title, text, None
    except Exception as e:
        return None, None, str(e)


# ═══════════════════════════════════════════════
# UI HELPERS (PDF Preview + Download + Analysis)
# ═══════════════════════════════════════════════
def cat_label(cid):
    return CATEGORIES.get(cid, cid or "other")


def render_pdf_preview(pdf_bytes, height=520):
    b64 = base64.b64encode(pdf_bytes).decode("ascii")
    html = f"""
    <iframe src="data:application/pdf;base64,{b64}"
            style="width:100%;height:{height}px;border:1px solid #EFE3C9;border-radius:8px;"
            title="PDF Preview"></iframe>
    """
    components.html(html, height=height + 10, scrolling=False)


def _doc_dialog_body(doc_id):
    version = db_version()
    doc = cached_document(doc_id, version)
    if not doc:
        st.error("ලේඛනය හමු නොවීය")
        return
    st.markdown(f"## {doc['title']}")
    meta = []
    if doc.get("doc_no"):
        meta.append(f"අංකය: {doc['doc_no']}")
    if doc.get("date"):
        meta.append(f"දිනය: {doc['date']}")
    meta.append(cat_label(doc.get("category")))
    meta.append(doc.get("source") or "")
    st.caption(" · ".join(meta))
    st.markdown("---")

    # PDF section: preview + download
    if doc.get("has_pdf_blob"):
        blob, fname = cached_pdf_blob(doc_id, version)
        if blob:
            st.download_button(
                f"⬇️ මුල් PDF ගොනුව බාගන්න ({fname}) — {len(blob):,} bytes",
                data=blob,
                file_name=fname,
                mime="application/pdf",
                key=f"dl_blob_{doc_id}",
                type="primary",
                use_container_width=True,
            )
            if len(blob) <= MAX_PDF_PREVIEW_BYTES:
                with st.expander("👁️ PDF ගොනුව ඇප් එක තුළ කියවන්න", expanded=False):
                    render_pdf_preview(blob, height=520)
            else:
                st.info(f"PDF එක {len(blob)/1024/1024:.1f}MB — කෙලින්ම බාගන්න.")
    elif doc.get("pdf_url"):
        st.link_button("📕 බාහිර PDF සබැඳිය open කරන්න", doc["pdf_url"])

    # Content
    content = doc.get("content") or ""
    st.markdown(content[:20000] + ("\n\n… (තව ඇත)" if len(content) > 20000 else ""))
    st.markdown("---")

    # Download buttons
    c1, c2, c3 = st.columns(3)
    md = f"# {doc['title']}\n\n{doc.get('date','')}\n\n{content}"
    c1.download_button(
        "⬇️ .md බාගන්න",
        data=md.encode("utf-8"),
        file_name=f"doc_{doc['id']}.md",
        mime="text/markdown",
        key=f"dl_doc_{doc['id']}",
    )
    c2.download_button(
        "⬇️ .txt බාගන්න",
        data=content.encode("utf-8"),
        file_name=f"doc_{doc['id']}.txt",
        mime="text/plain",
        key=f"dl_txt_{doc['id']}",
    )
    if doc.get("source_url"):
        c3.link_button("🔗 මූලාශ්‍රය", doc["source_url"])

    # ✅ Gemini Analysis section inside modal
    st.markdown("### 🤖 Gemini විශ්ලේෂණය")
    mode = st.selectbox(
        "විශ්ලේෂණ වර්ගය",
        ["summary", "keypoints", "questions", "custom"],
        format_func=lambda m: {
            "summary": "📝 සාරාංශය",
            "keypoints": "🔑 ප්‍රධාන කරුණු",
            "questions": "❓ විභාග ප්‍රශ්න 5ක්",
            "custom": "💬 මගේ ප්‍රශ්නය",
        }[m],
        key=f"an_mode_{doc_id}",
    )
    extra_q = ""
    if mode == "custom":
        extra_q = st.text_input("ඔයාගේ ප්‍රශ්නය", key=f"an_q_{doc_id}")
    if st.button("▶️ විශ්ලේෂණය කරන්න", key=f"an_run_{doc_id}", type="primary"):
        if mode == "custom" and not extra_q.strip():
            st.warning("ප්‍රශ්නයක් ලියන්න")
        else:
            with st.spinner("Gemini විශ්ලේෂණය කරමින්..."):
                result = gemini_analyze_text(doc["title"], content, mode, extra_q)
            st.markdown(result)

    if st.button("💬 මේ ගැන Chat එකේ අහන්න", key=f"ask_doc_{doc_id}"):
        st.session_state["pending_prompt"] = f"“{doc['title']}” ගැන විස්තර කරන්න"
        st.session_state["_goto_page"] = "🤖 සහයෝගී AI"
        st.rerun()


if hasattr(st, "dialog"):
    @st.dialog("📄 ලේඛනය", width="large")
    def doc_dialog(doc_id):
        _doc_dialog_body(doc_id)
else:
    def doc_dialog(doc_id):
        _doc_dialog_body(doc_id)


def render_sources(docs, web_sources, prefix=""):
    if docs:
        with st.expander(f"📚 අභ්‍යන්තර මූලාශ්‍ර ({len(docs)})", expanded=True):
            for i, d in enumerate(docs, 1):
                line = f"**[{i}] {d.get('title','')}** · `{cat_label(d.get('category'))}`"
                if d.get("doc_no"):
                    line += f" · අංකය: {d['doc_no']}"
                if d.get("has_pdf_blob"):
                    line += " · 📕 මුල් PDF ඇත"
                st.markdown(line)
                c1, c2 = st.columns([1, 1])
                if c1.button("📄 බලන්න / PDF", key=f"src_{prefix}_{i}_{d.get('id')}"):
                    doc_dialog(d.get("id"))
                if d.get("has_pdf_blob"):
                    blob, fname = cached_pdf_blob(d.get("id"), db_version())
                    if blob:
                        c2.download_button(
                            f"⬇️ {fname[:18]}",
                            data=blob,
                            file_name=fname,
                            mime="application/pdf",
                            key=f"srcdl_{prefix}_{i}_{d.get('id')}",
                        )
    if web_sources:
        with st.expander(f"🌐 වෙබ් මූලාශ්‍ර ({len(web_sources)})", expanded=False):
            for s in web_sources:
                st.markdown(f"- [{s.get('title') or s.get('uri')}]({s.get('uri')})")


def safe_eval(expr):
    if len(expr) > 200:
        raise ValueError("ඉතා දිග ප්‍රකාශනයක්")
    ops = {
        ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos,
    }

    def _eval(n):
        if isinstance(n, ast.Expression):
            return _eval(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            a, b = _eval(n.left), _eval(n.right)
            if isinstance(n.op, ast.Pow) and abs(b) > 100:
                raise ValueError("ඉතා විශාල බලයක්")
            return ops[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and type(n.op) in ops:
            return ops[type(n.op)](_eval(n.operand))
        raise ValueError("අනුමත නොවන ප්‍රකාශනය")

    node = ast.parse(expr, mode="eval")
    return _eval(node)


# ═══════════════════════════════════════════════
# LIVE SEARCH COMPONENT (Single-char instant)
# ═══════════════════════════════════════════════
def render_live_search_widget():
    catalog = cached_catalog(db_version(), 800)
    # Prepare compact catalog for client-side instant filtering
    items = []
    for c in catalog:
        items.append({
            "id": c["id"],
            "t": c["title"] or "",
            "c": CATEGORIES.get(c.get("category"), c.get("category") or ""),
            "d": c.get("date") or "",
        })
    payload = json.dumps(items, ensure_ascii=False)
    html = f"""
    <div style="font-family:'Noto Sans Sinhala',sans-serif;">
      <input id="ls-input" placeholder="🔍 අකුරක් ගහන්න — අදාළ සියලු මූලාශ්‍ර ක්ෂණිකව පෙන්වයි..."
        style="width:100%;padding:10px 14px;border-radius:10px;border:1px solid #EFE3C9;
               background:#fff;font-size:14px;color:#3F0A0A;" />
      <div id="ls-info" style="margin:8px 0;font-size:12px;color:#7A1C1C;"></div>
      <div id="ls-results" style="max-height:340px;overflow-y:auto;"></div>
    </div>
    <script>
      const DATA = {payload};
      const inp = document.getElementById('ls-input');
      const res = document.getElementById('ls-results');
      const info = document.getElementById('ls-info');
      function render(q) {{
        q = (q || '').trim().toLowerCase();
        res.innerHTML = '';
        if (!q) {{ info.textContent = 'මුළු මූලාශ්‍ර ' + DATA.length + 'ක් ඇත. සෙවීමට අකුරක් ගහන්න.'; return; }}
        const hits = DATA.filter(x =>
          (x.t || '').toLowerCase().includes(q) || (x.c || '').toLowerCase().includes(q)
        ).slice(0, 80);
        info.textContent = '🔎 "' + q + '" ට ගැලපෙන මූලාශ්‍ර ' + hits.length + 'ක්';
        if (!hits.length) {{
          res.innerHTML = '<div style="padding:12px;color:#7A1C1C;font-size:13px;">ගැලපෙන මූලාශ්‍ර නැත.</div>';
          return;
        }}
        res.innerHTML = hits.map(h => `
          <div style="padding:8px 10px;border-bottom:1px solid #F8F1E2;display:flex;justify-content:space-between;gap:10px;">
            <div>
              <div style="font-weight:600;font-size:14px;color:#3F0A0A;">${{h.t}}</div>
              <div style="font-size:11px;color:#7A1C1C;">${{h.c}} ${{h.d ? '· ' + h.d : ''}}</div>
            </div>
            <a href="#/library?doc=${{h.id}}" style="font-size:12px;color:#A8861B;align-self:center;text-decoration:underline;">බලන්න →</a>
          </div>`).join('');
      }}
      inp.addEventListener('input', e => render(e.target.value));
      render('');
    </script>
    """
    components.html(html, height=430, scrolling=False)


# ═══════════════════════════════════════════════
# PAGES
# ═══════════════════════════════════════════════
def handle_prompt(prompt, use_web, deep):
    prompt = (prompt or "").strip()
    if not prompt:
        return
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant", avatar="🪷"):
        k = 14 if deep else 8
        docs = search_documents(prompt, k=k)
        acc = GroundingAccumulator()
        if not GEMINI_API_KEY:
            answer = st.write_stream(local_answer_stream(prompt, docs))
        else:
            answer = st.write_stream(stream_answer(prompt, docs, GEMINI_API_KEY, use_web, acc))
        if isinstance(answer, list):
            answer = "".join(str(x) for x in answer)
        if not answer:
            answer = local_answer(prompt, docs)
        render_sources(docs, acc.sources, prefix=f"new{len(st.session_state.messages)}")
        audio = None
        if st.session_state.get("voice_out", True) and HAS_TTS:
            with st.spinner("🔊 හඬ සාදමින්..."):
                audio = tts_audio(answer)
            if audio:
                st.audio(audio, format="audio/mp3", autoplay=True)
        st.session_state.messages.append({
            "role": "assistant",
            "content": answer,
            "docs": [
                {k2: d.get(k2) for k2 in ("id", "title", "category", "doc_no", "source_url", "has_pdf_blob")}
                for d in docs
            ],
            "web_sources": acc.sources,
            "audio": audio if audio and len(audio) < 3_000_000 else None,
        })
    if len(st.session_state.messages) > 40:
        st.session_state.messages = st.session_state.messages[-40:]


def page_chat():
    st.markdown("# 🤖 පිරිවෙන් AI සහායකයා")
    if not GEMINI_API_KEY:
        st.info("⚡ **Local Mode:** Gemini API key එක සකසා නැත. දැනුම් ගබඩාවෙන් Local Search මඟින් තොරතුරු ලබා දේ.")
    c1, c2 = st.columns(2)
    with c1:
        use_web = st.checkbox("🌐 වෙබ් සෙවුම (Google Search)", value=True, key="chat_web")
    with c2:
        deep = st.checkbox("🧠 ගැඹුරු සොයාගැනීම (ලේඛන 14ක්)", value=False, key="chat_deep")

    if "messages" not in st.session_state:
        st.session_state.messages = [dict(WELCOME)]

    for idx, msg in enumerate(st.session_state.messages):
        with st.chat_message(msg["role"], avatar="🪷" if msg["role"] == "assistant" else None):
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                if msg.get("audio"):
                    st.audio(msg["audio"], format="audio/mp3")
                elif HAS_TTS:
                    if st.button("🔊 කියවන්න", key=f"tts_{idx}"):
                        audio = tts_audio(msg["content"])
                        if audio:
                            st.audio(audio, format="audio/mp3", autoplay=True)
            render_sources(msg.get("docs") or [], msg.get("web_sources") or [], prefix=f"m{idx}")

    if len(st.session_state.messages) <= 1:
        suggestions = [
            "2026 ධර්ම පරීක්ෂණ චක්‍රලේඛයේ කරුණු මොනවද?",
            "පිරිවෙන් ගුරුවරයෙකුට අවශ්‍ය සුදුසුකම් මොනවද?",
            "අලුත්ම විෂය නිර්දේශය කවදා සිට ක්‍රියාත්මකද?",
            "පිරිවෙන් විභාග කාලසටහන",
        ]
        cols = st.columns(2)
        for i, s in enumerate(suggestions):
            if cols[i % 2].button(s, key=f"sugg_{i}"):
                st.session_state["pending_prompt"] = s
                st.rerun()

    c1, c2 = st.columns(2)
    with c1:
        if st.button("🗑 චැට් මකන්න", key="clear_chat"):
            st.session_state.messages = [dict(WELCOME)]
            st.rerun()
    with c2:
        md = "\n\n".join(
            f"### {'පරිශීලක' if m['role']=='user' else 'සහායක'}\n\n{m['content']}"
            for m in st.session_state.messages
        )
        st.download_button(
            "⬇️ චැට් export",
            data=md.encode("utf-8"),
            file_name="pirivena_chat.md",
            mime="text/markdown",
            key="export_chat",
        )

    vc = st.session_state.get("voice_counter", 0)
    with st.expander("🎤 හඬින් අසන්න"):
        if hasattr(st, "audio_input"):
            st.caption("පටිගත කරලා නිම වූ විට ඉබේම යවනු ලැබේ.")
            audio_in = st.audio_input("හඬ පටිගත කරන්න", key=f"voice_input_{vc}")
            if audio_in is not None and not st.session_state.get(f"voice_done_{vc}"):
                with st.spinner("🎤 හඳුනාගනිමින්..."):
                    text, err = transcribe_audio(audio_in.getvalue(), GEMINI_API_KEY)
                st.session_state[f"voice_done_{vc}"] = True
                if text:
                    st.session_state["pending_prompt"] = text
                    st.rerun()
                elif err:
                    st.error(f"හඬ දෝෂය: {err}")
        else:
            st.info("මේ Streamlit version එකේ `st.audio_input` නෑ — streamlit>=1.42 install කරන්න.")

    prompt = st.chat_input("ප්‍රශ්නයක් අසන්න...")
    pending = st.session_state.pop("pending_prompt", None)
    if pending and not prompt:
        prompt = pending
    if prompt:
        st.session_state["voice_counter"] = vc + 1
        handle_prompt(prompt, use_web, deep)


def page_library():
    st.markdown("# 📚 පිරිවෙන් ලේඛන පුස්තකාලය")
    st.caption("චක්‍රලේඛ · විෂය නිර්දේශ · ගුරු මාර්ගෝපදේශ · නිවේදන · PDF · Google Sheets")

    # ⚡ Instant Live Search widget (single-char keystroke)
    with st.expander("⚡ ක්ෂණික සෙවීම (අකුරක් ගැහුවම අදාළ හැම මූලාශ්‍රයක්ම)", expanded=True):
        render_live_search_widget()

    # Server-side full search
    c1, c2 = st.columns([3, 1])
    q = c1.text_input(
        "🔍 සම්පූර්ණ සෙවීම (අකුරක් වුණත් ගහලා Enter)",
        key="lib_search",
        placeholder="මාතෘකාව, අන්තර්ගතය, අංකය හෝ ටැග්...",
    )
    cat = c2.selectbox(
        "ප්‍රවර්ගය",
        ["all"] + list(CATEGORIES.keys()),
        format_func=lambda x: "සියල්ල" if x == "all" else CATEGORIES[x],
        key="lib_cat",
    )
    cat_val = None if cat == "all" else cat

    # Export options
    with st.expander("📥 දත්ත බාගන්න (Export)"):
        ec1, ec2, ec3 = st.columns(3)
        csv_bytes = export_documents_csv(cat_val, q or None)
        if csv_bytes:
            ec1.download_button(
                "📄 CSV (Excel)",
                data=csv_bytes,
                file_name="pirivena_documents.csv",
                mime="text/csv",
                key="lib_dl_csv",
            )
        ec2.download_button(
            "🗂️ JSON",
            data=export_documents_json(),
            file_name="pirivena_documents.json",
            mime="application/json",
            key="lib_dl_json",
        )
        if os.path.exists(DB_PATH):
            with open(DB_PATH, "rb") as f:
                ec3.download_button(
                    "💾 SQLite DB",
                    data=f.read(),
                    file_name="pirivena.db",
                    mime="application/octet-stream",
                    key="lib_dl_db",
                )

    total = db_count_documents(cat_val, q or None)
    limit = st.session_state.get("lib_limit", 30)
    docs = db_list_documents(cat_val, q or None, limit=limit, offset=0)
    st.markdown(f"**📄 මුළු {total} න් {len(docs)} පෙන්වමින්**")
    st.divider()
    if not docs:
        st.info("ලේඛන නොමැත.")
        return
    for d in docs:
        with st.container(border=True):
            c1, c2, c3 = st.columns([4, 1, 1])
            with c1:
                st.markdown(f"**{d['title']}**")
                meta = [cat_label(d.get("category"))]
                if d.get("doc_no"):
                    meta.append(f"අංකය: {d['doc_no']}")
                if d.get("date"):
                    meta.append(d["date"])
                meta.append(f"{(d.get('content_len') or 0):,} අකුරු")
                if d.get("has_pdf_blob"):
                    meta.append("📕 මුල් PDF ඇත")
                elif d.get("pdf_url"):
                    meta.append("🔗 PDF ලින්ක්")
                st.caption(" · ".join(meta))
            with c2:
                if st.button("📄 කියවන්න", key=f"open_{d['id']}", use_container_width=True):
                    doc_dialog(d["id"])
            with c3:
                if d.get("has_pdf_blob"):
                    blob, fname = cached_pdf_blob(d["id"], db_version())
                    if blob:
                        st.download_button(
                            "⬇️ මුල් PDF",
                            data=blob,
                            file_name=fname,
                            mime="application/pdf",
                            key=f"lib_pdf_{d['id']}",
                            use_container_width=True,
                        )
    if len(docs) < total:
        if st.button("තව බලන්න", key="lib_more"):
            st.session_state["lib_limit"] = limit + 30
            st.rerun()


def run_ai_stream(prompt):
    body = {
        "systemInstruction": {"parts": [{"text": "ඔබ පිරිවෙන් අධ්‍යාපන ක්ෂේත්‍රයේ විශේෂඥ සහායකයෙකි. සිංහලෙන් පැහැදිලිව පිළිතුරු දෙන්න."}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 4096},
    }
    try:
        for kind, payload in stream_gemini(body, GEMINI_API_KEY):
            if kind == "text":
                yield payload
    except Exception as e:
        yield f"⚠️ Gemini සම්බන්ධතා දෝෂය: {e}"


def page_tools():
    st.markdown("# 🧰 මෙවලම්")
    tabs = st.tabs(["🔢 ගණකය", "📅 දින ගණනය", "📊 සංඛ්‍යාලේඛන", "📄 පෙළ විශ්ලේෂණය", "🤖 AI මෙවලම්"])

    with tabs[0]:
        st.markdown("### 🔢 ගණකය")
        expr = st.text_input("ගණිත ප්‍රකාශනය", value="(12 + 8) * 3 / 2", key="calc_expr")
        if st.button("= ගණනය කරන්න", key="calc_btn"):
            try:
                st.success(f"= {safe_eval(expr)}")
            except Exception as e:
                st.error(f"දෝෂය: {e}")

    with tabs[1]:
        st.markdown("### 📅 දින දෙකක් අතර පරතරය")
        c1, c2 = st.columns(2)
        d1 = c1.date_input("ආරම්භක දිනය", value=date.today(), key="dd1")
        d2 = c2.date_input("අවසාන දිනය", value=date.today(), key="dd2")
        diff = abs((d2 - d1).days)
        st.metric("දින ගණන", diff)
        st.caption(f"සති: {diff // 7} · මාස (ආසන්න): {diff / 30.44:.1f}")

    with tabs[2]:
        st.markdown("### 📊 පුස්තකාල සංඛ්‍යාලේඛන")
        stats = cached_stats(db_version())
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("මුළු ලේඛන", stats["total"])
        c2.metric("මුළු අකුරු", f"{stats['chars']:,}")
        c3.metric("PDF සහිත", stats.get("with_pdf", 0))
        c4.metric("ප්‍රවර්ග", len([k for k, v in stats["by_category"].items() if v]))
        data = pd.DataFrame({
            "ප්‍රවර්ගය": [cat_label(k) for k in CATEGORIES],
            "ලේඛන": [stats["by_category"].get(k, 0) for k in CATEGORIES],
        }).set_index("ප්‍රවර්ගය")
        st.bar_chart(data)

    with tabs[3]:
        st.markdown("### 📄 පෙළ විශ්ලේෂණය")
        text = st.text_area("පෙළ", height=200, key="text_stats")
        if text:
            chars = len(text)
            words = len(re.findall(r"\S+", text))
            si = len(re.findall(r"[\u0D80-\u0DFF]", text))
            en = len(re.findall(r"[A-Za-z]", text))
            lines = len(text.splitlines())
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("අකුරු", f"{chars:,}")
            c2.metric("වචන", f"{words:,}")
            c3.metric("සිංහල", f"{si:,}")
            c4.metric("English", f"{en:,}")
            c5.metric("පේළි", lines)

    with tabs[4]:
        st.markdown("### 🤖 AI මෙවලම්")
        if not GEMINI_API_KEY:
            st.warning("Gemini API key අවශ්‍යයි (නැත්නම් Local fallback ක්‍රියාත්මකයි)")
        tool = st.selectbox("මෙවලම", [
            "📝 ලේඛනයක් සාරාංශ කරන්න",
            "🔑 ප්‍රධාන කරුණු",
            "❓ ප්‍රශ්න 5ක් සාදන්න",
            "🌐 පරිවර්තනය කරන්න",
        ], key="tool_sel")
        if tool.startswith("📝") or tool.startswith("🔑") or tool.startswith("❓"):
            docs = db_list_documents(limit=300)
            if not docs:
                st.info("ලේඛන නොමැත")
                return
            labels = [f"{d['id']} — {d['title'][:70]}" for d in docs]
            idx = st.selectbox("ලේඛනය", range(len(labels)), format_func=lambda i: labels[i], key="tool_doc")
            if st.button("▶️ ධාවනය", type="primary", key="tool_run"):
                doc = cached_document(docs[idx]["id"], db_version())
                if not doc:
                    st.error("ලේඛනය හමු නොවීය")
                    return
                mode = "summary" if tool.startswith("📝") else ("keypoints" if tool.startswith("🔑") else "questions")
                with st.chat_message("assistant", avatar="🪷"):
                    with st.spinner("විශ්ලේෂණය කරමින්..."):
                        ans = gemini_analyze_text(doc["title"], doc.get("content") or "", mode)
                    st.markdown(ans)
                    if st.session_state.get("voice_out", True):
                        audio = tts_audio(ans or "")
                        if audio:
                            st.audio(audio, format="audio/mp3", autoplay=True)
        else:
            text = st.text_area("පෙළ", height=180, key="trans_text")
            direction = st.selectbox("දිශාව", ["සිංහල → English", "English → සිංහල"], key="trans_dir")
            if st.button("▶️ ධාවනය", type="primary", key="trans_run"):
                if not text.strip():
                    st.warning("පෙළ දෙන්න")
                else:
                    prompt = f"Translate the following text. Direction: {direction}. Return only the translation.\n\n{text}"
                    with st.chat_message("assistant", avatar="🪷"):
                        ans = st.write_stream(run_ai_stream(prompt))
                        if st.session_state.get("voice_out", True):
                            audio = tts_audio(ans or "")
                            if audio:
                                st.audio(audio, format="audio/mp3", autoplay=True)


# ── ADMIN ───────────────────────────────────────
def login_form():
    st.markdown("### 🔐 ඇඩ්මින් පිවිසුම")
    with st.form("login"):
        username = st.text_input("පරිශීලක නාමය", value="admin")
        password = st.text_input("මුරපදය", type="password")
        submitted = st.form_submit_button("පිවිසෙන්න", type="primary", use_container_width=True)
    if submitted:
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            st.session_state.logged_in = True
            st.rerun()
        else:
            st.error("❌ වැරදි අක්තපත්‍ර")


def _admin_docs_tab():
    version = db_version()
    edit_id = st.session_state.get("edit_doc_id")
    doc = cached_document(edit_id, version) if edit_id else None
    st.markdown("### ✏️ ලේඛනයක් " + ("සංස්කරණය" if doc else "එකතු කරන්න"))
    with st.form("doc_form", clear_on_submit=False):
        title = st.text_input("මාතෘකාව *", value=doc["title"] if doc else "")
        c1, c2 = st.columns(2)
        cat = c1.selectbox(
            "ප්‍රවර්ගය",
            list(CATEGORIES.keys()),
            index=list(CATEGORIES.keys()).index(doc["category"]) if doc and doc.get("category") in CATEGORIES else len(CATEGORIES) - 1,
            format_func=lambda x: CATEGORIES[x],
        )
        doc_no = c2.text_input("චක්‍රලේඛ අංකය", value=doc.get("doc_no", "") if doc else "")
        c1, c2 = st.columns(2)
        date_val = c1.text_input("දිනය (YYYY-MM-DD)", value=(doc.get("date", "") if doc else ""))
        tags = c2.text_input("ටැග් (කොමාවෙන්)", value=(doc.get("tags", "") if doc else ""))
        content = st.text_area("අන්තර්ගතය *", value=(doc.get("content", "") if doc else ""), height=220)
        c1, c2 = st.columns(2)
        pdf_url = c1.text_input("PDF සබැඳිය", value=(doc.get("pdf_url", "") if doc else ""))
        source_url = c2.text_input("මූලාශ්‍ර වෙබ් අඩවිය", value=(doc.get("source_url", "") if doc else ""))
        submitted = st.form_submit_button("💾 සුරකින්න", type="primary")
    if submitted:
        if not title.strip() or not content.strip():
            st.error("මාතෘකාව සහ අන්තර්ගතය අවශ්‍යයි")
        else:
            payload = {
                "title": title.strip(), "content": content.strip(), "category": cat,
                "doc_no": doc_no.strip(), "date": date_val.strip(), "tags": tags.strip(),
                "pdf_url": pdf_url.strip(), "source_url": source_url.strip(), "source": "manual",
            }
            if edit_id:
                db_save_document(payload, doc_id=edit_id, skip_duplicates=False)
                st.session_state.pop("edit_doc_id", None)
                st.success("✅ යාවත්කාලීන විය")
            else:
                new_id, created = db_save_document(payload)
                if created:
                    st.success(f"✅ එකතු විය (ID {new_id})")
                else:
                    st.info("මේ ලේඛනය දැනටමත් තිබේ (duplicate)")
            st.rerun()
    if edit_id:
        if st.button("✖️ සංස්කරණය අවලංගු කරන්න", key="cancel_edit"):
            st.session_state.pop("edit_doc_id", None)
            st.rerun()

    st.divider()
    st.markdown("### 📎 පවතින ලේඛනයකට මුල් PDF එකක් අමුණන්න")
    docs = db_list_documents(limit=300)
    if not docs:
        st.info("ලේඛන නොමැත")
        return
    labels = [
        f"{d['id']} — {d['title'][:60]}" + (" 📕" if d.get("has_pdf_blob") else "")
        for d in docs
    ]
    idx = st.selectbox(
        "ලේඛනය තෝරන්න", range(len(labels)),
        format_func=lambda i: labels[i], key="admin_doc_pick",
    )
    sel = docs[idx]
    c1, c2, c3 = st.columns(3)
    if c1.button("✏️ සංස්කරණය", key="admin_edit"):
        st.session_state["edit_doc_id"] = sel["id"]
        st.rerun()
    if c2.button("📄 බලන්න / PDF", key="admin_view"):
        doc_dialog(sel["id"])
    confirm = c3.checkbox("🗑 තහවුරු", key="admin_del_confirm")
    if c3.button("🗑 මකන්න", disabled=not confirm, key="admin_del"):
        db_delete_document(sel["id"])
        st.success("🗑 මකා දැමුවා")
        st.rerun()

    # Attach PDF to existing doc
    up_pdf = st.file_uploader("මේ ලේඛනයට මුල් PDF එකක් අමුණන්න", type=["pdf"], key="attach_pdf")
    if up_pdf:
        if st.button("📎 මුල් PDF අමුණන්න", type="primary", key="attach_pdf_btn"):
            db_attach_pdf(sel["id"], up_pdf.getvalue(), up_pdf.name)
            st.success("✅ මුල් PDF එක අමුණන ලදී")
            st.rerun()


def _admin_csv_tab():
    st.markdown("### 📥 CSV import")
    st.caption("තීරු: title, content, category, docNo, date, tags, pdfUrl, sourceUrl (සිංහල නම් ද වැඩ කරයි)")
    counter = st.session_state.get("csv_counter", 0)
    file = st.file_uploader("CSV", type=["csv"], key=f"csv_up_{counter}")
    if not file:
        return
    try:
        df = None
        raw = file.getvalue()
        for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
            try:
                df = pd.read_csv(io.BytesIO(raw), encoding=enc)
                break
            except Exception:
                continue
        if df is None:
            df = pd.read_csv(io.BytesIO(raw))
        st.success(f"✅ {len(df):,} පේළි, {len(df.columns)} තීරු")
        st.dataframe(df.head(10), use_container_width=True)
        default_cat = st.selectbox(
            "Default category", ["(රැඳෙන්න)"] + list(CATEGORIES.keys()),
            format_func=lambda x: x if x == "(රැඳෙන්න)" else CATEGORIES[x], key="csv_cat",
        )
        preview = df_to_docs(df, "csv", "" if default_cat == "(රැඳෙන්න)" else default_cat)
        st.info(f"📋 ලේඛන **{len(preview)}**ක් හඳුනාගත්තා")
        if st.button("💾 ඇතුළත් කරන්න", type="primary", key="csv_import"):
            added = db_bulk_insert(preview)
            st.success(f"✅ එකතු විය: {added} · duplicate/හිස්: {len(preview) - added}")
            st.session_state["csv_counter"] = counter + 1
            st.balloons()
            st.rerun()
    except Exception as e:
        st.error(f"CSV දෝෂය: {e}")


def _admin_sheets_tab():
    st.markdown("### 🔗 Google Sheets")
    st.caption(
        "Public sheet: Share → Anyone with the link → Viewer. "
        "Private: Secrets හි `google_service_account` + sheet එක service account email එකට Viewer ලෙස share කරන්න."
    )

    with st.form("sheet_add"):
        url = st.text_input("Sheet URL හෝ ID", placeholder="https://docs.google.com/spreadsheets/d/1ABC.../edit")
        c1, c2 = st.columns(2)
        label = c1.text_input("Label (optional)")
        mode = c2.selectbox("Mode", ["public", "private"])
        c1, c2 = st.columns(2)
        default_cat = c1.selectbox(
            "Default category", ["(රැඳෙන්න)"] + list(CATEGORIES.keys()),
            format_func=lambda x: x if x == "(රැඳෙන්න)" else CATEGORIES[x],
        )
        auto = c2.checkbox("Auto-sync (6 පැයට වරක්)", value=True)
        if st.form_submit_button("➕ Sync list එකට එකතු කරන්න", type="primary"):
            sid = extract_sheet_id(url)
            if not sid:
                st.error("Sheet ID හමු නොවීය")
            else:
                db_add_sheet_source(
                    sid, label or sid[:12], mode,
                    "" if default_cat == "(රැඳෙන්න)" else default_cat, auto,
                )
                st.success("✅ එකතු විය")
                st.rerun()

    rows = db_list_sheet_sources()
    if rows:
        st.markdown("#### 📌 Sync sources")
        for r in rows:
            with st.container(border=True):
                c1, c2, c3 = st.columns([4, 1, 1])
                c1.markdown(f"**{r.get('label') or r['sheet_id']}** · `{r['mode']}`")
                c1.caption(f"ID: {r['sheet_id']} · Last sync: {r.get('last_sync') or 'නෑ'}")
                if c2.button("🔄 Sync", key=f"sync_{r['id']}"):
                    with st.spinner("Sync..."):
                        added, err = sync_source(r)
                    if err:
                        st.error(f"❌ {err}")
                    else:
                        st.success(f"✅ {added} නව ලේඛන")
                    st.rerun()
                if c3.button("🗑", key=f"delsrc_{r['id']}"):
                    db_delete_sheet_source(r["id"])
                    st.rerun()
        if st.button("🔄 සියල්ල sync කරන්න", type="primary", key="sync_all"):
            with st.spinner("හැම source එකක්ම sync කරමින්..."):
                total, errs = sync_all_sources(force=True)
            st.success(f"✅ {total} නව ලේඛන")
            if errs:
                st.warning("\n".join(errs))

    st.divider()
    st.markdown("#### ⚡ එක් වරක් import (preview)")
    url2 = st.text_input("Sheet URL (හෝ published CSV URL)", key="sheet_preview_url")
    mode2 = st.radio("Mode", ["public", "private"], horizontal=True, key="sheet_preview_mode")
    if st.button("📥 ලබාගන්න", key="sheet_preview_fetch"):
        if "/d/e/" in url2 and ("csv" in url2 or "pub" in url2):
            sheets, err = fetch_csv_url(url2)
        else:
            sid = extract_sheet_id(url2)
            sheets, err = (fetch_sheets(sid, mode2) if sid else (None, "ID හමු නොවීය"))
        if err:
            st.error(f"❌ {err}")
        else:
            st.session_state["sheet_preview"] = sheets
            st.success(f"✅ Tabs {len(sheets)}ක්")
    if st.session_state.get("sheet_preview"):
        sheets = st.session_state["sheet_preview"]
        default_cat = st.selectbox(
            "Default category", ["(රැඳෙන්න)"] + list(CATEGORIES.keys()),
            format_func=lambda x: x if x == "(රැඳෙන්න)" else CATEGORIES[x],
            key="sheet_prev_cat",
        )
        if st.button(f"💾 හැම tab එකක්ම ගබඩා කරන්න ({len(sheets)})", type="primary", key="sheet_save_all"):
            total = 0
            for name, df in sheets.items():
                docs = df_to_docs(df, "google_sheet", "" if default_cat == "(රැඳෙන්න)" else default_cat)
                total += db_bulk_insert(docs)
            st.success(f"✅ {total} නව ලේඛන")
            st.session_state.pop("sheet_preview", None)
            st.rerun()
        for name, df in sheets.items():
            with st.expander(f"📄 {name} — {len(df):,} පේළි"):
                st.dataframe(df.head(10), use_container_width=True)


def _admin_pdf_tab():
    st.markdown("### 📕 PDF → පෙළ + මුල් PDF ගොනුව සුරැකීම (Batch)")
    st.caption("එකවර PDF කිහිපයක් උඩුගත කර ඒවායේ පෙළ සහ මුල් PDF ෆයිල් එකේ පිටපතද ගබඩා කරගන්න.")
    counter = st.session_state.get("pdf_counter", 0)
    files = st.file_uploader("PDF ගොනු (එකක් හෝ කිහිපයක්)", type=["pdf"], accept_multiple_files=True, key=f"pdf_up_{counter}")
    if not files:
        return
    cat = st.selectbox("ප්‍රවර්ගය", list(CATEGORIES.keys()), format_func=lambda x: CATEGORIES[x], key="pdf_cat_batch")
    if st.button(f"💾 PDF {len(files)}ක් සුරකින්න (මුල් PDF සමඟ)", type="primary", key="pdf_save_batch"):
        saved = 0
        for f in files:
            with st.spinner(f"කියවමින්: {f.name}..."):
                text, pages, err = extract_pdf_text(f)
            new_id, created = db_save_document({
                "title": f.name.replace(".pdf", "").replace("_", " "),
                "content": text,
                "category": cat,
                "source": "pdf",
                "pdf_blob": f.getvalue(),
                "pdf_filename": f.name,
            })
            if created:
                saved += 1
        st.session_state["pdf_counter"] = counter + 1
        st.success(f"✅ PDF {saved}ක් මුල් ගොනු සමඟ සුරැකිණි!")
        st.balloons()
        st.rerun()


def _admin_web_tab():
    st.markdown("### 🌐 වෙබ් අඩවියකින් තොරතුරු")
    url = st.text_input("URL", placeholder="https://pirivena.moe.gov.lk/...", key="web_url")
    if st.button("📥 ලබාගන්න", key="web_fetch"):
        if not url.strip():
            st.warning("URL දෙන්න")
        else:
            with st.spinner("වෙබ් අඩවිය කියවමින්..."):
                title, text, err = scrape_url(url.strip())
            if err:
                st.error(f"❌ {err}")
            else:
                st.session_state["web_scraped"] = {"url": url.strip(), "title": title, "text": text}
    scraped = st.session_state.get("web_scraped")
    if scraped:
        st.success(f"✅ {scraped['title']} · අකුරු {len(scraped['text']):,}")
        st.text_area("පෙරදසුන", scraped["text"][:1500], height=160, disabled=True, key="web_prev")
        title = st.text_input("මාතෘකාව", value=scraped["title"], key="web_title")
        cat = st.selectbox("ප්‍රවර්ගය", list(CATEGORIES.keys()), format_func=lambda x: CATEGORIES[x], key="web_cat")
        if st.button("💾 ගබඩා කරන්න", type="primary", key="web_save"):
            new_id, created = db_save_document({
                "title": title, "content": scraped["text"], "category": cat,
                "source_url": scraped["url"], "source": "web",
            })
            st.session_state.pop("web_scraped", None)
            st.success("✅ සුරකින ලදී" if created else "ℹ️ දැනටමත් තිබේ")
            st.rerun()


def _admin_backup_tab():
    st.markdown("### 💾 Backup / Restore / Export")
    st.caption("⚠️ Streamlit Cloud හි filesystem ephemeral — restart වුණාම දත්ත නැති වේ. GitHub backup සකසන්න හෝ බාගන්න.")

    st.markdown("#### 📥 දත්ත බාගන්න")
    e1, e2, e3 = st.columns(3)
    csv_bytes = export_documents_csv()
    if csv_bytes:
        e1.download_button(
            "📄 සියලු දත්ත CSV (Excel)",
            data=csv_bytes,
            file_name=f"pirivena_docs_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv",
            key="adm_dl_csv",
        )
    e2.download_button(
        "🗂️ සියලු දත්ත JSON",
        data=export_documents_json(),
        file_name=f"pirivena_docs_{datetime.now().strftime('%Y%m%d')}.json",
        mime="application/json",
        key="adm_dl_json",
    )
    if st.button("🗜️ DB ෆයිල් සූදානම් කරන්න", type="primary", key="make_backup"):
        try:
            conn = _db_conn()
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except Exception:
                pass
            with open(DB_PATH, "rb") as f:
                st.session_state["db_backup_bytes"] = f.read()
            st.success("✅ සූදානම්")
        except Exception as e:
            st.error(f"❌ {e}")
    if st.session_state.get("db_backup_bytes"):
        e3.download_button(
            "💾 SQLite DB බාගන්න",
            data=st.session_state["db_backup_bytes"],
            file_name=f"pirivena_{datetime.now().strftime('%Y%m%d_%H%M')}.db",
            mime="application/octet-stream",
            key="dl_db",
        )

    st.divider()
    st.markdown("**☁️ GitHub backup**")
    if github_enabled():
        st.success(f"සකසා ඇත: `{GH_REPO}` / `{GH_PATH}`")
        c1, c2 = st.columns(2)
        if c1.button("☁️ දැන් backup කරන්න", key="gh_backup"):
            with st.spinner("Upload..."):
                ok, err = github_put_db("manual backup")
            if ok:
                st.success("✅ Backup විය")
            else:
                st.error(f"❌ {err}")
        if c2.button("☁️ GitHub එකෙන් restore", key="gh_restore"):
            with st.spinner("Download..."):
                data = github_download()
            if data:
                restore_db_bytes(data)
                st.success("✅ Restore විය")
                st.rerun()
            else:
                st.warning("GitHub එකේ DB ෆයිල් එකක් හමු නොවීය")
    else:
        st.info("Secrets හි `github_token`, `github_repo` දාන්න (optional).")

    st.divider()
    st.markdown("**📤 Local restore**")
    up = st.file_uploader("DB ෆයිල් එකක් upload කරන්න", type=["db"], key="restore_db")
    if up:
        if st.checkbox("මම තහවුරු කරමි — දැනට තියෙන දත්ත replace වේ", key="restore_confirm"):
            if st.button("⚠️ Restore කරන්න", type="primary", key="do_restore"):
                restore_db_bytes(up.getvalue())
                st.success("✅ Restore විය")
                st.balloons()
                st.rerun()


def _admin_diag_tab():
    st.markdown("### 🩺 පරීක්ෂණ")
    size = os.path.getsize(DB_PATH) / (1024 * 1024) if os.path.exists(DB_PATH) else 0
    stats = cached_stats(db_version())
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("ලේඛන", stats["total"])
    c2.metric("PDF", stats.get("with_pdf", 0))
    c3.metric("DB size", f"{size:.2f} MB")
    c4.metric("FTS", "✅" if FTS_ENABLED else "⚠️ LIKE")
    st.markdown(f"- Gemini key: {'✅' if GEMINI_API_KEY else '❌ (Local Mode ක්‍රියාත්මකයි)'}")
    st.markdown(f"- GitHub backup: {'✅' if github_enabled() else '❌'}")
    st.markdown(f"- Service Account: {'✅' if _service_account_info() else '❌'}")
    st.markdown(f"- OCR (Tesseract): {'✅' if HAS_OCR else '❌'}")
    st.markdown(f"- TTS (gTTS): {'✅' if HAS_TTS else '❌'}")
    st.markdown(f"- STT (SpeechRecognition): {'✅' if HAS_SR else '❌'}")

    if st.button("🧪 Gemini සම්බන්ධතාවය පරීක්ෂා කරන්න", key="diag_ping"):
        if not GEMINI_API_KEY:
            st.warning("Gemini key නෑ — Local Search Mode සක්‍රීයයි")
        else:
            with st.spinner("..."):
                ok, model, err = gemini_ping(GEMINI_API_KEY)
            if ok:
                st.success(f"✅ වැඩ කරයි — `{model}`")
            else:
                st.error(f"❌ {err}")
    if st.button("🔎 Models ලැයිස්තුව", key="diag_models"):
        st.write(cached_models(GEMINI_API_KEY)[:30])


def page_admin():
    if not st.session_state.get("logged_in"):
        login_form()
        return
    st.markdown("# 🔐 ඇඩ්මින් පුවරුව")
    if st.button("🚪 ඉවත් වන්න", key="logout"):
        st.session_state.logged_in = False
        st.rerun()

    if not st.session_state.get("_auto_sync_done"):
        st.session_state["_auto_sync_done"] = True
        if any(r.get("auto_sync") for r in db_list_sheet_sources()):
            with st.spinner("🔄 Sheets auto-sync..."):
                total, errs = sync_all_sources(stale_hours=6)
            if total:
                st.toast(f"🔄 {total} නව ලේඛන")
            if errs:
                st.toast("⚠️ සමහර sheets fail: " + "; ".join(errs[:2]))

    tabs = st.tabs(["📝 ලේඛන", "📥 CSV", "🔗 Sheets", "📕 PDF", "🌐 වෙබ්", "☁️ Backup", "🩺 පරීක්ෂණ"])
    with tabs[0]:
        _admin_docs_tab()
    with tabs[1]:
        _admin_csv_tab()
    with tabs[2]:
        _admin_sheets_tab()
    with tabs[3]:
        _admin_pdf_tab()
    with tabs[4]:
        _admin_web_tab()
    with tabs[5]:
        _admin_backup_tab()
    with tabs[6]:
        _admin_diag_tab()


# ═══════════════════════════════════════════════
# BOOT + MAIN
# ═══════════════════════════════════════════════
def boot():
    init_db()
    if not st.session_state.get("_booted"):
        if github_enabled() and db_count() == 0:
            with st.spinner("☁️ GitHub එකෙන් දත්ත ලබාගනිමින්..."):
                data = github_download()
            if data:
                restore_db_bytes(data)
                st.toast("☁️ GitHub එකෙන් දත්ත ප්‍රතිස්ථාපනය විය")
        if db_list_sheet_sources() and not st.session_state.get("_boot_sheet_sync"):
            st.session_state["_boot_sheet_sync"] = True
            try:
                total, errs = sync_all_sources(stale_hours=6)
                if total:
                    st.toast(f"🔄 Google Sheets වලින් {total} නව දත්ත")
            except Exception:
                pass
        st.session_state["_booted"] = True


CSS = """
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Sinhala:wght@400;500;700&display=swap" rel="stylesheet">
<style>
html, body, [class*="css"], .stMarkdown, .stChatMessage {
    font-family: 'Noto Sans Sinhala', sans-serif !important;
}
.stApp { background: #FDFAF3; }
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #3F0A0A 0%, #5A1111 100%);
}
section[data-testid="stSidebar"] * { color: #F8F1E2 !important; }
.stChatMessage {
    background: #fff; border-radius: 12px;
    padding: 12px 16px; border: 1px solid #EFE3C9;
}
</style>
"""


def main():
    st.set_page_config(
        page_title="පිරිවෙන් AI දැනුම් පද්ධතිය",
        page_icon="🪷",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    boot()
    st.markdown(CSS, unsafe_allow_html=True)

    if "_goto_page" in st.session_state:
        st.session_state["nav_page"] = st.session_state.pop("_goto_page")

    with st.sidebar:
        st.markdown("# 🪷 පිරිවෙන් AI")
        st.markdown("### දැනුම් පද්ධතිය")
        st.divider()
        page = st.radio(
            "මෙනුව",
            ["🤖 සහායකයා", "📚 පුස්තකාලය", "🧰 මෙවලම්", "🔐 ඇඩ්මින්"],
            key="nav_page",
            label_visibility="collapsed",
        )
        st.checkbox("🔊 හඬින් පිළිතුරු දෙන්න", value=True, key="voice_out")
        st.divider()
        try:
            stats = cached_stats(db_version())
            st.markdown("**📊 දත්ත**")
            st.markdown(f"- 📄 මුළු ලේඛන: **{stats['total']}**")
            st.markdown(f"- 📕 PDF: **{stats.get('with_pdf', 0)}**")
            for cid, n in stats["by_category"].items():
                if n:
                    st.markdown(f"- {cat_label(cid)}: **{n}**")
        except Exception:
            pass

        if st.button("📥 සියලු දත්ත CSV බාගන්න", key="sidebar_csv"):
            data = export_documents_csv()
            if data:
                st.download_button(
                    "⬇️ CSV ෆයිල් එක",
                    data=data,
                    file_name="pirivena_all_documents.csv",
                    mime="text/csv",
                    key="sb_dl_csv",
                )

        if ADMIN_PASSWORD == "pirivena123":
            st.warning("⚠️ Default admin password — Secrets වලින් වෙනස් කරන්න")
        if st.session_state.get("logged_in"):
            st.success("🔓 ඇඩ්මින් ලෙස පිවිසී ඇත")

    if page == "🤖 සහායකයා":
        page_chat()
    elif page == "📚 පුස්තකාලය":
        page_library()
    elif page == "🧰 මෙවලම්":
        page_tools()
    elif page == "🔐 ඇඩ්මින්":
        page_admin()

    if st.session_state.pop("_backup_dirty", False) and github_enabled():
        with st.spinner("☁️ GitHub backup..."):
            ok, err = github_put_db("auto backup")
        if ok:
            st.toast("☁️ දත්ත GitHub එකට backup විය")
        else:
            st.toast(f"⚠️ GitHub backup: {err}")


if __name__ == "__main__":
    main()

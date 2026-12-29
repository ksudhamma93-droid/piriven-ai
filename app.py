"""
📚 පිරිවෙන් AI දැනුම් පද්ධතිය සහ සහායකයා
Streamlit + SQLite + Gemini (with Google Search Grounding)
════════════════════════════════════════════════════════
✅ Hybrid RAG — අභ්‍යන්තර දත්ත + Google Search Grounding
✅ Citations — අභ්‍යන්තර මූලාශ්‍ර + වෙබ් URLs
✅ Admin login (secrets-based, no Firebase)
✅ CSV / Google Sheets (multi-tab) / PDF / Web scraping
✅ Library (search + category filter)
✅ Backup / Restore
✅ UTF-8 SSE fix — සිංහල අකුරු නිවැරදිව decode වේ
"""
import streamlit as st
import sqlite3, json, re, os, io
from datetime import datetime
import pandas as pd
import requests

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

try:
    import fitz  # PyMuPDF
    HAS_FITZ = True
except ImportError:
    HAS_FITZ = False


# ═══════════════════════════════════════════════
# CONFIG
# ═══════════════════════════════════════════════
DB_PATH = "pirivena.db"

CATEGORIES = {
    "circular": "📜 චක්‍රලේඛ",
    "syllabus": "📘 විෂය නිර්දේශ",
    "teacher":  "🧑‍🏫 ගුරු මාර්ගෝපදේශ",
    "notice":   "📢 නිවේදන",
    "exam":     "📝 විභාග",
    "other":    "📦 වෙනත්",
}

SYSTEM_PROMPT = """ඔබ "පිරිවෙන් AI දැනුම් සහායකයා" — ශ්‍රී ලංකාවේ පිරිවෙන් අධ්‍යාපන පද්ධතිය පිළිබඳ විශේෂඥ AI සහායකයෙකි.

පිළිතුරු සපයන ක්‍රමය:
1. පළමුව "අභ්‍යන්තර දැනුම් මූලාශ්‍ර" පරීක්ෂා කරන්න. අදාළ තොරතුරු එහි ඇත්නම් එය පදනම් කරගෙන පිළිතුරු දෙන්න. එවිට අදාළ මූලාශ්‍ර අංකය [1], [2] ලෙස යෙදන්න.
2. අභ්‍යන්තර මූලාශ්‍රවල නොමැති හෝ නවතම තොරතුරු අවශ්‍ය නම් Google Search භාවිත කරන්න. වෙබ් අඩවියෙන් ලබාගත් තොරතුරු සඳහා අදාළ URL එක සඳහන් කරන්න.
3. මූලාශ්‍රයක් නොදැක්වීමෙන් තොරතුරු ඉදිරිපත් නොකරන්න. අනුමාන නොකරන්න.
4. පිළිතුර අවසානයේ "📚 මූලාශ්‍ර" කොටසක් දාන්න — අභ්‍යන්තර: [1] මාතෘකාව · වෙබ්: URL.

භාෂාව: සිංහල. සරල, පැහැදිලි, ව්‍යුහගත (මාතෘකා, බුලට් ලකුණු) ආකාරයෙන් ලියන්න.
නිල පාරිභාෂිත වචන (චක්‍රලේඛ, විෂය නිර්දේශ, පිරිවෙන්, සද්ධර්මාචාර්ය, ධර්මාචාර්ය, විභාග) නිවැරදිව භාවිත කරන්න."""


# ═══════════════════════════════════════════════
# SECRETS
# ═══════════════════════════════════════════════
def _get_secret(name, default=""):
    try:
        return st.secrets[name]
    except (KeyError, FileNotFoundError):
        return os.environ.get(name.upper(), default)

ADMIN_USERNAME  = _get_secret("admin_username", "admin")
ADMIN_PASSWORD  = _get_secret("admin_password", "pirivena123")
GEMINI_API_KEY  = _get_secret("gemini_api_key", "")


def _get_service_account():
    """Service account credentials — Streamlit Secrets හි 'google_service_account' එකෙන්."""
    try:
        sa = st.secrets["google_service_account"]
    except (KeyError, FileNotFoundError):
        return None
    try:
        if isinstance(sa, str):
            return json.loads(sa)
        return json.loads(json.dumps(dict(sa)))
    except Exception:
        return None


# ═══════════════════════════════════════════════
# DATABASE
# ═══════════════════════════════════════════════
def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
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
        created_at TEXT,
        updated_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_documents_category ON documents(category);
    CREATE INDEX IF NOT EXISTS idx_documents_created ON documents(created_at DESC);
    """)
    conn.commit()
    conn.close()

init_db()


def db_fetch_documents(category=None, search=None):
    conn = get_db()
    q = "SELECT * FROM documents"
    params, conditions = [], []
    if category and category != "all":
        conditions.append("category = ?")
        params.append(category)
    if search:
        conditions.append(
            "(LOWER(title) LIKE LOWER(?) OR LOWER(content) LIKE LOWER(?) OR LOWER(tags) LIKE LOWER(?))"
        )
        like = f"%{search}%"
        params.extend([like, like, like])
    if conditions:
        q += " WHERE " + " AND ".join(conditions)
    q += " ORDER BY created_at DESC LIMIT 2000"
    rows = [dict(r) for r in conn.execute(q, params).fetchall()]
    conn.close()
    return rows


def db_save_document(doc: dict, doc_id=None):
    now = datetime.now().isoformat()
    conn = get_db()
    if doc_id:
        conn.execute("""
        UPDATE documents SET
            title=?, content=?, category=?, doc_no=?, date=?,
            tags=?, pdf_url=?, source_url=?, source=?, updated_at=?
        WHERE id=?
        """, (
            doc["title"], doc["content"], doc.get("category", "other"),
            doc.get("doc_no", ""), doc.get("date", ""),
            doc.get("tags", ""), doc.get("pdf_url", ""),
            doc.get("source_url", ""), doc.get("source", "manual"),
            now, doc_id,
        ))
    else:
        cur = conn.execute("""
        INSERT INTO documents
            (title, content, category, doc_no, date, tags,
             pdf_url, source_url, source, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            doc["title"], doc["content"], doc.get("category", "other"),
            doc.get("doc_no", ""), doc.get("date", ""),
            doc.get("tags", ""), doc.get("pdf_url", ""),
            doc.get("source_url", ""), doc.get("source", "manual"),
            now, now,
        ))
        doc_id = cur.lastrowid
    conn.commit()
    conn.close()
    return doc_id


def db_delete_document(doc_id):
    conn = get_db()
    conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    conn.commit()
    conn.close()


def db_stats():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) as n FROM documents").fetchone()["n"]
    by_cat = {}
    for row in conn.execute("SELECT category, COUNT(*) as n FROM documents GROUP BY category").fetchall():
        by_cat[row["category"]] = row["n"]
    conn.close()
    return {"total": total, "by_category": by_cat}


# ═══════════════════════════════════════════════
# RETRIEVAL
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
    words = re.findall(r"[\u0D80-\u0DFF]{2,}|[a-zA-Z0-9]{2,}", text.lower())
    return [w for w in dict.fromkeys(words) if w not in STOPWORDS][:25]

def score_doc(doc, terms):
    title = (doc.get("title") or "").lower()
    body  = (doc.get("content") or "").lower()
    tags  = (doc.get("tags") or "").lower()
    s = 0
    for t in terms:
        s += title.count(t) * 8
        s += body.count(t)  * 2
        s += tags.count(t)  * 5
    return s

def retrieve_docs(query, docs=None, top_k=6):
    if docs is None:
        docs = db_fetch_documents()
    if not docs:
        return []
    terms = tokenize(query)
    if not terms:
        return docs[:top_k]
    scored = [(d, score_doc(d, terms)) for d in docs]
    scored = [(d, s) for d, s in scored if s > 0]
    scored.sort(key=lambda x: -x[1])
    return [d for d, _ in scored[:top_k]]


# ═══════════════════════════════════════════════
# GEMINI + GROUNDING
# ═══════════════════════════════════════════════
MODEL_PRIORITY = [
    "gemini-flash-latest", "gemini-2.5-flash",
    "gemini-2.0-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite",
]

@st.cache_data(ttl=600, show_spinner=False)
def cached_models(api_key):
    try:
        r = requests.get(
            f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}",
            timeout=15,
        )
        if r.status_code != 200:
            return MODEL_PRIORITY
        models = []
        for m in r.json().get("models", []):
            if "generateContent" not in m.get("supportedGenerationMethods", []):
                continue
            name = m["name"].replace("models/", "")
            if any(x in name.lower() for x in ["embedding", "aqa", "imagen", "veo", "learnlm"]):
                continue
            models.append(name)
        if not models:
            return MODEL_PRIORITY
        models.sort(key=lambda m: 0 if m == "gemini-flash-latest" else (1 if "flash" in m else 2))
        return models
    except Exception:
        return MODEL_PRIORITY


def build_context(docs):
    parts = []
    for i, d in enumerate(docs, 1):
        meta = []
        if d.get("doc_no"):
            meta.append(f"අංකය: {d['doc_no']}")
        if d.get("date"):
            meta.append(f"දිනය: {d['date']}")
        if d.get("category"):
            meta.append(CATEGORIES.get(d["category"], d["category"]))
        parts.append(f"[{i}] {d['title']}\n({' · '.join(meta)})\n{(d.get('content') or '')[:12000]}\n")
    return "\n".join(parts) if parts else "(නොමැත)"


class GroundingAccumulator:
    def __init__(self):
        self.sources = []
        self._seen = set()
    def add(self, uri, title=""):
        if uri and uri not in self._seen:
            self._seen.add(uri)
            self.sources.append({"uri": uri, "title": title or uri})


def _iter_sse(resp):
    """✅ UTF-8 FIX — Gemini SSE response එකේ charset නෑ. bytes ලෙස ගෙන UTF-8 ලෙස decode කරන්න."""
    for raw_line in resp.iter_lines(decode_unicode=False):
        if not raw_line:
            continue
        try:
            line = raw_line.decode("utf-8", errors="replace").strip()
        except Exception:
            continue
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            continue
        cand = data.get("candidates", [{}])[0]
        for part in cand.get("content", {}).get("parts", []):
            if part.get("text"):
                yield part["text"], None
        if cand.get("groundingMetadata"):
            yield None, cand["groundingMetadata"]


def stream_answer(query, docs, api_key, use_web, acc):
    user_prompt = (
        f"### අභ්‍යන්තර දැනුම් මූලාශ්‍ර\n{build_context(docs)}\n\n"
        f"### ප්‍රශ්නය\n{query}"
    )
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.25, "topP": 0.9, "maxOutputTokens": 8192},
    }
    if use_web:
        body["tools"] = [{"google_search": {}}]

    last_err = None
    for model in cached_models(api_key):
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:streamGenerateContent?alt=sse&key={api_key}"
        )
        try:
            with requests.post(url, json=body, stream=True, timeout=300) as resp:
                resp.encoding = "utf-8"
                if resp.status_code != 200:
                    last_err = f"{model}: HTTP {resp.status_code}"
                    continue
                got_any = False
                for text, meta in _iter_sse(resp):
                    if text:
                        got_any = True
                        yield text
                    if meta:
                        for ch in meta.get("groundingChunks", []):
                            w = ch.get("web", {})
                            acc.add(w.get("uri"), w.get("title", ""))
                if got_any:
                    return
        except Exception as e:
            last_err = f"{model}: {e}"
    yield f"❌ Gemini වෙත සම්බන්ධ විය නොහැක — {last_err}"


# ═══════════════════════════════════════════════
# GOOGLE SHEETS
# ═══════════════════════════════════════════════
def extract_google_sheet_id(url):
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", url)
    return m.group(1) if m else None


def fetch_google_sheet_public(sheet_id):
    """Public Google Sheet — anyone with link. XLSX export හරහා හැම tab එකක්ම."""
    try:
        xlsx_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
        r = requests.get(xlsx_url, timeout=120)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code} — Sheet එක public ද? (Anyone with link)"
        try:
            all_sheets = pd.read_excel(
                io.BytesIO(r.content), sheet_name=None, engine="openpyxl"
            )
        except Exception as e:
            return None, f"XLSX parse error: {e}"
        if not all_sheets:
            return None, "Sheet එකේ tabs නෑ"
        filtered = {name: df for name, df in all_sheets.items() if not df.empty}
        if not filtered:
            return None, "සියලු tabs හිස්"
        return filtered, None
    except Exception as e:
        return None, str(e)


def fetch_google_sheet_private(sheet_id):
    """Private Google Sheet — Service Account හරහා හැම tab එකක්ම."""
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError:
        return None, "google-api-python-client install කරන්න (requirements.txt)"

    sa_info = _get_service_account()
    if not sa_info:
        return None, (
            "Streamlit Secrets එකේ `google_service_account` නෑ. "
            "Service account JSON එක [google_service_account] section එකක් ලෙස දාන්න."
        )

    try:
        creds = service_account.Credentials.from_service_account_info(
            sa_info,
            scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"],
        )
        service = build("sheets", "v4", credentials=creds)
        meta = service.spreadsheets().get(spreadsheetId=sheet_id).execute()
        sheets = meta.get("sheets", [])
        if not sheets:
            return None, "Tabs නෑ"

        result = {}
        for sheet in sheets:
            title = sheet["properties"]["title"]
            try:
                vals = service.spreadsheets().values().get(
                    spreadsheetId=sheet_id, range=title
                ).execute().get("values", [])
                if not vals or len(vals) < 2:
                    continue
                headers = vals[0]
                rows = vals[1:]
                normalized = []
                for row in rows:
                    row = list(row) + [""] * (len(headers) - len(row))
                    normalized.append(row[: len(headers)])
                df = pd.DataFrame(normalized, columns=headers)
                if not df.empty:
                    result[title] = df
            except Exception:
                continue
        if not result:
            return None, "දත්ත නෑ"
        return result, None
    except Exception as e:
        return None, str(e)


# ═══════════════════════════════════════════════
# DATAFRAME → DOCUMENTS
# ═══════════════════════════════════════════════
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


def _find_col(df, aliases):
    for a in aliases:
        a_norm = a.lower().replace("_", "").replace(" ", "")
        for c in df.columns:
            if str(c).lower().replace("_", "").replace(" ", "") == a_norm:
                return c
    return None


def _match_category(raw):
    raw_norm = str(raw or "").strip().lower()
    if not raw_norm:
        return "other"
    for cid, clabel in CATEGORIES.items():
        if raw_norm == cid or cid in raw_norm:
            return cid
        # Sinhala label matching
        if any(ch in raw_norm for ch in clabel if "\u0D80" <= ch <= "\u0DFF"):
            # extract sinhala chars from label
            label_si = "".join(ch for ch in clabel if "\u0D80" <= ch <= "\u0DFF")
            if label_si and label_si in raw_norm:
                return cid
    return "other"


def df_to_documents(df, source="csv"):
    """Convert a DataFrame → list of document dicts using column aliases."""
    c_title   = _find_col(df, COL_ALIASES["title"])
    c_content = _find_col(df, COL_ALIASES["content"])
    c_cat     = _find_col(df, COL_ALIASES["category"])
    c_no      = _find_col(df, COL_ALIASES["doc_no"])
    c_date    = _find_col(df, COL_ALIASES["date"])
    c_tags    = _find_col(df, COL_ALIASES["tags"])
    c_pdf     = _find_col(df, COL_ALIASES["pdf_url"])
    c_src     = _find_col(df, COL_ALIASES["source_url"])

    # Fallback: first column as title
    if not c_title:
        if len(df.columns) > 0:
            c_title = df.columns[0]
        else:
            return None, "`title` තීරුව අවශ්‍යයි"

    docs = []
    for _, row in df.iterrows():
        try:
            title_raw = row.get(c_title)
            if pd.isna(title_raw):
                continue
            title = str(title_raw).strip()
            if not title or title.lower() == "nan":
                continue

            content = ""
            if c_content and pd.notna(row.get(c_content)):
                content = str(row[c_content]).strip()
            if not content or content.lower() == "nan":
                # Fallback: join all non-null values
                parts = []
                for c in df.columns:
                    v = row.get(c)
                    if pd.notna(v) and str(v).strip():
                        parts.append(f"{c}: {v}")
                content = " | ".join(parts)
            if not content.strip():
                content = title

            date_val = ""
            if c_date and pd.notna(row.get(c_date)):
                date_val = str(row[c_date]).strip()[:10]

            tags_val = ""
            if c_tags and pd.notna(row.get(c_tags)):
                raw_tags = str(row[c_tags]).strip()
                # Normalize separators
                tags_val = re.sub(r"[,;|]+", ", ", raw_tags)

            docs.append({
                "title": title,
                "content": content,
                "category": _match_category(row.get(c_cat) if c_cat else ""),
                "doc_no": str(row[c_no]).strip() if c_no and pd.notna(row.get(c_no)) else "",
                "date": date_val,
                "tags": tags_val,
                "pdf_url": str(row[c_pdf]).strip() if c_pdf and pd.notna(row.get(c_pdf)) else "",
                "source_url": str(row[c_src]).strip() if c_src and pd.notna(row.get(c_src)) else "",
                "source": source,
            })
        except Exception:
            continue

    if not docs:
        return None, "දත්ත නෑ (හැම පේළියම හිස්)"
    return docs, None


def save_df_to_documents(df, default_category=None, source="csv"):
    """Save all rows in df to DB. Returns (count, error)."""
    docs, err = df_to_documents(df, source=source)
    if err:
        return 0, err
    count = 0
    for doc in docs:
        if default_category and (not doc.get("category") or doc["category"] == "other"):
            doc["category"] = default_category
        try:
            db_save_document(doc)
            count += 1
        except Exception as e:
            return count, str(e)
    return count, None


# ═══════════════════════════════════════════════
# AUTH
# ═══════════════════════════════════════════════
def is_logged_in():
    return st.session_state.get("logged_in", False)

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


# ═══════════════════════════════════════════════
# PAGE: CHAT
# ═══════════════════════════════════════════════
def page_chat():
    st.markdown("# 🤖 පිරිවෙන් AI සහායකයා")

    if not GEMINI_API_KEY:
        st.warning(
            "⚠️ Gemini API key එක සකසා නැත. "
            "Streamlit Cloud → Settings → Secrets හි `gemini_api_key = \"AIza...\"` ලෙස දාන්න."
        )

    use_web = st.checkbox("🌐 වෙබ් සෙවුම (Google Search Grounding)", value=True)

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = [{
            "role": "assistant",
            "content": (
                "👋 ආයුබෝවන්! මම පිරිවෙන් AI සහායකයා.\n\n"
                "අභ්‍යන්තර දැනුම් ගබඩාව සහ නිල වෙබ් අඩවි සසඳා "
                "සිංහලෙන් නිවැරදි පිළිතුරු දෙනවා. සෑම පිළිතුරකටම මූලාශ්‍ර සහිතයි.\n\n"
                "ප්‍රශ්නයක් අහන්න 👇"
            ),
        }]

    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("internal_sources"):
                with st.expander(f"📚 අභ්‍යන්තර මූලාශ්‍ර ({len(msg['internal_sources'])})"):
                    for i, d in enumerate(msg["internal_sources"], 1):
                        st.markdown(
                            f"**[{i}] {d['title']}** · "
                            f"`{CATEGORIES.get(d.get('category'), d.get('category'))}`"
                            + (f" · අංකය: {d['doc_no']}" if d.get("doc_no") else "")
                        )
                        if d.get("source_url"):
                            st.markdown(f"[🔗 මූලාශ්‍රය]({d['source_url']})")
            if msg.get("web_sources"):
                with st.expander(f"🌐 වෙබ් මූලාශ්‍ර ({len(msg['web_sources'])})"):
                    for src in msg["web_sources"]:
                        st.markdown(f"- [{src['title']}]({src['uri']})")

    prompt = st.chat_input("ප්‍රශ්නයක් අසන්න...")

    if prompt:
        st.session_state.chat_history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            if not GEMINI_API_KEY:
                st.error("Gemini API key සකසා නැත.")
                return

            all_docs = db_fetch_documents()
            relevant_docs = retrieve_docs(prompt, all_docs, top_k=6)
            acc = GroundingAccumulator()

            answer = st.write_stream(
                stream_answer(prompt, relevant_docs, GEMINI_API_KEY, use_web, acc)
            )

            if relevant_docs:
                with st.expander(f"📚 අභ්‍යන්තර මූලාශ්‍ර ({len(relevant_docs)})"):
                    for i, d in enumerate(relevant_docs, 1):
                        st.markdown(
                            f"**[{i}] {d['title']}** · "
                            f"`{CATEGORIES.get(d.get('category'), d.get('category'))}`"
                            + (f" · අංකය: {d['doc_no']}" if d.get("doc_no") else "")
                        )
                        if d.get("source_url"):
                            st.markdown(f"[🔗 මූලාශ්‍රය]({d['source_url']})")
            if acc.sources:
                with st.expander(f"🌐 වෙබ් මූලාශ්‍ර ({len(acc.sources)})"):
                    for src in acc.sources:
                        st.markdown(f"- [{src['title']}]({src['uri']})")

        st.session_state.chat_history.append({
            "role": "assistant",
            "content": answer,
            "internal_sources": relevant_docs,
            "web_sources": acc.sources,
        })

    if len(st.session_state.chat_history) > 1:
        if st.button("🗑 චැට් මකන්න"):
            st.session_state.chat_history = st.session_state.chat_history[:1]
            st.rerun()


# ═══════════════════════════════════════════════
# PAGE: LIBRARY
# ═══════════════════════════════════════════════
def page_library():
    st.markdown("# 📚 දත්ත පුස්තකාලය")
    st.caption("චක්‍රලේඛ · විෂය නිර්දේශ · ගුරු මාර්ගෝපදේශ · නිවේදන")

    col1, col2 = st.columns([2, 1])
    with col1:
        search = st.text_input("🔍 සොයන්න", placeholder="මාතෘකාව, අන්තර්ගතය හෝ ටැග්...")
    with col2:
        cat = st.selectbox(
            "ප්‍රවර්ගය",
            ["all"] + list(CATEGORIES.keys()),
            format_func=lambda x: "සියල්ල" if x == "all" else CATEGORIES[x],
        )

    docs = db_fetch_documents(
        category=cat if cat != "all" else None,
        search=search or None,
    )

    st.markdown(f"**📄 ලේඛන {len(docs)}ක් හමුවිය**")
    st.divider()

    if not docs:
        st.info("ලේඛන නොමැත. ඇඩ්මින් පැනලයෙන් දත්ත ඇතුළත් කරන්න.")
        return

    for doc in docs:
        with st.expander(f"📄 **{doc['title']}** · {CATEGORIES.get(doc['category'], doc['category'])}"):
            col1, col2 = st.columns([3, 1])
            with col1:
                if doc.get("doc_no"):
                    st.markdown(f"**අංකය:** {doc['doc_no']}")
                if doc.get("date"):
                    st.markdown(f"**දිනය:** {doc['date']}")
                if doc.get("tags"):
                    st.markdown(f"**ටැග්:** {doc['tags']}")
                if doc.get("source"):
                    st.markdown(f"**මූලාශ්‍රය:** `{doc['source']}`")
            with col2:
                if doc.get("pdf_url"):
                    st.markdown(f"[📕 PDF]({doc['pdf_url']})")
                if doc.get("source_url"):
                    st.markdown(f"[🔗 මූලාශ්‍රය]({doc['source_url']})")
            st.markdown("---")
            content = doc["content"]
            st.markdown(content[:5000] + ("..." if len(content) > 5000 else ""))


# ═══════════════════════════════════════════════
# PAGE: ADMIN
# ═══════════════════════════════════════════════
def extract_pdf_text(file):
    if not HAS_FITZ:
        return None, "PyMuPDF install කරන්න: pip install pymupdf"
    try:
        file.seek(0)
        raw = file.read()
        doc = fitz.open(stream=raw, filetype="pdf")
        pages = []
        for i, page in enumerate(doc, 1):
            text = page.get_text("text") or ""
            pages.append(f"--- Page {i} ---\n{text}")
        doc.close()
        result = "\n\n".join(pages)
        if len(result.strip()) < 20:
            return None, "PDF එකේ text හමු නොවීය (scan කළ PDF ද?)"
        return result, None
    except Exception as e:
        return None, str(e)


def scrape_url(url):
    try:
        r = requests.get(url, timeout=30, headers={
            "User-Agent": "Mozilla/5.0 (compatible; PirivenaBot/1.0)"
        })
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
        text = re.sub(r"\n{3,}", "\n\n", text)[:60000]
        return title, text, None
    except Exception as e:
        return None, None, str(e)


def page_admin():
    if not is_logged_in():
        login_form()
        return

    st.markdown("# 🔐 ඇඩ්මින් පුවරුව")
    if st.button("🚪 ඉවත් වන්න"):
        st.session_state.logged_in = False
        st.rerun()

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "📝 ලේඛන", "📥 CSV", "🔗 Google Sheet",
        "📕 PDF", "🌐 වෙබ්", "📦 Backup",
    ])

    # ── Manual ────────────────────────────────
    with tab1:
        st.markdown("### ✏️ නව ලේඛනයක්")
        with st.form("doc_form", clear_on_submit=True):
            title = st.text_input("මාතෘකාව *")
            col1, col2 = st.columns(2)
            with col1:
                category = st.selectbox("ප්‍රවර්ගය", list(CATEGORIES.keys()),
                                        format_func=lambda x: CATEGORIES[x])
            with col2:
                doc_no = st.text_input("චක්‍රලේඛ අංකය")
            col1, col2 = st.columns(2)
            with col1:
                date = st.text_input("දිනය (YYYY-MM-DD)")
            with col2:
                tags = st.text_input("ටැග් (කොමාවෙන්)")
            content = st.text_area("අන්තර්ගතය *", height=200)
            col1, col2 = st.columns(2)
            with col1:
                pdf_url = st.text_input("PDF සබැඳිය (optional)")
            with col2:
                source_url = st.text_input("මූලාශ්‍ර වෙබ් අඩවිය (optional)")
            if st.form_submit_button("💾 සුරකින්න", type="primary"):
                if not title or not content:
                    st.error("මාතෘකාව සහ අන්තර්ගතය අවශ්‍යයි")
                else:
                    db_save_document({
                        "title": title, "content": content, "category": category,
                        "doc_no": doc_no, "date": date, "tags": tags,
                        "pdf_url": pdf_url, "source_url": source_url, "source": "manual",
                    })
                    st.success("✅ සුරකින ලදී")
                    st.rerun()

        st.divider()
        st.markdown("### 📋 සියලු ලේඛන")
        docs = db_fetch_documents()
        if docs:
            for d in docs[:100]:
                with st.expander(f"📄 {d['title']}"):
                    col1, col2 = st.columns([4, 1])
                    with col1:
                        st.markdown(f"**ප්‍රවර්ගය:** {CATEGORIES.get(d['category'], d['category'])}")
                        if d.get("doc_no"):
                            st.markdown(f"**අංකය:** {d['doc_no']}")
                        st.markdown(f"**මූලාශ්‍රය:** `{d.get('source', '')}`")
                    with col2:
                        if st.button("🗑 මකන්න", key=f"del_{d['id']}"):
                            db_delete_document(d["id"])
                            st.rerun()
        else:
            st.info("ලේඛන නොමැත")

    # ── CSV ───────────────────────────────────
    with tab2:
        st.markdown("### 📥 CSV import")
        st.caption(
            "තීරු නම්: `title`, `content`, `category`, `docNo`, `date`, `tags`, "
            "`pdfUrl`, `sourceUrl` (සිංහල නම් — මාතෘකාව, අන්තර්ගතය — ද වැඩ කරයි)"
        )
        uploaded = st.file_uploader("CSV", type=["csv"], key="csv_up")
        if uploaded:
            try:
                df = None
                for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
                    try:
                        uploaded.seek(0)
                        df = pd.read_csv(uploaded, encoding=enc)
                        break
                    except Exception:
                        continue
                if df is None:
                    df = pd.read_csv(uploaded)

                st.success(f"✅ {len(df)} පේළි, {len(df.columns)} තීරු")
                st.dataframe(df.head(10), use_container_width=True)

                preview_docs, err = df_to_documents(df, source="csv")
                if err:
                    st.error(f"❌ {err}")
                else:
                    st.info(f"📋 ලේඛන **{len(preview_docs)}**ක් හඳුනාගත්තා")
                    default_cat = st.selectbox(
                        "හැම ලේඛනයකටම default category (category තීරුව නැති ඒවාට)",
                        ["(රැඳෙන්න)"] + list(CATEGORIES.keys()),
                        format_func=lambda x: x if x == "(රැඳෙන්න)" else CATEGORIES[x],
                        key="csv_def_cat",
                    )
                    if st.button("💾 ඇතුළත් කරන්න", type="primary"):
                        default_cat_val = None if default_cat == "(රැඳෙන්න)" else default_cat
                        count, err = save_df_to_documents(df, default_category=default_cat_val, source="csv")
                        if err:
                            st.error(f"❌ {err}")
                        else:
                            st.success(f"✅ ලේඛන **{count}**ක් ඇතුළත් විය")
                            st.balloons()
            except Exception as e:
                st.error(f"CSV කියවීමේ දෝෂය: {e}")

    # ── Google Sheets ────────────────────────
    with tab3:
        st.markdown("### 🔗 Google Sheet import")
        st.caption(
            "**Multi-tab support** — Sheet එකේ තියෙන හැම tab එකක්ම ලබාගන්න පුළුවන්. "
            "තීරු නම් CSV එකේ වගේම (`title`, `content`, `category`, ...)"
        )

        gs_mode = st.radio(
            "**Sheet type:**",
            ["🌐 Public (Anyone with link)", "🔐 Private (Service Account)"],
            horizontal=True,
            key="gs_mode",
        )

        if gs_mode.startswith("🌐"):
            st.caption(
                "Sheet එක **Anyone with the link** ලෙස share කරන්න: "
                "Share → General access → Anyone with the link → Viewer"
            )
            url = st.text_input(
                "Google Sheets URL (හෝ Sheet ID)",
                placeholder="https://docs.google.com/spreadsheets/d/1ABC.../edit",
                key="gs_url",
            )
            if url and st.button("📥 ලබාගන්න", key="gs_fetch_pub"):
                sid = extract_google_sheet_id(url)
                if not sid:
                    st.error("❌ Sheet ID හමු නොවීය. URL එක නිවැරදිද?")
                else:
                    with st.spinner("⏳ හැම tab එකක්ම ලබාගනිමින්..."):
                        all_sheets, err = fetch_google_sheet_public(sid)
                    if err:
                        st.error(f"❌ {err}")
                    else:
                        st.session_state["gs_sheets"] = all_sheets
                        st.success(
                            f"✅ **{len(all_sheets)}** tabs හමුවිය: "
                            + ", ".join(f"`{n}`" for n in all_sheets.keys())
                        )
                        st.balloons()
        else:
            st.caption(
                "**Service Account setup:** "
                "Streamlit Cloud → Settings → Secrets → `[google_service_account]` section "
                "එකට service account JSON එකේ සියලු fields දාන්න. "
                "Sheet එක Service account එකේ ඊමේල් එකට **Viewer** ලෙස share කරන්න."
            )
            sa_ok = _get_service_account() is not None
            if not sa_ok:
                st.warning(
                    "⚠️ `google_service_account` secret එක සකසා නැත. "
                    "Secrets editor එකෙන් add කරන්න."
                )
            sheet_id = st.text_input(
                "Sheet ID",
                placeholder="1ABC...xyz (URL එකේ /d/ සහ /edit අතර කොටස)",
                key="gs_sid",
            )
            if sheet_id and st.button("📥 ලබාගන්න", key="gs_fetch_priv"):
                with st.spinner("⏳ හැම tab එකක්ම ලබාගනිමින්..."):
                    all_sheets, err = fetch_google_sheet_private(sheet_id)
                if err:
                    st.error(f"❌ {err}")
                else:
                    st.session_state["gs_sheets"] = all_sheets
                    st.success(
                        f"✅ **{len(all_sheets)}** tabs: "
                        + ", ".join(f"`{n}`" for n in all_sheets.keys())
                    )
                    st.balloons()

        # ── Display fetched sheets ──
        if "gs_sheets" in st.session_state:
            all_sheets = st.session_state["gs_sheets"]
            st.divider()
            st.markdown(f"### 📋 **{len(all_sheets)}** tabs ලැබී ඇත")

            # Save-all block
            col1, col2 = st.columns([2, 1])
            with col1:
                default_cat = st.selectbox(
                    "හැම tab එකකටම default category",
                    ["(රැඳෙන්න)"] + list(CATEGORIES.keys()),
                    format_func=lambda x: x if x == "(රැඳෙන්න)" else CATEGORIES[x],
                    key="gs_all_cat",
                )
            with col2:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.button(
                    f"💾 හැම tab එකක්ම ගබඩා කරන්න ({len(all_sheets)})",
                    type="primary",
                    key="gs_save_all",
                ):
                    default_cat_val = None if default_cat == "(රැඳෙන්න)" else default_cat
                    total = 0
                    progress = st.progress(0)
                    errors = []
                    for i, (sheet_name, df) in enumerate(all_sheets.items()):
                        if df.empty:
                            progress.progress((i + 1) / max(len(all_sheets), 1))
                            continue
                        count, err = save_df_to_documents(
                            df, default_category=default_cat_val, source="google_sheet"
                        )
                        if err:
                            errors.append(f"{sheet_name}: {err}")
                        else:
                            total += count
                        progress.progress((i + 1) / max(len(all_sheets), 1))
                    progress.empty()
                    if errors:
                        st.warning("⚠️ සමහර tabs skip විය:\n" + "\n".join(errors))
                    st.success(f"✅ **{total}** ලේඛන ගබඩා විය!")
                    st.balloons()

            st.divider()
            st.markdown("**හෝ tab එකින් එක තෝරන්න:**")

            for sheet_name, df in all_sheets.items():
                if df.empty:
                    continue
                with st.expander(
                    f"📄 **{sheet_name}** — {len(df):,} පේළි, {len(df.columns)} තීරු"
                ):
                    st.dataframe(df.head(10), use_container_width=True)

                    preview_docs, err = df_to_documents(df, source="google_sheet")
                    if err:
                        st.error(f"❌ {err}")
                        continue
                    st.caption(f"📋 ලේඛන **{len(preview_docs)}**ක් හඳුනාගත්තා")

                    col1, col2 = st.columns([2, 1])
                    with col1:
                        tab_cat = st.selectbox(
                            "Category (category තීරුව නැති ඒවාට)",
                            ["(රැඳෙන්න)"] + list(CATEGORIES.keys()),
                            format_func=lambda x: x if x == "(රැඳෙන්න)" else CATEGORIES[x],
                            key=f"gs_tab_cat_{sheet_name}",
                        )
                    with col2:
                        st.markdown("<br>", unsafe_allow_html=True)
                        if st.button(
                            f"💾 {sheet_name} ගබඩා කරන්න",
                            type="primary",
                            key=f"gs_save_{sheet_name}",
                        ):
                            tab_cat_val = None if tab_cat == "(රැඳෙන්න)" else tab_cat
                            count, err = save_df_to_documents(
                                df, default_category=tab_cat_val, source="google_sheet"
                            )
                            if err:
                                st.error(f"❌ {err}")
                            else:
                                st.success(f"✅ **{count}** ලේඛන ගබඩා විය!")
                                st.balloons()

            if st.button("🗑 ලැබුණු sheets ඉවත් කරන්න", key="gs_clear"):
                st.session_state.pop("gs_sheets", None)
                st.rerun()

    # ── PDF ──────────────────────────────────
    with tab4:
        st.markdown("### 📕 PDF ගොනුවකින් පෙළ උපුටා ගන්න")
        pdf_file = st.file_uploader("PDF", type=["pdf"], key="pdf_up")
        if pdf_file:
            with st.spinner("PDF කියවමින්..."):
                text, err = extract_pdf_text(pdf_file)
            if err:
                st.error(f"❌ {err}")
            else:
                st.success(f"✅ අකුරු {len(text):,}")
                st.text_area("පෙරදසුන", text[:2000], height=200, disabled=True)
                title = st.text_input("මාතෘකාව", value=pdf_file.name.replace(".pdf", ""))
                category = st.selectbox("ප්‍රවර්ගය", list(CATEGORIES.keys()),
                                        format_func=lambda x: CATEGORIES[x], key="pdf_cat")
                if st.button("💾 ඇතුළත් කරන්න", type="primary"):
                    db_save_document({
                        "title": title, "content": text, "category": category,
                        "source": "pdf",
                    })
                    st.success("✅ සුරකින ලදී")
                    st.rerun()

    # ── Web ──────────────────────────────────
    with tab5:
        st.markdown("### 🌐 වෙබ් අඩවියකින් තොරතුරු ලබාගන්න")
        st.caption("උදා: `https://pirivena.moe.gov.lk/...` · `https://www.doenets.lk/...`")
        url = st.text_input("URL", placeholder="https://...")
        if st.button("📥 ලබාගන්න", type="primary"):
            if not url:
                st.warning("URL එකක් දෙන්න")
            else:
                with st.spinner("වෙබ් අඩවිය කියවමින්..."):
                    title, text, err = scrape_url(url)
                if err:
                    st.error(f"❌ {err}")
                else:
                    st.success(f"✅ '{title}' — අකුරු {len(text):,}")
                    st.text_area("පෙරදසුන", text[:2000], height=200, disabled=True)
                    if st.button("💾 ඇතුළත් කරන්න", key="scrape_save"):
                        db_save_document({
                            "title": title, "content": text, "category": "notice",
                            "source_url": url, "source": "web",
                        })
                        st.success("✅ සුරකින ලදී")
                        st.rerun()

    # ── Backup / Restore ─────────────────────
    with tab6:
        st.markdown("### 📦 Backup / Restore")
        st.caption(
            "⚠️ Streamlit Cloud හි ෆයිල් සිස්ටම් **ephemeral** — app එක "
            "restart වුණාම DB නැති වෙනවා. විටින් විට backup ගන්න."
        )

        if st.button("🗜️ Backup හදන්න", type="primary"):
            if os.path.exists(DB_PATH):
                with open(DB_PATH, "rb") as f:
                    st.download_button(
                        "⬇️ SQLite DB බාගන්න",
                        data=f.read(),
                        file_name=f"pirivena_{datetime.now().strftime('%Y%m%d_%H%M')}.db",
                        mime="application/octet-stream",
                    )
            else:
                st.info("DB ෆයිල් එකක් නෑ")

        st.divider()
        restore_file = st.file_uploader(
            "Restore — DB ෆයිල් එකක් upload කරන්න", type=["db"]
        )
        if restore_file:
            st.warning("⚠️ මේක කළොත් දැනට තියෙන සියලු දත්ත replace වෙනවා")
            if st.checkbox("මම තහවුරු කරමි"):
                if st.button("⚠️ Restore කරන්න", type="primary"):
                    try:
                        with open(DB_PATH, "wb") as f:
                            f.write(restore_file.read())
                        st.success("✅ Restore විය")
                        st.balloons()
                        st.rerun()
                    except Exception as e:
                        st.error(f"❌ {e}")


# ═══════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════
def main():
    st.set_page_config(
        page_title="පිරිවෙන් AI දැනුම් පද්ධතිය",
        page_icon="🪷",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    st.markdown("""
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
    """, unsafe_allow_html=True)

    with st.sidebar:
        st.markdown("# 🪷 පිරිවෙන් AI")
        st.markdown("### දැනුම් පද්ධතිය")
        st.divider()

        page = st.radio(
            "මෙනුව",
            ["🤖 සහායකයා", "📚 පුස්තකාලය", "🔐 ඇඩ්මින්"],
            label_visibility="collapsed",
        )

        st.divider()
        stats = db_stats()
        st.markdown("**📊 දත්ත**")
        st.markdown(f"- 📄 මුළු ලේඛන: **{stats['total']}**")
        for cat, n in stats["by_category"].items():
            if n > 0:
                st.markdown(f"- {CATEGORIES.get(cat, cat)}: **{n}**")

        if ADMIN_PASSWORD == "pirivena123":
            st.warning("⚠️ Default admin password භාවිතයෙන්! Secrets වලින් වෙනස් කරන්න.")

        if is_logged_in():
            st.success("🔓 ඇඩ්මින් ලෙස පිවිසී ඇත")

    if page == "🤖 සහායකයා":
        page_chat()
    elif page == "📚 පුස්තකාලය":
        page_library()
    elif page == "🔐 ඇඩ්මින්":
        page_admin()


if __name__ == "__main__":
    main()

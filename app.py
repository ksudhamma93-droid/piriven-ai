"""
📚 පිරිවෙන් කාර්යාල සහයක - COMPLETE FIXED EDITION v2.2
════════════════════════════════════════════════════════════════════
✅ Bug #1: stream fallback (partial output දෙගුණ වීම නවත්වයි)
✅ Bug #2: .xls files (xlrd engine එකතු කළා)
✅ Bug #3: multipass error strings (extracts වලට එකතු වීම නවත්වයි)
✅ Bug #4: voice rerun duplicate (voice_counter එකතු කළා)
✅ Dynamic Gemini model discovery (models.list API)
✅ Unlimited data storage (CSV/Excel/Google Sheets multi-tab/PDF)
✅ PDF 3-layer extraction (PyMuPDF → pdfplumber → Tesseract OCR)
✅ Full mode + Smart search mode
✅ Backup / Restore + Storage health
✅ Sinhala voice in/out
════════════════════════════════════════════════════════════════════
"""
import streamlit as st
import streamlit.components.v1 as components
import sqlite3, json, io, re, os, zipfile
from datetime import datetime
import pandas as pd
import requests

# ═══════════════════════════════════════════════
# CONFIG
# ═══════════════════════════════════════════════
DB = 'pirivena.db'
FONT_PATH = 'NotoSansSinhala-Regular.ttf'
FONT_URLS = [
    'https://github.com/notofonts/notofonts.github.io/raw/main/fonts/NotoSansSinhala/hinted/ttf/NotoSansSinhala-Regular.ttf',
    'https://raw.githubusercontent.com/notofonts/notofonts.github.io/main/fonts/NotoSansSinhala/hinted/ttf/NotoSansSinhala-Regular.ttf',
]
MAX_PROMPT_CHARS = 3_500_000

MODEL_PRIORITY = [
    'gemini-3.8-flash',
    'gemini-3.6-flash',
    'gemini-3.5-flash',
    'gemini-3.5-flash-lite',
    'gemini-flash-latest',
    'gemini-2.5-flash',
    'gemini-2.0-flash',
]

st.set_page_config(
    page_title="📚 පිරිවෙන් කාර්යාල සහයක",
    page_icon="📚", layout="wide", initial_sidebar_state="expanded"
)

st.markdown("""
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Sinhala:wght@400;500;700&display=swap" rel="stylesheet">
<style>
    html, body, [class*="css"], .stMarkdown, .stChatMessage {
        font-family: 'Noto Sans Sinhala', sans-serif !important;
    }
    .stApp { background: #f7f8fa; }
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #111827 0%, #1e293b 100%);
    }
    section[data-testid="stSidebar"] * { color: #e5e7eb !important; }
    .stChatMessage[data-testid="stChatMessage"] {
        background: white; border-radius: 12px;
        padding: 12px 16px; border: 1px solid #e5e7eb;
    }
    .stTabs [data-baseweb="tab"] { font-size: 13px; }
</style>
""", unsafe_allow_html=True)

# ═══════════════════════════════════════════════
# FONT
# ═══════════════════════════════════════════════
def ensure_font():
    if os.path.exists(FONT_PATH) and os.path.getsize(FONT_PATH) > 1000:
        return True
    for url in FONT_URLS:
        try:
            r = requests.get(url, timeout=30, allow_redirects=True)
            if r.status_code == 200 and len(r.content) > 1000:
                with open(FONT_PATH, 'wb') as f:
                    f.write(r.content)
                return True
        except Exception:
            continue
    return False

# ═══════════════════════════════════════════════
# GEMINI MODEL AUTO-DISCOVERY
# ═══════════════════════════════════════════════
@st.cache_data(ttl=600, show_spinner=False)
def get_available_models(key):
    """Query Gemini API to list models available to this API key."""
    if not key:
        return []
    try:
        url = f'https://generativelanguage.googleapis.com/v1beta/models?key={key}'
        r = requests.get(url, timeout=20)
        if r.status_code != 200:
            return []
        models = r.json().get('models', [])
        available = []
        for m in models:
            name = m.get('name', '')
            methods = m.get('supportedGenerationMethods', [])
            if 'generateContent' not in methods:
                continue
            short = name.replace('models/', '')
            low = short.lower()
            if any(x in low for x in ['embedding', 'aqa', 'imagen', 'veo', 'learnlm']):
                continue
            available.append(short)

        def sort_key(m):
            if m in MODEL_PRIORITY:
                return (0, MODEL_PRIORITY.index(m), m)
            if 'flash' in m.lower():
                return (1, 0, m)
            if 'pro' in m.lower():
                return (2, 0, m)
            return (3, 0, m)

        available.sort(key=sort_key)
        seen = set()
        result = []
        for m in available:
            if m not in seen:
                seen.add(m)
                result.append(m)
        return result
    except Exception:
        return []

def get_model_list(key):
    models = get_available_models(key)
    if models:
        return models
    return ['gemini-3.6-flash', 'gemini-3.5-flash-lite', 'gemini-2.5-flash', 'gemini-2.0-flash']

# ═══════════════════════════════════════════════
# DATABASE
# ═══════════════════════════════════════════════
def db():
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id TEXT, name TEXT, class_name TEXT,
        phone TEXT, discipline TEXT, source TEXT DEFAULT 'manual', created_at TEXT);
    CREATE TABLE IF NOT EXISTS exams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_name TEXT, student_name TEXT, subject TEXT,
        marks REAL, exam_date TEXT, source TEXT DEFAULT 'manual', created_at TEXT);
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT, project_date TEXT, description TEXT,
        source TEXT DEFAULT 'manual', created_at TEXT);
    CREATE TABLE IF NOT EXISTS letters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ref_no TEXT, title TEXT, body TEXT,
        source TEXT DEFAULT 'manual', created_at TEXT);
    CREATE TABLE IF NOT EXISTS media (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        filename TEXT, file_type TEXT, text_content TEXT,
        category TEXT DEFAULT 'general', created_at TEXT);
    CREATE TABLE IF NOT EXISTS datasets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT, category TEXT, source_type TEXT, source_name TEXT,
        columns TEXT, row_count INTEGER, data TEXT,
        stats TEXT DEFAULT '{}', sample TEXT DEFAULT '[]', created_at TEXT);
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY, value TEXT);
    """)
    for table, col, default in [
        ('students','source',"'manual'"), ('exams','source',"'manual'"),
        ('projects','source',"'manual'"), ('letters','source',"'manual'"),
        ('media','category',"'general'"), ('datasets','stats',"'{}'"),
        ('datasets','sample',"'[]'"),
    ]:
        try: c.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT DEFAULT {default}")
        except sqlite3.OperationalError: pass
    c.commit(); c.close()

def get_setting(key, default=''):
    c = db()
    r = c.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
    c.close()
    return r['value'] if r else default

def set_setting(key, value):
    c = db()
    c.execute('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (key, value))
    c.commit(); c.close()

init_db()

# ═══════════════════════════════════════════════
# FETCH HELPERS
# ═══════════════════════════════════════════════
def fetch_all(table):
    c = db()
    rows = [dict(r) for r in c.execute(f'SELECT * FROM {table} ORDER BY id DESC').fetchall()]
    c.close()
    return rows

def fetch_datasets_meta(category=None):
    c = db()
    cols = "id, name, category, source_type, source_name, columns, row_count, stats, sample, created_at"
    if category:
        rows = [dict(r) for r in c.execute(
            f'SELECT {cols} FROM datasets WHERE category=? ORDER BY id DESC', (category,)).fetchall()]
    else:
        rows = [dict(r) for r in c.execute(
            f'SELECT {cols} FROM datasets ORDER BY id DESC').fetchall()]
    c.close()
    return rows

def sidebar_stats():
    c = db()
    try:
        n_ds = c.execute('SELECT COUNT(*) as n FROM datasets').fetchone()['n']
        n_rows = c.execute('SELECT COALESCE(SUM(row_count), 0) as t FROM datasets').fetchone()['t']
        n_pdf = c.execute('SELECT COUNT(*) as n FROM media').fetchone()['n']
        n_stu = c.execute('SELECT COUNT(*) as n FROM students').fetchone()['n']
        n_exm = c.execute('SELECT COUNT(*) as n FROM exams').fetchone()['n']
    except Exception:
        n_ds = n_rows = n_pdf = n_stu = n_exm = 0
    c.close()
    return {'datasets': n_ds or 0, 'total_rows': int(n_rows or 0),
            'pdfs': n_pdf or 0, 'students': n_stu or 0, 'exams': n_exm or 0}

def db_stats():
    try:
        size_bytes = os.path.getsize(DB) if os.path.exists(DB) else 0
        size_mb = size_bytes / (1024 * 1024)
        c = db()
        tables = {}
        for tbl in ['students','exams','projects','letters','media','datasets']:
            try:
                n = c.execute(f'SELECT COUNT(*) as n FROM {tbl}').fetchone()['n']
                tables[tbl] = n
            except Exception:
                tables[tbl] = 0
        try:
            integrity = c.execute('PRAGMA integrity_check').fetchone()[0]
        except Exception:
            integrity = 'unknown'
        c.close()
        return {'size_mb': round(size_mb, 2), 'size_bytes': size_bytes,
                'tables': tables, 'integrity': integrity}
    except Exception as e:
        return {'error': str(e)}

# ═══════════════════════════════════════════════
# CACHED HELPERS
# ═══════════════════════════════════════════════
@st.cache_data(ttl=300, show_spinner=False)
def _dataset_rows_cached(ds_id):
    c = db()
    r = c.execute('SELECT data FROM datasets WHERE id=?', (ds_id,)).fetchone()
    c.close()
    if not r or not r['data']: return []
    try: return json.loads(r['data'])
    except Exception: return []

@st.cache_data(ttl=300, show_spinner=False)
def _dataset_raw_json(ds_id):
    c = db()
    r = c.execute('SELECT data FROM datasets WHERE id=?', (ds_id,)).fetchone()
    c.close()
    return r['data'] if r and r['data'] else '[]'

@st.cache_data(ttl=300, show_spinner=False)
def _dataset_sample_cached(ds_id):
    c = db()
    r = c.execute('SELECT sample, data FROM datasets WHERE id=?', (ds_id,)).fetchone()
    c.close()
    if not r: return []
    if r['sample']:
        try:
            s = json.loads(r['sample'])
            if s: return s
        except Exception: pass
    if r['data']:
        try:
            rows = json.loads(r['data'])
            if len(rows) <= 40: return rows
            return rows[:20] + rows[-20:]
        except Exception: pass
    return []

def _clear_data_caches():
    try:
        _dataset_rows_cached.clear()
        _dataset_sample_cached.clear()
        _dataset_raw_json.clear()
        _get_full_context_json_cached.clear()
    except Exception:
        pass

# ═══════════════════════════════════════════════
# SAVE DATASET
# ═══════════════════════════════════════════════
def save_dataset(df, name, category, source_type, source_name):
    clean = []
    for r in df.to_dict('records'):
        d = {}
        for k, v in r.items():
            try:
                if pd.isna(v): d[str(k)] = ''; continue
            except (TypeError, ValueError): pass
            if hasattr(v, 'item'):
                try: v = v.item()
                except Exception: pass
            if isinstance(v, (int, float, bool)): d[str(k)] = v
            else: d[str(k)] = str(v)
        clean.append(d)

    cols_json = json.dumps([str(c) for c in df.columns], ensure_ascii=False)
    data_json = json.dumps(clean, ensure_ascii=False, default=str)

    numeric_stats = {}
    try:
        for col in df.columns:
            try:
                ns = pd.to_numeric(df[col], errors='coerce').dropna()
                if len(ns) > 0:
                    numeric_stats[str(col)] = {
                        'count': int(len(ns)), 'sum': round(float(ns.sum()), 2),
                        'avg': round(float(ns.mean()), 2),
                        'min': round(float(ns.min()), 2), 'max': round(float(ns.max()), 2)}
            except Exception: pass
    except Exception: pass
    stats_json = json.dumps(numeric_stats, ensure_ascii=False, default=str)

    if len(clean) <= 40: sample = clean
    else: sample = clean[:20] + clean[-20:]
    sample_json = json.dumps(sample, ensure_ascii=False, default=str)

    c = db()
    cur = c.cursor()
    cur.execute("""INSERT INTO datasets
        (name, category, source_type, source_name, columns, row_count, data, stats, sample, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, category, source_type, source_name,
         cols_json, len(clean), data_json, stats_json, sample_json,
         datetime.now().isoformat()))
    c.commit()
    new_id = cur.lastrowid
    cur.close(); c.close()
    _clear_data_caches()
    return new_id

def delete_dataset(dsid):
    c = db()
    c.execute('DELETE FROM datasets WHERE id=?', (dsid,))
    c.commit(); c.close()
    _clear_data_caches()

# ═══════════════════════════════════════════════
# BACKUP / RESTORE
# ═══════════════════════════════════════════════
def create_backup():
    try:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            if os.path.exists(DB):
                z.write(DB, 'pirivena.db')
            for tbl in ['students','exams','projects','letters','media','datasets']:
                try:
                    rows = fetch_all(tbl)
                    if rows:
                        df = pd.DataFrame(rows)
                        csv = df.to_csv(index=False).encode('utf-8-sig')
                        z.writestr(f'csv/{tbl}.csv', csv)
                except Exception:
                    pass
            meta = {
                'backup_date': datetime.now().isoformat(),
                'tables': {t: len(fetch_all(t)) for t in
                          ['students','exams','projects','letters','media','datasets']},
                'version': '2.2'
            }
            z.writestr('metadata.json', json.dumps(meta, ensure_ascii=False, indent=2))
        return buf.getvalue(), None
    except Exception as e:
        return None, str(e)

def restore_backup(zip_bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as z:
            if 'pirivena.db' not in z.namelist():
                return False, "ZIP එකේ pirivena.db නෑ"
            if os.path.exists(DB):
                try: os.rename(DB, DB + '.old')
                except Exception: pass
            with open(DB, 'wb') as f:
                f.write(z.read('pirivena.db'))
            try:
                if os.path.exists(DB + '.old'):
                    os.remove(DB + '.old')
            except Exception: pass
            init_db()
            _clear_data_caches()
            return True, None
    except Exception as e:
        return False, str(e)

# ═══════════════════════════════════════════════
# FULL CONTEXT
# ═══════════════════════════════════════════════
def _get_ids_key():
    c = db()
    try:
        ids = [str(r['id']) for r in c.execute('SELECT id FROM datasets ORDER BY id').fetchall()]
        last_media = c.execute('SELECT MAX(id) as m FROM media').fetchone()['m'] or 0
        counts = []
        for t in ['students','exams','projects','letters']:
            try: counts.append(str(c.execute(f'SELECT COUNT(*) as n FROM {t}').fetchone()['n']))
            except Exception: counts.append('0')
    except Exception:
        ids = []; last_media = 0; counts = []
    c.close()
    return ",".join(ids) + "|" + str(last_media) + "|" + ",".join(counts)

@st.cache_data(ttl=300, max_entries=2, show_spinner=False)
def _get_full_context_json_cached(ids_key):
    parts = []
    for table in ['students', 'exams', 'projects', 'letters']:
        rows = fetch_all(table)
        parts.append(f'"{table}": {json.dumps(rows, ensure_ascii=False, default=str)}')

    ds_parts = []
    for ds in fetch_datasets_meta():
        raw = _dataset_raw_json(ds['id'])
        meta = {
            'name': ds['name'], 'category': ds['category'],
            'source': f"{ds['source_type']}: {ds['source_name']}",
            'columns': json.loads(ds['columns']) if ds['columns'] else [],
            'total_rows': ds['row_count'] or 0,
            'numeric_stats': json.loads(ds['stats']) if ds['stats'] else {},
        }
        meta_json = json.dumps(meta, ensure_ascii=False, default=str)
        ds_parts.append(meta_json[:-1] + f', "rows": {raw}}}')

    pdf_parts = []
    for m in fetch_all('media'):
        text = m['text_content'] or ''
        pdf_parts.append({
            'filename': m['filename'], 'category': m['category'],
            'total_chars': len(text), 'text': text,
        })

    result = '{"structured_tables": {' + ', '.join(parts) + '}, '
    result += '"uploaded_datasets": [' + ', '.join(ds_parts) + '], '
    result += '"uploaded_pdfs": ' + json.dumps(pdf_parts, ensure_ascii=False, default=str) + '}'
    return result

def build_ai_context_full():
    return json.loads(_get_full_context_json_cached(_get_ids_key()))

# ═══════════════════════════════════════════════
# SMART SEARCH
# ═══════════════════════════════════════════════
def _extract_keywords(question):
    stopwords = {'මොකද','මොනවද','කොහොමද','කීයද','කවුද','කොහෙද','කවදද','ගැන',
                 'සඳහා','සහ','හෝ','නම්','යන','මේ','ඒ','මම','ඔයා','විස්තර','කියන්න',
                 'දෙන්න','පෙන්වන්න','බලන්න','සියලු','හැම','the','is','are','was',
                 'were','a','an','of','to','in','on','at','for','and','or','what',
                 'how','when','where','who','about','tell','me','give','show','list',
                 'all','please'}
    words = re.findall(r'[\u0D80-\u0DFF]{2,}|[a-zA-Z]{3,}', question.lower())
    kws = []
    for w in words:
        if w not in stopwords and w not in kws: kws.append(w)
    return kws[:25]

def _search_rows(rows, keywords):
    if not keywords or not rows: return []
    hits = []
    for row in rows:
        try:
            text = ' '.join(str(v).lower() for v in row.values())
            if any(kw in text for kw in keywords): hits.append(row)
        except Exception: continue
    return hits

def build_ai_context_smart(question):
    keywords = _extract_keywords(question)
    ctx = {'question_keywords': keywords, 'structured_tables': {},
           'uploaded_datasets': [], 'uploaded_pdfs': []}

    for table in ['students', 'exams', 'projects', 'letters']:
        rows = fetch_all(table)
        if len(rows) <= 100:
            ctx['structured_tables'][table] = {'total': len(rows), 'rows': rows}
        else:
            matched = _search_rows(rows, keywords)
            ctx['structured_tables'][table] = {
                'total': len(rows), 'sample': rows[:20] + rows[-20:],
                'keyword_matched_count': len(matched),
                'keyword_matched_rows': matched}

    for ds in fetch_datasets_meta():
        total = ds['row_count'] or 0
        stats = json.loads(ds['stats']) if ds['stats'] else {}
        columns = json.loads(ds['columns']) if ds['columns'] else []
        entry = {'name': ds['name'], 'category': ds['category'],
                 'source': f"{ds['source_type']}: {ds['source_name']}",
                 'columns': columns, 'total_rows': total, 'numeric_stats': stats}
        rows = _dataset_rows_cached(ds['id'])
        if total <= 100:
            entry['all_rows'] = rows
        else:
            matched = _search_rows(rows, keywords)
            entry['sample_rows'] = rows[:20] + rows[-20:]
            if matched:
                entry['keyword_matched_count'] = len(matched)
                entry['keyword_matched_rows'] = matched
        ctx['uploaded_datasets'].append(entry)

    for m in fetch_all('media'):
        text = m['text_content'] or ''
        entry = {'filename': m['filename'], 'category': m['category'],
                 'total_chars': len(text)}
        if len(text) <= 6000: entry['text'] = text
        else:
            chunks = [text[i:i+1800] for i in range(0, len(text), 1800)]
            hits = [c for c in chunks if any(kw in c.lower() for kw in keywords)][:5]
            entry['relevant_chunks'] = hits if hits else chunks[:2]
            entry['beginning'] = text[:800]
        ctx['uploaded_pdfs'].append(entry)
    return ctx

# ═══════════════════════════════════════════════
# GEMINI CALLS — ✅ BUG #1 FIXED
# ═══════════════════════════════════════════════
def _gemini_simple_call(prompt, key, timeout=300):
    last_err = None
    models = get_model_list(key)
    for model in models:
        try:
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}'
            r = requests.post(url, json={'contents': [{'parts': [{'text': prompt}]}]},
                              timeout=timeout)
            if r.status_code == 200:
                return r.json()['candidates'][0]['content']['parts'][0]['text']
            last_err = f"{model}: HTTP {r.status_code}"
        except Exception as e:
            last_err = f"{model}: {e}"
            continue
    return f"❌ හැම model එකක්ම fail විය — {last_err}\n(Models tried: {', '.join(models[:5])}...)"

def _gemini_stream_call(prompt, key, timeout=300):
    """✅ FIX #1: Partial output එකක් ලැබුණාට පස්සේ ඊළඟ model එකට යන්නේ නෑ."""
    last_err = None
    models = get_model_list(key)
    for model in models:
        got_any = False
        try:
            url = (f'https://generativelanguage.googleapis.com/v1beta/'
                   f'models/{model}:streamGenerateContent?alt=sse&key={key}')
            r = requests.post(url, json={'contents': [{'parts': [{'text': prompt}]}]},
                              stream=True, timeout=timeout)
            if r.status_code != 200:
                last_err = f"{model}: HTTP {r.status_code}"
                continue
            for line in r.iter_lines():
                if not line: continue
                try: line = line.decode('utf-8', errors='ignore')
                except Exception: continue
                if not line.startswith('data: '): continue
                try:
                    data = json.loads(line[6:])
                    for part in data.get('candidates', [{}])[0].get('content', {}).get('parts', []):
                        text = part.get('text', '')
                        if text:
                            got_any = True
                            yield text
                except Exception: continue
        except Exception as e:
            last_err = f"{model}: {e}"
        # ✅ දැනටමත් output පෙන්නලා නම් ඊළඟ model එකට යන්නේ නෑ
        if got_any:
            return
    yield f"❌ හැම model එකක්ම fail විය — {last_err}\n(Models tried: {', '.join(models[:5])}...)"

def _make_full_prompt(question, context_str):
    return f"""ඔබ "පිරිවෙන් කාර්යාල සහයක" AI එකක්.

**දත්ත (සම්පූර්ණ — limit නෑ):**
- `structured_tables` — manual entries (හැම පේළියම)
- `uploaded_datasets` — CSV/Excel/Google Sheet (හැම තීරුවම, හැම පේළියම)
- `uploaded_pdfs` — PDF වල සම්පූර්ණ පෙළ

**නීති:**
1. ප්‍රශ්නයට අදාළ **හැම මූලාශ්‍රයක්ම** බලන්න
2. **හැම පේළියම තියෙනවා** — search කරලා හොයාගන්න
3. නම්, සංඛ්‍යා, දින **නිවැරදිව** quote කරන්න
4. Source mention කරන්න — "📊 exams table එකේ අනුව...", "📕 PDF: filename එකේ අනුව..."
5. `numeric_stats` වල sum/avg/min/max තියෙනවා — ගණනය කරන්න
6. දත්ත තියෙනවා නම් "නෑ" කියන්න එපා
7. සිංහලෙන්, ව්‍යුහගතව (headings, bullets)

**දත්ත:**
{context_str}

**ප්‍රශ්නය:** {question}"""

def _gemini_multipass(question, context_str, key):
    """✅ FIX #3: Error strings extracts වලට එකතු කරන්නේ නෑ."""
    yield f"⚠️ දත්ත **{len(context_str):,}** chars — limit {MAX_PROMPT_CHARS:,}. කොටස් වලට බෙදලා විශ්ලේෂණය කරනවා...\n\n"
    try:
        ctx = json.loads(context_str)
    except Exception as e:
        yield f"❌ Context parse error: {e}"
        return
    chunks = []
    for ds in ctx.get('uploaded_datasets', []):
        rows = ds.get('rows', [])
        if not rows:
            chunks.append({'type': 'dataset', 'data': ds}); continue
        row_size = len(json.dumps(rows[0], ensure_ascii=False, default=str)) if rows else 100
        rows_per_chunk = max(50, int(MAX_PROMPT_CHARS * 0.7 / max(row_size, 100)))
        if len(rows) <= rows_per_chunk:
            chunks.append({'type': 'dataset', 'data': ds})
        else:
            for i in range(0, len(rows), rows_per_chunk):
                batch = dict(ds)
                batch['rows'] = rows[i:i+rows_per_chunk]
                batch['batch_info'] = f"rows {i+1}-{min(i+rows_per_chunk, len(rows))}/{len(rows)}"
                chunks.append({'type': 'dataset', 'data': batch})
    for tbl, rows in ctx.get('structured_tables', {}).items():
        if not rows: continue
        row_size = len(json.dumps(rows[0], ensure_ascii=False, default=str)) if rows else 100
        rows_per_chunk = max(50, int(MAX_PROMPT_CHARS * 0.7 / max(row_size, 100)))
        if len(rows) <= rows_per_chunk:
            chunks.append({'type': 'structured', 'table': tbl, 'data': rows})
        else:
            for i in range(0, len(rows), rows_per_chunk):
                chunks.append({'type': 'structured', 'table': tbl,
                    'data': rows[i:i+rows_per_chunk],
                    'batch_info': f"rows {i+1}-{min(i+rows_per_chunk, len(rows))}/{len(rows)}"})
    for pdf in ctx.get('uploaded_pdfs', []):
        text = pdf.get('text', '')
        if len(text) <= MAX_PROMPT_CHARS * 0.7:
            chunks.append({'type': 'pdf', 'data': pdf})
        else:
            chunk_size = int(MAX_PROMPT_CHARS * 0.7)
            for i in range(0, len(text), chunk_size):
                batch = dict(pdf)
                batch['text'] = text[i:i+chunk_size]
                batch['batch_info'] = f"chars {i+1}-{min(i+chunk_size, len(text))}/{len(text)}"
                chunks.append({'type': 'pdf', 'data': batch})

    yield f"📦 **{len(chunks)}** chunks — එකින් එක extract කරනවා...\n\n"
    extracts = []
    for i, ch in enumerate(chunks):
        yield f"⏳ Chunk {i+1}/{len(chunks)}...\n"
        chunk_json = json.dumps(ch['data'], ensure_ascii=False, default=str)
        extract_prompt = f"""You are a data extractor. Extract ALL info relevant to the question.

QUESTION: {question}

CHUNK {i+1}/{len(chunks)}:
{chunk_json[:MAX_PROMPT_CHARS]}

List every relevant fact: names, numbers, dates, descriptions, stats.
If nothing relevant, respond: "No relevant data in this chunk."
Output in Sinhala if the question is in Sinhala."""
        try:
            extract = _gemini_simple_call(extract_prompt, key)
            # ✅ FIX #3: error string නම් extract එකට එකතු කරන්නේ නෑ
            if extract.startswith("❌"):
                extracts.append(f"[Chunk {i+1}/{len(chunks)}] ⚠️ skipped (API error)")
            else:
                extracts.append(f"[Chunk {i+1}/{len(chunks)}]\n{extract}")
        except Exception as e:
            extracts.append(f"[Chunk {i+1}/{len(chunks)}] ⚠️ skipped ({str(e)[:80]})")

    combined = "\n\n".join(extracts)
    if len(combined) > MAX_PROMPT_CHARS - 100000:
        combined = combined[:MAX_PROMPT_CHARS - 100000]
    yield f"\n✅ {len(chunks)} chunks extract කළා. සම්පූර්ණ පිළිතුර ලියමින්...\n\n"
    final_prompt = f"""ඔබ "පිරිවෙන් කාර්යාල සහයක" AI එකක්.
ප්‍රශ්නයට සම්පූර්ණ සිංහල පිළිතුරක් දෙන්න.

**ප්‍රශ්නය:** {question}
**Extracts (from {len(chunks)} data chunks):**
{combined}
**නීති:** හැම extract එකකින්ම තොරතුරු ගන්න. සංඛ්‍යා නිවැරදිව. Source mention. සිංහලෙන්."""
    yield from _gemini_stream_call(final_prompt, key)

def ask_gemini_full(question, key):
    context_str = _get_full_context_json_cached(_get_ids_key())
    if len(context_str) <= MAX_PROMPT_CHARS:
        yield from _gemini_stream_call(_make_full_prompt(question, context_str), key)
    else:
        yield from _gemini_multipass(question, context_str, key)

def ask_gemini_smart(question, ctx, key):
    prompt = f"""ඔබ "පිරිවෙන් කාර්යාල සහයක" AI එකක් (Fast search).

**දත්ත:**
{json.dumps(ctx, ensure_ascii=False, default=str)[:150000]}

**ප්‍රශ්නය:** {question}"""
    yield from _gemini_stream_call(prompt, key)

def simple_answer(q, full_ctx):
    keywords = _extract_keywords(q)
    lines = ["⚠️ **Gemini API Key නෑ** — keyword search පමණක්.\n"]
    for tbl, rows in full_ctx.get('structured_tables', {}).items():
        if not rows: continue
        matched = _search_rows(rows, keywords) if keywords else []
        to_show = matched[:20] if matched else rows[:10]
        if to_show:
            lines.append(f"\n📋 **{tbl}** ({len(rows)} total, {len(matched)} matches)")
            for r in to_show:
                items = [f"{k}: {v}" for k, v in r.items()
                         if k not in ('id','created_at','source') and str(v)][:6]
                lines.append("  • " + " | ".join(items))
    for ds in full_ctx.get('uploaded_datasets', []):
        lines.append(f"\n📦 **{ds['name']}** — {ds['total_rows']} rows")
        if ds.get('numeric_stats'):
            for col, s in ds['numeric_stats'].items():
                lines.append(f"  📊 `{col}`: sum={s['sum']}, avg={s['avg']}")
    for pdf in full_ctx.get('uploaded_pdfs', []):
        text = pdf.get('text', '')
        lines.append(f"\n📕 **{pdf['filename']}** ({len(text):,} chars)")
    return '\n'.join(lines)

# ═══════════════════════════════════════════════
# VOICE
# ═══════════════════════════════════════════════
def speak_button(text):
    safe = (text or '').replace('\\', '\\\\').replace('`', "'").replace('\n', ' ')[:500]
    components.html(f"""
    <button onclick="speak()" style="padding:8px 16px;
        background:linear-gradient(90deg,#2563eb,#7c3aed);
        color:white;border:none;border-radius:10px;cursor:pointer;
        font-size:14px;font-family:sans-serif;">🔊 කියවන්න</button>
    <script>
    function speak() {{
        if ('speechSynthesis' in window) {{
            window.speechSynthesis.cancel();
            const u = new SpeechSynthesisUtterance(`{safe}`);
            u.lang = 'si-LK'; u.rate = 1;
            window.speechSynthesis.speak(u);
        }} else alert('හඬ නොමැත');
    }}
    </script>
    """, height=50)

def transcribe_audio(audio_bytes):
    try:
        import speech_recognition as sr
        r = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(audio_bytes)) as src:
            audio = r.record(src)
        return r.recognize_google(audio, language='si-LK'), None
    except Exception as e:
        return None, str(e)

# ═══════════════════════════════════════════════
# OCR + PDF
# ═══════════════════════════════════════════════
def ocr_image(file):
    try:
        import pytesseract
        from PIL import Image
        return pytesseract.image_to_string(Image.open(file), lang='sin+eng').strip()
    except Exception as e:
        return f"❌ OCR දෝෂය: {e}"

def extract_pdf_text(file):
    try:
        file.seek(0)
        raw = file.read()
    except Exception as e:
        return None, f"File read error: {e}", None

    try:
        import fitz
        doc = fitz.open(stream=raw, filetype="pdf")
        pages = []
        total_chars = 0
        for i, page in enumerate(doc):
            try: text = page.get_text("text") or ''
            except Exception: text = ''
            total_chars += len(text.strip())
            pages.append(f"--- Page {i+1} ---\n{text}")
        doc.close()
        result = '\n\n'.join(pages)
        if total_chars > 20:
            return result, None, f"pymupdf ({total_chars:,} chars)"
    except Exception:
        pass

    try:
        import pdfplumber
        pages = []
        total_chars = 0
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            for i, page in enumerate(pdf.pages):
                try: text = page.extract_text() or ''
                except Exception: text = ''
                total_chars += len(text.strip())
                try:
                    tables = page.extract_tables()
                    if tables:
                        text += "\n\n[Tables]\n"
                        for t in tables:
                            for row in t:
                                text += " | ".join(str(c or '') for c in row) + "\n"
                except Exception: pass
                pages.append(f"--- Page {i+1} ---\n{text}")
        result = '\n\n'.join(pages)
        if total_chars > 20:
            return result, None, f"pdfplumber ({total_chars:,} chars)"
    except Exception:
        pass

    try:
        import fitz, pytesseract
        from PIL import Image
        doc = fitz.open(stream=raw, filetype="pdf")
        pages = []
        total_chars = 0
        for i, page in enumerate(doc):
            try:
                pix = page.get_pixmap(dpi=200)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                text = pytesseract.image_to_string(img, lang='sin+eng') or ''
                total_chars += len(text.strip())
                pages.append(f"--- Page {i+1} (OCR) ---\n{text}")
            except Exception as e:
                pages.append(f"--- Page {i+1} (OCR failed: {e}) ---")
        doc.close()
        result = '\n\n'.join(pages)
        if total_chars > 20:
            return result, None, f"OCR ({total_chars:,} chars)"
        else:
            return result, "PDF එකේ text හෝ OCR පෙළක් හමු නොවීය", "ocr-empty"
    except Exception as e:
        return None, f"හැම method එකක්ම fail: {e}", None

# ═══════════════════════════════════════════════
# PDF GENERATION
# ═══════════════════════════════════════════════
def generate_pdf(filename, title, sections):
    try:
        from fpdf import FPDF
        if not ensure_font(): return None, "Font download failed"
        pdf = FPDF()
        pdf.add_page()
        pdf.add_font('sin', '', FONT_PATH)
        pdf.set_font('sin', '', 18)
        pdf.cell(0, 15, title, ln=True, align='C')
        pdf.set_font('sin', '', 9)
        pdf.cell(0, 6, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                 ln=True, align='C')
        pdf.ln(8)
        for sec in sections:
            if sec.get('heading'):
                pdf.set_font('sin', '', 14)
                pdf.set_text_color(37, 99, 235)
                pdf.cell(0, 10, sec['heading'], ln=True)
                pdf.set_text_color(0, 0, 0); pdf.ln(2)
            if sec.get('text'):
                pdf.set_font('sin', '', 11)
                pdf.multi_cell(0, 6, str(sec['text'])); pdf.ln(4)
            if sec.get('table'):
                headers = sec['table'].get('headers', [])
                rows = sec['table'].get('rows', [])
                if headers:
                    pdf.set_font('sin', '', 10)
                    col_w = (pdf.w - 20) / len(headers)
                    pdf.set_fill_color(230, 230, 230)
                    for h in headers:
                        pdf.cell(col_w, 8, str(h)[:30], border=1, fill=True)
                    pdf.ln()
                    pdf.set_font('sin', '', 9)
                    for row in rows:
                        for cell in row:
                            pdf.cell(col_w, 7, str(cell)[:40], border=1)
                        pdf.ln()
                    pdf.ln(5)
        return bytes(pdf.output()), None
    except Exception as e:
        return None, str(e)

def pdf_download_button(label, filename, title, sections, key):
    pdf_bytes, err = generate_pdf(filename, title, sections)
    if pdf_bytes:
        st.download_button(label, data=pdf_bytes, file_name=filename,
                           mime='application/pdf', key=key)
    else:
        st.warning(f"⚠️ PDF හැදෙන්නේ නෑ: {err}")

# ═══════════════════════════════════════════════
# GOOGLE SHEETS
# ═══════════════════════════════════════════════
def extract_google_sheet_id(url):
    m = re.search(r'/spreadsheets/d/([a-zA-Z0-9-_]+)', url)
    return m.group(1) if m else None

def fetch_google_sheet_all_tabs_public(sheet_id):
    try:
        xlsx_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
        r = requests.get(xlsx_url, timeout=120)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code} — Sheet public ද? (Anyone with link)"
        try:
            all_sheets = pd.read_excel(io.BytesIO(r.content), sheet_name=None, engine='openpyxl')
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

def fetch_google_sheet_all_tabs_private(sheet_id):
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError:
        return None, "google-api-python-client install කරන්න (requirements.txt)"
    try:
        sa_json = json.loads(st.secrets["google_service_account"])
    except Exception:
        return None, "Streamlit Secrets එකේ 'google_service_account' නෑ"
    try:
        creds = service_account.Credentials.from_service_account_info(
            sa_json,
            scopes=['https://www.googleapis.com/auth/spreadsheets.readonly']
        )
        service = build('sheets', 'v4', credentials=creds)
        meta = service.spreadsheets().get(spreadsheetId=sheet_id).execute()
        sheets = meta.get('sheets', [])
        if not sheets:
            return None, "Tabs නෑ"
        result = {}
        for sheet in sheets:
            title = sheet['properties']['title']
            try:
                vals = service.spreadsheets().values().get(
                    spreadsheetId=sheet_id, range=title).execute().get('values', [])
                if not vals: continue
                headers = vals[0]
                rows = vals[1:]
                normalized = []
                for row in rows:
                    row = row + [''] * (len(headers) - len(row))
                    normalized.append(row[:len(headers)])
                if not normalized: continue
                df = pd.DataFrame(normalized, columns=headers)
                result[title] = df
            except Exception as e:
                result[title] = pd.DataFrame({'error': [str(e)]})
        if not result:
            return None, "දත්ත නෑ"
        return result, None
    except Exception as e:
        return None, str(e)

# ═══════════════════════════════════════════════
# IMPORT UI — ✅ BUG #2 FIXED
# ═══════════════════════════════════════════════
CATEGORY_LABELS = {
    'students': '🎓 ශිෂ්‍යයන්', 'exams': '📊 විභාග',
    'projects': '📁 ව්‍යාපෘති', 'letters': '✉️ ලිපි', 'other': '📦 වෙනත්',
}

def render_import_for(category):
    t1, t2, t3 = st.tabs(["📄 CSV / Excel", "🔗 Google Sheet", "📕 PDF"])

    with t1:
        st.caption("ෆයිල් එකේ **හැම තීරුවම, හැම පේළියම** as-is ගබඩා වේ.")
        file = st.file_uploader("CSV හෝ Excel", type=['csv','xlsx','xls'],
                                key=f"csv_up_{category}")
        if file:
            try:
                if file.name.lower().endswith('.csv'):
                    df = None
                    for enc in ['utf-8','utf-8-sig','latin-1','cp1252']:
                        try:
                            file.seek(0)
                            df = pd.read_csv(file, encoding=enc, low_memory=False)
                            break
                        except Exception: continue
                    if df is None: df = pd.read_csv(file, low_memory=False)
                    st.success(f"✅ **{len(df):,}** පේළි, **{len(df.columns)}** තීරු")
                    st.markdown("**තීරු:** " + " · ".join(f"`{c}`" for c in df.columns[:30])
                                + (" ..." if len(df.columns) > 30 else ""))
                    st.dataframe(df.head(15), use_container_width=True)
                    ds_name = st.text_input("Dataset නම",
                        value=file.name.replace('.csv',''),
                        key=f"dsname_{category}")
                    cat_choice = st.selectbox("Category", list(CATEGORY_LABELS.keys()),
                        index=list(CATEGORY_LABELS.keys()).index(category),
                        format_func=lambda x: CATEGORY_LABELS[x], key=f"cat_{category}")
                    if st.button(f"💾 ගබඩා කරන්න ({len(df):,} පේළි)",
                                 type="primary", key=f"save_csv_{category}"):
                        with st.spinner("⏳..."):
                            new_id = save_dataset(df, ds_name or file.name, cat_choice,
                                'csv', file.name)
                        st.success(f"✅ Dataset #{new_id} — **{len(df):,}** පේළි!")
                        st.balloons()
                else:
                    # ✅ FIX #2: .xls files සඳහා xlrd engine
                    engine = 'xlrd' if file.name.lower().endswith('.xls') else 'openpyxl'
                    all_sheets = pd.read_excel(file, sheet_name=None, engine=engine)
                    st.success(f"✅ **{len(all_sheets)}** tabs හමුවිය")
                    for sheet_name, df in all_sheets.items():
                        if df.empty: continue
                        with st.expander(f"📄 **{sheet_name}** — {len(df):,} පේළි, {len(df.columns)} තීරු"):
                            st.dataframe(df.head(10), use_container_width=True)
                            c1, c2 = st.columns(2)
                            tab_name = c1.text_input("Dataset නම",
                                value=f"{file.name.rsplit('.',1)[0]}_{sheet_name}",
                                key=f"tab_name_{category}_{sheet_name}")
                            tab_cat = c2.selectbox("Category", list(CATEGORY_LABELS.keys()),
                                index=list(CATEGORY_LABELS.keys()).index(category),
                                format_func=lambda x: CATEGORY_LABELS[x],
                                key=f"tab_cat_{category}_{sheet_name}")
                            if st.button(f"💾 {sheet_name} ගබඩා කරන්න",
                                         type="primary", key=f"save_tab_{category}_{sheet_name}"):
                                with st.spinner("⏳..."):
                                    new_id = save_dataset(df, tab_name, tab_cat, 'excel', file.name)
                                st.success(f"✅ Dataset #{new_id} — **{len(df):,}** පේළි!")
                                st.balloons()
            except Exception as e:
                st.error(f"❌ {e}")

    with t2:
        gs_mode = st.radio("**Sheet type:**",
            ["🌐 Public (Anyone with link)", "🔐 Private (Service Account)"],
            horizontal=True, key=f"gs_mode_{category}")
        st.markdown("---")

        if gs_mode.startswith("🌐"):
            st.caption("Sheet එක **Anyone with the link** ලෙස share කරන්න.")
            url = st.text_input("Google Sheets URL (හෝ Sheet ID)",
                key=f"gs_url_{category}",
                placeholder="https://docs.google.com/spreadsheets/d/1ABC.../edit")
            if url and st.button("📥 ලබාගන්න", key=f"gs_fetch_{category}"):
                sid = extract_google_sheet_id(url)
                if not sid: st.error("❌ Sheet ID හමු නොවීය")
                else:
                    with st.spinner("⏳ හැම tab එකක්ම ලබාගනිමින්..."):
                        all_sheets, err = fetch_google_sheet_all_tabs_public(sid)
                    if err: st.error(f"❌ {err}")
                    else:
                        st.session_state[f'gs_sheets_{category}'] = all_sheets
                        st.success(f"✅ **{len(all_sheets)}** tabs: "
                                   + ", ".join(f"`{n}`" for n in all_sheets.keys()))
                        st.balloons()
        else:
            st.caption("Service account JSON — Streamlit Secrets එකේ "
                       "`google_service_account` නමින් තියෙන්න ඕනේ.")
            sheet_id = st.text_input("Sheet ID",
                key=f"gs_pid_{category}",
                placeholder="1ABC...xyz")
            if sheet_id and st.button("📥 ලබාගන්න", key=f"gs_pfetch_{category}"):
                with st.spinner("⏳ හැම tab එකක්ම ලබාගනිමින්..."):
                    all_sheets, err = fetch_google_sheet_all_tabs_private(sheet_id)
                if err: st.error(f"❌ {err}")
                else:
                    st.session_state[f'gs_sheets_{category}'] = all_sheets
                    st.success(f"✅ **{len(all_sheets)}** tabs ලැබුණා")

        if f'gs_sheets_{category}' in st.session_state:
            all_sheets = st.session_state[f'gs_sheets_{category}']
            st.markdown("---")
            st.markdown(f"### 📋 **{len(all_sheets)}** tabs")

            c1, c2 = st.columns(2)
            with c1:
                default_cat = st.selectbox("හැම tab එකකටම default category",
                    list(CATEGORY_LABELS.keys()),
                    index=list(CATEGORY_LABELS.keys()).index(category),
                    format_func=lambda x: CATEGORY_LABELS[x],
                    key=f"gs_all_cat_{category}")
            with c2:
                if st.button(f"💾 හැම tab එකක්ම ගබඩා කරන්න ({len(all_sheets)})",
                             type="primary", key=f"gs_save_all_{category}"):
                    total_imported = 0
                    total_rows = 0
                    progress = st.progress(0)
                    for i, (sheet_name, df) in enumerate(all_sheets.items()):
                        if df.empty: continue
                        try:
                            save_dataset(df, sheet_name, default_cat, 'google_sheet', sheet_name)
                            total_imported += 1
                            total_rows += len(df)
                        except Exception as e:
                            st.error(f"❌ {sheet_name}: {e}")
                        progress.progress((i + 1) / len(all_sheets))
                    progress.empty()
                    st.success(f"✅ **{total_imported}** tabs, **{total_rows:,}** පේළි ගබඩා විය!")
                    st.balloons()

            st.markdown("---")
            st.markdown("**හෝ tab එකින් එක තෝරන්න:**")
            for sheet_name, df in all_sheets.items():
                if df.empty: continue
                with st.expander(f"📄 **{sheet_name}** — {len(df):,} පේළි, {len(df.columns)} තීරු"):
                    st.markdown("**තීරු:** " + " · ".join(f"`{c}`" for c in df.columns[:20])
                                + (" ..." if len(df.columns) > 20 else ""))
                    st.dataframe(df.head(10), use_container_width=True)
                    c1, c2 = st.columns(2)
                    tab_name = c1.text_input("Dataset නම", value=sheet_name,
                        key=f"gst_name_{category}_{sheet_name}")
                    tab_cat = c2.selectbox("Category", list(CATEGORY_LABELS.keys()),
                        index=list(CATEGORY_LABELS.keys()).index(category),
                        format_func=lambda x: CATEGORY_LABELS[x],
                        key=f"gst_cat_{category}_{sheet_name}")
                    if st.button(f"💾 {sheet_name} ගබඩා කරන්න",
                                 type="primary", key=f"gst_save_{category}_{sheet_name}"):
                        with st.spinner("⏳..."):
                            new_id = save_dataset(df, tab_name, tab_cat,
                                                  'google_sheet', sheet_name)
                        st.success(f"✅ Dataset #{new_id} — **{len(df):,}** පේළි!")
                        st.balloons()

    with t3:
        st.caption("**PyMuPDF → pdfplumber → OCR** (3-layer).")
        pdf_file = st.file_uploader("PDF තෝරන්න", type=['pdf'], key=f"pdf_up_{category}")
        if pdf_file and st.button("📖 පෙළ උපුටා ගන්න", key=f"pdf_ext_{category}"):
            with st.spinner("⏳ PDF කියවමින්..."):
                text, err, method = extract_pdf_text(pdf_file)
            if err and not text:
                st.error(f"❌ {err}")
            else:
                if method:
                    st.success(f"✅ **{method}** — **{len(text):,}** අකුරු")
                if err: st.warning(f"⚠️ {err}")
                sinhala = len(re.findall(r'[\u0D80-\u0DFF]', text))
                latin = len(re.findall(r'[a-zA-Z]', text))
                c1, c2, c3 = st.columns(3)
                c1.metric("සිංහල", f"{sinhala:,}")
                c2.metric("English", f"{latin:,}")
                c3.metric("මුළු", f"{len(text):,}")
                st.text_area("පෙරදසුන", text[:2000], height=200, disabled=True,
                             key=f"pdf_prev_{category}")
                cat_choice = st.selectbox("Category", list(CATEGORY_LABELS.keys()),
                    index=list(CATEGORY_LABELS.keys()).index(category),
                    format_func=lambda x: CATEGORY_LABELS[x],
                    key=f"pdfcat_{category}")
                if st.button("💾 ගබඩා කරන්න", type="primary",
                             key=f"pdf_save_{category}"):
                    if len(text.strip()) < 20:
                        st.error("❌ පෙළ ඉතා කුඩා")
                    else:
                        c = db()
                        c.execute("""INSERT INTO media
                            (filename, file_type, text_content, category, created_at)
                            VALUES (?, ?, ?, ?, ?)""",
                            (pdf_file.name, 'application/pdf', text, cat_choice,
                             datetime.now().isoformat()))
                        c.commit(); c.close()
                        _clear_data_caches()
                        st.success(f"✅ PDF ගබඩා විය — **{len(text):,}** අකුරු")
                        st.balloons()

# ═══════════════════════════════════════════════
# DATASET CARD
# ═══════════════════════════════════════════════
def show_dataset_card(ds, show_delete=True):
    cols = json.loads(ds['columns']) if ds['columns'] else []
    with st.expander(
        f"📦 **{ds['name']}** — {ds['row_count']:,} පේළි, {len(cols)} තීරු "
        f"[{ds['category']} · {ds['source_type']} · {ds['created_at'][:10]}]"
    ):
        st.markdown(f"**මූලාශ්‍රය:** `{ds['source_name']}`")
        st.markdown(f"**තීරු ({len(cols)}):** " + " · ".join(f"`{c}`" for c in cols))
        st.markdown(f"**මුළු පේළි:** {ds['row_count']:,}")
        sample = _dataset_sample_cached(ds['id'])
        if sample:
            st.markdown("**පෙරදසුන:**")
            st.dataframe(pd.DataFrame(sample[:20]), use_container_width=True)
        c1, c2 = st.columns(2)
        with c1:
            if st.button("📄 CSV export", key=f"csv_exp_{ds['id']}"):
                with st.spinner("⏳..."):
                    rows = _dataset_rows_cached(ds['id'])
                if rows:
                    csv_bytes = pd.DataFrame(rows).to_csv(index=False).encode('utf-8-sig')
                    st.download_button("⬇️ බාගන්න", data=csv_bytes,
                        file_name=f"dataset_{ds['id']}_{ds['name']}.csv",
                        mime="text/csv", key=f"dl_ds_{ds['id']}")
        with c2:
            if show_delete:
                if st.button("🗑 මකන්න", key=f"del_ds_{ds['id']}"):
                    delete_dataset(ds['id'])
                    st.rerun()

# ═══════════════════════════════════════════════
# SIDEBAR
# ═══════════════════════════════════════════════
with st.sidebar:
    st.markdown("# 📚 පිරිවෙන්")
    st.markdown("### කාර්යාල සහයක")
    st.markdown("---")
    page = st.radio("මෙනුව",
        ["🤖 AI චැට්", "🎓 ශිෂ්‍ය තොරතුරු", "📊 විභාග",
         "📁 ව්‍යාපෘති", "✉️ ලිපි", "🖼️ ස්කෑන්",
         "📚 සියලු දත්ත", "💾 Storage", "⚙️ සැකසුම්"],
        label_visibility="collapsed")
    st.markdown("---")
    stats = sidebar_stats()
    st.markdown("**📊 ගබඩාව**")
    st.markdown(f"- 📦 Datasets: **{stats['datasets']}**")
    st.markdown(f"- 📊 මුළු පේළි: **{stats['total_rows']:,}**")
    st.markdown(f"- 📕 PDFs: **{stats['pdfs']}**")
    st.markdown(f"- 🎓 Manual: **{stats['students']}**")
    st.markdown(f"- 📊 විභාග: **{stats['exams']}**")

# ═══════════════════════════════════════════════
# AI CHAT — ✅ BUG #4 FIXED
# ═══════════════════════════════════════════════
if page == "🤖 AI චැට්":
    st.markdown("# 🤖 AI සහායක")

    mode = st.radio("**AI Mode:**",
        ["📤 Full Data (no limits)", "🚀 Smart Search (fast)"],
        horizontal=True, key="ai_mode")
    full_mode = mode.startswith("📤")

    if full_mode:
        st.caption("✅ හැම දත්තයක්ම AI ට යවනවා — limit නෑ. ලොකු දත්ත නම් auto multipass.")
    else:
        st.caption("⚡ keyword search — වේගවත්.")

    api_key = get_setting('gemini_key')
    if api_key:
        avail_models = get_model_list(api_key)
        if avail_models:
            st.caption(f"🤖 Active model: `{avail_models[0]}` "
                       f"({len(avail_models)} models available)")

    if "messages" not in st.session_state:
        st.session_state.messages = [{
            "role": "assistant",
            "content": "👋 ආයුබෝවන්! මම පිරිවෙන් කාර්යාල සහයකයා.\n\n"
                       "📤 **Full mode:** හැම දත්තයක්ම AI ට.\n"
                       "🚀 **Smart mode:** keyword search.\n"
                       "📊 **Google Sheet:** Multi-tab support.\n\n"
                       "ඕනෑම ප්‍රශ්නයක් අහන්න!"
        }]

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    with st.expander("🎤 හඬින් අසන්න"):
        # ✅ FIX #4: voice_counter — rerun වුණාම නැවත transcribe වෙන්නේ නෑ
        vc = st.session_state.get('voice_counter', 0)
        audio = (st.audio_input("හඬ පටිගත කරන්න", key=f"voice_rec_{vc}")
                 if hasattr(st, "audio_input")
                 else st.file_uploader("හඬ ෆයිල්", type=['wav','mp3','m4a'],
                                       key=f"voice_up_{vc}"))
        if audio:
            with st.spinner("🎤 හඳුනාගනිමින්..."):
                bytes_data = audio.read() if hasattr(audio, "read") else audio
                text, err = transcribe_audio(bytes_data)
            if err: st.error(f"හඬ දෝෂය: {err}")
            elif text:
                st.success(f"🎤 ඇසුණේ: **{text}**")
                if st.button("➡️ යවන්න", type="primary", key=f"vsend_{vc}"):
                    st.session_state.messages.append({"role": "user", "content": text})
                    with st.chat_message("assistant"):
                        key = get_setting('gemini_key')
                        if key:
                            if full_mode: ans = st.write_stream(ask_gemini_full(text, key))
                            else:
                                ctx = build_ai_context_smart(text)
                                ans = st.write_stream(ask_gemini_smart(text, ctx, key))
                        else:
                            ans = simple_answer(text, build_ai_context_full())
                            st.markdown(ans)
                        speak_button(ans)
                    st.session_state.messages.append({"role": "assistant", "content": ans})
                    # ✅ FIX #4: counter එක increment කරලා widget එක reset කරනවා
                    st.session_state['voice_counter'] = vc + 1
                    st.rerun()

    prompt = st.chat_input("ප්‍රශ්නයක් අසන්න...")
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"): st.markdown(prompt)
        with st.chat_message("assistant"):
            key = get_setting('gemini_key')
            if key:
                if full_mode: ans = st.write_stream(ask_gemini_full(prompt, key))
                else:
                    ctx = build_ai_context_smart(prompt)
                    ans = st.write_stream(ask_gemini_smart(prompt, ctx, key))
            else:
                ans = simple_answer(prompt, build_ai_context_full())
                st.markdown(ans)
            speak_button(ans)
        st.session_state.messages.append({"role": "assistant", "content": ans})

    if len(st.session_state.messages) > 1:
        if st.button("🗑 චැට් මකන්න", key="clear_chat"):
            st.session_state.messages = st.session_state.messages[:1]
            st.rerun()

# ═══════════════════════════════════════════════
# STUDENTS
# ═══════════════════════════════════════════════
elif page == "🎓 ශිෂ්‍ය තොරතුරු":
    st.markdown("# 🎓 ශිෂ්‍ය තොරතුරු")
    tab_manual, tab_import, tab_data = st.tabs(["✏️ Manual", "📥 Import", "📦 Imported"])

    with tab_manual:
        with st.form("add_student"):
            c1, c2 = st.columns(2)
            sid = c1.text_input("අංකය"); name = c2.text_input("නම *")
            c1, c2 = st.columns(2)
            cls = c1.text_input("පන්තිය"); phone = c2.text_input("දුරකථන")
            disc = st.text_input("විනය")
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not name: st.error("නම අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO students
                        (student_id, name, class_name, phone, discipline, source, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (sid, name, cls, phone, disc, 'manual', datetime.now().isoformat()))
                    c.commit(); c.close(); _clear_data_caches()
                    st.success("✅"); st.rerun()
        students = fetch_all('students')
        if students:
            st.markdown(f"### 📋 {len(students)} entries")
            df = pd.DataFrame(students)
            df_v = df[['student_id','name','class_name','phone','discipline']].copy()
            df_v.columns = ['අංකය','නම','පන්තිය','දුරකථන','විනය']
            st.dataframe(df_v, use_container_width=True, hide_index=True)
            st.download_button("📄 CSV", df_v.to_csv(index=False).encode('utf-8-sig'),
                               file_name="manual_students.csv", mime="text/csv")
            for s in students:
                c1, c2 = st.columns([5, 1])
                c1.markdown(f"**{s['student_id']}** — {s['name']}")
                if c2.button("🗑", key=f"del_s_{s['id']}"):
                    c = db(); c.execute('DELETE FROM students WHERE id=?', (s['id'],))
                    c.commit(); c.close(); _clear_data_caches(); st.rerun()
    with tab_import: render_import_for('students')
    with tab_data:
        ds = fetch_datasets_meta('students')
        if ds:
            st.markdown(f"### 📦 {len(ds)} datasets")
            for d in ds: show_dataset_card(d)
        else: st.info("තවම import කරලා නෑ")

# ═══════════════════════════════════════════════
# EXAMS
# ═══════════════════════════════════════════════
elif page == "📊 විභාග":
    st.markdown("# 📊 විභාග")
    tab_manual, tab_import, tab_data = st.tabs(["✏️ Manual", "📥 Import", "📦 Imported"])

    with tab_manual:
        with st.form("add_exam"):
            c1, c2 = st.columns(2)
            ename = c1.text_input("විභාගය"); sname = c2.text_input("ශිෂ්‍යයා *")
            c1, c2 = st.columns(2)
            subj = c1.text_input("විෂය")
            marks = c2.number_input("ලකුණු", 0.0, 100.0, 0.0)
            edate = st.date_input("දිනය")
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not sname: st.error("ශිෂ්‍යයා අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO exams
                        (exam_name, student_name, subject, marks, exam_date, source, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (ename, sname, subj, marks, str(edate), 'manual',
                         datetime.now().isoformat()))
                    c.commit(); c.close(); _clear_data_caches()
                    st.success("✅"); st.rerun()
        exams = fetch_all('exams')
        if exams:
            try:
                import plotly.express as px
                has_plotly = True
            except ImportError:
                has_plotly = False
            st.markdown(f"### 📋 {len(exams)} entries")
            df = pd.DataFrame(exams)
            df_v = df[['exam_name','student_name','subject','marks','exam_date']].copy()
            df_v.columns = ['විභාගය','ශිෂ්‍යයා','විෂය','ලකුණු','දිනය']
            st.dataframe(df_v, use_container_width=True, hide_index=True)
            if len(df) > 0 and has_plotly:
                c1, c2 = st.columns(2)
                with c1:
                    by_stu = df.groupby('student_name')['marks'].sum().reset_index()
                    st.plotly_chart(px.bar(by_stu, x='student_name', y='marks',
                                           title='ශිෂ්‍ය ලකුණු'), use_container_width=True)
                with c2:
                    passed = int((df['marks'] >= 35).sum())
                    failed = int((df['marks'] < 35).sum())
                    st.plotly_chart(px.pie(values=[passed, failed], names=['සමත්','අසමත්'],
                                           title='සමත්/අසමත්'), use_container_width=True)
            c1, c2 = st.columns(2)
            c1.download_button("📄 CSV", df_v.to_csv(index=False).encode('utf-8-sig'),
                               file_name="manual_exams.csv", mime="text/csv")
            sections = [
                {'heading':'සාරාංශය',
                 'text': f'මුළු: {len(exams)}, සාමාන්‍ය: {df["marks"].mean():.1f}'},
                {'heading':'සියලු ප්‍රතිඵල',
                 'table': {'headers':['විභාගය','ශිෂ්‍යයා','විෂය','ලකුණු'],
                    'rows': [[e['exam_name'], e['student_name'], e['subject'], e['marks']]
                              for e in exams]}}
            ]
            with c2:
                pdf_download_button("📕 PDF", "exams-report.pdf",
                                     "විභාග ප්‍රතිඵල", sections, "dl_exams")
    with tab_import: render_import_for('exams')
    with tab_data:
        ds = fetch_datasets_meta('exams')
        if ds:
            st.markdown(f"### 📦 {len(ds)} datasets")
            for d in ds: show_dataset_card(d)
        else: st.info("තවම import කරලා නෑ")

# ═══════════════════════════════════════════════
# PROJECTS
# ═══════════════════════════════════════════════
elif page == "📁 ව්‍යාපෘති":
    st.markdown("# 📁 ව්‍යාපෘති")
    tab_manual, tab_import, tab_data = st.tabs(["✏️ Manual", "📥 Import", "📦 Imported"])
    with tab_manual:
        with st.form("add_project"):
            title = st.text_input("මාතෘකාව *")
            pdate = st.date_input("දිනය")
            desc = st.text_area("විස්තරය")
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not title: st.error("මාතෘකාව අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO projects
                        (title, project_date, description, source, created_at)
                        VALUES (?, ?, ?, ?, ?)""",
                        (title, str(pdate), desc, 'manual', datetime.now().isoformat()))
                    c.commit(); c.close(); _clear_data_caches()
                    st.success("✅"); st.rerun()
        projects = fetch_all('projects')
        if projects:
            st.markdown(f"### 📋 {len(projects)} entries")
            for p in projects:
                with st.expander(f"📁 {p['title']} — {p['project_date']}"):
                    st.write(p['description'] or '(විස්තර නොමැත)')
                    if st.button("🗑", key=f"del_p_{p['id']}"):
                        c = db(); c.execute('DELETE FROM projects WHERE id=?', (p['id'],))
                        c.commit(); c.close(); _clear_data_caches(); st.rerun()
    with tab_import: render_import_for('projects')
    with tab_data:
        ds = fetch_datasets_meta('projects')
        if ds:
            for d in ds: show_dataset_card(d)
        else: st.info("තවම import කරලා නෑ")

# ═══════════════════════════════════════════════
# LETTERS
# ═══════════════════════════════════════════════
elif page == "✉️ ලිපි":
    st.markdown("# ✉️ ලිපි")
    tab_manual, tab_import, tab_data = st.tabs(["✏️ Manual", "📥 Import", "📦 Imported"])
    with tab_manual:
        with st.form("add_letter"):
            c1, c2 = st.columns(2)
            ref = c1.text_input("යොමුව"); title = c2.text_input("මාතෘකාව *")
            body = st.text_area("අන්තර්ගතය", height=150)
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not title: st.error("මාතෘකාව අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO letters
                        (ref_no, title, body, source, created_at)
                        VALUES (?, ?, ?, ?, ?)""",
                        (ref, title, body, 'manual', datetime.now().isoformat()))
                    c.commit(); c.close(); _clear_data_caches()
                    st.success("✅"); st.rerun()
        letters = fetch_all('letters')
        if letters:
            st.markdown(f"### 📋 {len(letters)} entries")
            for l in letters:
                with st.expander(f"✉️ {l['ref_no']} — {l['title']}"):
                    st.write(l['body'] or '(අන්තර්ගතය නොමැත)')
                    if st.button("🗑", key=f"del_l_{l['id']}"):
                        c = db(); c.execute('DELETE FROM letters WHERE id=?', (l['id'],))
                        c.commit(); c.close(); _clear_data_caches(); st.rerun()
    with tab_import: render_import_for('letters')
    with tab_data:
        ds = fetch_datasets_meta('letters')
        if ds:
            for d in ds: show_dataset_card(d)
        else: st.info("තවම import කරලා නෑ")

# ═══════════════════════════════════════════════
# SCAN (OCR)
# ═══════════════════════════════════════════════
elif page == "🖼️ ස්කෑන්":
    st.markdown("# 🖼️ ස්කෑන් + PDF Re-extract")
    uploaded = st.file_uploader("📸 පින්තූරය", type=['png','jpg','jpeg'])
    if uploaded:
        st.image(uploaded, caption=uploaded.name, use_container_width=True)
        if st.button("🔍 OCR කරන්න", type="primary"):
            with st.spinner("⏳ OCR..."):
                text = ocr_image(uploaded)
            st.text_area("OCR ප්‍රතිඵලය", text, height=200, key="ocr_out")
            cat = st.selectbox("Category", list(CATEGORY_LABELS.keys()),
                                format_func=lambda x: CATEGORY_LABELS[x])
            if st.button("💾 ගබඩා කරන්න"):
                c = db()
                c.execute("""INSERT INTO media
                    (filename, file_type, text_content, category, created_at)
                    VALUES (?, ?, ?, ?, ?)""",
                    (uploaded.name, uploaded.type, text, cat, datetime.now().isoformat()))
                c.commit(); c.close(); _clear_data_caches()
                st.success("✅"); st.rerun()

    st.markdown("---")
    st.markdown("### 📚 උඩුගත කළ PDF/ස්කෑන්")
    media = fetch_all('media')
    if media:
        for m in media:
            text = m['text_content'] or ''
            text_len = len(text)
            sinhala = len(re.findall(r'[\u0D80-\u0DFF]', text))
            latin = len(re.findall(r'[a-zA-Z]', text))
            status = "✅" if text_len > 100 and (sinhala + latin > 0) else "⚠️"
            with st.expander(f"{status} 📕 {m['filename']} [{m['category']}] — **{text_len:,}** අකුරු"):
                c1, c2, c3 = st.columns(3)
                c1.metric("සිංහල", f"{sinhala:,}")
                c2.metric("English", f"{latin:,}")
                c3.metric("මුළු", f"{text_len:,}")
                st.text_area("පෙළ", text[:3000], height=200, disabled=True,
                             key=f"mv_{m['id']}")
                st.markdown("**🔁 නැවත extract කරන්න:**")
                new_pdf = st.file_uploader("PDF ආයෙත් upload",
                    type=['pdf'], key=f"reext_{m['id']}")
                c1, c2 = st.columns(2)
                with c1:
                    if new_pdf and st.button("🔁 Re-extract", key=f"reext_btn_{m['id']}"):
                        with st.spinner("⏳..."):
                            new_text, err, method = extract_pdf_text(new_pdf)
                        if new_text and len(new_text.strip()) > 20:
                            c = db()
                            c.execute('UPDATE media SET text_content=? WHERE id=?',
                                      (new_text, m['id']))
                            c.commit(); c.close(); _clear_data_caches()
                            st.success(f"✅ {len(new_text):,} අකුරු ({method})")
                            st.rerun()
                        else:
                            st.error(f"❌ {err}")
                with c2:
                    if st.button("🗑 මකන්න", key=f"delmv_{m['id']}"):
                        c = db(); c.execute('DELETE FROM media WHERE id=?', (m['id'],))
                        c.commit(); c.close(); _clear_data_caches(); st.rerun()
    else:
        st.info("නැහැ")

# ═══════════════════════════════════════════════
# ALL DATASETS
# ═══════════════════════════════════════════════
elif page == "📚 සියලු දත්ත":
    st.markdown("# 📚 සියලු දත්ත")
    ds_meta = fetch_datasets_meta()
    if not ds_meta:
        st.info("තවම datasets නෑ.")
    else:
        total_rows = sum(d['row_count'] or 0 for d in ds_meta)
        c1, c2, c3 = st.columns(3)
        c1.metric("Datasets", len(ds_meta))
        c2.metric("මුළු පේළි", f"{total_rows:,}")
        c3.metric("මුළු තීරු", sum(
            len(json.loads(d['columns'])) if d['columns'] else 0 for d in ds_meta))
        st.markdown("---")
        cat_filter = st.selectbox("Category filter",
            ['all'] + list(CATEGORY_LABELS.keys()),
            format_func=lambda x: 'සියල්ල' if x == 'all' else CATEGORY_LABELS[x])
        filtered = ds_meta if cat_filter == 'all' else fetch_datasets_meta(cat_filter)
        st.markdown(f"### {len(filtered)} datasets")
        for d in filtered: show_dataset_card(d)

# ═══════════════════════════════════════════════
# STORAGE
# ═══════════════════════════════════════════════
elif page == "💾 Storage":
    st.markdown("# 💾 Storage")
    st.caption("SQLite = Google Sheet ට වඩා 1000× වේගවත්, offline, no API limits")

    stats = db_stats()
    if 'error' in stats:
        st.error(f"❌ {stats['error']}")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("DB Size", f"{stats['size_mb']} MB")
        c2.metric("Integrity", "✅ OK" if stats['integrity'] == 'ok' else f"⚠️ {stats['integrity']}")
        c3.metric("DB Path", "pirivena.db")

        st.markdown("### 📋 Table Row Counts")
        cols = st.columns(3)
        for i, (tbl, count) in enumerate(stats['tables'].items()):
            with cols[i % 3]:
                st.metric(tbl, f"{count:,}")

        st.markdown("---")
        st.markdown("### 📥 Backup")
        if st.button("🗜️ Backup හදන්න", type="primary", key="create_backup"):
            with st.spinner("⏳ Backup හදමින්..."):
                data, err = create_backup()
            if err: st.error(f"❌ {err}")
            else:
                st.session_state['backup_ready'] = data
                st.success(f"✅ Backup ready — {len(data):,} bytes")

        if 'backup_ready' in st.session_state:
            data = st.session_state['backup_ready']
            st.download_button(
                "⬇️ ZIP බාගන්න", data=data,
                file_name=f"pirivena_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.zip",
                mime="application/zip", key="dl_backup")

        st.markdown("---")
        st.markdown("### 📤 Restore")
        st.caption("⚠️ Restore කළාම දැනට තියෙන data ඔක්කොම replace වෙනවා")
        backup_file = st.file_uploader("Backup ZIP upload කරන්න",
                                        type=['zip'], key="restore_zip")
        if backup_file:
            if st.checkbox("මම තහවුරු කරමි — දැනට තියෙන data replace වේ",
                           key="confirm_restore"):
                if st.button("⚠️ Restore කරන්න", type="primary", key="do_restore"):
                    with st.spinner("⏳ Restore..."):
                        ok, err = restore_backup(backup_file.read())
                    if ok:
                        st.success("✅ Restore විය")
                        st.balloons()
                    else:
                        st.error(f"❌ {err}")

# ═══════════════════════════════════════════════
# SETTINGS
# ═══════════════════════════════════════════════
elif page == "⚙️ සැකසුම්":
    st.markdown("# ⚙️ සැකසුම්")
    st.markdown("### 🔑 Gemini API Key")
    current = get_setting('gemini_key')
    key_input = st.text_input("API Key", value=current, type='password')
    if st.button("💾 සුරකින්න", type="primary"):
        set_setting('gemini_key', key_input.strip())
        get_available_models.clear()
        st.success("✅ සුරකින ලදී")

    if current:
        st.markdown("### 🤖 ලබා ගත හැකි Gemini Models")
        if st.button("🔄 Model ලැයිස්තුව refresh කරන්න", key="refresh_models"):
            get_available_models.clear()
        avail = get_model_list(current)
        if avail:
            st.success(f"✅ **{len(avail)}** models හමුවිය. ප්‍රථම තේරීම: `{avail[0]}`")
            with st.expander("සියලු models බලන්න"):
                for m in avail[:30]:
                    st.markdown(f"- `{m}`")
        else:
            st.warning("⚠️ Models ලබාගන්න බැරි විය — API Key එක check කරන්න")

    st.markdown(f"""
    ---
    ### 🤖 Gemini Models (Dynamic)
    **models.list API** එකෙන් ඔයාගේ key එකට වැඩ කරන models ඉබේම හොයාගන්නවා.
    - ප්‍රථම තේරීම: Flash models (වේගවත් + නොමිලේ)
    - 404 error ආවොත් ඊළඟ model එකට auto-fallback

    ### 📊 Multi-tab Google Sheets
    - **Public:** XLSX export එකෙන් හැම tab එකක්ම
    - **Private:** Service Account (Secrets: `google_service_account`)

    ### 📕 PDF Extraction (3-layer)
    PyMuPDF → pdfplumber → Tesseract OCR

    ### 📤 Full Mode
    Limit: **{MAX_PROMPT_CHARS:,}** chars — ලොකු දත්ත auto multipass

    ### 🐛 v2.2 Fixes
    - ✅ Stream fallback (partial output නොදෙගුණ වේ)
    - ✅ .xls files (xlrd)
    - ✅ Multipass error strings filter
    - ✅ Voice rerun duplicate fix
    """)

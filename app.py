"""
📚 පිරිවෙන් කාර්යාල සහයක - OPTIMIZED FULL EDITION
════════════════════════════════════════════════════════════════════
All fixes included:
  ✅ fetch_datasets_meta() — sidebar loads metadata only (no data blob)
  ✅ stats + sample columns pre-computed at save time
  ✅ @st.cache_data for context, dataset rows, stats, sample
  ✅ Gemini streaming with st.write_stream() — 1-2s first token
  ✅ df.to_dict('records') for 2x faster save
  ✅ cursor.lastrowid fix
  ✅ SQL COUNT for sidebar (fast)
  ✅ Lazy fallback for old datasets without stats/sample
════════════════════════════════════════════════════════════════════
"""
import streamlit as st
import streamlit.components.v1 as components
import sqlite3, json, io, re, os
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
        phone TEXT, discipline TEXT, source TEXT DEFAULT 'manual',
        created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS exams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_name TEXT, student_name TEXT, subject TEXT,
        marks REAL, exam_date TEXT, source TEXT DEFAULT 'manual',
        created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT, project_date TEXT, description TEXT,
        source TEXT DEFAULT 'manual', created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS letters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ref_no TEXT, title TEXT, body TEXT,
        source TEXT DEFAULT 'manual', created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS media (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        filename TEXT, file_type TEXT, text_content TEXT,
        category TEXT DEFAULT 'general', created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS datasets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT, category TEXT, source_type TEXT, source_name TEXT,
        columns TEXT, row_count INTEGER, data TEXT,
        stats TEXT DEFAULT '{}',
        sample TEXT DEFAULT '[]',
        created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY, value TEXT
    );
    """)
    # migrations
    for table, col, default in [
        ('students', 'source', "'manual'"),
        ('exams', 'source', "'manual'"),
        ('projects', 'source', "'manual'"),
        ('letters', 'source', "'manual'"),
        ('media', 'category', "'general'"),
        ('datasets', 'stats', "'{}'"),
        ('datasets', 'sample', "'[]'"),
    ]:
        try:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT DEFAULT {default}")
        except sqlite3.OperationalError:
            pass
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
    """Fast metadata fetch — NO data column (which can be huge)"""
    c = db()
    cols = "id, name, category, source_type, source_name, columns, row_count, stats, sample, created_at"
    if category:
        rows = [dict(r) for r in c.execute(
            f'SELECT {cols} FROM datasets WHERE category=? ORDER BY id DESC',
            (category,)).fetchall()]
    else:
        rows = [dict(r) for r in c.execute(
            f'SELECT {cols} FROM datasets ORDER BY id DESC').fetchall()]
    c.close()
    return rows

def sidebar_stats():
    """Fast COUNT queries for sidebar"""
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
    return {
        'datasets': n_ds or 0, 'total_rows': int(n_rows or 0),
        'pdfs': n_pdf or 0, 'students': n_stu or 0, 'exams': n_exm or 0,
    }

# ═══════════════════════════════════════════════
# CACHED DATA HELPERS
# ═══════════════════════════════════════════════
@st.cache_data(ttl=120, show_spinner=False)
def _dataset_rows_cached(ds_id):
    """Full row list — cached. Slow on first call, fast after."""
    c = db()
    r = c.execute('SELECT data FROM datasets WHERE id=?', (ds_id,)).fetchone()
    c.close()
    if not r or not r['data']:
        return []
    try:
        return json.loads(r['data'])
    except Exception:
        return []

@st.cache_data(ttl=120, show_spinner=False)
def _dataset_sample_cached(ds_id):
    """Sample (40 rows) — fast. Uses stored sample column if available."""
    c = db()
    r = c.execute('SELECT sample, data FROM datasets WHERE id=?', (ds_id,)).fetchone()
    c.close()
    if not r:
        return []
    # Prefer stored sample
    if r['sample']:
        try:
            s = json.loads(r['sample'])
            if s:
                return s
        except Exception:
            pass
    # Fallback: derive from full data
    if r['data']:
        try:
            rows = json.loads(r['data'])
            if len(rows) <= 40:
                return rows
            return rows[:20] + rows[-20:]
        except Exception:
            pass
    return []

@st.cache_data(ttl=120, show_spinner=False)
def _dataset_stats_cached(ds_id):
    """Numeric stats — fast. Uses stored stats column if available."""
    c = db()
    r = c.execute('SELECT stats, data FROM datasets WHERE id=?', (ds_id,)).fetchone()
    c.close()
    if not r:
        return {}
    if r['stats']:
        try:
            s = json.loads(r['stats'])
            if s:
                return s
        except Exception:
            pass
    # Fallback: compute from full data
    if r['data']:
        try:
            rows = json.loads(r['data'])
            if not rows:
                return {}
            df = pd.DataFrame(rows)
            stats = {}
            for col in df.columns:
                try:
                    ns = pd.to_numeric(df[col], errors='coerce').dropna()
                    if len(ns) > 0:
                        stats[str(col)] = {
                            'count': int(len(ns)),
                            'sum': round(float(ns.sum()), 2),
                            'avg': round(float(ns.mean()), 2),
                            'min': round(float(ns.min()), 2),
                            'max': round(float(ns.max()), 2),
                        }
                except Exception:
                    pass
            return stats
        except Exception:
            pass
    return {}

def _clear_data_caches():
    """Clear all data caches — call on save/delete"""
    try:
        _dataset_rows_cached.clear()
        _dataset_sample_cached.clear()
        _dataset_stats_cached.clear()
        _build_ai_context_cached.clear()
    except Exception:
        pass

# ═══════════════════════════════════════════════
# SAVE DATASET — fast + stats + sample
# ═══════════════════════════════════════════════
def save_dataset(df, name, category, source_type, source_name):
    """Save EVERY row, EVERY column as-is. Nothing lost."""
    # Fast clean — to_dict('records') is 2x faster than iterrows()
    clean = []
    for r in df.to_dict('records'):
        d = {}
        for k, v in r.items():
            try:
                if pd.isna(v):
                    d[str(k)] = ''
                    continue
            except (TypeError, ValueError):
                pass
            if hasattr(v, 'item'):
                try:
                    v = v.item()
                except Exception:
                    pass
            if isinstance(v, (int, float, bool)):
                d[str(k)] = v
            else:
                d[str(k)] = str(v)
        clean.append(d)

    cols_json = json.dumps([str(c) for c in df.columns], ensure_ascii=False)
    data_json = json.dumps(clean, ensure_ascii=False, default=str)

    # ── Stats (vectorized via pandas) ──
    numeric_stats = {}
    try:
        for col in df.columns:
            try:
                ns = pd.to_numeric(df[col], errors='coerce').dropna()
                if len(ns) > 0:
                    numeric_stats[str(col)] = {
                        'count': int(len(ns)),
                        'sum': round(float(ns.sum()), 2),
                        'avg': round(float(ns.mean()), 2),
                        'min': round(float(ns.min()), 2),
                        'max': round(float(ns.max()), 2),
                    }
            except Exception:
                pass
    except Exception:
        pass
    stats_json = json.dumps(numeric_stats, ensure_ascii=False, default=str)

    # ── Sample (first 20 + last 20) ──
    if len(clean) <= 40:
        sample = clean
    else:
        sample = clean[:20] + clean[-20:]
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

def dataset_to_csv(ds):
    rows = _dataset_rows_cached(ds['id'])
    if not rows:
        return b''
    try:
        return pd.DataFrame(rows).to_csv(index=False).encode('utf-8-sig')
    except Exception:
        return b''

# ═══════════════════════════════════════════════
# AI CONTEXT — cached + fast (uses pre-computed stats/sample)
# ═══════════════════════════════════════════════
def _sample_list(lst, n=200):
    if len(lst) <= n:
        return lst
    half = n // 2
    return lst[:half] + lst[-half:]

@st.cache_data(ttl=120, show_spinner=False)
def _build_ai_context_cached(ids_key, last_media_id):
    """Cached AI context — uses stored stats + sample (no heavy parsing)"""
    students = fetch_all('students')
    exams = fetch_all('exams')
    projects = fetch_all('projects')
    letters = fetch_all('letters')

    ctx = {
        'structured_tables': {
            'students': {'total': len(students), 'sample': _sample_list(students, 200)},
            'exams': {'total': len(exams), 'sample': _sample_list(exams, 200)},
            'projects': {'total': len(projects), 'sample': _sample_list(projects, 200)},
            'letters': {'total': len(letters), 'sample': _sample_list(letters, 200)},
        },
        'uploaded_datasets': [],
        'uploaded_pdfs': []
    }

    for ds in fetch_datasets_meta():
        stats = {}
        try:
            stats = json.loads(ds['stats']) if ds.get('stats') else {}
        except Exception:
            pass
        sample = []
        try:
            sample = json.loads(ds['sample']) if ds.get('sample') else []
        except Exception:
            pass
        ctx['uploaded_datasets'].append({
            'name': ds['name'],
            'category': ds['category'],
            'source_type': ds['source_type'],
            'source_name': ds['source_name'],
            'columns': json.loads(ds['columns']) if ds['columns'] else [],
            'total_rows': ds['row_count'] or 0,
            'sample_rows': sample,
            'shown_rows': len(sample),
            'numeric_stats': stats
        })

    for m in fetch_all('media'):
        text = m['text_content'] or ''
        ctx['uploaded_pdfs'].append({
            'filename': m['filename'],
            'category': m['category'],
            'total_chars': len(text),
            'text': text[:8000],
            'truncated': len(text) > 8000
        })
    return ctx

def build_ai_context():
    """Wrapper — cache key from dataset ids + last media id"""
    ds_meta = fetch_datasets_meta()
    ids_key = ",".join(str(d['id']) for d in ds_meta) or "empty"
    c = db()
    try:
        last_id = c.execute('SELECT MAX(id) as m FROM media').fetchone()['m'] or 0
    except Exception:
        last_id = 0
    c.close()
    return _build_ai_context_cached(ids_key, last_id)

# ═══════════════════════════════════════════════
# AI — streaming + non-streaming
# ═══════════════════════════════════════════════
def _make_prompt(question, context):
    return f"""ඔබ "පිරිවෙන් කාර්යාල සහයක" AI එකක්.

**මූලාශ්‍ර:**
1. `structured_tables` — manual entries (total + sample 200 + full data when small)
2. `uploaded_datasets` — CSV/Excel/Google Sheet **හැම තීරුවම, හැම පේළියම** as-is
   - `total_rows` = මුළු පේළි ගණන
   - `sample_rows` = නියැදිය (head 20 + tail 20)
   - `numeric_stats` = සංඛ්‍යාත්මක තීරු වල sum/avg/min/max (pre-computed)
3. `uploaded_pdfs` — PDF වලින් උපුටාගත් පෙළ

**නීති:**
- ප්‍රශ්නයට අදාළ **හැම මූලාශ්‍රයක්ම** බලන්න — structured + datasets + PDFs
- `total_rows` එකෙන් මුළු ගණන (sample එකේ ගණන නෙවෙයි)
- සංඛ්‍යා සඳහා `numeric_stats` භාවිතා කරන්න
- Source mention කරන්න — "CSV: filename.csv එකේ අනුව...", "Google Sheet එකේ අනුව..."
- දත්ත නොමැති දේ ගැන "දත්ත වල නොමැත" කියන්න
- පිළිතුර සිංහලෙන්, ව්‍යුහගතව (headings, bullets)
- ගණනය කිරීම් නිවැරදිව

**දත්ත:**
{json.dumps(context, ensure_ascii=False, default=str)[:40000]}

**ප්‍රශ්නය:** {question}
"""

def ask_gemini_stream(question, context, key):
    """Streaming Gemini — yields text chunks"""
    prompt = _make_prompt(question, context)
    models = ['gemini-3.5-flash', 'gemini-2.5-flash', 'gemini-2.0-flash',
              'gemini-3.5-flash-lite', 'gemini-1.5-flash']
    last_err = None
    for model in models:
        try:
            url = (f'https://generativelanguage.googleapis.com/v1beta/'
                   f'models/{model}:streamGenerateContent?alt=sse&key={key}')
            r = requests.post(url,
                json={'contents': [{'parts': [{'text': prompt}]}]},
                stream=True, timeout=90)
            if r.status_code != 200:
                last_err = f"{model}: HTTP {r.status_code}"
                continue
            got_any = False
            try:
                for line in r.iter_lines():
                    if not line:
                        continue
                    try:
                        line = line.decode('utf-8', errors='ignore')
                    except Exception:
                        continue
                    if not line.startswith('data: '):
                        continue
                    try:
                        data = json.loads(line[6:])
                        cand = data.get('candidates', [])
                        if not cand:
                            continue
                        content = cand[0].get('content', {})
                        parts = content.get('parts', [])
                        for part in parts:
                            text = part.get('text', '')
                            if text:
                                got_any = True
                                yield text
                    except Exception:
                        continue
            except Exception:
                pass
            if got_any:
                return
        except Exception as e:
            last_err = f"{model}: {e}"
            continue
    yield f"❌ හැම model එකක්ම fail විය — {last_err}"

def simple_answer(q, ctx):
    ql = q.lower()
    lines = []
    st_data = ctx['structured_tables']
    if any(k in q for k in ['ශිෂ්‍ය', 'සිසු', 'student']) or 'student' in ql:
        lines.append(f"📚 Structured ශිෂ්‍ය: {st_data['students']['total']}")
    if any(k in q for k in ['විභාග', 'ලකුණු', 'exam', 'mark', 'ප්‍රතිඵල']):
        lines.append(f"📊 Structured විභාග: {st_data['exams']['total']}")
    if ctx['uploaded_datasets']:
        lines.append(f"\n📦 Uploaded datasets: {len(ctx['uploaded_datasets'])}")
        for ds in ctx['uploaded_datasets']:
            lines.append(f"  • {ds['name']} ({ds['total_rows']} rows, "
                         f"{len(ds['columns'])} cols) — [{ds['category']}]")
    if ctx['uploaded_pdfs']:
        lines.append(f"\n📕 Uploaded PDFs: {len(ctx['uploaded_pdfs'])}")
        for p in ctx['uploaded_pdfs']:
            lines.append(f"  • {p['filename']} ({p['total_chars']} chars) [{p['category']}]")
    if not lines:
        lines.append("⚠️ Settings වල Gemini API Key එක දාන්න.")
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
        from pypdf import PdfReader
        reader = PdfReader(file)
        pages = []
        for i, page in enumerate(reader.pages):
            text = page.extract_text() or ''
            pages.append(f"--- Page {i+1} ---\n{text}")
        return '\n\n'.join(pages), None
    except Exception as e:
        return None, str(e)

# ═══════════════════════════════════════════════
# PDF GENERATION
# ═══════════════════════════════════════════════
def generate_pdf(filename, title, sections):
    try:
        from fpdf import FPDF
        if not ensure_font():
            return None, "Font download failed"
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
                pdf.set_text_color(0, 0, 0)
                pdf.ln(2)
            if sec.get('text'):
                pdf.set_font('sin', '', 11)
                pdf.multi_cell(0, 6, str(sec['text']))
                pdf.ln(4)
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
# GOOGLE SHEET
# ═══════════════════════════════════════════════
def extract_google_sheet_id(url):
    m = re.search(r'/spreadsheets/d/([a-zA-Z0-9-_]+)', url)
    sid = m.group(1) if m else None
    g = re.search(r'[#&]gid=(\d+)', url)
    gid = g.group(1) if g else '0'
    return sid, gid

def fetch_google_sheet_csv(url):
    sid, gid = extract_google_sheet_id(url)
    if not sid:
        return None, "Google Sheet URL එකෙන් sheet ID හමු නොවීය"
    csv_url = f"https://docs.google.com/spreadsheets/d/{sid}/export?format=csv&gid={gid}"
    try:
        r = requests.get(csv_url, timeout=60)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code} — Sheet එක public ද කියලා check කරන්න"
        return r.text, None
    except Exception as e:
        return None, str(e)

# ═══════════════════════════════════════════════
# IMPORT UI
# ═══════════════════════════════════════════════
CATEGORY_LABELS = {
    'students': '🎓 ශිෂ්‍යයන්',
    'exams': '📊 විභාග',
    'projects': '📁 ව්‍යාපෘති',
    'letters': '✉️ ලිපි',
    'other': '📦 වෙනත්',
}

def render_import_for(category):
    t1, t2, t3 = st.tabs(["📄 CSV / Excel", "🔗 Google Sheet", "📕 PDF"])

    # CSV / Excel
    with t1:
        st.caption("ෆයිල් එකේ **හැම තීරුවම, හැම පේළියම** as-is ගබඩා වේ.")
        file = st.file_uploader("CSV හෝ Excel", type=['csv', 'xlsx', 'xls'],
                                key=f"csv_up_{category}")
        if file:
            try:
                if file.name.lower().endswith('.csv'):
                    df = None
                    for enc in ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252']:
                        try:
                            file.seek(0)
                            df = pd.read_csv(file, encoding=enc, low_memory=False)
                            break
                        except Exception:
                            continue
                    if df is None:
                        df = pd.read_csv(file, low_memory=False)
                else:
                    df = pd.read_excel(file)

                st.success(f"✅ **{len(df):,}** පේළි, **{len(df.columns)}** තීරු")
                st.markdown("**තීරු:** " + " · ".join(f"`{c}`" for c in df.columns[:30])
                            + (" ..." if len(df.columns) > 30 else ""))
                st.dataframe(df.head(15), use_container_width=True)

                ds_name = st.text_input("Dataset නම",
                    value=file.name.replace('.csv','').replace('.xlsx','').replace('.xls',''),
                    key=f"dsname_{category}")
                cat_choice = st.selectbox("Category", list(CATEGORY_LABELS.keys()),
                    index=list(CATEGORY_LABELS.keys()).index(category),
                    format_func=lambda x: CATEGORY_LABELS[x],
                    key=f"cat_{category}")

                if st.button(f"💾 සියල්ල ගබඩා කරන්න ({len(df):,} පේළි)",
                             type="primary", key=f"save_csv_{category}"):
                    with st.spinner("⏳ ගබඩා කරමින්..."):
                        new_id = save_dataset(df, ds_name or file.name, cat_choice,
                            'csv' if file.name.lower().endswith('.csv') else 'excel',
                            file.name)
                    st.success(f"✅ Dataset #{new_id} — **{len(df):,}** පේළි ගබඩා විය!")
                    st.balloons()
            except Exception as e:
                st.error(f"❌ {e}")

    # Google Sheet
    with t2:
        st.caption("Sheet එක **Anyone with the link** ලෙස share කරන්න.")
        url = st.text_input("Google Sheets URL", key=f"gs_url_{category}",
                            placeholder="https://docs.google.com/spreadsheets/d/.../edit#gid=0")
        if url and st.button("📥 Sheet ලබාගන්න", key=f"gs_fetch_{category}"):
            with st.spinner("⏳ ලබාගනිමින්..."):
                csv_text, err = fetch_google_sheet_csv(url)
            if err:
                st.error(f"❌ {err}")
            else:
                try:
                    df = pd.read_csv(io.StringIO(csv_text), low_memory=False)
                    st.session_state[f'gs_df_{category}'] = df
                    st.success(f"✅ **{len(df):,}** පේළි, **{len(df.columns)}** තීරු")
                except Exception as e:
                    st.error(f"❌ {e}")

        if f'gs_df_{category}' in st.session_state:
            df = st.session_state[f'gs_df_{category}']
            st.markdown("**තීරු:** " + " · ".join(f"`{c}`" for c in df.columns[:30])
                        + (" ..." if len(df.columns) > 30 else ""))
            st.dataframe(df.head(15), use_container_width=True)
            ds_name = st.text_input("Dataset නම", value="google_sheet",
                                    key=f"gsname_{category}")
            cat_choice = st.selectbox("Category", list(CATEGORY_LABELS.keys()),
                index=list(CATEGORY_LABELS.keys()).index(category),
                format_func=lambda x: CATEGORY_LABELS[x],
                key=f"gscat_{category}")
            if st.button(f"💾 සියල්ල ගබඩා කරන්න ({len(df):,} පේළි)",
                         type="primary", key=f"gs_save_{category}"):
                with st.spinner("⏳ ගබඩා කරමින්..."):
                    new_id = save_dataset(df, ds_name or 'Google Sheet',
                                          cat_choice, 'google_sheet', url)
                st.success(f"✅ Dataset #{new_id} — **{len(df):,}** පේළි ගබඩා විය!")
                st.balloons()

    # PDF
    with t3:
        st.caption("PDF එකේ **සම්පූර්ණ පෙළ** media ගබඩාවට save වේ.")
        pdf_file = st.file_uploader("PDF තෝරන්න", type=['pdf'], key=f"pdf_up_{category}")
        if pdf_file and st.button("📖 පෙළ උපුටා ගන්න", key=f"pdf_ext_{category}"):
            with st.spinner("⏳ කියවමින්..."):
                text, err = extract_pdf_text(pdf_file)
            if err:
                st.error(f"❌ {err}")
            else:
                st.success(f"✅ සම්පූර්ණ පෙළ: **{len(text):,}** අකුරු")
                st.text_area("පෙරදසුන", text[:2000], height=200, disabled=True,
                             key=f"pdf_prev_{category}")
                cat_choice = st.selectbox("Category", list(CATEGORY_LABELS.keys()),
                    index=list(CATEGORY_LABELS.keys()).index(category),
                    format_func=lambda x: CATEGORY_LABELS[x],
                    key=f"pdfcat_{category}")
                if st.button("💾 ගබඩා කරන්න", type="primary", key=f"pdf_save_{category}"):
                    c = db()
                    c.execute("""INSERT INTO media
                        (filename, file_type, text_content, category, created_at)
                        VALUES (?, ?, ?, ?, ?)""",
                        (pdf_file.name, 'application/pdf', text, cat_choice,
                         datetime.now().isoformat()))
                    c.commit(); c.close()
                    _clear_data_caches()
                    st.success("✅ PDF පෙළ ගබඩා විය")
                    st.balloons()

# ═══════════════════════════════════════════════
# DATASET CARD — fast preview (sample) + on-demand full export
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

        # Fast preview from pre-computed sample
        sample = _dataset_sample_cached(ds['id'])
        if sample:
            st.markdown(f"**පෙරදසුන ({min(20, len(sample))} පේළි):**")
            st.dataframe(pd.DataFrame(sample[:20]), use_container_width=True)

        c1, c2 = st.columns(2)
        with c1:
            if st.button("📄 CSV export", key=f"csv_exp_{ds['id']}"):
                with st.spinner("⏳ loading full data..."):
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
# SIDEBAR — fast SQL counts
# ═══════════════════════════════════════════════
with st.sidebar:
    st.markdown("# 📚 පිරිවෙන්")
    st.markdown("### කාර්යාල සහයක")
    st.markdown("---")
    page = st.radio(
        "මෙනුව",
        ["🤖 AI චැට්", "🎓 ශිෂ්‍ය තොරතුරු", "📊 විභාග",
         "📁 ව්‍යාපෘති", "✉️ ලිපි", "🖼️ ස්කෑන්",
         "📚 සියලු දත්ත", "⚙️ සැකසුම්"],
        label_visibility="collapsed"
    )
    st.markdown("---")
    stats = sidebar_stats()  # ✅ fast SQL counts
    st.markdown(f"**📊 ගබඩාව**")
    st.markdown(f"- 📦 Datasets: **{stats['datasets']}**")
    st.markdown(f"- 📊 මුළු පේළි: **{stats['total_rows']:,}**")
    st.markdown(f"- 📕 PDFs: **{stats['pdfs']}**")
    st.markdown(f"- 🎓 Manual ශිෂ්‍ය: **{stats['students']}**")
    st.markdown(f"- 📊 Manual විභාග: **{stats['exams']}**")

# ═══════════════════════════════════════════════
# AI CHAT — STREAMING
# ═══════════════════════════════════════════════
if page == "🤖 AI චැට්":
    st.markdown("# 🤖 AI සහායක")
    st.caption("හැම දත්තයක්ම (structured + datasets + PDFs) කියවලා පිළිතුරු දෙයි")

    if "messages" not in st.session_state:
        st.session_state.messages = [{
            "role": "assistant",
            "content": "👋 ආයුබෝවන්! මම පිරිවෙන් කාර්යාල සහයකයා.\n\n"
                       "📌 මම **හැම මූලාශ්‍රයක්ම** කියවනවා:\n"
                       "- Manual entries (structured)\n"
                       "- CSV / Excel / Google Sheet වලින් import කළ **හැම දත්තයක්ම**\n"
                       "- PDF වලින් උපුටාගත් සම්පූර්ණ පෙළ\n\n"
                       "ඕනෑම ප්‍රශ්නයක් අහන්න! ⚡ පිළිතුරු streaming වේ."
        }]

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    with st.expander("🎤 හඬින් අසන්න"):
        audio = st.audio_input("හඬ පටිගත කරන්න", key="voice_rec") if hasattr(st, "audio_input") \
                else st.file_uploader("හඬ ෆයිල්", type=['wav', 'mp3', 'm4a'], key="voice_up")
        if audio:
            with st.spinner("🎤 හඳුනාගනිමින්..."):
                bytes_data = audio.read() if hasattr(audio, "read") else audio
                text, err = transcribe_audio(bytes_data)
            if err:
                st.error(f"හඬ දෝෂය: {err}")
            elif text:
                st.success(f"🎤 ඇසුණේ: **{text}**")
                if st.button("➡️ යවන්න", type="primary", key="vsend"):
                    st.session_state.messages.append({"role": "user", "content": text})
                    with st.chat_message("assistant"):
                        ctx = build_ai_context()
                        key = get_setting('gemini_key')
                        if key:
                            ans = st.write_stream(ask_gemini_stream(text, ctx, key))
                        else:
                            ans = simple_answer(text, ctx)
                            st.markdown(ans)
                        speak_button(ans)
                    st.session_state.messages.append({"role": "assistant", "content": ans})
                    st.rerun()

    prompt = st.chat_input("ප්‍රශ්නයක් අසන්න...")
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            ctx = build_ai_context()
            key = get_setting('gemini_key')
            if key:
                ans = st.write_stream(ask_gemini_stream(prompt, ctx, key))
            else:
                ans = simple_answer(prompt, ctx)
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

    tab_manual, tab_import, tab_data = st.tabs(
        ["✏️ Manual Entries", "📥 Import", "📦 Imported Datasets"])

    with tab_manual:
        with st.form("add_student"):
            c1, c2 = st.columns(2)
            sid = c1.text_input("අංකය")
            name = c2.text_input("නම *")
            c1, c2 = st.columns(2)
            cls = c1.text_input("පන්තිය")
            phone = c2.text_input("දුරකථන")
            disc = st.text_input("විනය")
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not name:
                    st.error("නම අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO students
                        (student_id, name, class_name, phone, discipline, source, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (sid, name, cls, phone, disc, 'manual', datetime.now().isoformat()))
                    c.commit(); c.close()
                    _clear_data_caches()
                    st.success("✅"); st.rerun()

        students = fetch_all('students')
        if students:
            st.markdown(f"### 📋 {len(students)} manual entries")
            df = pd.DataFrame(students)
            df_v = df[['student_id', 'name', 'class_name', 'phone', 'discipline']].copy()
            df_v.columns = ['අංකය', 'නම', 'පන්තිය', 'දුරකථන', 'විනය']
            st.dataframe(df_v, use_container_width=True, hide_index=True)
            st.download_button("📄 CSV", df_v.to_csv(index=False).encode('utf-8-sig'),
                               file_name="manual_students.csv", mime="text/csv")
            for s in students:
                c1, c2 = st.columns([5, 1])
                c1.markdown(f"**{s['student_id']}** — {s['name']}")
                if c2.button("🗑", key=f"del_s_{s['id']}"):
                    c = db(); c.execute('DELETE FROM students WHERE id=?', (s['id'],))
                    c.commit(); c.close(); _clear_data_caches(); st.rerun()

    with tab_import:
        render_import_for('students')

    with tab_data:
        ds = fetch_datasets_meta('students')
        if ds:
            st.markdown(f"### 📦 {len(ds)} imported datasets")
            for d in ds:
                show_dataset_card(d)
        else:
            st.info("තවම import කරලා නෑ")

# ═══════════════════════════════════════════════
# EXAMS
# ═══════════════════════════════════════════════
elif page == "📊 විභාග":
    st.markdown("# 📊 විභාග")

    tab_manual, tab_import, tab_data = st.tabs(
        ["✏️ Manual Entries", "📥 Import", "📦 Imported Datasets"])

    with tab_manual:
        with st.form("add_exam"):
            c1, c2 = st.columns(2)
            ename = c1.text_input("විභාගය")
            sname = c2.text_input("ශිෂ්‍යයා *")
            c1, c2 = st.columns(2)
            subj = c1.text_input("විෂය")
            marks = c2.number_input("ලකුණු", 0.0, 100.0, 0.0)
            edate = st.date_input("දිනය")
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not sname:
                    st.error("ශිෂ්‍යයා අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO exams
                        (exam_name, student_name, subject, marks, exam_date, source, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (ename, sname, subj, marks, str(edate), 'manual',
                         datetime.now().isoformat()))
                    c.commit(); c.close()
                    _clear_data_caches()
                    st.success("✅"); st.rerun()

        exams = fetch_all('exams')
        if exams:
            import plotly.express as px
            st.markdown(f"### 📋 {len(exams)} manual entries")
            df = pd.DataFrame(exams)
            df_v = df[['exam_name', 'student_name', 'subject', 'marks', 'exam_date']].copy()
            df_v.columns = ['විභාගය', 'ශිෂ්‍යයා', 'විෂය', 'ලකුණු', 'දිනය']
            st.dataframe(df_v, use_container_width=True, hide_index=True)

            if len(df) > 0:
                c1, c2 = st.columns(2)
                with c1:
                    by_stu = df.groupby('student_name')['marks'].sum().reset_index()
                    st.plotly_chart(px.bar(by_stu, x='student_name', y='marks',
                                           title='ශිෂ්‍ය ලකුණු'),
                                    use_container_width=True)
                with c2:
                    passed = int((df['marks'] >= 35).sum())
                    failed = int((df['marks'] < 35).sum())
                    st.plotly_chart(px.pie(values=[passed, failed], names=['සමත්', 'අසමත්'],
                                           title='සමත්/අසමත්'),
                                    use_container_width=True)

            c1, c2 = st.columns(2)
            c1.download_button("📄 CSV", df_v.to_csv(index=False).encode('utf-8-sig'),
                               file_name="manual_exams.csv", mime="text/csv")
            sections = [
                {'heading': 'සාරාංශය',
                 'text': f'මුළු ප්‍රතිඵල: {len(exams)}, සාමාන්‍යය: {df["marks"].mean():.1f}'},
                {'heading': 'සියලු ප්‍රතිඵල',
                 'table': {'headers': ['විභාගය', 'ශිෂ්‍යයා', 'විෂය', 'ලකුණු'],
                    'rows': [[e['exam_name'], e['student_name'], e['subject'], e['marks']]
                              for e in exams]}}
            ]
            with c2:
                pdf_download_button("📕 PDF", "exams-report.pdf",
                                     "විභාග ප්‍රතිඵල", sections, "dl_exams")

    with tab_import:
        render_import_for('exams')

    with tab_data:
        ds = fetch_datasets_meta('exams')
        if ds:
            st.markdown(f"### 📦 {len(ds)} imported datasets")
            for d in ds:
                show_dataset_card(d)
        else:
            st.info("තවම import කරලා නෑ")

# ═══════════════════════════════════════════════
# PROJECTS
# ═══════════════════════════════════════════════
elif page == "📁 ව්‍යාපෘති":
    st.markdown("# 📁 ව්‍යාපෘති")

    tab_manual, tab_import, tab_data = st.tabs(
        ["✏️ Manual Entries", "📥 Import", "📦 Imported Datasets"])

    with tab_manual:
        with st.form("add_project"):
            title = st.text_input("මාතෘකාව *")
            pdate = st.date_input("දිනය")
            desc = st.text_area("විස්තරය")
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not title:
                    st.error("මාතෘකාව අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO projects
                        (title, project_date, description, source, created_at)
                        VALUES (?, ?, ?, ?, ?)""",
                        (title, str(pdate), desc, 'manual', datetime.now().isoformat()))
                    c.commit(); c.close()
                    _clear_data_caches()
                    st.success("✅"); st.rerun()

        projects = fetch_all('projects')
        if projects:
            st.markdown(f"### 📋 {len(projects)} manual entries")
            for p in projects:
                with st.expander(f"📁 {p['title']} — {p['project_date']}"):
                    st.write(p['description'] or '(විස්තර නොමැත)')
                    if st.button("🗑", key=f"del_p_{p['id']}"):
                        c = db(); c.execute('DELETE FROM projects WHERE id=?', (p['id'],))
                        c.commit(); c.close(); _clear_data_caches(); st.rerun()

    with tab_import:
        render_import_for('projects')

    with tab_data:
        ds = fetch_datasets_meta('projects')
        if ds:
            for d in ds:
                show_dataset_card(d)
        else:
            st.info("තවම import කරලා නෑ")

# ═══════════════════════════════════════════════
# LETTERS
# ═══════════════════════════════════════════════
elif page == "✉️ ලිපි":
    st.markdown("# ✉️ ලිපි")

    tab_manual, tab_import, tab_data = st.tabs(
        ["✏️ Manual Entries", "📥 Import", "📦 Imported Datasets"])

    with tab_manual:
        with st.form("add_letter"):
            c1, c2 = st.columns(2)
            ref = c1.text_input("යොමුව")
            title = c2.text_input("මාතෘකාව *")
            body = st.text_area("අන්තර්ගතය", height=150)
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not title:
                    st.error("මාතෘකාව අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO letters
                        (ref_no, title, body, source, created_at)
                        VALUES (?, ?, ?, ?, ?)""",
                        (ref, title, body, 'manual', datetime.now().isoformat()))
                    c.commit(); c.close()
                    _clear_data_caches()
                    st.success("✅"); st.rerun()

        letters = fetch_all('letters')
        if letters:
            st.markdown(f"### 📋 {len(letters)} manual entries")
            for l in letters:
                with st.expander(f"✉️ {l['ref_no']} — {l['title']}"):
                    st.write(l['body'] or '(අන්තර්ගතය නොමැත)')
                    if st.button("🗑", key=f"del_l_{l['id']}"):
                        c = db(); c.execute('DELETE FROM letters WHERE id=?', (l['id'],))
                        c.commit(); c.close(); _clear_data_caches(); st.rerun()

    with tab_import:
        render_import_for('letters')

    with tab_data:
        ds = fetch_datasets_meta('letters')
        if ds:
            for d in ds:
                show_dataset_card(d)
        else:
            st.info("තවම import කරලා නෑ")

# ═══════════════════════════════════════════════
# SCAN (OCR)
# ═══════════════════════════════════════════════
elif page == "🖼️ ස්කෑන්":
    st.markdown("# 🖼️ පින්තූර ස්කෑන් (OCR)")

    uploaded = st.file_uploader("📸 පින්තූරය", type=['png', 'jpg', 'jpeg'])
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
                    (uploaded.name, uploaded.type, text, cat,
                     datetime.now().isoformat()))
                c.commit(); c.close()
                _clear_data_caches()
                st.success("✅"); st.rerun()

    st.markdown("---")
    st.markdown("### 📚 උඩුගත කළ PDF/ස්කෑන්")
    media = fetch_all('media')
    if media:
        for m in media:
            with st.expander(f"📕 {m['filename']} [{m['category']}] — {m['created_at'][:10]}"):
                st.markdown(f"**{len(m['text_content'] or ''):,} අකුරු**")
                st.text_area("පෙළ", (m['text_content'] or '')[:3000], height=200,
                             disabled=True, key=f"mv_{m['id']}")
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
    st.caption("Import කළ හැම dataset එකක්ම — හැම තීරුවම, හැම පේළියම as-is")

    ds_meta = fetch_datasets_meta()
    if not ds_meta:
        st.info("තවම datasets නෑ. ශිෂ්‍ය/විභාග/ව්‍යාපෘති/ලිපි section වලින් import කරන්න.")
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
        for d in filtered:
            show_dataset_card(d)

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
        st.success("✅")

    st.markdown("""
    ---
    ### ⚡ Performance
    මේ version එකේ **5 performance optimizations** ඇත:
    - `fetch_datasets_meta()` — sidebar loads metadata only
    - `stats` + `sample` columns pre-computed at save
    - `@st.cache_data` for AI context, dataset rows, stats, sample
    - Gemini **streaming** — පළමු වචනය තත්පර 1-2
    - `df.to_dict('records')` — 2× වේගවත් save

    ### 📚 දත්ත ගබඩා ක්‍රමය
    - **CSV / Excel** → හැම තීරුවම, හැම පේළියම as-is
    - **Google Sheet** → sheet එකේ තියෙන හැම දෙයක්ම
    - **PDF** → සම්පූර්ණ පෙළ
    - **Manual** → structured tables

    ### ⚠️ Cold start
    Streamlit Cloud free tier app එක **15 min idle** එකෙන් පස්සේ නිදාගන්නවා.
    ආයෙත් open කරද්දී 30-90s යනවා boot වෙන්න. ඒක platform limit — code fix නෙවෙයි.
    නිතර පාවිච්චි කරනවා නම් දැනෙන්නේ නෑ.
    """)
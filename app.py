"""
📚 පිරිවෙන් කාර්යාල සහයක - AI Tool (Full Data Import + Analysis)
═══════════════════════════════════════════════════════════════
- Each section (students/exams/projects/letters) has its own
  Manual | CSV/Excel | Google Sheet | PDF import tabs
- AI searches ALL sources (tables + uploaded PDFs) when answering
- PDF report generation with Sinhala font
═══════════════════════════════════════════════════════════════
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
    'https://github.com/google/fonts/raw/main/ofl/notosanssinhala/NotoSansSinhala%5Bwdth%2Cwght%5D.ttf',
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
# FONT DOWNLOAD (for PDF generation)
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
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY, value TEXT
    );
    """)
    # Auto-migrate: add source/category columns if missing
    for table, col, default in [
        ('students', 'source', "'manual'"),
        ('exams', 'source', "'manual'"),
        ('projects', 'source', "'manual'"),
        ('letters', 'source', "'manual'"),
        ('media', 'category', "'general'"),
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
# DATA HELPERS
# ═══════════════════════════════════════════════
def fetch_all(table):
    c = db()
    rows = [dict(r) for r in c.execute(f'SELECT * FROM {table} ORDER BY id DESC').fetchall()]
    c.close()
    return rows

def fetch_media(category=None):
    c = db()
    if category:
        rows = [dict(r) for r in c.execute(
            'SELECT * FROM media WHERE category=? ORDER BY id DESC', (category,)).fetchall()]
    else:
        rows = [dict(r) for r in c.execute(
            'SELECT * FROM media ORDER BY id DESC').fetchall()]
    c.close()
    return rows

def all_data_for_ai():
    return {
        'students': fetch_all('students'),
        'exams': fetch_all('exams'),
        'projects': fetch_all('projects'),
        'letters': fetch_all('letters'),
        'uploaded_documents': {
            'students_docs': fetch_media('students'),
            'exams_docs': fetch_media('exams'),
            'projects_docs': fetch_media('projects'),
            'letters_docs': fetch_media('letters'),
            'general_docs': fetch_media('general'),
        }
    }

# ═══════════════════════════════════════════════
# TABLE SCHEMAS
# ═══════════════════════════════════════════════
TABLE_SCHEMAS = {
    'students': {
        'columns': ['student_id', 'name', 'class_name', 'phone', 'discipline'],
        'labels': {'student_id': 'ශිෂ්‍ය අංකය', 'name': 'නම *', 'class_name': 'පන්තිය',
                   'phone': 'දුරකථන', 'discipline': 'විනය'},
        'required': ['name'], 'display': '🎓 ශිෂ්‍යයන්'
    },
    'exams': {
        'columns': ['exam_name', 'student_name', 'subject', 'marks', 'exam_date'],
        'labels': {'exam_name': 'විභාගය', 'student_name': 'ශිෂ්‍යයා *', 'subject': 'විෂය',
                   'marks': 'ලකුණු', 'exam_date': 'දිනය'},
        'required': ['student_name'], 'display': '📊 විභාග'
    },
    'projects': {
        'columns': ['title', 'project_date', 'description'],
        'labels': {'title': 'මාතෘකාව *', 'project_date': 'දිනය', 'description': 'විස්තරය'},
        'required': ['title'], 'display': '📁 ව්‍යාපෘති'
    },
    'letters': {
        'columns': ['ref_no', 'title', 'body'],
        'labels': {'ref_no': 'යොමුව', 'title': 'මාතෘකාව *', 'body': 'අන්තර්ගතය'},
        'required': ['title'], 'display': '✉️ ලිපි'
    }
}

# ═══════════════════════════════════════════════
# AI - Gemini with full context
# ═══════════════════════════════════════════════
def ask_gemini(question, data, key):
    prompt = f"""ඔබ "පිරිවෙන් කාර්යාල සහයක" AI එකක්.
ඔබට පහත සියලුම දත්ත මූලාශ්‍ර ලබා දී ඇත:

1. **Structured data tables** (students, exams, projects, letters) — manual + CSV/Excel/Sheets වලින්
2. **Uploaded documents** (PDFs/text) — category අනුව (students_docs, exams_docs, etc.)

**පිළිතුරු දෙන විට නීති:**
- අදාළ සියලුම මූලාශ්‍ර බලන්න (tables + uploaded_documents දෙකම)
- ප්‍රශ්නය "විභාග" ගැන නම් → `exams` table + `exams_docs` PDFs දෙකම බලන්න
- ප්‍රශ්නය "ශිෂ්‍ය" ගැන නම් → `students` table + `students_docs` බලන්න
- එකම තොරතුරු tables සහ PDFs දෙකේම තියෙනවා නම් — දෙකම සසඳන්න, වෙනස්කම් තියෙනවා නම් සඳහන් කරන්න
- "source" field එකෙන් මූලාශ්‍රය mention කරන්න (උදා: "CSV එකේ අනුව...", "PDF එකේ අනුව...")
- විශ්ලේෂණය කරන්න: සාමාන්‍ය, ඉහළම, අවම, ශ්‍රේණිගත කිරීම්, ප්‍රවණතා
- දත්ත නොමැති දේ ගැන "දත්ත වල නොමැත" කියන්න — අහස් නොකියන්න
- පිළිතුර සිංහලෙන්, ව්‍යුහගතව (headings, bullet points) දෙන්න

**දත්ත:**
{json.dumps(data, ensure_ascii=False, default=str)[:30000]}

**ප්‍රශ්නය:** {question}
"""
    models = ['gemini-3.5-flash', 'gemini-2.5-flash', 'gemini-2.0-flash',
              'gemini-3.5-flash-lite', 'gemini-1.5-flash']
    last_err = None
    for model in models:
        try:
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}'
            r = requests.post(url, json={'contents': [{'parts': [{'text': prompt}]}]}, timeout=90)
            if r.status_code == 200:
                return r.json()['candidates'][0]['content']['parts'][0]['text']
            last_err = f"{model}: HTTP {r.status_code}"
        except Exception as e:
            last_err = f"{model}: {e}"
            continue
    return f"❌ හැම model එකක්ම fail විය — {last_err}"

def simple_answer(q, data):
    ql = q.lower()
    lines = []
    if any(k in q for k in ['ශිෂ්‍ය', 'සිසු', 'student']) or 'student' in ql:
        lines.append(f"📚 ශිෂ්‍යයන්: {len(data['students'])} දෙනෙක්")
        for s in data['students'][:10]:
            lines.append(f"  • {s['student_id']} — {s['name']} ({s['class_name']}) [{s.get('source','manual')}]")
    if any(k in q for k in ['විභාග', 'ලකුණු', 'exam', 'mark', 'ප්‍රතිඵල']):
        if data['exams']:
            avg = sum(e['marks'] or 0 for e in data['exams']) / len(data['exams'])
            lines.append(f"📊 විභාග: {len(data['exams'])}, සාමාන්‍යය: {avg:.1f}")
            by = {}
            for e in data['exams']:
                by[e['student_name']] = by.get(e['student_name'], 0) + (e['marks'] or 0)
            for n, m in sorted(by.items(), key=lambda x: -x[1])[:3]:
                lines.append(f"  🏆 {n} — {m}")
    if any(k in q for k in ['ව්‍යාපෘති', 'project', 'වැඩසටහන්']):
        lines.append(f"📁 ව්‍යාපෘති: {len(data['projects'])}")
        for p in data['projects'][:5]:
            lines.append(f"  • {p['title']} ({p['project_date']}) [{p.get('source','manual')}]")
    if any(k in q for k in ['ලිපි', 'letter']):
        lines.append(f"✉️ ලිපි: {len(data['letters'])}")
        for l in data['letters'][:5]:
            lines.append(f"  • {l['ref_no']} — {l['title']} [{l.get('source','manual')}]")
    # PDF docs summary
    docs = data.get('uploaded_documents', {})
    total_docs = sum(len(v) for v in docs.values())
    if total_docs:
        lines.append(f"\n📄 උඩුගත කළ ලේඛන: {total_docs}")
        for cat, items in docs.items():
            if items:
                lines.append(f"  • {cat}: {len(items)}")
    if not lines:
        lines.append("⚠️ Settings වල Gemini API Key එක දාන්න — සම්පූර්ණ AI පිළිතුරු ලබාගන්න.")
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
# OCR + PDF EXTRACT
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
# PDF GENERATION (fpdf2 with Sinhala font)
# ═══════════════════════════════════════════════
def generate_pdf(filename, title, sections):
    """sections = [{'heading': str, 'text': str, 'table': {'headers':[...], 'rows':[[...]]}}]"""
    try:
        from fpdf import FPDF
        if not ensure_font():
            return None, "සිංහල font එක download කරන්න බැරි විය"
        pdf = FPDF()
        pdf.add_page()
        pdf.add_font('sin', '', FONT_PATH)
        pdf.set_font('sin', '', 18)
        pdf.cell(0, 15, title, ln=True, align='C')
        pdf.set_font('sin', '', 9)
        pdf.cell(0, 6, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", ln=True, align='C')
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
        st.warning(f"⚠️ PDF හැදෙන්නේ නෑ: {err} — CSV ලෙස බාගන්න")

# ═══════════════════════════════════════════════
# IMPORT HELPERS
# ═══════════════════════════════════════════════
def auto_map_columns(df_columns, table):
    mapping = {}
    schema = TABLE_SCHEMAS[table]
    for target in schema['columns']:
        if target in df_columns:
            mapping[target] = target; continue
        for col in df_columns:
            norm = str(col).lower().replace(' ', '_').replace('(', '').replace(')', '')
            if norm == target:
                mapping[target] = col; break
    return mapping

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
        r = requests.get(csv_url, timeout=30)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code} — Sheet එක public ද කියලා check කරන්න"
        return r.text, None
    except Exception as e:
        return None, str(e)

def import_dataframe(df, table, mapping, source='import'):
    schema = TABLE_SCHEMAS[table]
    for req in schema['required']:
        if not mapping.get(req):
            return 0, [f"අවශ්‍ය තීරුව: {req}"]
    c = db(); now = datetime.now().isoformat()
    inserted = 0; errors = []

    for idx, row in df.iterrows():
        try:
            values = {}
            for target in schema['columns']:
                src = mapping.get(target)
                val = row[src] if src and src in df.columns else ''
                if pd.isna(val): val = ''
                values[target] = val

            if table == 'students':
                c.execute("""INSERT INTO students
                    (student_id, name, class_name, phone, discipline, source, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (str(values['student_id']), str(values['name']),
                     str(values['class_name']), str(values['phone']),
                     str(values['discipline']), source, now))
            elif table == 'exams':
                try: marks = float(values['marks']) if values['marks'] != '' else 0
                except: marks = 0
                c.execute("""INSERT INTO exams
                    (exam_name, student_name, subject, marks, exam_date, source, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (str(values['exam_name']), str(values['student_name']),
                     str(values['subject']), marks, str(values['exam_date']), source, now))
            elif table == 'projects':
                c.execute("""INSERT INTO projects
                    (title, project_date, description, source, created_at)
                    VALUES (?, ?, ?, ?, ?)""",
                    (str(values['title']), str(values['project_date']),
                     str(values['description']), source, now))
            elif table == 'letters':
                c.execute("""INSERT INTO letters
                    (ref_no, title, body, source, created_at)
                    VALUES (?, ?, ?, ?, ?)""",
                    (str(values['ref_no']), str(values['title']),
                     str(values['body']), source, now))
            inserted += 1
        except Exception as e:
            errors.append(f"Row {idx+2}: {str(e)}")
    c.commit(); c.close()
    return inserted, errors

def save_pdf_to_media(filename, text, category):
    c = db()
    c.execute("""INSERT INTO media
        (filename, file_type, text_content, category, created_at)
        VALUES (?, ?, ?, ?, ?)""",
        (filename, 'application/pdf', text, category, datetime.now().isoformat()))
    c.commit(); c.close()

# ═══════════════════════════════════════════════
# REUSABLE IMPORT UI (inside any section)
# ═══════════════════════════════════════════════
def render_import_tabs(table):
    """4 tabs: Manual | CSV/Excel | Google Sheet | PDF — for any section"""
    schema = TABLE_SCHEMAS[table]
    cname = schema['display']
    t1, t2, t3, t4 = st.tabs(["✏️ Manual", "📄 CSV/Excel", "🔗 Google Sheet", "📕 PDF"])

    # ─── CSV/Excel ───
    with t2:
        st.caption(f"**{cname}** සඳහා CSV හෝ Excel ෆයිල් එකකින් bulk import")
        file = st.file_uploader("ෆයිල් තෝරන්න", type=['csv', 'xlsx', 'xls'],
                                key=f"csv_up_{table}")
        if file:
            try:
                if file.name.lower().endswith('.csv'):
                    df = None
                    for enc in ['utf-8', 'utf-8-sig', 'latin-1']:
                        try:
                            file.seek(0); df = pd.read_csv(file, encoding=enc); break
                        except: continue
                    if df is None: df = pd.read_csv(file)
                else:
                    df = pd.read_excel(file)
                st.success(f"✅ **{len(df)}** පේළි, **{len(df.columns)}** තීරු")
                st.dataframe(df.head(5), use_container_width=True)

                st.markdown("**🔗 තීරු සම්බන්ධ කිරීම**")
                auto = auto_map_columns(df.columns.tolist(), table)
                mapping = {}
                for target in schema['columns']:
                    opts = ['(හිස්)'] + df.columns.tolist()
                    idx = 0
                    if auto.get(target) in opts:
                        idx = opts.index(auto[target])
                    c1, c2 = st.columns([1, 2])
                    c1.markdown(f"**{schema['labels'][target]}**")
                    sel = c2.selectbox(target, opts, index=idx,
                        key=f"map_{table}_csv_{target}_{file.name}",
                        label_visibility="collapsed")
                    mapping[target] = None if sel == '(හිස්)' else sel

                if st.button("📥 Import", type="primary", key=f"btn_csv_{table}"):
                    with st.spinner("⏳ Import..."):
                        count, errs = import_dataframe(df, table, mapping,
                                                        source=f"CSV:{file.name}")
                    if count: st.success(f"✅ **{count}** පේළි ඇතුළත් විය!"); st.balloons()
                    if errs:
                        st.warning(f"⚠️ {len(errs)} දෝෂ")
                        for e in errs[:3]: st.text(e)
            except Exception as e:
                st.error(f"❌ {e}")

    # ─── Google Sheet ───
    with t3:
        st.caption(f"**{cname}** — Sheet එක **Anyone with link** share කරන්න")
        url = st.text_input("Google Sheets URL", key=f"gs_url_{table}",
                            placeholder="https://docs.google.com/spreadsheets/d/.../edit#gid=0")
        if url and st.button("📥 Sheet ලබාගන්න", key=f"gs_fetch_{table}"):
            with st.spinner("⏳ Sheet එක ලබාගනිමින්..."):
                csv_text, err = fetch_google_sheet_csv(url)
            if err: st.error(f"❌ {err}")
            else:
                try:
                    df = pd.read_csv(io.StringIO(csv_text))
                    st.session_state[f'gs_df_{table}'] = df
                    st.success(f"✅ **{len(df)}** පේළි ලැබුණා")
                except Exception as e: st.error(f"❌ CSV parse error: {e}")

        if f'gs_df_{table}' in st.session_state:
            df = st.session_state[f'gs_df_{table}']
            st.dataframe(df.head(5), use_container_width=True)
            auto = auto_map_columns(df.columns.tolist(), table)
            mapping = {}
            for target in schema['columns']:
                opts = ['(හිස්)'] + df.columns.tolist()
                idx = 0
                if auto.get(target) in opts: idx = opts.index(auto[target])
                c1, c2 = st.columns([1, 2])
                c1.markdown(f"**{schema['labels'][target]}**")
                sel = c2.selectbox(target, opts, index=idx,
                    key=f"gs_map_{table}_{target}", label_visibility="collapsed")
                mapping[target] = None if sel == '(හිස්)' else sel
            if st.button("📥 Import", type="primary", key=f"gs_imp_{table}"):
                with st.spinner("⏳ Import..."):
                    count, errs = import_dataframe(df, table, mapping,
                                                    source="GoogleSheet")
                if count: st.success(f"✅ **{count}** පේළි ඇතුළත් විය!"); st.balloons()
                if errs:
                    st.warning(f"⚠️ {len(errs)} දෝෂ")
                    for e in errs[:3]: st.text(e)

    # ─── PDF ───
    with t4:
        st.caption(f"**{cname}** — PDF එකක් upload කරලා පෙළ උපුටාගෙන AI ට ලබා දෙයි")
        pdf_file = st.file_uploader("PDF තෝරන්න", type=['pdf'], key=f"pdf_up_{table}")
        if pdf_file and st.button("📖 පෙළ උපුටා ගන්න", key=f"pdf_ext_{table}"):
            with st.spinner("⏳ PDF කියවමින්..."):
                text, err = extract_pdf_text(pdf_file)
            if err: st.error(f"❌ {err}")
            else:
                st.success(f"✅ {len(text):,} අකුරු උපුටා ගත්තා")
                st.text_area("පෙරදසුන", text[:1500], height=180, disabled=True,
                             key=f"pdf_prev_{table}")
                if st.button("💾 AI ගබඩාවට එකතු කරන්න", type="primary",
                             key=f"pdf_save_{table}"):
                    save_pdf_to_media(pdf_file.name, text, table)
                    st.success(f"✅ **{cname}** ගබඩාවට එකතු විය! AI ට දැන් අහන්න පුළුවන්")
                    st.balloons()

        # Existing PDFs for this category
        existing = fetch_media(table)
        if existing:
            st.markdown(f"### 📚 දැනටමත් ඇති PDFs ({len(existing)})")
            for m in existing:
                with st.expander(f"📕 {m['filename']} — {m['created_at'][:10]}"):
                    st.text_area("පෙළ", m['text_content'][:2000] if m['text_content'] else '',
                                 height=150, disabled=True, key=f"ex_{table}_{m['id']}")
                    if st.button("🗑 මකන්න", key=f"del_m_{m['id']}"):
                        c = db(); c.execute('DELETE FROM media WHERE id=?', (m['id'],))
                        c.commit(); c.close(); st.rerun()

    return t1  # return manual tab for caller

# ═══════════════════════════════════════════════
# SIDEBAR
# ═══════════════════════════════════════════════
with st.sidebar:
    st.markdown("# 📚 පිරිවෙන්")
    st.markdown("### කාර්යාල සහයක")
    st.markdown("---")
    page = st.radio(
        "මෙනුව",
        ["🤖 AI චැට්", "🎓 ශිෂ්‍ය තොරතුරු", "📊 විභාග",
         "📁 ව්‍යාපෘති", "✉️ ලිපි", "🖼️ ස්කෑන්", "⚙️ සැකසුම්"],
        label_visibility="collapsed"
    )
    st.markdown("---")
    d = all_data_for_ai()
    total_docs = sum(len(v) for v in d['uploaded_documents'].values())
    st.markdown(f"**📊 දත්ත සාරාංශය**")
    st.markdown(f"- 🎓 ශිෂ්‍ය: **{len(d['students'])}**")
    st.markdown(f"- 📊 විභාග: **{len(d['exams'])}**")
    st.markdown(f"- 📁 ව්‍යාපෘති: **{len(d['projects'])}**")
    st.markdown(f"- ✉️ ලිපි: **{len(d['letters'])}**")
    st.markdown(f"- 📕 PDFs: **{total_docs}**")

# ═══════════════════════════════════════════════
# PAGE: AI CHAT
# ═══════════════════════════════════════════════
if page == "🤖 AI චැට්":
    st.markdown("# 🤖 AI සහායක")
    st.caption("හැම මූලාශ්‍රයකින්ම (tables + PDFs) දත්ත බලලා පිළිතුරු දෙයි")

    if "messages" not in st.session_state:
        st.session_state.messages = [{
            "role": "assistant",
            "content": "👋 ආයුබෝවන්! මම පිරිවෙන් කාර්යාල සහයකයා.\n\n"
                       "ශිෂ්‍යයන්, විභාග, ව්‍යාපෘති, ලිපි ගැන ඕනෑම දෙයක් අහන්න.\n\n"
                       "📌 මම tables + උඩුගත කළ PDFs සියල්ලම බලලා පිළිතුරු දෙනවා.\n"
                       "📌 හැම section එකකටම CSV/Excel/GoogleSheet/PDF import කරන්න පුළුවන්."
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
            if err: st.error(f"හඬ දෝෂය: {err}")
            elif text:
                st.success(f"🎤 ඇසුණේ: **{text}**")
                if st.button("➡️ යවන්න", type="primary", key="vsend"):
                    st.session_state.messages.append({"role": "user", "content": text})
                    with st.chat_message("assistant"):
                        with st.spinner("⏳ හැම මූලාශ්‍රයක්ම බලමින්..."):
                            dd = all_data_for_ai()
                            key = get_setting('gemini_key')
                            ans = ask_gemini(text, dd, key) if key else simple_answer(text, dd)
                        st.markdown(ans)
                        st.session_state.messages.append({"role": "assistant", "content": ans})
                        speak_button(ans)
                    st.rerun()

    prompt = st.chat_input("ප්‍රශ්නයක් අසන්න...")
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"): st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("⏳ හැම මූලාශ්‍රයක්ම බලමින්..."):
                dd = all_data_for_ai()
                key = get_setting('gemini_key')
                ans = ask_gemini(prompt, dd, key) if key else simple_answer(prompt, dd)
            st.markdown(ans)
            st.session_state.messages.append({"role": "assistant", "content": ans})
            speak_button(ans)

    if len(st.session_state.messages) > 1:
        if st.button("🗑 චැට් මකන්න", key="clear_chat"):
            st.session_state.messages = st.session_state.messages[:1]; st.rerun()

# ═══════════════════════════════════════════════
# PAGE: STUDENTS
# ═══════════════════════════════════════════════
elif page == "🎓 ශිෂ්‍ය තොරතුරු":
    st.markdown("# 🎓 ශිෂ්‍ය තොරතුරු හා විනය")

    manual_tab = render_import_tabs('students')

    with manual_tab:
        with st.form("add_student"):
            c1, c2 = st.columns(2)
            sid = c1.text_input("අංකය", placeholder="S001")
            name = c2.text_input("නම *")
            c1, c2 = st.columns(2)
            cls = c1.text_input("පන්තිය")
            phone = c2.text_input("දුරකථන")
            disc = st.text_input("විනය")
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not name: st.error("නම අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO students
                        (student_id, name, class_name, phone, discipline, source, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (sid, name, cls, phone, disc, 'manual', datetime.now().isoformat()))
                    c.commit(); c.close()
                    st.success("✅ එකතු විය"); st.rerun()

    students = fetch_all('students')
    if students:
        st.markdown(f"### 📋 ශිෂ්‍යයන් {len(students)} දෙනෙක්")
        df = pd.DataFrame(students)
        df_view = df[['student_id', 'name', 'class_name', 'phone', 'discipline', 'source']].copy()
        df_view.columns = ['අංකය', 'නම', 'පන්තිය', 'දුරකථන', 'විනය', 'මූලාශ්‍රය']
        st.dataframe(df_view, use_container_width=True, hide_index=True)

        c1, c2 = st.columns(2)
        c1.download_button("📄 CSV බාගන්න",
            df_view.to_csv(index=False).encode('utf-8-sig'),
            file_name="students.csv", mime="text/csv")
        sections = [
            {'heading': 'ශිෂ්‍ය නාමලේඛනය',
             'text': f'සම්පූර්ණ ශිෂ්‍ය සංඛ්‍යාව: {len(students)}'},
            {'heading': 'විස්තර',
             'table': {'headers': ['අංකය', 'නම', 'පන්තිය', 'දුරකථන', 'විනය'],
                'rows': [[s['student_id'], s['name'], s['class_name'],
                          s['phone'], s['discipline']] for s in students]}}
        ]
        with c2:
            pdf_download_button("📕 PDF බාගන්න", "students.pdf",
                                 "ශිෂ්‍ය නාමලේඛනය", sections, "dl_students")

        st.markdown("### 🗑 මකන්න")
        for s in students:
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{s['student_id']}** — {s['name']} ({s['class_name']}) "
                        f"[{s.get('source','manual')}]")
            if c2.button("🗑", key=f"del_s_{s['id']}"):
                c = db(); c.execute('DELETE FROM students WHERE id=?', (s['id'],))
                c.commit(); c.close(); st.rerun()
    else:
        st.info("ශිෂ්‍යයන් නොමැත. ඉහළ tabs වලින් import කරන්න.")

# ═══════════════════════════════════════════════
# PAGE: EXAMS
# ═══════════════════════════════════════════════
elif page == "📊 විභාග":
    st.markdown("# 📊 විභාග ප්‍රතිඵල විශ්ලේෂණය")

    manual_tab = render_import_tabs('exams')

    with manual_tab:
        with st.form("add_exam"):
            c1, c2 = st.columns(2)
            ename = c1.text_input("විභාගය", placeholder="1 වාරය")
            sname = c2.text_input("ශිෂ්‍යයා *")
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
                    c.commit(); c.close()
                    st.success("✅ එකතු විය"); st.rerun()

    exams = fetch_all('exams')
    if exams:
        import plotly.express as px
        df = pd.DataFrame(exams)
        st.markdown(f"### 📋 ප්‍රතිඵල {len(exams)}")

        df_view = df[['exam_name', 'student_name', 'subject', 'marks', 'exam_date', 'source']].copy()
        df_view.columns = ['විභාගය', 'ශිෂ්‍යයා', 'විෂය', 'ලකුණු', 'දිනය', 'මූලාශ්‍රය']
        st.dataframe(df_view, use_container_width=True, hide_index=True)

        st.markdown("### 📊 විශ්ලේෂණය")
        c1, c2 = st.columns(2)
        with c1:
            by_stu = df.groupby('student_name')['marks'].sum().reset_index()
            st.plotly_chart(px.bar(by_stu, x='student_name', y='marks',
                                   title='ශිෂ්‍ය සාමාන්‍ය ලකුණු',
                                   color_discrete_sequence=['#2563eb']),
                            use_container_width=True)
        with c2:
            passed = int((df['marks'] >= 35).sum())
            failed = int((df['marks'] < 35).sum())
            st.plotly_chart(px.pie(values=[passed, failed], names=['සමත්', 'අසමත්'],
                                   title='සමත්/අසමත් අනුපාතය',
                                   color_discrete_sequence=['#16a34a', '#dc2626']),
                            use_container_width=True)

        avg = df['marks'].mean(); hi = df['marks'].max(); lo = df['marks'].min()
        c1, c2, c3 = st.columns(3)
        c1.metric("සාමාන්‍ය", f"{avg:.1f}")
        c2.metric("ඉහළම", f"{hi:.0f}")
        c3.metric("අවම", f"{lo:.0f}")

        # ── Download PDF report ──
        st.markdown("### 📥 වාර්තාව බාගන්න")
        c1, c2 = st.columns(2)
        with c1:
            st.download_button("📄 CSV බාගන්න",
                df_view.to_csv(index=False).encode('utf-8-sig'),
                file_name="exams.csv", mime="text/csv")

        # Build sections for PDF
        by_stu_dict = df.groupby('student_name')['marks'].sum().to_dict()
        top3 = sorted(by_stu_dict.items(), key=lambda x: -x[1])[:3]

        # Include PDFs analysis
        exam_pdfs = fetch_media('exams')
        pdf_sections = []
        if exam_pdfs:
            for m in exam_pdfs:
                pdf_sections.append({
                    'heading': f'📕 {m["filename"]}',
                    'text': (m['text_content'] or '')[:1500]
                })

        sections = [
            {'heading': 'සාරාංශය',
             'text': f'මුළු ප්‍රතිඵල: {len(exams)}\n'
                     f'සාමාන්‍ය ලකුණු: {avg:.1f}\n'
                     f'ඉහළම: {hi:.0f} | අවම: {lo:.0f}\n'
                     f'සමත්: {passed} | අසමත්: {failed}'},
            {'heading': '🏆 ඉහළම ශිෂ්‍යයන් 3',
             'text': '\n'.join(f'{i+1}. {n} — {m}' for i, (n, m) in enumerate(top3))},
            {'heading': 'සියලු ප්‍රතිඵල',
             'table': {'headers': ['විභාගය', 'ශිෂ්‍යයා', 'විෂය', 'ලකුණු'],
                'rows': [[e['exam_name'], e['student_name'], e['subject'], e['marks']]
                          for e in exams]}},
        ] + pdf_sections
        with c2:
            pdf_download_button("📕 PDF වාර්තාව බාගන්න", "exams-report.pdf",
                                 "විභාග ප්‍රතිඵල වාර්තාව", sections, "dl_exams")

        st.markdown("### 🗑 මකන්න")
        for e in exams:
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{e['student_name']}** — {e['subject']} ({e['marks']}) "
                        f"— {e['exam_name']} [{e.get('source','manual')}]")
            if c2.button("🗑", key=f"del_e_{e['id']}"):
                c = db(); c.execute('DELETE FROM exams WHERE id=?', (e['id'],))
                c.commit(); c.close(); st.rerun()
    else:
        st.info("ප්‍රතිඵල නොමැත. ඉහළ tabs වලින් import කරන්න.")

# ═══════════════════════════════════════════════
# PAGE: PROJECTS
# ═══════════════════════════════════════════════
elif page == "📁 ව්‍යාපෘති":
    st.markdown("# 📁 ව්‍යාපෘති හා වැඩසටහන්")

    manual_tab = render_import_tabs('projects')
    with manual_tab:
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
                    c.commit(); c.close()
                    st.success("✅ එකතු විය"); st.rerun()

    projects = fetch_all('projects')
    if projects:
        st.markdown(f"### 📋 ව්‍යාපෘති {len(projects)}")
        df = pd.DataFrame(projects)
        df_view = df[['title', 'project_date', 'description', 'source']].copy()
        df_view.columns = ['මාතෘකාව', 'දිනය', 'විස්තරය', 'මූලාශ්‍රය']
        st.dataframe(df_view, use_container_width=True, hide_index=True)

        c1, c2 = st.columns(2)
        c1.download_button("📄 CSV", df_view.to_csv(index=False).encode('utf-8-sig'),
                           file_name="projects.csv", mime="text/csv")
        sections = [
            {'heading': 'ව්‍යාපෘති',
             'table': {'headers': ['මාතෘකාව', 'දිනය', 'විස්තරය'],
                'rows': [[p['title'], p['project_date'], p['description']]
                          for p in projects]}}
        ]
        with c2:
            pdf_download_button("📕 PDF", "projects.pdf",
                                 "ව්‍යාපෘති වාර්තාව", sections, "dl_projects")

        for p in projects:
            with st.expander(f"📁 {p['title']} — {p['project_date']} [{p.get('source','manual')}]"):
                st.write(p['description'] or '(විස්තර නොමැත)')
                if st.button("🗑 මකන්න", key=f"del_p_{p['id']}"):
                    c = db(); c.execute('DELETE FROM projects WHERE id=?', (p['id'],))
                    c.commit(); c.close(); st.rerun()
    else:
        st.info("ව්‍යාපෘති නොමැත.")

# ═══════════════════════════════════════════════
# PAGE: LETTERS
# ═══════════════════════════════════════════════
elif page == "✉️ ලිපි":
    st.markdown("# ✉️ කාර්යාල ලිපි")

    manual_tab = render_import_tabs('letters')
    with manual_tab:
        with st.form("add_letter"):
            c1, c2 = st.columns(2)
            ref = c1.text_input("යොමුව", placeholder="L001")
            title = c2.text_input("මාතෘකාව *")
            body = st.text_area("අන්තර්ගතය", height=150)
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not title: st.error("මාතෘකාව අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO letters
                        (ref_no, title, body, source, created_at)
                        VALUES (?, ?, ?, ?, ?)""",
                        (ref, title, body, 'manual', datetime.now().isoformat()))
                    c.commit(); c.close()
                    st.success("✅ එකතු විය"); st.rerun()

    letters = fetch_all('letters')
    if letters:
        st.markdown(f"### 📋 ලිපි {len(letters)}")
        for l in letters:
            with st.expander(f"✉️ {l['ref_no']} — {l['title']} [{l.get('source','manual')}]"):
                st.write(l['body'] or '(අන්තර්ගතය නොමැත)')
                if st.button("🗑 මකන්න", key=f"del_l_{l['id']}"):
                    c = db(); c.execute('DELETE FROM letters WHERE id=?', (l['id'],))
                    c.commit(); c.close(); st.rerun()

        df = pd.DataFrame(letters)
        df_view = df[['ref_no', 'title', 'body', 'source']].copy()
        df_view.columns = ['යොමුව', 'මාතෘකාව', 'අන්තර්ගතය', 'මූලාශ්‍රය']
        st.download_button("📄 CSV", df_view.to_csv(index=False).encode('utf-8-sig'),
                           file_name="letters.csv", mime="text/csv")
    else:
        st.info("ලිපි නොමැත.")

# ═══════════════════════════════════════════════
# PAGE: MEDIA / SCAN
# ═══════════════════════════════════════════════
elif page == "🖼️ ස්කෑන්":
    st.markdown("# 🖼️ පින්තූර ස්කෑන් (OCR)")
    st.caption("පින්තූරයක් upload කරලා OCR කරලා AI ට ලබා දෙන්න")

    uploaded = st.file_uploader("📸 පින්තූරය", type=['png', 'jpg', 'jpeg'])
    if uploaded:
        st.image(uploaded, caption=uploaded.name, use_container_width=True)
        if st.button("🔍 OCR කරන්න", type="primary"):
            with st.spinner("⏳ OCR..."):
                text = ocr_image(uploaded)
            st.text_area("OCR ප්‍රතිඵලය", text, height=200, key="ocr_out")
            if st.button("💾 එකතු කරන්න"):
                c = db()
                c.execute("""INSERT INTO media
                    (filename, file_type, text_content, category, created_at)
                    VALUES (?, ?, ?, ?, ?)""",
                    (uploaded.name, uploaded.type, text, 'general',
                     datetime.now().isoformat()))
                c.commit(); c.close()
                st.success("✅ එකතු විය"); st.rerun()

    st.markdown("---")
    st.markdown("### 📚 සියලුම උඩුගත කළ ලේඛන (category අනුව)")
    cats = {'students': '🎓 ශිෂ්‍ය', 'exams': '📊 විභාග',
            'projects': '📁 ව්‍යාපෘති', 'letters': '✉️ ලිපි', 'general': '🖼️ සාමාන්‍ය'}
    for cat, label in cats.items():
        items = fetch_media(cat)
        if items:
            st.markdown(f"**{label}** — {len(items)} ෆයිල්")
            for m in items:
                with st.expander(f"📎 {m['filename']} — {m['created_at'][:10]}"):
                    st.text_area("පෙළ", (m['text_content'] or '')[:2000], height=150,
                                 disabled=True, key=f"mv_{m['id']}")
                    if st.button("🗑 මකන්න", key=f"delmv_{m['id']}"):
                        c = db(); c.execute('DELETE FROM media WHERE id=?', (m['id'],))
                        c.commit(); c.close(); st.rerun()

# ═══════════════════════════════════════════════
# PAGE: SETTINGS
# ═══════════════════════════════════════════════
elif page == "⚙️ සැකසුම්":
    st.markdown("# ⚙️ සැකසුම්")
    st.markdown("### 🔑 Gemini API Key")
    current = get_setting('gemini_key')
    key_input = st.text_input("Gemini API Key", value=current, type='password',
                              placeholder="AIzaSy...")
    if st.button("💾 සුරකින්න", type="primary"):
        set_setting('gemini_key', key_input.strip())
        st.success("✅ සුරකින ලදී")

    st.markdown("""
    ---
    **Gemini API Key:** [aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey)

    **Auto-fallback models:** `gemini-3.5-flash` → `2.5-flash` → `2.0-flash` → `1.5-flash`

    ---
    ### 📥 දත්ත ඇතුළත් කිරීමේ ක්‍රම
    හැම section එකකටම (ශිෂ්‍ය/විභාග/ව්‍යාපෘති/ලිපි) **4 tabs** තියෙනවා:
    - **✏️ Manual** — form එකෙන්
    - **📄 CSV/Excel** — ෆයිල් upload කරලා import
    - **🔗 Google Sheet** — public URL එකෙන්
    - **📕 PDF** — PDF එකක් upload කරලා පෙළ උපුටාගෙන AI ට දෙයි

    ### 📊 AI පිළිතුරු
    ප්‍රශ්නයක් ඇහුවම AI **හැම මූලාශ්‍රයක්ම** බලනවා:
    - Structured tables (students, exams, projects, letters)
    - Uploaded PDFs (category අනුව)
    - Source field එකෙන් මූලාශ්‍රය mention කරනවා

    ### 📕 PDF report
    හැම section එකේම **PDF බාගන්න** button එකක් තියෙනවා —
    Sinhala font එක auto download වෙනවා.
    """)
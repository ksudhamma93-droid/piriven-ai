
"""
📚 පිරිවෙන් කාර්යාල සහයක - AI Tool (with Data Import)
═══════════════════════════════════════════════════════════════
Features:
  ✅ CSV / Excel import (bulk)
  ✅ Google Sheets import (public URL)
  ✅ PDF text extraction
  ✅ Gemini 3.5-flash + auto-fallback
  ✅ Sinhala voice in/out
  ✅ OCR for images
═══════════════════════════════════════════════════════════════
"""
import streamlit as st
import streamlit.components.v1 as components
import sqlite3, json, io, re
from datetime import datetime
import pandas as pd
import requests

# ═══════════════════════════════════════════════
# PAGE CONFIG
# ═══════════════════════════════════════════════
st.set_page_config(
    page_title="📚 පිරිවෙන් කාර්යාල සහයක",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ═══════════════════════════════════════════════
# CSS
# ═══════════════════════════════════════════════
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
</style>
""", unsafe_allow_html=True)

# ═══════════════════════════════════════════════
# DATABASE
# ═══════════════════════════════════════════════
DB = 'pirivena.db'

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
        phone TEXT, discipline TEXT, created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS exams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_name TEXT, student_name TEXT, subject TEXT,
        marks REAL, exam_date TEXT, created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT, project_date TEXT, description TEXT, created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS letters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ref_no TEXT, title TEXT, body TEXT, created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS media (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        filename TEXT, file_type TEXT, text_content TEXT, created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY, value TEXT
    );
    """)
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

def fetch_all(table):
    c = db()
    rows = [dict(r) for r in c.execute(f'SELECT * FROM {table} ORDER BY id DESC').fetchall()]
    c.close()
    return rows

def all_data():
    return {
        'students': fetch_all('students'),
        'exams': fetch_all('exams'),
        'projects': fetch_all('projects'),
        'letters': fetch_all('letters'),
        'media': fetch_all('media'),
    }

# ═══════════════════════════════════════════════
# TABLE SCHEMAS (for import mapping)
# ═══════════════════════════════════════════════
TABLE_SCHEMAS = {
    'students': {
        'columns': ['student_id', 'name', 'class_name', 'phone', 'discipline'],
        'labels': {'student_id': 'ශිෂ්‍ය අංකය', 'name': 'නම *', 'class_name': 'පන්තිය',
                   'phone': 'දුරකථන', 'discipline': 'විනය'},
        'required': ['name'],
        'display': '🎓 ශිෂ්‍යයන්'
    },
    'exams': {
        'columns': ['exam_name', 'student_name', 'subject', 'marks', 'exam_date'],
        'labels': {'exam_name': 'විභාගය', 'student_name': 'ශිෂ්‍යයා *', 'subject': 'විෂය',
                   'marks': 'ලකුණු', 'exam_date': 'දිනය'},
        'required': ['student_name'],
        'display': '📊 විභාග'
    },
    'projects': {
        'columns': ['title', 'project_date', 'description'],
        'labels': {'title': 'මාතෘකාව *', 'project_date': 'දිනය', 'description': 'විස්තරය'},
        'required': ['title'],
        'display': '📁 ව්‍යාපෘති'
    },
    'letters': {
        'columns': ['ref_no', 'title', 'body'],
        'labels': {'ref_no': 'යොමුව', 'title': 'මාතෘකාව *', 'body': 'අන්තර්ගතය'},
        'required': ['title'],
        'display': '✉️ ලිපි'
    }
}

# ═══════════════════════════════════════════════
# AI - Gemini
# ═══════════════════════════════════════════════
def ask_gemini(question, data, key):
    prompt = f"""ඔබ "පිරිවෙන් කාර්යාල සහයක" AI එකක්.
පහත දත්ත පදනම් කරගෙන ප්‍රශ්නයට සවිස්තරාත්මක සිංහල පිළිතුරක් දෙන්න.
දත්ත වල නොමැති දේ ගැන අහස් නොකියන්න — "දත්ත වල නොමැත" කියන්න.
සංඛ්‍යා, සාමාන්‍ය, ශ්‍රේණිගත කිරීම් ගණනය කරන්න පුළුවන් නම් කරන්න.

දත්ත:
{json.dumps(data, ensure_ascii=False)[:15000]}

ප්‍රශ්නය: {question}
"""
    models = [
        'gemini-3.5-flash',
        'gemini-2.5-flash',
        'gemini-2.0-flash',
        'gemini-3.5-flash-lite',
        'gemini-1.5-flash',
    ]
    last_err = None
    for model in models:
        try:
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}'
            r = requests.post(url, json={'contents': [{'parts': [{'text': prompt}]}]}, timeout=60)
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
            lines.append(f"  • {s['student_id']} — {s['name']} ({s['class_name']}) — {s['discipline']}")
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
            lines.append(f"  • {p['title']} ({p['project_date']})")
    if any(k in q for k in ['ලිපි', 'letter']):
        lines.append(f"✉️ ලිපි: {len(data['letters'])}")
        for l in data['letters'][:5]:
            lines.append(f"  • {l['ref_no']} — {l['title']}")
    if not lines:
        lines.append("⚠️ Settings වල Gemini API Key එක දාන්න — සම්පූර්ණ AI පිළිතුරු ලබාගන්න.")
        lines.append(f"📊 දැනට: ශිෂ්‍ය {len(data['students'])}, විභාග {len(data['exams'])}, "
                     f"ව්‍යාපෘති {len(data['projects'])}, ලිපි {len(data['letters'])}")
    return '\n'.join(lines)

# ═══════════════════════════════════════════════
# VOICE TTS
# ═══════════════════════════════════════════════
def speak_button(text):
    safe = (text or '').replace('\\', '\\\\').replace('`', "'").replace('\n', ' ')[:500]
    components.html(f"""
    <button onclick="speak()" style="padding:8px 16px;
        background:linear-gradient(90deg,#2563eb,#7c3aed);
        color:white;border:none;border-radius:10px;cursor:pointer;
        font-size:14px;font-family:sans-serif;">
        🔊 කියවන්න
    </button>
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

# ═══════════════════════════════════════════════
# VOICE INPUT
# ═══════════════════════════════════════════════
def transcribe_audio(audio_bytes):
    try:
        import speech_recognition as sr
        r = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(audio_bytes)) as src:
            audio = r.record(src)
        text = r.recognize_google(audio, language='si-LK')
        return text, None
    except Exception as e:
        return None, str(e)

# ═══════════════════════════════════════════════
# OCR
# ═══════════════════════════════════════════════
def ocr_image(file):
    try:
        import pytesseract
        from PIL import Image
        img = Image.open(file)
        return pytesseract.image_to_string(img, lang='sin+eng').strip()
    except Exception as e:
        return f"❌ OCR දෝෂය: {e}"

# ═══════════════════════════════════════════════
# IMPORT HELPERS
# ═══════════════════════════════════════════════
def auto_map_columns(df_columns, table):
    mapping = {}
    schema = TABLE_SCHEMAS[table]
    for target in schema['columns']:
        if target in df_columns:
            mapping[target] = target
            continue
        for col in df_columns:
            if str(col).lower().replace(' ', '_').replace('(', '').replace(')', '') == target:
                mapping[target] = col
                break
    return mapping

def extract_google_sheet_id(url):
    m = re.search(r'/spreadsheets/d/([a-zA-Z0-9-_]+)', url)
    sheet_id = m.group(1) if m else None
    gid_m = re.search(r'[#&]gid=(\d+)', url)
    gid = gid_m.group(1) if gid_m else '0'
    return sheet_id, gid

def fetch_google_sheet_csv(url):
    sheet_id, gid = extract_google_sheet_id(url)
    if not sheet_id:
        return None, "Google Sheet URL එකෙන් sheet ID හමු නොවීය"
    csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
    try:
        r = requests.get(csv_url, timeout=30)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code} — Sheet එක public ද කියලා check කරන්න"
        return r.text, None
    except Exception as e:
        return None, str(e)

def import_dataframe(df, table, mapping):
    schema = TABLE_SCHEMAS[table]
    for req in schema['required']:
        if not mapping.get(req):
            return 0, [f"අවශ්‍ය තීරුව සම්බන්ධ නොකළා: {req}"]

    c = db()
    now = datetime.now().isoformat()
    inserted = 0
    errors = []

    for idx, row in df.iterrows():
        try:
            values = {}
            for target in schema['columns']:
                src = mapping.get(target)
                val = row[src] if src and src in df.columns else ''
                if pd.isna(val):
                    val = ''
                values[target] = val

            if table == 'students':
                c.execute("""INSERT INTO students
                    (student_id, name, class_name, phone, discipline, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (str(values['student_id']), str(values['name']),
                     str(values['class_name']), str(values['phone']),
                     str(values['discipline']), now))
            elif table == 'exams':
                try:
                    marks = float(values['marks']) if values['marks'] != '' else 0
                except:
                    marks = 0
                c.execute("""INSERT INTO exams
                    (exam_name, student_name, subject, marks, exam_date, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (str(values['exam_name']), str(values['student_name']),
                     str(values['subject']), marks,
                     str(values['exam_date']), now))
            elif table == 'projects':
                c.execute("""INSERT INTO projects
                    (title, project_date, description, created_at)
                    VALUES (?, ?, ?, ?)""",
                    (str(values['title']), str(values['project_date']),
                     str(values['description']), now))
            elif table == 'letters':
                c.execute("""INSERT INTO letters
                    (ref_no, title, body, created_at)
                    VALUES (?, ?, ?, ?)""",
                    (str(values['ref_no']), str(values['title']),
                     str(values['body']), now))
            inserted += 1
        except Exception as e:
            errors.append(f"Row {idx+2}: {str(e)}")

    c.commit(); c.close()
    return inserted, errors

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
# REPORT DOWNLOAD
# ═══════════════════════════════════════════════
def download_report_button(title, content_html, key):
    full = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>{title}</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Sinhala:wght@400;700&display=swap" rel="stylesheet">
<style>
body{{font-family:'Noto Sans Sinhala',sans-serif;padding:24px;max-width:900px;margin:0 auto;color:#1f2937;}}
h1{{color:#2563eb;}} table{{width:100%;border-collapse:collapse;margin:16px 0;}}
th,td{{padding:8px 12px;border:1px solid #e5e7eb;text-align:left;font-size:13px;}}
th{{background:#f3f4f6;font-weight:600;}}
.footer{{margin-top:32px;padding-top:16px;border-top:1px solid #e5e7eb;font-size:12px;color:#6b7280;}}
@media print{{body{{padding:0;}}}}
</style></head>
<body>{content_html}
<div class="footer">* PDF එකක් විදියට save කරන්න: <b>Ctrl+P → Save as PDF</b></div>
</body></html>"""
    st.download_button(
        "📄 වාර්තාව ඩවුන්ලෝඩ් (HTML → PDF)",
        data=full, file_name=f"{title}.html", mime="text/html", key=key
    )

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
         "📁 ව්‍යාපෘති", "✉️ ලිපි", "🖼️ මාධ්‍ය / ස්කෑන්",
         "📥 දත්ත ඇතුළත් කිරීම", "⚙️ සැකසුම්"],
        label_visibility="collapsed"
    )
    st.markdown("---")
    d = all_data()
    st.markdown(f"**📊 දත්ත සාරාංශය**")
    st.markdown(f"- 🎓 ශිෂ්‍ය: **{len(d['students'])}**")
    st.markdown(f"- 📊 විභාග: **{len(d['exams'])}**")
    st.markdown(f"- 📁 ව්‍යාපෘති: **{len(d['projects'])}**")
    st.markdown(f"- ✉️ ලිපි: **{len(d['letters'])}**")
    st.markdown(f"- 🖼️ මාධ්‍ය: **{len(d['media'])}**")

# ═══════════════════════════════════════════════
# PAGE 1 — AI CHAT
# ═══════════════════════════════════════════════
if page == "🤖 AI චැට්":
    st.markdown("# 🤖 AI සහායක")
    st.caption("පිරිවෙන් දත්ත ගැන ඕනෑම දෙයක් අහන්න")

    if "messages" not in st.session_state:
        st.session_state.messages = [{
            "role": "assistant",
            "content": "👋 ආයුබෝවන්! මම පිරිවෙන් කාර්යාල සහයකයා.\n\n"
                       "ශිෂ්‍යයන්, විභාග, ව්‍යාපෘති, ලිපි ගැන ඕනෑම දෙයක් අහන්න.\n\n"
                       "📌 පැති තීරුවේ මෙනුවෙන් දත්ත ඇතුළත් කරන්න.\n"
                       "📥 Google Sheets, CSV, PDF වලින් bulk import කරන්නත් පුළුවන්."
        }]

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    with st.expander("🎤 හඬින් අසන්න"):
        audio = None
        if hasattr(st, "audio_input"):
            audio = st.audio_input("හඬ පටිගත කරන්න", key="voice_rec")
        else:
            audio = st.file_uploader("හඬ ෆයිල් එකක් upload කරන්න",
                                     type=['wav', 'mp3', 'm4a', 'ogg'], key="voice_up")

        if audio:
            with st.spinner("🎤 හඬ හඳුනාගනිමින්..."):
                bytes_data = audio.read() if hasattr(audio, "read") else audio
                text, err = transcribe_audio(bytes_data)
            if err:
                st.error(f"හඬ දෝෂය: {err}")
            elif text:
                st.success(f"🎤 ඇසුණේ: **{text}**")
                if st.button("➡️ මේක යවන්න", type="primary", key="voice_send"):
                    st.session_state.messages.append({"role": "user", "content": text})
                    with st.chat_message("assistant"):
                        with st.spinner("⏳ සිතමින්..."):
                            dd = all_data()
                            key = get_setting('gemini_key')
                            if key:
                                try:
                                    ans = ask_gemini(text, dd, key)
                                except Exception as e:
                                    ans = f"❌ AI දෝෂය: {e}\n\n{simple_answer(text, dd)}"
                            else:
                                ans = simple_answer(text, dd)
                        st.markdown(ans)
                        st.session_state.messages.append({"role": "assistant", "content": ans})
                        speak_button(ans)
                    st.rerun()

    prompt = st.chat_input("ප්‍රශ්නයක් අසන්න...")

    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("⏳ සිතමින්..."):
                dd = all_data()
                key = get_setting('gemini_key')
                if key:
                    try:
                        ans = ask_gemini(prompt, dd, key)
                    except Exception as e:
                        ans = f"❌ AI දෝෂය: {e}\n\n{simple_answer(prompt, dd)}"
                else:
                    ans = simple_answer(prompt, dd)
            st.markdown(ans)
            st.session_state.messages.append({"role": "assistant", "content": ans})
            speak_button(ans)

    if len(st.session_state.messages) > 1:
        if st.button("🗑 චැට් ඉතිහාසය මකන්න", key="clear_chat"):
            st.session_state.messages = st.session_state.messages[:1]
            st.rerun()

# ═══════════════════════════════════════════════
# PAGE 2 — STUDENTS
# ═══════════════════════════════════════════════
elif page == "🎓 ශිෂ්‍ය තොරතුරු":
    st.markdown("# 🎓 ශිෂ්‍ය තොරතුරු හා විනය වාර්තා")

    with st.expander("➕ නව ශිෂ්‍යයෙක් එකතු කරන්න", expanded=False):
        with st.form("add_student"):
            c1, c2 = st.columns(2)
            sid = c1.text_input("ශිෂ්‍ය අංකය", placeholder="S001")
            name = c2.text_input("නම *", placeholder="සුනිල් පෙරේරා")
            c1, c2 = st.columns(2)
            cls = c1.text_input("පන්තිය", placeholder="10")
            phone = c2.text_input("දුරකථන", placeholder="0771234567")
            disc = st.text_input("විනය තත්ත්වය", placeholder="හොඳයි")
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not name:
                    st.error("නම අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO students
                        (student_id, name, class_name, phone, discipline, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                        (sid, name, cls, phone, disc, datetime.now().isoformat()))
                    c.commit(); c.close()
                    st.success("✅ එකතු විය")
                    st.rerun()

    students = fetch_all('students')
    if students:
        st.markdown(f"### 📋 ශිෂ්‍යයන් {len(students)} දෙනෙක්")
        df = pd.DataFrame(students)
        df_view = df[['student_id', 'name', 'class_name', 'phone', 'discipline']].copy()
        df_view.columns = ['අංකය', 'නම', 'පන්තිය', 'දුරකථන', 'විනය']
        st.dataframe(df_view, use_container_width=True, hide_index=True)

        st.markdown("### 🗑 මකන්න")
        for s in students:
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{s['student_id']}** — {s['name']} ({s['class_name']}) — {s['discipline']}")
            if c2.button("🗑", key=f"del_s_{s['id']}"):
                c = db(); c.execute('DELETE FROM students WHERE id=?', (s['id'],))
                c.commit(); c.close()
                st.rerun()

        rows_html = "".join(
            f"<tr><td>{s['student_id']}</td><td>{s['name']}</td>"
            f"<td>{s['class_name']}</td><td>{s['phone']}</td>"
            f"<td>{s['discipline']}</td></tr>" for s in students
        )
        content = f"""<h1>ශිෂ්‍ය නාමලේඛනය</h1>
        <p>නිකුත් කළ දිනය: {datetime.now().strftime('%Y-%m-%d')}</p>
        <table><thead><tr><th>අංකය</th><th>නම</th><th>පන්තිය</th>
        <th>දුරකථන</th><th>විනය</th></tr></thead><tbody>{rows_html}</tbody></table>"""
        download_report_button("students-report", content, key="dl_students")
    else:
        st.info("ශිෂ්‍යයන් නොමැත. 📥 දත්ත ඇතුළත් කිරීම මෙනුවෙන් bulk import කරන්න.")

# ═══════════════════════════════════════════════
# PAGE 3 — EXAMS
# ═══════════════════════════════════════════════
elif page == "📊 විභාග":
    st.markdown("# 📊 විභාග ප්‍රතිඵල විශ්ලේෂණය")

    with st.expander("➕ නව ප්‍රතිඵලයක් එකතු කරන්න", expanded=False):
        with st.form("add_exam"):
            c1, c2 = st.columns(2)
            ename = c1.text_input("විභාගය", placeholder="1 වාරය")
            sname = c2.text_input("ශිෂ්‍යයා *")
            c1, c2 = st.columns(2)
            subj = c1.text_input("විෂය", placeholder="ගණිතය")
            marks = c2.number_input("ලකුණු (100ට)", 0.0, 100.0, 0.0)
            edate = st.date_input("දිනය")
            if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
                if not sname:
                    st.error("ශිෂ්‍යයා අවශ්‍යයි")
                else:
                    c = db()
                    c.execute("""INSERT INTO exams
                        (exam_name, student_name, subject, marks, exam_date, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                        (ename, sname, subj, marks, str(edate), datetime.now().isoformat()))
                    c.commit(); c.close()
                    st.success("✅ එකතු විය")
                    st.rerun()

    exams = fetch_all('exams')
    if exams:
        import plotly.express as px
        df = pd.DataFrame(exams)

        st.markdown(f"### 📋 ප්‍රතිඵල {len(exams)}")
        df_view = df[['exam_name', 'student_name', 'subject', 'marks', 'exam_date']].copy()
        df_view.columns = ['විභාගය', 'ශිෂ්‍යයා', 'විෂය', 'ලකුණු', 'දිනය']
        st.dataframe(df_view, use_container_width=True, hide_index=True)

        st.markdown("### 📊 විශ්ලේෂණය")
        c1, c2 = st.columns(2)
        with c1:
            by_stu = df.groupby('student_name')['marks'].sum().reset_index()
            fig1 = px.bar(by_stu, x='student_name', y='marks',
                          title='ශිෂ්‍ය සාමාන්‍ය ලකුණු',
                          color_discrete_sequence=['#2563eb'])
            st.plotly_chart(fig1, use_container_width=True)
        with c2:
            passed = int((df['marks'] >= 35).sum())
            failed = int((df['marks'] < 35).sum())
            fig2 = px.pie(values=[passed, failed], names=['සමත්', 'අසමත්'],
                          title='සමත්/අසමත් අනුපාතය',
                          color_discrete_sequence=['#16a34a', '#dc2626'])
            st.plotly_chart(fig2, use_container_width=True)

        st.markdown("### 📈 සාරාංශය")
        avg = df['marks'].mean()
        hi = df['marks'].max()
        lo = df['marks'].min()
        c1, c2, c3 = st.columns(3)
        c1.metric("සාමාන්‍ය ලකුණු", f"{avg:.1f}")
        c2.metric("ඉහළම ලකුණ", f"{hi:.0f}")
        c3.metric("අවම ලකුණ", f"{lo:.0f}")

        st.markdown("### 🗑 මකන්න")
        for e in exams:
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{e['student_name']}** — {e['subject']} ({e['marks']}) — {e['exam_name']}")
            if c2.button("🗑", key=f"del_e_{e['id']}"):
                c = db(); c.execute('DELETE FROM exams WHERE id=?', (e['id'],))
                c.commit(); c.close()
                st.rerun()

        rows = "".join(
            f"<tr><td>{e['exam_name']}</td><td>{e['student_name']}</td>"
            f"<td>{e['subject']}</td><td>{e['marks']}</td>"
            f"<td>{'සමත්' if e['marks']>=35 else 'අසමත්'}</td></tr>"
            for e in exams
        )
        content = f"""<h1>විභාග ප්‍රතිඵල වාර්තාව</h1>
        <p>නිකුත් කළ දිනය: {datetime.now().strftime('%Y-%m-%d')}</p>
        <p>සාමාන්‍ය ලකුණු: <b>{avg:.1f}</b> | ඉහළම: <b>{hi:.0f}</b> | අවම: <b>{lo:.0f}</b></p>
        <table><thead><tr><th>විභාගය</th><th>ශිෂ්‍යයා</th><th>විෂය</th>
        <th>ලකුණු</th><th>තත්ත්වය</th></tr></thead><tbody>{rows}</tbody></table>"""
        download_report_button("exams-report", content, key="dl_exams")
    else:
        st.info("ප්‍රතිඵල නොමැත. 📥 Import මෙනුවෙන් bulk import කරන්න.")

# ═══════════════════════════════════════════════
# PAGE 4 — PROJECTS
# ═══════════════════════════════════════════════
elif page == "📁 ව්‍යාපෘති":
    st.markdown("# 📁 ව්‍යාපෘති හා වැඩසටහන්")

    with st.form("add_project"):
        title = st.text_input("මාතෘකාව *")
        pdate = st.date_input("දිනය")
        desc = st.text_area("විස්තරය")
        if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
            if not title:
                st.error("මාතෘකාව අවශ්‍යයි")
            else:
                c = db()
                c.execute("""INSERT INTO projects (title, project_date, description, created_at)
                    VALUES (?, ?, ?, ?)""",
                    (title, str(pdate), desc, datetime.now().isoformat()))
                c.commit(); c.close()
                st.success("✅ එකතු විය")
                st.rerun()

    projects = fetch_all('projects')
    if projects:
        for p in projects:
            with st.expander(f"📁 {p['title']} — {p['project_date']}"):
                st.write(p['description'] or '(විස්තර නොමැත)')
                if st.button("🗑 මකන්න", key=f"del_p_{p['id']}"):
                    c = db(); c.execute('DELETE FROM projects WHERE id=?', (p['id'],))
                    c.commit(); c.close()
                    st.rerun()
    else:
        st.info("ව්‍යාපෘති නොමැත.")

# ═══════════════════════════════════════════════
# PAGE 5 — LETTERS
# ═══════════════════════════════════════════════
elif page == "✉️ ලිපි":
    st.markdown("# ✉️ කාර්යාල ලිපි")

    with st.form("add_letter"):
        c1, c2 = st.columns(2)
        ref = c1.text_input("යොමු අංකය", placeholder="L001")
        title = c2.text_input("මාතෘකාව *")
        body = st.text_area("අන්තර්ගතය", height=150)
        if st.form_submit_button("💾 එකතු කරන්න", type="primary"):
            if not title:
                st.error("මාතෘකාව අවශ්‍යයි")
            else:
                c = db()
                c.execute("""INSERT INTO letters (ref_no, title, body, created_at)
                    VALUES (?, ?, ?, ?)""",
                    (ref, title, body, datetime.now().isoformat()))
                c.commit(); c.close()
                st.success("✅ එකතු විය")
                st.rerun()

    letters = fetch_all('letters')
    if letters:
        for l in letters:
            with st.expander(f"✉️ {l['ref_no']} — {l['title']}"):
                st.write(l['body'] or '(අන්තර්ගතය නොමැත)')
                if st.button("🗑 මකන්න", key=f"del_l_{l['id']}"):
                    c = db(); c.execute('DELETE FROM letters WHERE id=?', (l['id'],))
                    c.commit(); c.close()
                    st.rerun()
    else:
        st.info("ලිපි නොමැත.")

# ═══════════════════════════════════════════════
# PAGE 6 — MEDIA / OCR
# ═══════════════════════════════════════════════
elif page == "🖼️ මාධ්‍ය / ස්කෑන්":
    st.markdown("# 🖼️ මාධ්‍ය / ස්කෑන්")
    st.caption("පින්තූරයක් upload කරලා OCR කරලා දත්ත ගබඩාවට එකතු කරන්න.")

    uploaded = st.file_uploader("📸 පින්තූරය තෝරන්න", type=['png', 'jpg', 'jpeg'])
    if uploaded:
        st.image(uploaded, caption=uploaded.name, use_container_width=True)
        if st.button("🔍 OCR කරන්න", type="primary"):
            with st.spinner("⏳ OCR කරමින්..."):
                text = ocr_image(uploaded)
            st.text_area("OCR ප්‍රතිඵලය", text, height=200, key="ocr_result")
            if st.button("💾 දත්ත ගබඩාවට එකතු කරන්න"):
                c = db()
                c.execute("""INSERT INTO media (filename, file_type, text_content, created_at)
                    VALUES (?, ?, ?, ?)""",
                    (uploaded.name, uploaded.type, text, datetime.now().isoformat()))
                c.commit(); c.close()
                st.success("✅ එකතු විය")
                st.rerun()

    st.markdown("---")
    st.markdown("### 📚 එකතු කළ මාධ්‍ය")
    media = fetch_all('media')
    if media:
        for m in media:
            with st.expander(f"📎 {m['filename']} — {m['created_at'][:10]}"):
                st.text_area("පෙළ", m['text_content'] or '', height=200,
                             disabled=True, key=f"m_{m['id']}")
                if st.button("🗑 මකන්න", key=f"del_m_{m['id']}"):
                    c = db(); c.execute('DELETE FROM media WHERE id=?', (m['id'],))
                    c.commit(); c.close()
                    st.rerun()
    else:
        st.info("මාධ්‍ය නොමැත.")

# ═══════════════════════════════════════════════
# PAGE 7 — DATA IMPORT (NEW!)
# ═══════════════════════════════════════════════
elif page == "📥 දත්ත ඇතුළත් කිරීම":
    st.markdown("# 📥 දත්ත ඇතුළත් කිරීම")
    st.caption("CSV, Excel, Google Sheets, PDF වලින් දත්ත bulk ලෙස ඇතුළත් කරන්න")

    source = st.radio(
        "මූලාශ්‍රය",
        ["📄 CSV / Excel ෆයිල්", "🔗 Google Sheets URL", "📕 PDF ෆයිල්"],
        horizontal=True, key="import_source"
    )

    st.markdown("---")

    # ═════════ CSV / Excel ═════════
    if source == "📄 CSV / Excel ෆයිල්":
        file = st.file_uploader("CSV හෝ Excel ෆයිල් තෝරන්න",
            type=['csv', 'xlsx', 'xls'], key="csv_upload")

        if file:
            try:
                if file.name.lower().endswith('.csv'):
                    df = None
                    for enc in ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252']:
                        try:
                            file.seek(0)
                            df = pd.read_csv(file, encoding=enc)
                            break
                        except:
                            continue
                    if df is None:
                        df = pd.read_csv(file)
                else:
                    df = pd.read_excel(file)

                st.success(f"✅ ෆයිල් කියවා ගත්තා — **{len(df)}** පේළි, **{len(df.columns)}** තීරු")

                st.markdown("### 👀 පෙරදසුන (පළමු 10 පේළි)")
                st.dataframe(df.head(10), use_container_width=True)

                st.markdown("### 🎯 කුමන ගබඩාවටද?")
                table = st.selectbox("Table එක තෝරන්න",
                    ['students', 'exams', 'projects', 'letters'],
                    format_func=lambda x: TABLE_SCHEMAS[x]['display'],
                    key="csv_table")

                st.markdown("### 🔗 තීරු සම්බන්ධ කිරීම")
                st.caption("ඔයාගේ ෆයිල් එකේ තීරු මේ ගබඩාවේ තීරු වලට ගැලපෙන්න. Auto-detect කරලා තියෙනවා.")
                schema = TABLE_SCHEMAS[table]
                auto_map = auto_map_columns(df.columns.tolist(), table)
                mapping = {}

                for target in schema['columns']:
                    options = ['(හිස්)'] + df.columns.tolist()
                    default_idx = 0
                    if auto_map.get(target) and auto_map[target] in options:
                        default_idx = options.index(auto_map[target])

                    col1, col2 = st.columns([1, 2])
                    col1.markdown(f"**{schema['labels'][target]}**")
                    selected = col2.selectbox(target, options, index=default_idx,
                        key=f"map_{table}_{target}_{file.name}",
                        label_visibility="collapsed")
                    mapping[target] = None if selected == '(හිස්)' else selected

                if st.button("📥 දත්ත ඇතුළත් කරන්න", type="primary", key="csv_import_btn"):
                    with st.spinner("⏳ Import කරමින්..."):
                        count, errors = import_dataframe(df, table, mapping)
                    if count:
                        st.success(f"✅ **{count}** පේළි සාර්ථකව ඇතුළත් විය!")
                        st.balloons()
                    if errors:
                        st.warning(f"⚠️ **{len(errors)}** දෝෂ:")
                        for err in errors[:5]:
                            st.text(err)
            except Exception as e:
                st.error(f"❌ ෆයිල් කියවීමේ දෝෂය: {e}")

    # ═════════ Google Sheets ═════════
    elif source == "🔗 Google Sheets URL":
        st.info("""
        **⚠️ වැදගත්:** Sheet එක **"Anyone with the link"** ලෙස share කරලා තියෙන්න ඕනේ.

        Sheet → **Share** → **General access** → **Anyone with the link** → **Viewer** → **Done**

        ඊට පස්සේ URL එක මෙතන paste කරන්න.
        """)

        url = st.text_input("Google Sheets URL එක paste කරන්න",
            placeholder="https://docs.google.com/spreadsheets/d/1ABC.../edit#gid=0")

        if url and st.button("📥 Sheet එක ලබාගන්න", key="gs_fetch"):
            with st.spinner("⏳ Sheet එක ලබාගනිමින්..."):
                csv_text, err = fetch_google_sheet_csv(url)

            if err:
                st.error(f"❌ {err}")
            else:
                try:
                    df = pd.read_csv(io.StringIO(csv_text))
                    st.session_state['gs_df'] = df
                    st.success(f"✅ **{len(df)}** පේළි, **{len(df.columns)}** තීරු ලැබුණා")
                except Exception as e:
                    st.error(f"❌ CSV parse error: {e}")

        if 'gs_df' in st.session_state:
            df = st.session_state['gs_df']
            st.markdown("### 👀 පෙරදසුන")
            st.dataframe(df.head(10), use_container_width=True)

            table = st.selectbox("Table එක තෝරන්න",
                ['students', 'exams', 'projects', 'letters'],
                format_func=lambda x: TABLE_SCHEMAS[x]['display'],
                key="gs_table")

            st.markdown("### 🔗 තීරු සම්බන්ධ කිරීම")
            schema = TABLE_SCHEMAS[table]
            auto_map = auto_map_columns(df.columns.tolist(), table)
            mapping = {}

            for target in schema['columns']:
                options = ['(හිස්)'] + df.columns.tolist()
                default_idx = 0
                if auto_map.get(target) and auto_map[target] in options:
                    default_idx = options.index(auto_map[target])

                col1, col2 = st.columns([1, 2])
                col1.markdown(f"**{schema['labels'][target]}**")
                selected = col2.selectbox(target, options, index=default_idx,
                    key=f"gs_map_{table}_{target}",
                    label_visibility="collapsed")
                mapping[target] = None if selected == '(හිස්)' else selected

            if st.button("📥 දත්ත ඇතුළත් කරන්න", type="primary", key="gs_import_btn"):
                with st.spinner("⏳ Import කරමින්..."):
                    count, errors = import_dataframe(df, table, mapping)
                if count:
                    st.success(f"✅ **{count}** පේළි ඇතුළත් විය!")
                    st.balloons()
                if errors:
                    st.warning(f"⚠️ **{len(errors)}** දෝෂ")
                    for err in errors[:5]:
                        st.text(err)

    # ═════════ PDF ═════════
    elif source == "📕 PDF ෆයිල්":
        st.markdown("""
        PDF ෆයිල් එකකින් පෙළ උපුටාගෙන **මාධ්‍ය ගබඩාවට** එකතු කරයි.

        ඊට පස්සේ **AI චැට්** එකෙන් ඒ ගැන ප්‍රශ්න අහන්න පුළුවන්.
        """)

        file = st.file_uploader("PDF ෆයිල් තෝරන්න", type=['pdf'], key="pdf_upload")

        if file and st.button("📖 PDF පෙළ උපුටා ගන්න", key="pdf_extract"):
            with st.spinner("⏳ PDF කියවමින්..."):
                text, err = extract_pdf_text(file)

            if err:
                st.error(f"❌ {err}")
            else:
                st.success(f"✅ පෙළ උපුටා ගත්තා ({len(text):,} අකුරු)")
                st.text_area("පෙරදසුන (පළමු 2000 අකුරු)", text[:2000], height=200, disabled=True)

                if st.button("💾 මාධ්‍ය ගබඩාවට එකතු කරන්න", type="primary", key="pdf_save"):
                    c = db()
                    c.execute("""INSERT INTO media
                        (filename, file_type, text_content, created_at)
                        VALUES (?, ?, ?, ?)""",
                        (file.name, 'application/pdf', text, datetime.now().isoformat()))
                    c.commit(); c.close()
                    st.success("✅ එකතු විය! දැන් AI ට මේ ගැන අහන්න පුළුවන්")
                    st.balloons()

# ═══════════════════════════════════════════════
# PAGE 8 — SETTINGS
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
    **Gemini API Key එකක් නොමිලේ ලබාගන්න:**
    👉 [aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey)

    **Model list (auto-fallback):**
    - `gemini-3.5-flash` (ප්‍රථම තේරීම)
    - `gemini-2.5-flash`
    - `gemini-2.0-flash`
    - `gemini-3.5-flash-lite`
    - `gemini-1.5-flash`

    ---
    **📥 Data Import:**
    - **CSV / Excel** — Upload කරලා import
    - **Google Sheets** — Sheet එක "Anyone with link" share කරන්න
    - **PDF** — පෙළ උපුටාගෙන මාධ්‍ය ගබඩාවට

    **📌 CSV/Excel නිර්දේශිත තීරු නම්:**

    **ශිෂ්‍යයන්:** `student_id, name, class_name, phone, discipline`

    **විභාග:** `exam_name, student_name, subject, marks, exam_date`

    **ව්‍යාපෘති:** `title, project_date, description`

    **ලිපි:** `ref_no, title, body`

    ---
    **හඬ (Voice):**
    - 🔊 TTS: Browser එකේම වැඩ කරයි
    - 🎤 හඬ ආදානය: `SpeechRecognition` package

    **OCR:**
    - `tesseract-ocr` + `tesseract-ocr-sin` install කරන්න
    - Streamlit Cloud: `packages.txt` වලට එකතු කරන්න
    """)

"""
📚 පිරිවෙන් කාර්යාල සහයක - AI Tool
═══════════════════════════════════════════════════════════════
GitHub + Streamlit Cloud වලට deploy කරන විදිය:
  1. GitHub repo එකකට app.py + requirements.txt දාන්න
  2. https://share.streamlit.io → New app → repo select → Deploy
  3. https://<your-app>.streamlit.app ලැබෙනවා

Local run:
  pip install -r requirements.txt
  streamlit run app.py
═══════════════════════════════════════════════════════════════
"""
import streamlit as st
import streamlit.components.v1 as components
import sqlite3, os, json, io, random
from datetime import datetime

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
# CSS + Sinhala Font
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
    .main-title {
        background: linear-gradient(90deg, #2563eb, #7c3aed);
        -webkit-background-clip: text; background-clip: text;
        -webkit-text-fill-color: transparent; font-weight: 700;
    }
    .stat-card {
        background: white; border: 1px solid #e5e7eb;
        border-radius: 12px; padding: 16px;
        box-shadow: 0 1px 3px rgba(0,0,0,.05);
    }
    .stat-num {
        font-size: 32px; font-weight: 700;
        background: linear-gradient(90deg, #2563eb, #7c3aed);
        -webkit-background-clip: text; background-clip: text;
        -webkit-text-fill-color: transparent;
    }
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

# ═══════════════════════════════════════════════
# DATA HELPERS
# ═══════════════════════════════════════════════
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
# AI - Gemini
# ═══════════════════════════════════════════════
def ask_gemini(question, data, key):
    import requests
    prompt = f"""ඔබ "පිරිවෙන් කාර්යාල සහයක" AI එකක්.
පහත දත්ත පදනම් කරගෙන ප්‍රශ්නයට සවිස්තරාත්මක සිංහල පිළිතුරක් දෙන්න.
දත්ත වල නොමැති දේ ගැන අහස් නොකියන්න — "දත්ත වල නොමැත" කියන්න.
සංඛ්‍යා, සාමාන්‍ය, ශ්‍රේණිගත කිරීම් ගණනය කරන්න පුළුවන් නම් කරන්න.

දත්ත:
{json.dumps(data, ensure_ascii=False)[:15000]}

ප්‍රශ්නය: {question}
"""
    url = f'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent?key={key}'
    r = requests.post(url, json={'contents': [{'parts': [{'text': prompt}]}]}, timeout=60)
    if r.status_code != 200:
        return f"❌ API දෝෂය: {r.status_code}\n{r.text[:200]}"
    return r.json()['candidates'][0]['content']['parts'][0]['text']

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
# VOICE - TTS via browser
# ═══════════════════════════════════════════════
def speak_button(text, key):
    safe = text.replace('`', '').replace('\\', '\\\\').replace('\n', ' ')[:500]
    components.html(f"""
    <button onclick="speak()" style="padding:8px 16px;background:linear-gradient(90deg,#2563eb,#7c3aed);
        color:white;border:none;border-radius:10px;cursor:pointer;font-size:14px;font-family:sans-serif;">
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
    """, height=50, key=key)

# ═══════════════════════════════════════════════
# VOICE INPUT - audio transcription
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
        return f"❌ OCR දෝෂය: {e}\n(පද්ධතියේ Tesseract install කරන්න)"

# ═══════════════════════════════════════════════
# HTML REPORT / PDF DOWNLOAD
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
.footer{{margin-top:32px;padding-top:16px;border-top:1px solid #e5e7eb;
font-size:12px;color:#6b7280;}}
@media print{{body{{padding:0;}}}}
</style></head>
<body>{content_html}
<div class="footer">* PDF එකක් විදියට save කරන්න: <b>Ctrl+P (හෝ Cmd+P) → Save as PDF</b></div>
</body></html>"""
    st.download_button(
        "📄 වාර්තාව ඩවුන්ලෝඩ් (HTML → PDF)",
        data=full,
        file_name=f"{title}.html",
        mime="text/html",
        key=key
    )

# ═══════════════════════════════════════════════
# SIDEBAR MENU
# ═══════════════════════════════════════════════
with st.sidebar:
    st.markdown("# 📚 පිරිවෙන්")
    st.markdown("### කාර්යාල සහයක")
    st.markdown("---")
    page = st.radio(
        "මෙනුව",
        ["🤖 AI චැට්", "🎓 ශිෂ්‍ය තොරතුරු", "📊 විභාග",
         "📁 ව්‍යාපෘති", "✉️ ලිපි", "🖼️ මාධ්‍ය / ස්කෑන්", "⚙️ සැකසුම්"],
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
# PAGE 1 — AI CHAT (default, ChatGPT-style)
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
                       "🎤 පහළින් හඬින් අහන්නත් පුළුවන්."
        }]

    # Chat history
    for i, msg in enumerate(st.session_state.messages):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Voice input expander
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
                        speak_button(ans, key=f"speak_{random.randint(1,99999)}")
                    st.rerun()

    # Text input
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
            speak_button(ans, key=f"speak_{random.randint(1,99999)}")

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
            disc = st.text_input("විනය තත්ත්වය", placeholder="හොඳයි / ප්‍රමාද වීම")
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
        import pandas as pd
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

        # Report download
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
        st.info("ශිෂ්‍යයන් නොමැත.")

# ═══════════════════════════════════════════════
# PAGE 3 — EXAMS
# ═══════════════════════════════════════════════
elif page == "📊 විභාග":
    st.markdown("# 📊 විභාග ප්‍රතිඵල විශ්ලේෂණය")

    with st.expander("➕ නව ප්‍රතිඵලයක් එකතු කරන්න", expanded=False):
        with st.form("add_exam"):
            c1, c2 = st.columns(2)
            ename = c1.text_input("විභාගය", placeholder="1 වාරය / මාසික පරීක්ෂණය")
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
        import pandas as pd
        import plotly.express as px
        df = pd.DataFrame(exams)

        st.markdown(f"### 📋 ප්‍රතිඵල {len(exams)}")
        df_view = df[['exam_name', 'student_name', 'subject', 'marks', 'exam_date']].copy()
        df_view.columns = ['විභාගය', 'ශිෂ්‍යයා', 'විෂය', 'ලකුණු', 'දිනය']
        st.dataframe(df_view, use_container_width=True, hide_index=True)

        # Analysis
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

        # Stats
        st.markdown("### 📈 සාරාංශය")
        avg = df['marks'].mean()
        hi = df['marks'].max()
        lo = df['marks'].min()
        c1, c2, c3 = st.columns(3)
        c1.metric("සාමාන්‍ය ලකුණු", f"{avg:.1f}")
        c2.metric("ඉහළම ලකුණ", f"{hi:.0f}")
        c3.metric("අවම ලකුණ", f"{lo:.0f}")

        # Delete
        st.markdown("### 🗑 මකන්න")
        for e in exams:
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{e['student_name']}** — {e['subject']} ({e['marks']}) — {e['exam_name']}")
            if c2.button("🗑", key=f"del_e_{e['id']}"):
                c = db(); c.execute('DELETE FROM exams WHERE id=?', (e['id'],))
                c.commit(); c.close()
                st.rerun()

        # Report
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
        st.info("ප්‍රතිඵල නොමැත.")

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
    st.caption("පින්තූරයක් upload කරලා OCR කරලා දත්ත ගබඩාවට එකතු කරන්න. AI ට ඒ ගැන අහන්න පුළුවන්.")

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
                st.success("✅ එකතු විය — දැන් AI ට මේ ගැන අහන්න පුළුවන්")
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
# PAGE 7 — SETTINGS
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

    **Key නොමැති විට:** සරල keyword search පමණක් ක්‍රියා කරයි.

    ---
    **හඬ (Voice):**
    - 🔊 TTS: Browser එකේම වැඩ කරයි
    - 🎤 හඬ ආදානය: `SpeechRecognition` package එක අවශ්‍ය

    **OCR:**
    - පද්ධතියේ `tesseract-ocr` + `tesseract-ocr-sin` install කරන්න
    - Streamlit Cloud: `packages.txt` ෆයිල් එකට එකතු කරන්න

    **දත්ත ගබඩාව:**
    - SQLite (`pirivena.db`) — local file
    - Streamlit Cloud වල persistence නොමැත (restart වූ විට reset වේ)
    - තිරසාර ගබඩාවක් අවශ්‍ය නම් Supabase/Firebase භාවිතා කරන්න
    """)
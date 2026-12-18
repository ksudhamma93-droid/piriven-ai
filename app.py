# -*- coding: utf-8 -*-
"""පිරිවෙන් AI සහායක — ස්මාර්ට් පරිපාලන මෙවලම"""
import io
import os
import re
from datetime import datetime, date
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types
from pypdf import PdfReader

APP_NAME = "පිරිවෙන් AI සහායක"
DEFAULT_MODELS = ["gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]

REQUIRED_COLS = {
    "students": ["id", "name", "grade", "class", "gender", "dob", "guardian", "phone", "address", "enrolled", "status"],
    "teachers": ["id", "name", "subject", "qualification", "phone", "email", "joined", "status"],
    "marks": ["id", "student_id", "student_name", "subject", "term", "marks", "max_marks", "date"],
    "attendance": ["id", "student_id", "student_name", "date", "status"],
}

NAV_ITEMS = [
    ("dashboard", "🏠 උපකරණ පුවරුව"),
    ("students", "👨‍🎓 සිසුන්"),
    ("teachers", "👨‍🏫 ගුරුවරු"),
    ("marks", "📝 විභාග ලකුණු"),
    ("attendance", "📅 පැමිණීම"),
    ("ai", "💬 AI සහායක"),
    ("reports", "📄 වාර්තා"),
    ("settings", "⚙️ සැකසුම්"),
]

st.set_page_config(page_title=APP_NAME, page_icon="🏫", layout="wide", initial_sidebar_state="expanded")


# ==================== STATE ====================
def init_state():
    for key, cols in REQUIRED_COLS.items():
        st.session_state.setdefault(key, pd.DataFrame(columns=cols))
    st.session_state.setdefault("chat_history", [])
    st.session_state.setdefault("api_key_input", "")
    st.session_state.setdefault("model_name", DEFAULT_MODELS[0])
    st.session_state.setdefault("page", "dashboard")
    st.session_state.setdefault("pdf_texts", {})

init_state()


# ==================== HELPERS ====================
def next_id(prefix, df, id_col="id"):
    if df.empty or id_col not in df.columns:
        return f"{prefix}001"
    existing = df[id_col].astype(str).str.extract(rf"{prefix}(\d+)")[0].dropna()
    if existing.empty:
        return f"{prefix}001"
    return f"{prefix}{existing.astype(int).max() + 1:03d}"


def fill_ids(df, prefix, id_col="id"):
    if df.empty or id_col not in df.columns:
        return df
    nums = []
    for val in df[id_col]:
        if pd.notna(val) and str(val).strip():
            m = re.match(rf"{prefix}(\d+)", str(val).strip())
            if m:
                nums.append(int(m.group(1)))
    counter = max(nums) + 1 if nums else 1
    for i in range(len(df)):
        val = df.at[i, id_col]
        if pd.isna(val) or str(val).strip() in ("", "nan", "None"):
            df.at[i, id_col] = f"{prefix}{counter:03d}"
            counter += 1
    return df


def ensure_columns(df, required):
    for col in required:
        if col not in df.columns:
            df[col] = ""
    return df


def get_secret_key():
    try:
        val = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        if val:
            return val
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "").strip()


def active_api_key():
    return (st.session_state.get("api_key_input") or "").strip() or get_secret_key()


def to_sheet_csv_url(url):
    url = url.strip()
    if "output=csv" in url or "format=csv" in url:
        return url
    if "docs.google.com/spreadsheets/d/" in url:
        base = url.split("/edit")[0].split("/pubhtml")[0]
        gid = "0"
        if "gid=" in url:
            gid = url.split("gid=")[1].split("&")[0].split("#")[0]
        if "/pub" in url:
            return f"{base}/pub?gid={gid}&single=true&output=csv"
        return f"{base}/export?format=csv&gid={gid}"
    return url


def read_tabular_file(uploaded):
    if uploaded.name.lower().endswith(".csv"):
        return pd.read_csv(uploaded).fillna("")
    return pd.read_excel(uploaded).fillna("")


def extract_pdf_text(uploaded):
    reader = PdfReader(io.BytesIO(uploaded.getvalue()))
    return "\n".join(
        f"[පිටුව {i+1}] {(p.extract_text() or '').strip()}"
        for i, p in enumerate(reader.pages)
    )


def load_sample_data():
    students = [
        ["S001", "සමන් කුමාර", "10", "A", "පිරිමි", "2010-05-15", "නන්දසේන", "0771234567", "කොළඹ", "2024-01-15", "ක්‍රියාකාරී"],
        ["S002", "නිමලී සිල්වා", "10", "A", "ගැහැණු", "2010-08-22", "රත්නසේන", "0772345678", "මහනුවර", "2024-01-15", "ක්‍රියාකාරී"],
        ["S003", "රුවන් පෙරේරා", "10", "B", "පිරිමි", "2010-03-10", "සුනිල්", "0773456789", "ගාල්ල", "2024-01-15", "ක්‍රියාකාරී"],
        ["S004", "අනුර ජයසිංහ", "11", "B", "පිරිමි", "2009-11-08", "අමරසිංහ", "0774567890", "කොළඹ", "2023-01-15", "ක්‍රියාකාරී"],
        ["S005", "දිල්හානි ප්‍රනාන්දු", "11", "B", "ගැහැණු", "2009-06-20", "කමලා", "0775678901", "මහනුවර", "2023-01-15", "ක්‍රියාකාරී"],
    ]
    teachers = [
        ["T001", "විමලධර්ම හිමි", "බුද්ධ ධර්මය, පාලි", "M.A.", "0712345678", "wimala@pirivena.lk", "2020-01-15", "ක්‍රියාකාරී"],
        ["T002", "සුමනසාර හිමි", "සිංහල, සංස්කෘත", "B.A.", "0713456789", "", "2021-06-01", "ක්‍රියාකාරී"],
        ["T003", "නන්දා මිය", "ගණිතය, විද්‍යාව", "B.Sc.", "0714567890", "", "2019-03-10", "ක්‍රියාකාරී"],
    ]
    marks = [
        ["M001", "S001", "සමන් කුමාර", "ගණිතය", "1 වාරය", 85, 100, "2024-03-15"],
        ["M002", "S002", "නිමලී සිල්වා", "ගණිතය", "1 වාරය", 78, 100, "2024-03-15"],
        ["M003", "S003", "රුවන් පෙරේරා", "සිංහල", "1 වාරය", 92, 100, "2024-03-16"],
        ["M004", "S004", "අනුර ජයසිංහ", "සිංහල", "1 වාරය", 65, 100, "2024-03-16"],
        ["M005", "S005", "දිල්හානි ප්‍රනාන්දු", "ඉංග්‍රීසි", "1 වාරය", 88, 100, "2024-03-17"],
    ]
    attendance = [
        ["A001", "S001", "සමන් කුමාර", "2024-03-18", "පැමිණියා"],
        ["A002", "S002", "නිමලී සිල්වා", "2024-03-18", "පැමිණියා"],
        ["A003", "S003", "රුවන් පෙරේරා", "2024-03-18", "නොපැමිණියා"],
        ["A004", "S004", "අනුර ජයසිංහ", "2024-03-18", "පැමිණියා"],
        ["A005", "S005", "දිල්හානි ප්‍රනාන්දු", "2024-03-18", "ප්‍රමාද"],
    ]
    st.session_state.students = pd.DataFrame(students, columns=REQUIRED_COLS["students"])
    st.session_state.teachers = pd.DataFrame(teachers, columns=REQUIRED_COLS["teachers"])
    st.session_state.marks = pd.DataFrame(marks, columns=REQUIRED_COLS["marks"])
    st.session_state.attendance = pd.DataFrame(attendance, columns=REQUIRED_COLS["attendance"])


def build_context_text():
    parts = []
    for key, label in [("students", "සිසුන්"), ("teachers", "ගුරුවරු"),
                       ("marks", "විභාග ලකුණු"), ("attendance", "පැමිණීම")]:
        df = st.session_state[key]
        if not df.empty:
            parts.append(f"### {label} ({len(df)} පේළි)\n{df.head(300).to_csv(index=False)}")
    for fname, ftxt in st.session_state.pdf_texts.items():
        parts.append(f"### PDF: {fname}\n{ftxt[:3000]}")
    return "\n\n".join(parts) if parts else "දත්ත නොමැත."


def ask_ai(question, history):
    api_key = active_api_key()
    if not api_key:
        return "⚠️ Settings වෙත ගොස් Gemini API Key ඇතුළත් කරන්න."
    client = genai.Client(api_key=api_key)
    system = (
        "ඔබ ශ්‍රී ලංකාවේ පිරිවෙන් අධ්‍යාපන ආයතනයක විශේෂඥ පරිපාලන AI සහායකයෙකි.\n"
        "කාර්යය: සිසුන්, ගුරුවරු, විභාග ලකුණු, පැමිණීම තාර්කිකව විශ්ලේෂණය කර සිංහලෙන් පිළිතුරු දීම.\n\n"
        "නීති:\n"
        "- සෑම විටම සිංහලෙන් පිළිතුරු දෙන්න\n"
        "- ගණනය කිරීම් (සාමාන්‍ය, මධ්‍යස්ථ, ශ්‍රේණිගත, ප්‍රතිශත) නිවැරදිව සිදු කරන්න\n"
        "- වගු ආකාරයෙන් (markdown tables) පිළිතුරු දෙන්න\n"
        "- දත්ත නොමැතිනම් පැහැදිලිව කියන්න — අනුමාන නොකරන්න\n"
        "- සියලු පේළි භාවිත කරන්න (නියැදියක් නොව)\n"
        "- පිරිවෙන් සංස්කෘතික සන්දර්භය තේරුම් ගන්න\n\n"
        f"## දැනට ඇති දත්ත:\n{build_context_text()[:28000]}"
    )
    contents = []
    for h in history[-6:]:
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=h["q"])]))
        contents.append(types.Content(role="model", parts=[types.Part.from_text(text=h["a"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=question)]))
    models_to_try = [st.session_state.model_name] + [m for m in DEFAULT_MODELS if m != st.session_state.model_name]
    last_err = None
    for m in models_to_try:
        try:
            res = client.models.generate_content(
                model=m, contents=contents,
                config=types.GenerateContentConfig(system_instruction=system, temperature=0.2),
            )
            st.session_state.model_name = m
            return (res.text or "").strip() or "පිළිතුරක් සකස් කළ නොහැකි විය."
        except Exception as e:
            last_err = e
    return f"AI දෝෂය: {last_err}"


def render_voice_speaker(text, idx):
    escaped = text.replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"').replace("\n", " ")
    components.html(
        f"""
        <div style="display:flex;gap:8px;margin-top:4px;">
          <button onclick="speak_{idx}()" style="border:1px solid #d1d5db;background:#f9fafb;border-radius:8px;padding:4px 10px;cursor:pointer;font-size:12px;">🔊 අසන්න</button>
          <button onclick="window.speechSynthesis.cancel()" style="border:1px solid #e5e7eb;background:#fff;border-radius:8px;padding:4px 8px;cursor:pointer;font-size:12px;">⏹ නවතන්න</button>
        </div>
        <script>
          function speak_{idx}() {{
            window.speechSynthesis.cancel();
            const u = new SpeechSynthesisUtterance("{escaped}");
            u.lang = "si-LK"; u.rate = 0.95;
            window.speechSynthesis.speak(u);
          }}
        </script>
        """,
        height=38,
    )


def render_mic_recorder():
    components.html(
        """
        <div style="display:flex;flex-direction:column;gap:8px;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <button id="micBtn" onclick="startRec()" style="border:none;background:#111827;color:#fff;border-radius:999px;padding:8px 14px;cursor:pointer;font-size:13px;">🎤 කටහඬින් කියන්න</button>
            <span id="micStatus" style="font-size:12px;color:#4b5563;"></span>
          </div>
          <textarea id="voiceOut" style="width:100%;min-height:60px;border:1px solid #d1d5db;border-radius:8px;padding:8px;font-family:inherit;font-size:13px;" placeholder="කටහඬින් කියූ දේ මෙහි පෙන්වයි. Copy කරගන්න."></textarea>
        </div>
        <script>
          function startRec() {
            const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
            const stEl = document.getElementById("micStatus");
            const outEl = document.getElementById("voiceOut");
            if (!SR) { stEl.innerText = "මෙම browser එක Speech Recognition සඳහා සහාය නොදක්වයි (Chrome භාවිත කරන්න)."; return; }
            const rec = new SR();
            rec.lang = "si-LK"; rec.interimResults = false;
            stEl.innerText = "සවන් දෙමින්...";
            rec.onresult = (e) => {
              const txt = e.results[0][0].transcript;
              outEl.value = txt; outEl.select();
              stEl.innerText = "✅ හඳුනාගත්තා! Copy කරගන්න.";
              navigator.clipboard?.writeText(txt).catch(() => {});
            };
            rec.onerror = (e) => { stEl.innerText = "දෝෂය: " + e.error; };
            rec.start();
          }
        </script>
        """,
        height=130,
    )


def build_full_report(title):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    html = f"""<!DOCTYPE html><html lang="si"><head><meta charset="utf-8"><title>{title}</title>
<style>
body {{ font-family: 'Noto Sans Sinhala','Iskoola Pota',sans-serif; padding:24px; color:#111; max-width:1000px; margin:0 auto; }}
h1 {{ color:#1f2937; border-bottom:3px solid #4f46e5; padding-bottom:10px; }}
h2 {{ color:#374151; margin-top:28px; border-bottom:2px solid #e5e7eb; padding-bottom:6px; }}
h3 {{ color:#4b5563; margin-top:18px; }}
table {{ border-collapse:collapse; margin:10px 0; width:100%; font-size:12px; }}
th,td {{ border:1px solid #d1d5db; padding:6px 10px; text-align:left; }}
th {{ background:#f3f4f6; font-weight:bold; }}
tr:nth-child(even) {{ background:#f9fafb; }}
.stat {{ background:#eef2ff; padding:8px 12px; border-radius:6px; display:inline-block; margin:4px; }}
.footer {{ margin-top:40px; font-size:12px; color:#6b7280; text-align:center; }}
@media print {{ .no-print {{ display:none !important; }} }}
</style></head><body>
<button class="no-print" onclick="window.print()" style="position:fixed;top:10px;right:10px;padding:12px 24px;background:#4f46e5;color:white;border:none;border-radius:8px;cursor:pointer;z-index:1000;font-size:14px;font-weight:bold;box-shadow:0 2px 8px rgba(0,0,0,0.2);">🖨️ Print / Save as PDF</button>
<h1>🏫 {title}</h1><p style="color:#6b7280;">සකස් කළේ: {now}</p>"""
    if not st.session_state.students.empty:
        df = st.session_state.students
        html += f"<h2>👨‍🎓 සිසුන් ({len(df)})</h2>" + df.head(500).to_html(index=False, escape=True)
        if 'grade' in df.columns:
            html += "<h3>📊 ශ්‍රේණි අනුව</h3><div>"
            for g, c in df.groupby('grade').size().items():
                html += f"<span class='stat'><b>{g}</b>: {c}</span>"
            html += "</div>"
    if not st.session_state.teachers.empty:
        df = st.session_state.teachers
        html += f"<h2>👨‍🏫 ගුරුවරු ({len(df)})</h2>" + df.head(200).to_html(index=False, escape=True)
    if not st.session_state.marks.empty:
        df = st.session_state.marks.copy()
        df['marks'] = pd.to_numeric(df['marks'], errors='coerce')
        df['max_marks'] = pd.to_numeric(df['max_marks'], errors='coerce')
        df['pct'] = (df['marks'] / df['max_marks'] * 100).round(1)
        html += f"<h2>📝 විභාග ලකුණු ({len(df)})</h2>" + df.head(500).to_html(index=False, escape=True)
        html += "<h3>📊 විෂය අනුව සාමාන්‍ය</h3><div>"
        for subj, g in df.groupby('subject'):
            html += f"<span class='stat'><b>{subj}</b>: {g['pct'].mean():.1f}%</span>"
        html += "</div>"
    if not st.session_state.attendance.empty:
        df = st.session_state.attendance
        html += f"<h2>📅 පැමිණීම ({len(df)})</h2>" + df.head(1000).to_html(index=False, escape=True)
        present = len(df[df['status'] == 'පැමිණියා'])
        pct = present / len(df) * 100 if len(df) > 0 else 0
        html += f"<p><b>පැමිණීමේ අනුපාතය:</b> {pct:.1f}% ({present}/{len(df)})</p>"
    if st.session_state.chat_history:
        html += "<h2>💬 AI සංවාදය</h2>"
        for h in st.session_state.chat_history[-5:]:
            html += f"<div style='margin:10px 0;padding:10px;background:#f9fafb;border-left:3px solid #4f46e5;'><p><b>ප්‍රශ්නය:</b> {h['q']}</p><p><b>පිළිතුර:</b> {h['a'][:800]}</p></div>"
    html += f"<div class='footer'>© {APP_NAME} — {datetime.now().year}</div></body></html>"
    return html


# ==================== PAGES ====================
def render_dashboard():
    st.markdown("## 🏠 උපකරණ පුවරුව")
    students, teachers = st.session_state.students, st.session_state.teachers
    marks, att = st.session_state.marks, st.session_state.attendance
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("👨‍🎓 සිසුන්", len(students))
    col2.metric("👨‍🏫 ගුරුවරු", len(teachers))
    col3.metric("📝 ලකුණු", len(marks))
    col4.metric("📅 පැමිණීම්", len(att))

    if all(df.empty for df in [students, teachers, marks, att]):
        st.info("👋 **ආයුබෝවන්!** ආරම්භ කිරීමට පහත බොත්තම ඔබන්න හෝ වම් පස මෙනුවෙන් පිටුවකට යන්න.")
        col1, col2 = st.columns(2)
        if col1.button("🎬 නැවතුම් දත්ත පූරණය (Demo)", use_container_width=True, type="primary"):
            load_sample_data()
            st.success("✅ Demo දත්ත පූරණය විය!")
            st.rerun()
        if col2.button("👨‍🎓 සිසුන් එකතු කිරීම ආරම්භ", use_container_width=True):
            st.session_state.page = "students"
            st.rerun()
        return

    st.markdown("---")
    col1, col2 = st.columns(2)
    with col1:
        if not students.empty and 'grade' in students.columns:
            st.markdown("### 📊 ශ්‍රේණි අනුව සිසුන්")
            st.bar_chart(students.groupby('grade').size().sort_index())
    with col2:
        if not marks.empty:
            st.markdown("### 📈 විෂය අනුව සාමාන්‍ය %")
            df_m = marks.copy()
            df_m['marks'] = pd.to_numeric(df_m['marks'], errors='coerce')
            df_m['max_marks'] = pd.to_numeric(df_m['max_marks'], errors='coerce')
            df_m['pct'] = df_m['marks'] / df_m['max_marks'] * 100
            subj = df_m.groupby('subject')['pct'].mean().sort_values(ascending=False)
            if not subj.empty:
                st.bar_chart(subj)

    if not marks.empty:
        st.markdown("---")
        st.markdown("### 🆕 මෑත ලකුණු")
        st.dataframe(marks.tail(5)[['student_name', 'subject', 'marks', 'max_marks', 'term']], use_container_width=True, hide_index=True)


def render_students():
    st.markdown("## 👨‍🎓 සිසුන් කළමනාකරණය")
    df_s = st.session_state.students

    with st.expander("➕ නව සිසුවෙකු එකතු කරන්න", expanded=df_s.empty):
        with st.form("add_student", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            name = c1.text_input("නම *")
            grade = c2.selectbox("ශ්‍රේණිය *", ["6", "7", "8", "9", "10", "11", "12", "13"])
            cls = c3.text_input("පන්තිය", placeholder="A")
            c1, c2, c3 = st.columns(3)
            gender = c1.selectbox("ස්ත්‍රී/පුරුෂ", ["පිරිමි", "ගැහැණු"])
            dob = c2.date_input("උපන් දිනය", value=date(2010, 1, 1))
            enrolled = c3.date_input("ඇතුළත් දිනය", value=date.today())
            c1, c2 = st.columns(2)
            guardian = c1.text_input("භාරකරු")
            phone = c2.text_input("දුරකථන")
            address = st.text_area("ලිපිනය", height=60)
            if st.form_submit_button("✅ එකතු කරන්න", type="primary", use_container_width=True):
                if not name.strip():
                    st.error("❌ නම අවශ්‍යයි")
                else:
                    new_id = next_id("S", df_s)
                    new_row = pd.DataFrame([{
                        "id": new_id, "name": name.strip(), "grade": grade, "class": cls.strip(),
                        "gender": gender, "dob": str(dob), "guardian": guardian.strip(),
                        "phone": phone.strip(), "address": address.strip(),
                        "enrolled": str(enrolled), "status": "ක්‍රියාකාරී"
                    }])
                    st.session_state.students = pd.concat([df_s, new_row], ignore_index=True)
                    st.success(f"✅ '{name}' (ID: {new_id}) එකතු විය")
                    st.rerun()

    if not df_s.empty:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("මුළු සිසුන්", len(df_s))
        c2.metric("පිරිමි", int((df_s['gender'] == 'පිරිමි').sum()))
        c3.metric("ගැහැණු", int((df_s['gender'] == 'ගැහැණු').sum()))
        c4.metric("ක්‍රියාකාරී", int((df_s['status'] == 'ක්‍රියාකාරී').sum()))
        st.markdown("---")
        search = st.text_input("🔍 සොයන්න (නම, ID, ශ්‍රේණිය, පන්තිය)", key="student_search")
        if search:
            mask = df_s.astype(str).apply(lambda c: c.str.contains(search, case=False, na=False)).any(axis=1)
            filtered = df_s[mask]
            st.caption(f"සොයාගත්තා: {len(filtered)}")
            st.dataframe(filtered, use_container_width=True, hide_index=True)
        else:
            st.markdown("**✏️ සංස්කරණය:** පහත වගුවේ පේළි සෘජුවම වෙනස් / එකතු කරන්න")
            edited = st.data_editor(df_s, num_rows="dynamic", use_container_width=True, hide_index=True, key="students_editor")
            if not edited.equals(df_s):
                cleaned = edited.dropna(how='all').reset_index(drop=True)
                cleaned = fill_ids(cleaned, "S")
                st.session_state.students = cleaned
                st.rerun()
        st.download_button("📥 CSV බාගත", df_s.to_csv(index=False).encode('utf-8'), "students.csv", "text/csv")
    else:
        st.info("තවම සිසුන් නැත.")


def render_teachers():
    st.markdown("## 👨‍🏫 ගුරුවරු කළමනාකරණය")
    df_t = st.session_state.teachers

    with st.expander("➕ නව ගුරුවරයෙකු එකතු කරන්න", expanded=df_t.empty):
        with st.form("add_teacher", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input("නම *")
            subject = c2.text_input("විෂය(ය)", placeholder="බුද්ධ ධර්මය, පාලි")
            c1, c2, c3 = st.columns(3)
            qualification = c1.text_input("සුදුසුකම්", placeholder="B.A.")
            phone = c2.text_input("දුරකථන")
            email = c3.text_input("විද්‍යුත් තැපෑල")
            joined = st.date_input("එකතු වූ දිනය", value=date.today())
            if st.form_submit_button("✅ එකතු කරන්න", type="primary", use_container_width=True):
                if not name.strip():
                    st.error("❌ නම අවශ්‍යයි")
                else:
                    new_id = next_id("T", df_t)
                    new_row = pd.DataFrame([{
                        "id": new_id, "name": name.strip(), "subject": subject.strip(),
                        "qualification": qualification.strip(), "phone": phone.strip(),
                        "email": email.strip(), "joined": str(joined), "status": "ක්‍රියාකාරී"
                    }])
                    st.session_state.teachers = pd.concat([df_t, new_row], ignore_index=True)
                    st.success(f"✅ '{name}' (ID: {new_id}) එකතු විය")
                    st.rerun()

    if not df_t.empty:
        c1, c2 = st.columns(2)
        c1.metric("මුළු ගුරුවරු", len(df_t))
        c2.metric("ක්‍රියාකාරී", int((df_t['status'] == 'ක්‍රියාකාරී').sum()))
        st.markdown("---")
        edited = st.data_editor(df_t, num_rows="dynamic", use_container_width=True, hide_index=True, key="teachers_editor")
        if not edited.equals(df_t):
            cleaned = edited.dropna(how='all').reset_index(drop=True)
            cleaned = fill_ids(cleaned, "T")
            st.session_state.teachers = cleaned
            st.rerun()
        st.download_button("📥 CSV බාගත", df_t.to_csv(index=False).encode('utf-8'), "teachers.csv", "text/csv")
    else:
        st.info("තවම ගුරුවරු නැත.")


def render_marks():
    st.markdown("## 📝 විභාග ලකුණු")
    students = st.session_state.students
    active = students[students['status'] == 'ක්‍රියාකාරී'] if not students.empty else students
    if active.empty:
        st.warning("⚠️ පළමුව සිසුන් එකතු කරන්න.")
        return
    df_m = st.session_state.marks

    with st.expander("➕ නව ලකුණු එකතු කරන්න", expanded=df_m.empty):
        student_opts = {f"{r['id']} — {r['name']} ({r['grade']}{r['class']})": r['id'] for _, r in active.iterrows()}
        existing_subjects = sorted(set(df_m['subject'].dropna().tolist())) if not df_m.empty else []
        placeholder = "උදා: " + ", ".join(existing_subjects[:3]) if existing_subjects else "උදා: ගණිතය"
        with st.form("add_mark", clear_on_submit=True):
            c1, c2 = st.columns(2)
            student = c1.selectbox("සිසුවා *", list(student_opts.keys()))
            term = c2.selectbox("වාරය", ["1 වාරය", "2 වාරය", "3 වාරය", "වාරාන්ත", "අනෙක"])
            c1, c2, c3, c4 = st.columns(4)
            subject = c1.text_input("විෂය *", placeholder=placeholder)
            marks = c2.number_input("ලකුණු *", min_value=0.0, step=0.5)
            max_marks = c3.number_input("උපරිම", min_value=1.0, value=100.0, step=1.0)
            dv = c4.date_input("දිනය", value=date.today())
            if st.form_submit_button("✅ සුරකින්න", type="primary", use_container_width=True):
                if not subject.strip():
                    st.error("විෂය අවශ්‍යයි")
                elif marks > max_marks:
                    st.error("ලකුණු උපරිමයට වඩා වැඩියි")
                else:
                    sid = student_opts[student]
                    sname = active[active['id'] == sid]['name'].iloc[0]
                    new_id = next_id("M", df_m)
                    new_row = pd.DataFrame([{
                        "id": new_id, "student_id": sid, "student_name": sname,
                        "subject": subject.strip(), "term": term,
                        "marks": marks, "max_marks": max_marks, "date": str(dv)
                    }])
                    st.session_state.marks = pd.concat([df_m, new_row], ignore_index=True)
                    st.success(f"✅ {sname} — {subject}: {marks}/{max_marks}")
                    st.rerun()

    df_m = st.session_state.marks
    if not df_m.empty:
        df_calc = df_m.copy()
        df_calc['marks'] = pd.to_numeric(df_calc['marks'], errors='coerce')
        df_calc['max_marks'] = pd.to_numeric(df_calc['max_marks'], errors='coerce')
        df_calc['pct'] = (df_calc['marks'] / df_calc['max_marks'] * 100).round(1)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("මුළු ලකුණු", len(df_m))
        c2.metric("සාමාන්‍ය %", f"{df_calc['pct'].mean():.1f}")
        c3.metric("වැඩිම %", f"{df_calc['pct'].max():.1f}")
        c4.metric("අඩුම %", f"{df_calc['pct'].min():.1f}")
        st.markdown("---")
        c1, c2 = st.columns(2)
        subj_filter = c1.selectbox("විෂය", ["සියල්ල"] + sorted(df_m['subject'].dropna().unique().tolist()))
        term_filter = c2.selectbox("වාරය", ["සියල්ල"] + sorted(df_m['term'].dropna().unique().tolist()))
        view = df_m.copy()
        if subj_filter != "සියල්ල":
            view = view[view['subject'] == subj_filter]
        if term_filter != "සියල්ල":
            view = view[view['term'] == term_filter]
        view_d = view.copy()
        view_d['%'] = (pd.to_numeric(view_d['marks'], errors='coerce') / pd.to_numeric(view_d['max_marks'], errors='coerce') * 100).round(1)
        st.dataframe(view_d, use_container_width=True, hide_index=True)
        if not view.empty:
            st.markdown("### 📊 විෂය අනුව සාමාන්‍ය %")
            st.bar_chart(view_d.groupby('subject')['%'].mean().sort_values(ascending=False))
        st.download_button("📥 CSV බාගත", df_m.to_csv(index=False).encode('utf-8'), "marks.csv", "text/csv")


def render_attendance():
    st.markdown("## 📅 පැමිණීම")
    students = st.session_state.students
    active = students[students['status'] == 'ක්‍රියාකාරී'] if not students.empty else students
    if active.empty:
        st.warning("⚠️ පළුව සිසුන් එකතු කරන්න.")
        return

    with st.expander("📅 දිනක පැමිණීම (Bulk Entry)", expanded=True):
        att_date = st.date_input("දිනය", value=date.today(), key="att_date")
        with st.form("bulk_attendance"):
            df_att = active[['id', 'name', 'grade', 'class']].copy()
            df_att['තත්ත්වය'] = 'පැමිණියා'
            edited = st.data_editor(
                df_att,
                column_config={
                    "තත්ත්වය": st.column_config.SelectboxColumn(
                        "තත්ත්වය",
                        options=["පැමිණියා", "නොපැමිණියා", "ප්‍රමාද", "රෝගී", "නිවාඩු"],
                        required=True,
                    ),
                },
                hide_index=True, use_container_width=True,
                disabled=["id", "name", "grade", "class"],
                key=f"att_editor_{att_date}",
            )
            if st.form_submit_button("💾 සියල්ල සුරකින්න", type="primary", use_container_width=True):
                df_hist = st.session_state.attendance
                if not df_hist.empty:
                    df_hist = df_hist[df_hist['date'] != str(att_date)]
                nums = []
                if not df_hist.empty:
                    ex = df_hist['id'].astype(str).str.extract(r'A(\d+)')[0].dropna()
                    nums = ex.astype(int).tolist()
                counter = max(nums) + 1 if nums else 1
                new_rows = []
                for _, row in edited.iterrows():
                    new_rows.append({
                        "id": f"A{counter:03d}", "student_id": row['id'],
                        "student_name": row['name'], "date": str(att_date),
                        "status": row['තත්ත්වය']
                    })
                    counter += 1
                st.session_state.attendance = pd.concat([df_hist, pd.DataFrame(new_rows)], ignore_index=True)
                st.success(f"✅ {len(new_rows)} සිසුන් සඳහා {att_date} පැමිණීම සුරැකිණි")
                st.rerun()

    df_a = st.session_state.attendance
    if not df_a.empty:
        st.markdown("---")
        c1, c2, c3 = st.columns(3)
        c1.metric("මුළු වාර්තා", len(df_a))
        present = len(df_a[df_a['status'] == 'පැමිණියා'])
        c2.metric("පැමිණි", present)
        c3.metric("පැමිණීමේ %", f"{present / len(df_a) * 100:.1f}%")
        dates = sorted(df_a['date'].unique().tolist(), reverse=True)
        date_filter = st.selectbox("දිනය", ["සියල්ල"] + dates)
        view = df_a if date_filter == "සියල්ල" else df_a[df_a['date'] == date_filter]
        st.dataframe(view, use_container_width=True, hide_index=True)
        st.markdown("### 👥 සිසුවා අනුව පැමිණීම %")
        pivot = df_a.groupby('student_name').apply(
            lambda g: pd.Series({
                'total': len(g),
                'present': len(g[g['status'] == 'පැමිණියා']),
                'pct': round(len(g[g['status'] == 'පැමිණියා']) / len(g) * 100, 1) if len(g) > 0 else 0
            })
        ).sort_values('pct', ascending=False)
        st.dataframe(pivot, use_container_width=True)
        st.download_button("📥 CSV බාගත", df_a.to_csv(index=False).encode('utf-8'), "attendance.csv", "text/csv")


def render_ai():
    st.markdown("## 💬 AI සහායක")
    if not active_api_key():
        st.warning("⚠️ Settings වෙත ගොස් Gemini API Key ඇතුළත් කරන්න.")
    with st.expander("🎤 කටහඬින් ප්‍රශ්නය අසන්න", expanded=False):
        render_mic_recorder()
    if not st.session_state.chat_history:
        st.info(
            "👋 **ආයුබෝවන්!** මම ඔබේ පිරිවෙන් පරිපාලන AI සහායකයා.\n\n"
            "**උදාහරණ ප්‍රශ්න:**\n"
            "- *'වැඩිම ලකුණු ගත්තේ කවුද?'*\n"
            "- *'ගණිතය සඳහා සාමාන්‍ය ලකුණු කීයද?'*\n"
            "- *'පැමිණීම අඩුම සිසුන් කවුද?'*\n"
            "- *'10 ශ්‍රේණියේ සිසුන් ගණන කීයද?'*"
        )
    for i, item in enumerate(st.session_state.chat_history):
        with st.chat_message("user"):
            st.write(item["q"])
        with st.chat_message("assistant", avatar="🏫"):
            st.write(item["a"])
            render_voice_speaker(item["a"], i)
    prompt = st.chat_input("ප්‍රශ්නයක් අසන්න...")
    if prompt:
        with st.spinner("🤔 විශ්ලේෂණය කරමින්..."):
            answer = ask_ai(prompt, st.session_state.chat_history)
        st.session_state.chat_history.append({"q": prompt, "a": answer})
        st.rerun()
    if st.session_state.chat_history:
        if st.button("🧹 Chat මකන්න"):
            st.session_state.chat_history = []
            st.rerun()


def render_reports():
    st.markdown("## 📄 වාර්තා")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("සිසුන්", len(st.session_state.students))
    c2.metric("ගුරුවරු", len(st.session_state.teachers))
    c3.metric("ලකුණු", len(st.session_state.marks))
    c4.metric("පැමිණීම්", len(st.session_state.attendance))
    st.markdown("---")
    title = st.text_input("වාර්තා මාතෘකාව", value="පිරිවෙන් වාර්තාව")
    if st.button("📄 වාර්තාව සාදන්න", type="primary", use_container_width=True):
        html = build_full_report(title)
        st.download_button(
            "📥 HTML බාගත කරන්න (Print → PDF)",
            data=html.encode('utf-8'),
            file_name="pirivena_report.html", mime="text/html",
            use_container_width=True,
        )
        st.caption("💡 බාගත් HTML ගොනුව browser එකේ අරිා 🖨️ බොත්තමෙන් හෝ Ctrl+P → Save as PDF")


def render_settings():
    st.markdown("## ⚙️ සැකසුම්")
    st.markdown("### 🔑 Gemini API Key")
    st.caption("API key ලබාගන්න: https://aistudio.google.com/apikey")
    current_key = st.session_state.api_key_input or get_secret_key()
    api_input = st.text_input("API Key", value=current_key, type="password", placeholder="AIza...")
    if api_input.strip() != st.session_state.api_key_input:
        st.session_state.api_key_input = api_input.strip()
    st.markdown("### 🤖 Model")
    current_idx = DEFAULT_MODELS.index(st.session_state.model_name) if st.session_state.model_name in DEFAULT_MODELS else 0
    sel_model = st.selectbox("ප්‍රධාන මොඩලය", DEFAULT_MODELS, index=current_idx)
    st.session_state.model_name = sel_model
    st.markdown("---")
    st.markdown("### 📚 PDF ගොනු (AI සන්දර්භය සඳහා)")
    up_pdfs = st.file_uploader("PDF එකතු කරන්න", type=["pdf"], accept_multiple_files=True)
    if up_pdfs:
        for pf in up_pdfs:
            if pf.name not in st.session_state.pdf_texts:
                st.session_state.pdf_texts[pf.name] = extract_pdf_text(pf)
                st.success(f"✅ {pf.name} එකතු විය")
    if st.session_state.pdf_texts:
        for fname in list(st.session_state.pdf_texts.keys()):
            c1, c2 = st.columns([5, 1])
            c1.write(f"📄 {fname}")
            if c2.button("🗑️", key=f"del_pdf_{fname}"):
                del st.session_state.pdf_texts[fname]
                st.rerun()
    st.markdown("---")
    st.markdown("### 💾 දත්ත කළමනාකරණය")
    c1, c2 = st.columns(2)
    if c1.button("🎬 නැවතුම් දත්ත පූරණය", use_container_width=True):
        load_sample_data()
        st.success("✅ Demo දත්ත පූරණය විය")
        st.rerun()
    if c2.button("🗑️ සියල්ල මකන්න", use_container_width=True):
        if st.session_state.get("confirm_clear"):
            for k in ["students", "teachers", "marks", "attendance"]:
                st.session_state[k] = pd.DataFrame(columns=REQUIRED_COLS[k])
            st.session_state.chat_history = []
            st.session_state.pdf_texts = {}
            st.session_state.confirm_clear = False
            st.success("✅ සියල්ල මකා දමන ලදී")
            st.rerun()
        else:
            st.session_state.confirm_clear = True
            st.warning("තහවුරු කිරීමට නැවත ඔබන්න")
    st.markdown("---")
    st.markdown("### 📥 දත්ත ආනයනය")
    st.markdown("**📋 නැවතුම් ආකෘති බාගත කරන්න:**")
    c1, c2, c3, c4 = st.columns(4)
    c1.download_button("👨‍🎓 සිසුන්",
        "id,name,grade,class,gender,dob,guardian,phone,address,enrolled,status\n"
        "S001,සමන් කුමාර,10,A,පිරිමි,2010-05-15,නන්දසේන,0771234567,කොළඹ,2024-01-15,ක්‍රියාකාරී\n",
        "students_template.csv", "text/csv", use_container_width=True)
    c2.download_button("👨‍🏫 ගුරුවරු",
        "id,name,subject,qualification,phone,email,joined,status\n"
        "T001,විමලධර්ම හිමි,බුද්ධ ධර්මය,M.A.,0712345678,,2020-01-15,ක්‍රියාකාරී\n",
        "teachers_template.csv", "text/csv", use_container_width=True)
    c3.download_button("📝 ලකුණු",
        "id,student_id,student_name,subject,term,marks,max_marks,date\n"
        "M001,S001,සමන් කුමාර,ගණිතය,1 වාරය,85,100,2024-03-15\n",
        "marks_template.csv", "text/csv", use_container_width=True)
    c4.download_button("📅 පැමිණීම",
        "id,student_id,student_name,date,status\n"
        "A001,S001,සමන් කුමාර,2024-03-18,පැමිණියා\n",
        "attendance_template.csv", "text/csv", use_container_width=True)
    st.markdown("**🔗 Google Sheet URL:**")
    c1, c2 = st.columns([3, 1])
    sheet_url = c1.text_input("URL", key="sheet_url_in", label_visibility="collapsed")
    dtype = c2.selectbox("වර්ගය", ["සිසුන්", "ගුරුවරු", "ලකුණු", "පැමිණීම"], label_visibility="collapsed")
    if st.button("Sheet ගෙන්වන්න") and sheet_url.strip():
        try:
            r = requests.get(to_sheet_csv_url(sheet_url), timeout=20)
            r.raise_for_status()
            df = pd.read_csv(io.StringIO(r.text)).fillna("")
            mp = {"සිසුන්": "students", "ගුරුවරු": "teachers", "ලකුණු": "marks", "පැමිණීම": "attendance"}
            key = mp[dtype]
            st.session_state[key] = ensure_columns(df, REQUIRED_COLS[key])
            st.success(f"✅ {len(df)} පේළි {dtype} වෙත එකතු විය")
            st.rerun()
        except Exception as e:
            st.error(f"දෝෂය: {e}")
    st.markdown("**📁 CSV / Excel ගොනු:**")
    c1, c2 = st.columns([2, 1])
    uploaded = c1.file_uploader("ගොනුව", type=["csv", "xlsx", "xls"], label_visibility="collapsed")
    dtype2 = c2.selectbox("වර්ගය", ["සිසුන්", "ගුරුවරු", "ලකුණු", "පැමිණීම"], label_visibility="collapsed", key="file_type")
    if uploaded:
        try:
            df = read_tabular_file(uploaded)
            mp = {"සිසුන්": "students", "ගුරුවරු": "teachers", "ලකුණු": "marks", "පැමිණීම": "attendance"}
            key = mp[dtype2]
            st.session_state[key] = ensure_columns(df, REQUIRED_COLS[key])
            st.success(f"✅ {len(df)} පේළි ආනයනය විය")
            st.rerun()
        except Exception as e:
            st.error(f"දෝෂය: {e}")


# ==================== NAVIGATION + DISPATCH ====================
with st.sidebar:
    st.markdown(f"## 🏫 {APP_NAME}")
    st.markdown("---")
    page_labels = [label for _, label in NAV_ITEMS]
    page_keys = [key for key, _ in NAV_ITEMS]
    current_idx = page_keys.index(st.session_state.page)
    selected_label = st.radio("Navigation", page_labels, index=current_idx, label_visibility="collapsed")
    new_key = page_keys[page_labels.index(selected_label)]
    if new_key != st.session_state.page:
        st.session_state.page = new_key
        st.rerun()
    st.markdown("---")
    st.markdown("**📊 ඉක්මන් සංඛ්‍යාලේඛන**")
    st.caption(f"👨‍🎓 සිසුන්: {len(st.session_state.students)}")
    st.caption(f"👨‍🏫 ගුරුවරු: {len(st.session_state.teachers)}")
    st.caption(f"📝 ලකුණු: {len(st.session_state.marks)}")
    st.caption(f"📅 පැමිණීම්: {len(st.session_state.attendance)}")
    st.markdown("---")
    st.caption(f"API: {'✅ සක්‍රියයි' if active_api_key() else '⚠️ අවශ්‍යයි'}")
    st.caption(f"Model: {st.session_state.model_name}")

PAGE_FN = {
    "dashboard": render_dashboard, "students": render_students,
    "teachers": render_teachers, "marks": render_marks,
    "attendance": render_attendance, "ai": render_ai,
    "reports": render_reports, "settings": render_settings,
}
PAGE_FN[st.session_state.page]()
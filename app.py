# -*- coding: utf-8 -*-
"""පිරිවෙන් AI සහායක — සම්පූර්ණ පරිපාලන මෙවලම"""
import io
import os
from datetime import datetime
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types
from pypdf import PdfReader

APP_NAME = "පිරිවෙන් AI සහායක"
DEFAULT_MODELS = [
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
]

# ==================== නැවතුම් ආකෘති ====================
SAMPLE_TEMPLATES = {
    "සිසුන්": pd.DataFrame({
        "student_id": ["S001", "S002", "S003", "S004", "S005"],
        "name": ["සමන් කුමාර", "නිමලී සිල්වා", "රුවන් පෙරේරා", "අනුර ජයසිංහ", "දිල්හානි ප්‍රනාන්දු"],
        "grade": ["10", "10", "10", "11", "11"],
        "class": ["A", "A", "A", "B", "B"],
        "gender": ["පිරිමි", "ගැහැණු", "පිරිමි", "පිරිමි", "ගැහැණු"],
        "guardian": ["නන්දසේන", "රත්නසේන", "සුනිල්", "අමරසිංහ", "කමලා"],
        "phone": ["0771234567", "0772345678", "0773456789", "0774567890", "0775678901"],
    }),
    "විභාග ලකුණු": pd.DataFrame({
        "student_id": ["S001", "S002", "S003", "S004", "S005"],
        "name": ["සමන් කුමාර", "නිමලී සිල්වා", "රුවන් පෙරේරා", "අනුර ජයසිංහ", "දිල්හානි ප්‍රනාන්දු"],
        "subject": ["ගණිතය", "ගණිතය", "සිංහල", "සිංහල", "ඉංග්‍රීසි"],
        "term": ["1", "1", "1", "1", "1"],
        "marks": [85, 78, 92, 65, 88],
        "max_marks": [100, 100, 100, 100, 100],
    }),
    "පැමිණීම": pd.DataFrame({
        "student_id": ["S001", "S002", "S003", "S004", "S005"],
        "date": ["2024-01-15"] * 5,
        "status": ["පැමිණියා", "පැමිණියා", "නොපැමිණියා", "පැමිණියා", "පැමිණියා"],
    }),
    "ගුරුවරු": pd.DataFrame({
        "teacher_id": ["T001", "T002", "T003"],
        "name": ["විමලධර්ම හිමි", "සුමනසාර හිමි", "නන්දා මිය"],
        "subject": ["බුද්ධ ධර්මය", "පාලි භාෂාව", "ගණිතය"],
        "qualification": ["M.A.", "B.A.", "B.Sc."],
        "phone": ["0712345678", "0713456789", "0714567890"],
    }),
}

st.set_page_config(
    page_title=APP_NAME,
    page_icon="🏫",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Session defaults
st.session_state.setdefault("datasets", {})
st.session_state.setdefault("pdf_texts", {})
st.session_state.setdefault("chat_history", [])
st.session_state.setdefault("api_key_input", "")
st.session_state.setdefault("model_name", DEFAULT_MODELS[0])


# ==================== සහායක කාර්යයන් ====================
def get_secret_key() -> str:
    try:
        val = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        if val:
            return val
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "").strip()


def active_api_key() -> str:
    return (st.session_state.get("api_key_input") or "").strip() or get_secret_key()


def to_sheet_csv_url(url: str) -> str:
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


def read_tabular_file(uploaded) -> pd.DataFrame:
    if uploaded.name.lower().endswith(".csv"):
        return pd.read_csv(uploaded).fillna("")
    return pd.read_excel(uploaded).fillna("")


def extract_pdf_text(uploaded) -> str:
    reader = PdfReader(io.BytesIO(uploaded.getvalue()))
    return "\n".join(
        f"[පිටුව {i+1}] {(p.extract_text() or '').strip()}"
        for i, p in enumerate(reader.pages)
    )


def detect_numeric_cols(df: pd.DataFrame) -> list:
    numeric = []
    for c in df.columns:
        if df[c].empty:
            continue
        s = df[c].dropna().astype(str)
        if len(s) == 0:
            continue
        conv = pd.to_numeric(s.str.replace("%", "").str.replace(",", ""), errors="coerce")
        if conv.notna().sum() / max(len(s), 1) > 0.7:
            numeric.append(c)
    return numeric


def build_context_text() -> str:
    parts = []
    for name, df in st.session_state.datasets.items():
        parts.append(
            f"### දත්ත කට්ටලය: {name}\n"
            f"පේළි: {len(df)}, තීරු: {list(df.columns)}\n\n"
            f"{df.head(200).to_csv(index=False)}"
        )
    for fname, ftxt in st.session_state.pdf_texts.items():
        parts.append(f"### PDF: {fname}\n{ftxt[:4000]}")
    return "\n\n".join(parts) if parts else "දත්ත නොමැත."


def ask_ai(question: str, history: list) -> str:
    api_key = active_api_key()
    if not api_key:
        return "⚠️ කරුණාකර වම් පස **›** ඊතලයෙන් Settings අරිා ඔබේ **Gemini API Key** එක ඇතුළත් කරන්න."

    context_text = build_context_text()
    system = (
        "ඔබ ශ්‍රී ලංකාවේ පිරිවෙන් පාසල් පරිපාලනය සඳහා විශේෂඥ AI සහායකයෙකි.\n\n"
        "## ඔබේ වගකීම්:\n"
        "1. සිසුන්ගේ ලකුණු, පැමිණීම, ප්‍රගතිය තාර්කිකව විශ්ලේෂණය කිරීම\n"
        "2. ගුරුවරුන් සහ පන්ති පිළිබඳ දත්ත කළමනාකරණය\n"
        "3. සංඛ්‍යාලේඛන ගණනය කිරීම (සාමාන්‍යය, මධ්‍යස්ථ, වැඩිම, අඩුම, ප්‍රතිශතය)\n"
        "4. ශ්‍රේණිගත කිරීම, සංසන්දනය, ප්‍රවණතා හඳුනාගැනීම\n"
        "5. පැහැදිලි, ක්‍රමවත් සිංහලෙන් පිළිතුරු දීම\n\n"
        "## නීති:\n"
        "- සෑම විටම සිංහලෙන් පිළිතුරු දෙන්න\n"
        "- ගණනය කිරීම් සිදු කරන විට පියවර පැහැදිලිව පෙන්වන්න\n"
        "- දත්ත නොමැති නම් 'දත්ත නොමැත' යැයි පැහැදිලිව කියන්න - අනුමාන නොකරන්න\n"
        "- වගු ආකාරයෙන් (markdown tables) පිළිතුරු දෙන්න\n"
        "- සියලු දත්ත කට්ටල සලකා බලා පිළිතුරු දෙන්න\n"
        "- සංඛ්‍යා ගණනය කිරීමේදී සියලු පේළි භාවිත කරන්න (නියැදියක් නොව)\n"
        "- පිරිවෙන් සංස්කෘතික හා අධ්‍යාපනික සන්දර්භය තේරුම් ගන්න\n\n"
        f"## දැනට ඇති දත්ත:\n{context_text[:28000]}"
    )

    client = genai.Client(api_key=api_key)
    contents = []
    for h in history[-6:]:
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=h["q"])]))
        contents.append(types.Content(role="model", parts=[types.Part.from_text(text=h["a"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=question)]))

    models_to_try = [st.session_state.model_name] + [
        m for m in DEFAULT_MODELS if m != st.session_state.model_name
    ]
    last_err = None
    for m in models_to_try:
        try:
            res = client.models.generate_content(
                model=m,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=0.2,
                ),
            )
            st.session_state.model_name = m
            return (res.text or "").strip() or "පිළිතුරක් සකස් කළ නොහැකි විය."
        except Exception as e:
            last_err = e
    return f"AI දෝෂය: {last_err}"


def render_voice_speaker(text: str, idx: int):
    escaped = (
        text.replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace('"', '\\"')
        .replace("\n", " ")
    )
    components.html(
        f"""
        <div style="display:flex;gap:8px;margin-top:4px;">
          <button onclick="speak_{idx}()" style="border:1px solid #d1d5db;background:#f9fafb;border-radius:8px;padding:4px 10px;cursor:pointer;font-size:12px;">
            🔊 අසන්න
          </button>
          <button onclick="window.speechSynthesis.cancel()" style="border:1px solid #e5e7eb;background:#fff;border-radius:8px;padding:4px 8px;cursor:pointer;font-size:12px;">
            ⏹ නවතන්න
          </button>
        </div>
        <script>
          function speak_{idx}() {{
            window.speechSynthesis.cancel();
            const u = new SpeechSynthesisUtterance("{escaped}");
            u.lang = "si-LK";
            u.rate = 0.95;
            window.speechSynthesis.speak(u);
          }}
        </script>
        """,
        height=38,
    )


def render_mic_recorder():
    components.html(
        """
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <button id="micBtn" onclick="startRec()" style="border:none;background:#111827;color:#fff;border-radius:999px;padding:8px 14px;cursor:pointer;font-size:13px;">
            🎤 කටහඬින් කියන්න
          </button>
          <span id="micStatus" style="font-size:12px;color:#4b5563;"></span>
        </div>
        <script>
          function startRec() {
            const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
            const stEl = document.getElementById("micStatus");
            if (!SR) {
              stEl.innerText = "මෙම browser එක Speech Recognition සඳහා සහාය නොදක්වයි (Chrome භාවිත කරන්න).";
              return;
            }
            const rec = new SR();
            rec.lang = "si-LK";
            rec.interimResults = false;
            stEl.innerText = "සවන් දෙමින්...";
            rec.onresult = (e) => {
              const txt = e.results[0][0].transcript;
              stEl.innerText = "හඳුනාගත්තා: " + txt + " (copy විය)";
              navigator.clipboard?.writeText(txt).catch(() => {});
            };
            rec.onerror = (e) => { stEl.innerText = "දෝෂය: " + e.error; };
            rec.start();
          }
        </script>
        """,
        height=44,
    )


def build_html_report(title: str) -> str:
    html = f"""<!DOCTYPE html>
<html lang="si">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
body {{ font-family: 'Noto Sans Sinhala', 'Iskoola Pota', sans-serif; padding: 24px; color: #111; max-width: 1000px; margin: 0 auto; }}
h1 {{ color: #1f2937; border-bottom: 3px solid #4f46e5; padding-bottom: 10px; }}
h2 {{ color: #374151; margin-top: 28px; border-bottom: 2px solid #e5e7eb; padding-bottom: 6px; }}
table {{ border-collapse: collapse; margin: 10px 0; width: 100%; font-size: 13px; }}
th, td {{ border: 1px solid #d1d5db; padding: 6px 10px; text-align: left; }}
th {{ background: #f3f4f6; font-weight: bold; }}
tr:nth-child(even) {{ background: #f9fafb; }}
.stat {{ background: #eef2ff; padding: 8px 12px; border-radius: 6px; display: inline-block; margin: 4px; }}
.footer {{ margin-top: 40px; font-size: 12px; color: #6b7280; text-align: center; }}
@media print {{ .no-print {{ display: none; }} }}
</style>
</head>
<body>
<button class="no-print" onclick="window.print()" style="position:fixed;top:10px;right:10px;padding:10px 20px;background:#4f46e5;color:white;border:none;border-radius:8px;cursor:pointer;z-index:1000;font-size:14px;">🖨️ Print to PDF</button>
<h1>🏫 {title}</h1>
<p style="color:#6b7280;">සකස් කළේ: {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
"""
    for name, df in st.session_state.datasets.items():
        html += f"<h2>📊 {name}</h2>"
        if df.empty:
            html += "<p>දත්ත නොමැත.</p>"
            continue
        html += df.to_html(index=False, escape=True)
        numeric_cols = detect_numeric_cols(df)
        if numeric_cols:
            html += "<h3 style='margin-top:16px;'>📈 සංඛ්‍යාලේඛන</h3>"
            for col in numeric_cols:
                vals = pd.to_numeric(df[col], errors="coerce").dropna()
                if len(vals):
                    html += (
                        f"<div class='stat'><b>{col}</b><br>"
                        f"සාමාන්‍ය: {vals.mean():.2f} | "
                        f"මධ්‍යස්ථ: {vals.median():.2f} | "
                        f"වැඩිම: {vals.max():.2f} | "
                        f"අඩුම: {vals.min():.2f} | "
                        f"ගණන: {len(vals)}</div>"
                    )
    if st.session_state.chat_history:
        html += "<h2>💬 AI සහායක සංවාදය</h2>"
        for h in st.session_state.chat_history[-10:]:
            html += f"<p><b>ප්‍රශ්නය:</b> {h['q']}</p>"
            html += f"<p><b>පිළිතුර:</b> {h['a'][:800]}</p><hr>"
    html += f"<div class='footer'>© {APP_NAME} — {datetime.now().year}</div>"
    html += "</body></html>"
    return html


# ==================== Styling ====================
st.markdown(
    """
    <style>
      .block-container { max-width: 980px; padding-top: 1.2rem; padding-bottom: 5rem; }
      .chat-header {
        display: flex; align-items: center; justify-content: space-between;
        padding: 12px 16px; border: 1px solid #e5e7eb; border-radius: 14px;
        background: #ffffff; margin-bottom: 12px;
      }
      .pill { font-size: 12px; padding: 3px 10px; border-radius: 999px; background: #eef2ff; color: #3730a3; }
      .pill-ok { background: #dcfce7; color: #166534; }
      .pill-warn { background: #fef3c7; color: #92400e; }
      .dataset-chip {
        display: inline-block; padding: 4px 10px; margin: 2px; border-radius: 6px;
        background: #eef2ff; color: #3730a3; font-size: 12px;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==================== SIDEBAR ====================
with st.sidebar:
    st.markdown("### ⚙️ සැකසුම්")

    if "sidebar_api_key" not in st.session_state:
        st.session_state.sidebar_api_key = st.session_state.api_key_input or get_secret_key()

    st.text_input(
        "Gemini API Key",
        type="password",
        placeholder="AIza...",
        key="sidebar_api_key",
    )
    st.session_state.api_key_input = (st.session_state.sidebar_api_key or "").strip()

    st.session_state.model_name = st.selectbox(
        "Gemini Model",
        DEFAULT_MODELS,
        index=DEFAULT_MODELS.index(st.session_state.model_name)
        if st.session_state.model_name in DEFAULT_MODELS else 0,
        help="gemini-2.5-flash-lite — වේගවත්ම සහ ලාභදායී",
    )

    st.divider()
    st.markdown("### 📊 දත්ත කට්ටල")

    ds_list = list(st.session_state.datasets.keys())
    ds_options = ["➕ නව දත්ත කට්ටලයක්"] + ds_list
    selected_option = st.selectbox("කට්ටලය තෝරන්න", ds_options, key="ds_select")

    if selected_option == "➕ නව දත්ත කට්ටලයක්":
        with st.expander("🆕 නව කට්ටලයක් සාදන්න", expanded=False):
            new_name = st.text_input("නම", placeholder="උදා: සිසුන්", key="new_ds_name")
            cols_input = st.text_input(
                "තීරු (කොමාවෙන් වෙන් කර)",
                placeholder="name, grade, marks",
                key="new_ds_cols",
            )
            if st.button("✅ සාදන්න", use_container_width=True, key="create_ds_btn"):
                if new_name.strip():
                    cols = [c.strip() for c in cols_input.split(",") if c.strip()] or ["col1"]
                    st.session_state.datasets[new_name.strip()] = pd.DataFrame(columns=cols)
                    st.success(f"'{new_name}' සාදන ලදී.")
                    st.rerun()
                else:
                    st.warning("නම ඇතුළත් කරන්න.")

        st.markdown("**📋 නැවතුම් ආකෘති:**")
        for tpl_name in SAMPLE_TEMPLATES.keys():
            if st.button(f"📋 {tpl_name}", key=f"tpl_{tpl_name}", use_container_width=True):
                st.session_state.datasets[tpl_name] = SAMPLE_TEMPLATES[tpl_name].copy()
                st.success(f"'{tpl_name}' එකතු විය.")
                st.rerun()

        st.markdown("**📥 ආනයනය:**")
        sheet_url = st.text_input(
            "Google Sheet URL", key="sheet_url",
            placeholder="https://docs.google.com/spreadsheets/..."
        )
        if st.button("Sheet ගෙන්වන්න", use_container_width=True, key="sheet_btn") and sheet_url.strip():
            try:
                r = requests.get(to_sheet_csv_url(sheet_url), timeout=20)
                r.raise_for_status()
                df_imported = pd.read_csv(io.StringIO(r.text)).fillna("")
                st.session_state.datasets["Sheet_Import"] = df_imported
                st.success(f"Rows: {len(df_imported)}")
                st.rerun()
            except Exception as e:
                st.error(f"දෝෂය: {e}")

        up_tbl = st.file_uploader("Excel / CSV", type=["csv", "xlsx", "xls"], key="tbl_up")
        if up_tbl:
            try:
                df_imported = read_tabular_file(up_tbl)
                ds_name = up_tbl.name.rsplit(".", 1)[0]
                st.session_state.datasets[ds_name] = df_imported
                st.success(f"'{ds_name}' — Rows: {len(df_imported)}")
                st.rerun()
            except Exception as e:
                st.error(f"දෝෂය: {e}")

        up_pdfs = st.file_uploader(
            "PDF ගොනු", type=["pdf"], accept_multiple_files=True, key="pdf_up"
        )
        if up_pdfs:
            for pf in up_pdfs:
                st.session_state.pdf_texts[pf.name] = extract_pdf_text(pf)
            st.success(f"PDFs: {len(st.session_state.pdf_texts)}")

    else:
        ds_name = selected_option
        df = st.session_state.datasets[ds_name]

        st.markdown(f"**✏️ {ds_name}** — පේළි: {len(df)} | තීරු: {len(df.columns)}")
        edited_df = st.data_editor(
            df,
            num_rows="dynamic",
            use_container_width=True,
            key=f"editor_{ds_name}",
        )
        if not edited_df.equals(df):
            cleaned = edited_df.dropna(how="all").reset_index(drop=True)
            st.session_state.datasets[ds_name] = cleaned
            df = cleaned

        numeric_cols = detect_numeric_cols(df)
        if numeric_cols:
            with st.expander("📊 ඉක්මන් සංඛ්‍යාලේඛන"):
                for col in numeric_cols[:6]:
                    vals = pd.to_numeric(df[col], errors="coerce").dropna()
                    if len(vals):
                        st.markdown(
                            f"**{col}** — "
                            f"සාමාන්‍ය: {vals.mean():.2f} · "
                            f"වැඩිම: {vals.max():.2f} · "
                            f"අඩුම: {vals.min():.2f}"
                        )

        if numeric_cols:
            with st.expander("📈 ප්‍රස්තාර"):
                cat_cols = [c for c in df.columns if c not in numeric_cols]
                num_choice = st.selectbox("සංඛ්‍යා තීරුව", numeric_cols, key=f"chart_num_{ds_name}")
                if cat_cols:
                    grp_choice = st.selectbox("කාණ්ඩ තීරුව", cat_cols, key=f"chart_grp_{ds_name}")
                    try:
                        df_w = df.copy()
                        df_w[num_choice] = pd.to_numeric(df_w[num_choice], errors="coerce")
                        grp = df_w.groupby(grp_choice)[num_choice].mean().sort_values(ascending=False)
                        if len(grp) <= 30:
                            st.bar_chart(grp)
                        else:
                            st.info(f"කාණ්ඩ ගණන වැඩියි ({len(grp)}). පළමු 30 පමණක් පෙන්වයි.")
                            st.bar_chart(grp.head(30))
                    except Exception as e:
                        st.warning(f"ප්‍රස්තාර දෝෂය: {e}")
                else:
                    st.line_chart(df[num_choice])

        csv_data = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "📥 CSV බාගත",
            data=csv_data,
            file_name=f"{ds_name}.csv",
            mime="text/csv",
            use_container_width=True,
            key=f"dl_{ds_name}",
        )

        if st.button("🗑️ මකන්න", use_container_width=True, key=f"del_{ds_name}"):
            del st.session_state.datasets[ds_name]
            st.rerun()

    if st.session_state.datasets:
        st.divider()
        st.markdown("### 📄 වාර්තා")
        report_title = st.text_input(
            "වාර්තා මාතෘකාව",
            value="පිරිවෙන් වාර්තාව",
            key="report_title",
        )
        html_report = build_html_report(report_title)
        st.download_button(
            "📄 HTML වාර්තාව (Print → PDF)",
            data=html_report.encode("utf-8"),
            file_name="pirivena_report.html",
            mime="text/html",
            use_container_width=True,
            key="dl_html_report",
        )
        st.caption("💡 HTML ගොනුව browser එකේ අරිා 🖨️ බොත්තමෙන් හෝ Ctrl+P → Save as PDF")

    if st.session_state.pdf_texts:
        st.divider()
        st.markdown("### 📚 PDF ගොනු")
        for fname in list(st.session_state.pdf_texts.keys()):
            col1, col2 = st.columns([4, 1])
            col1.markdown(f"📄 {fname}")
            if col2.button("🗑️", key=f"del_pdf_{fname}"):
                del st.session_state.pdf_texts[fname]
                st.rerun()


# ==================== MAIN ====================
col_t, col_s = st.columns([6, 2])
with col_t:
    api_ok = active_api_key()
    pill_class = "pill pill-ok" if api_ok else "pill pill-warn"
    pill_text = "API සක්‍රියයි ✓" if api_ok else "API Key අවශ්‍යයි"
    ds_count = len(st.session_state.datasets)
    st.markdown(
        f'<div class="chat-header">'
        f'<div><b>🏫 {APP_NAME}</b><br>'
        f'<span style="font-size:12px;color:#6b7280;">'
        f'වම් පස <b>›</b> ඊතලයෙන් දත්ත, විශ්ලේෂණ සහ සැකසුම් විවෘත කරන්න · දත්ත කට්ටල: {ds_count}'
        f'</span></div>'
        f'<span class="{pill_class}">{pill_text}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )
with col_s:
    if st.button("🧹 Chat මකන්න", use_container_width=True):
        st.session_state.chat_history = []
        st.rerun()

if st.session_state.datasets:
    chips = " ".join(
        f'<span class="dataset-chip">📊 {name} ({len(df)})</span>'
        for name, df in st.session_state.datasets.items()
    )
    st.markdown(f"<div style='margin-bottom:10px;'>{chips}</div>", unsafe_allow_html=True)


# Quick start for new users
if not st.session_state.datasets and not st.session_state.chat_history:
    with st.expander("🚀 ඉක්මන් ආරම්භය — නැවතුම් දත්ත පූරණය කරන්න", expanded=True):
        st.caption("පහත බොත්තමක් ඔබා නැවතුම් දත්ත එකතු කරන්න. පසුව ඔබට ඒවා සංස්කරණය කළ හැක.")
        cols = st.columns(4)
        for i, name in enumerate(SAMPLE_TEMPLATES.keys()):
            with cols[i % 4]:
                if st.button(f"📋 {name}", key=f"quick_tpl_{name}", use_container_width=True):
                    st.session_state.datasets[name] = SAMPLE_TEMPLATES[name].copy()
                    st.rerun()


with st.expander("🎤 කටහඬින් ඇතුළත් කිරීම", expanded=False):
    render_mic_recorder()
    st.caption("කටහඬින් කියූ පසු copy වූ වාක්‍යය පහළ chat box එකට paste කරන්න.")


if not st.session_state.chat_history:
    st.info(
        "👋 ආයුබෝවන්! මම ඔබේ පිරිවෙන් පරිපාලන AI සහායකයා.\n\n"
        "**ආරම්භ කරන්නේ කෙසේද?**\n"
        "1. වම් පස **›** ඊතලය ඔබා Settings විවෘත කරන්න\n"
        "2. ඔබේ **Gemini API Key** ඇතුළත් කරන්න (ඉහත quick-start බොත්තම් වලින් දත්ත ලබාගන්න)\n"
        "3. **නැවතුම් ආකෘතියක්** (සිසුන් / විභාග ලකුණු / ගුරුවරු) තෝරන්න හෝ **Google Sheet / Excel** ආනයනය කරන්න\n"
        "4. පහත chat box එකේ ප්‍රශ්නයක් අසන්න\n\n"
        "**උදාහරණ ප්‍රශ්න:**\n"
        "- *'සිසුන් අතර වැඩිම ලකුණු ගත්තේ කවුද?'*\n"
        "- *'ගණිතය සඳහා සාමාන්‍ය ලකුණු කීයද?'*\n"
        "- *'10 ශ්‍රේණියේ සිසුන් ගණන කීයද?'*\n"
        "- *'පැමිණීම අඩුම සිසුන් ලැයිස්තුගත කරන්න'*\n"
        "- *'විෂය අනුව සාමාන්‍ය ලකුණු සංසන්දනය කරන්න'*"
    )

for i, item in enumerate(st.session_state.chat_history):
    with st.chat_message("user"):
        st.write(item["q"])
    with st.chat_message("assistant", avatar="🏫"):
        st.write(item["a"])
        render_voice_speaker(item["a"], i)


prompt = st.chat_input("ප්‍රශ්නයක් අසන්න හෝ කටහඬින් කියූ දේ paste කරන්න...")
if prompt:
    with st.spinner("🤔 විශ්ලේෂණය කරමින්..."):
        answer = ask_ai(prompt, st.session_state.chat_history)
    st.session_state.chat_history.append({"q": prompt, "a": answer})
    st.rerun()
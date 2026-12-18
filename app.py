# -*- coding: utf-8 -*-
"""පිරිවෙන් AI සහායක — Chat-first UI + Collapsible Tools + Voice + In-app Gemini API Key."""
import io
import os
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from fpdf import FPDF
from google import genai
from google.genai import types
from pypdf import PdfReader

APP_NAME = "පිරිවෙන් AI සහායක"
DEFAULT_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
]

st.set_page_config(
    page_title=APP_NAME,
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="collapsed",  # ආරම්භයේදී පැත්තේ menu සැඟවී තබයි (› ඊතලයෙන් අරින්න)
)

# Session defaults
st.session_state.setdefault("exam_df", pd.DataFrame())
st.session_state.setdefault("pdf_texts", {})
st.session_state.setdefault("chat_history", [])
st.session_state.setdefault("tools_open", False)
st.session_state.setdefault("api_key_input", "")
st.session_state.setdefault("model_name", DEFAULT_MODELS[0])
st.session_state.setdefault("voice_text", "")


def get_secret_key() -> str:
    try:
        val = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        if val:
            return val
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "").strip()


def active_api_key() -> str:
    typed = (st.session_state.get("api_key_input") or "").strip()
    return typed or get_secret_key()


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


def build_pdf_report(title: str, summary_lines: list, df: pd.DataFrame) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 10, "Pirivena AI Report", ln=True)

    pdf.set_font("Helvetica", size=10)
    for line in summary_lines:
        safe = str(line).encode("latin-1", "replace").decode("latin-1")
        pdf.multi_cell(0, 6, safe)
    pdf.ln(4)

    if df is not None and not df.empty:
        pdf.set_font("Helvetica", "B", 9)
        cols = list(df.columns)[:6]
        col_w = 186 / max(len(cols), 1)
        for c in cols:
            pdf.cell(col_w, 7, str(c)[:18].encode("latin-1", "replace").decode("latin-1"), border=1)
        pdf.ln()
        pdf.set_font("Helvetica", size=8)
        for _, row in df.head(40).iterrows():
            for c in cols:
                val = str(row[c])[:18].encode("latin-1", "replace").decode("latin-1")
                pdf.cell(col_w, 6, val, border=1)
            pdf.ln()

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")


def ask_ai(question: str, context_text: str, history: list) -> str:
    api_key = active_api_key()
    if not api_key:
        return "කරුණාකර ▸ (API & Tools) තුළ ඔබේ Gemini API Key එක ඇතුළත් කරන්න."

    client = genai.Client(api_key=api_key)
    system = (
        "ඔබ ශ්‍රී ලංකාවේ පිරිවෙන් කාර්යාල සහායක AI ය. "
        "පහත දී ඇති Google Sheets / Excel / CSV / PDF දත්ත පමණක් භාවිත කර පැහැදිලි සිංහලෙන් පිළිතුරු දෙන්න. "
        "ලකුණු විශ්ලේෂණය, සාමාන්‍ය, වැඩිම/අඩුම ලකුණු නිවැරදිව ගණනය කරන්න. දත්ත නැතිනම් නැති බව කියන්න.\n\n"
        f"දත්ත සන්දර්භය:\n{context_text[:25000]}"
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
                model=m,
                contents=contents,
                config=types.GenerateContentConfig(system_instruction=system, temperature=0.2),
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
              stEl.innerText = "හඳුනාගත්තා: " + txt;
              navigator.clipboard?.writeText(txt).catch(() => {});
            };
            rec.onerror = (e) => { stEl.innerText = "දෝෂය: " + e.error; };
            rec.start();
          }
        </script>
        """,
        height=44,
    )


# Clean chat-first styling
st.markdown(
    """
    <style>
      .block-container { max-width: 920px; padding-top: 1.2rem; padding-bottom: 5rem; }
      .chat-header {
        display: flex; align-items: center; justify-content: space-between;
        padding: 12px 16px; border: 1px solid #e5e7eb; border-radius: 14px;
        background: #ffffff; margin-bottom: 12px;
      }
      .pill { font-size: 12px; padding: 3px 10px; border-radius: 999px; background: #eef2ff; color: #3730a3; }
    </style>
    """,
    unsafe_allow_html=True,
)

# Sidebar (collapsed by default; opens via top-left › arrow)
with st.sidebar:
    st.markdown("### ⚙️ සැකසුම් & API")
    key_val = st.text_input(
        "Gemini API Key (ඇප් එකේම දාන්න)",
        value=st.session_state.api_key_input or get_secret_key(),
        type="password",
        placeholder="AIza...",
    )
    st.session_state.api_key_input = key_val.strip()

    st.session_state.model_name = st.selectbox(
        "Gemini Model",
        DEFAULT_MODELS,
        index=DEFAULT_MODELS.index(st.session_state.model_name)
        if st.session_state.model_name in DEFAULT_MODELS
        else 0,
    )

    st.divider()
    st.markdown("### 📂 දත්ත / විශ්ලේෂණ / PDF")
    tool_tab = st.radio(
        "තෝරන්න",
        ["දත්ත Import", "ප්‍රස්තාර", "PDF වාර්තා"],
        label_visibility="collapsed",
    )

    if tool_tab == "දත්ත Import":
        sheet_url = st.text_input("Google Sheet URL")
        if st.button("Sheet ගෙන්වන්න") and sheet_url.strip():
            try:
                r = requests.get(to_sheet_csv_url(sheet_url), timeout=20)
                r.raise_for_status()
                st.session_state.exam_df = pd.read_csv(io.StringIO(r.text)).fillna("")
                st.success(f"Rows: {len(st.session_state.exam_df)}")
            except Exception as e:
                st.error(f"දෝෂය: {e}")

        up_tbl = st.file_uploader("Excel / CSV", type=["csv", "xlsx", "xls"])
        if up_tbl:
            st.session_state.exam_df = read_tabular_file(up_tbl)
            st.success(f"Rows: {len(st.session_state.exam_df)}")

        up_pdfs = st.file_uploader("PDF ගොනු", type=["pdf"], accept_multiple_files=True)
        if up_pdfs:
            for pf in up_pdfs:
                st.session_state.pdf_texts[pf.name] = extract_pdf_text(pf)
            st.success(f"PDFs: {len(st.session_state.pdf_texts)}")

    elif tool_tab == "ප්‍රස්තාර":
        df = st.session_state.exam_df
        if df.empty:
            st.info("දත්ත upload කරන්න.")
        else:
            cols = list(df.columns)
            sub_col = st.selectbox("විෂය තීරුව", cols, index=min(1, len(cols) - 1))
            mk_col = st.selectbox("ලකුණු තීරුව", cols, index=min(2, len(cols) - 1))
            w = df.copy()
            w["_m"] = pd.to_numeric(w[mk_col].astype(str).str.replace("%", "", regex=False), errors="coerce")
            w = w.dropna(subset=["_m"])
            if not w.empty:
                st.metric("සාමාන්‍යය", f"{w['_m'].mean():.2f}")
                st.bar_chart(w.groupby(sub_col)["_m"].mean())

    else:
        title = st.text_input("වාර්තා මාතෘකාව", value="Pirivena Report")
        df = st.session_state.exam_df
        summary = [f"Title: {title}", f"Rows: {len(df)}"]
        if st.session_state.chat_history:
            summary.append(f"AI: {st.session_state.chat_history[-1]['a'][:200]}")
        st.download_button(
            "📥 PDF බාගත කරන්න",
            data=build_pdf_report(title, summary, df),
            file_name="pirivena_report.pdf",
            mime="application/pdf",
        )
        html_table = df.head(100).to_html(index=False) if not df.empty else ""
        html_doc = f"<!DOCTYPE html><html><head><meta charset='utf-8'></head><body><h2>{title}</h2>{html_table}</body></html>"
        st.download_button(
            "📄 සිංහල Print Report (.html)",
            data=html_doc.encode("utf-8"),
            file_name="pirivena_report.html",
            mime="text/html",
        )

# Top minimal header (chat-first)
col_t, col_s = st.columns([6, 2])
with col_t:
    api_ok = "API සක්‍රියයි" if active_api_key() else "API Key අවශ්‍යයි"
    st.markdown(
        f'<div class="chat-header"><div><b>💬 {APP_NAME}</b><br><span style="font-size:12px;color:#6b7280;">වම් පස <b>›</b> ඊතලයෙන් දත්ත, ප්‍රස්තාර සහ API Key අරින්න</span></div><span class="pill">{api_ok}</span></div>',
        unsafe_allow_html=True,
    )
with col_s:
    if st.button("🧹 Chat මකන්න", use_container_width=True):
        st.session_state.chat_history = []
        st.rerun()

# Optional inline drawer via expander (also keeps main view clean)
with st.expander("▸ ඉක්මන් දත්ත / API Key / ප්‍රස්තාර (අවශ්‍ය නම් පමණක්)", expanded=False):
    c1, c2 = st.columns(2)
    with c1:
        k_inline = st.text_input(
            "Gemini API Key",
            value=st.session_state.api_key_input or get_secret_key(),
            type="password",
            key="inline_api_key",
        )
        st.session_state.api_key_input = k_inline.strip()
        st.caption(f"දත්ත පේළි: {len(st.session_state.exam_df)} | PDFs: {len(st.session_state.pdf_texts)}")
    with c2:
        render_mic_recorder()
        st.caption("කටහඬින් කියූ පසු copy වූ වාක්‍යය පහළ chat box එකට paste කරන්න.")

# Chat feed
if not st.session_state.chat_history:
    st.info("ආයුබෝවන්! Google Sheets / Excel / CSV / PDF දත්ත ගැන ප්‍රශ්නයක් අසන්න. (උදා: *'වැඩිම ලකුණ ගත්තේ කවුද?'*)")

for i, item in enumerate(st.session_state.chat_history):
    with st.chat_message("user"):
        st.write(item["q"])
    with st.chat_message("assistant"):
        st.write(item["a"])
        render_voice_speaker(item["a"], i)

prompt = st.chat_input("මෙහි ලියන්න හෝ කටහඬින් කියූ දේ paste කරන්න...")
if prompt:
    ctx_parts = []
    if not st.session_state.exam_df.empty:
        ctx_parts.append("වගු දත්ත:\n" + st.session_state.exam_df.head(200).to_csv(index=False))
    for fname, ftxt in st.session_state.pdf_texts.items():
        ctx_parts.append(f"PDF ({fname}):\n{ftxt[:6000]}")
    context_text = "\n\n".join(ctx_parts) or "දත්ත upload කර නැත."

    with st.spinner("පිළිතුර සකස් කරමින්..."):
        answer = ask_ai(prompt, context_text, st.session_state.chat_history)
    st.session_state.chat_history.append({"q": prompt, "a": answer})
    st.rerun()

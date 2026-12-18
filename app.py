# -*- coding: utf-8 -*-
"""GitHub + Streamlit පමණක් භාවිත කරන සරල පිරිවෙන් AI සහ විභාග විශ්ලේෂණ ඇප් එක."""
import io
import os
import pandas as pd
import requests
import streamlit as st
from fpdf import FPDF
from google import genai
from google.genai import types
from pypdf import PdfReader

APP_NAME = "පිරිවෙන් AI සහ විභාග විශ්ලේෂණ පද්ධතිය"
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

st.set_page_config(page_title=APP_NAME, page_icon="📊", layout="wide")


def get_api_key() -> str:
    try:
        key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        if key:
            return key
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "").strip()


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
    name = uploaded.name.lower()
    if name.endswith(".csv"):
        return pd.read_csv(uploaded).fillna("")
    return pd.read_excel(uploaded).fillna("")


def extract_pdf_text(uploaded) -> str:
    reader = PdfReader(io.BytesIO(uploaded.getvalue()))
    pages = []
    for i, p in enumerate(reader.pages):
        txt = (p.extract_text() or "").strip()
        pages.append(f"[පිටුව {i+1}] {txt}")
    return "\n".join(pages)


def build_pdf_report(title: str, summary_lines: list, df: pd.DataFrame) -> bytes:
    """සරල PDF වාර්තාවක් සාදයි (ASCII/Latin fallback + safe text)."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 10, "Pirivena Exam & Analytics Report", ln=True)

    pdf.set_font("Helvetica", size=10)
    for line in summary_lines:
        safe = line.encode("latin-1", "replace").decode("latin-1")
        pdf.multi_cell(0, 6, safe)
    pdf.ln(4)

    if df is not None and not df.empty:
        pdf.set_font("Helvetica", "B", 10)
        cols = list(df.columns)[:6]
        col_w = 186 / max(len(cols), 1)
        for c in cols:
            pdf.cell(col_w, 7, str(c)[:18].encode("latin-1", "replace").decode("latin-1"), border=1)
        pdf.ln()

        pdf.set_font("Helvetica", size=9)
        for _, row in df.head(40).iterrows():
            for c in cols:
                val = str(row[c])[:18].encode("latin-1", "replace").decode("latin-1")
                pdf.cell(col_w, 6, val, border=1)
            pdf.ln()

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")


def ask_ai(question: str, context_text: str, history: list) -> str:
    api_key = get_api_key()
    if not api_key:
        return "GEMINI_API_KEY Streamlit Secrets තුළ සකස් කර නැත."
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
    res = client.models.generate_content(
        model=MODEL_NAME,
        contents=contents,
        config=types.GenerateContentConfig(system_instruction=system, temperature=0.2),
    )
    return (res.text or "").strip() or "පිළිතුරක් සකස් කළ නොහැකි විය."


# Session State
st.session_state.setdefault("exam_df", pd.DataFrame())
st.session_state.setdefault("pdf_texts", {})
st.session_state.setdefault("chat_history", [])

st.title("📊 " + APP_NAME)
st.caption("GitHub + Streamlit පමණයි — Google Sheets, Excel, CSV, PDF දත්ත මත AI විශ්ලේෂණය සහ PDF වාර්තා")

tab1, tab2, tab3, tab4 = st.tabs([
    "1. දත්ත ඇතුළත් කිරීම",
    "2. ප්‍රතිඵල විශ්ලේෂණය & ප්‍රස්තාර",
    "3. AI සහායකයා",
    "4. PDF වාර්තා සෑදීම",
])

with tab1:
    st.subheader("Google Sheets / Excel / CSV / PDF Upload")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Google Sheet Link (CSV/Publish to web)**")
        sheet_url = st.text_input("Google Sheet URL", placeholder="https://docs.google.com/spreadsheets/d/...")
        if st.button("Google Sheet ගෙන්වන්න") and sheet_url.strip():
            try:
                csv_url = to_sheet_csv_url(sheet_url)
                r = requests.get(csv_url, timeout=20)
                r.raise_for_status()
                df_new = pd.read_csv(io.StringIO(r.text)).fillna("")
                st.session_state.exam_df = df_new
                st.success(f"පේළි {len(df_new)}ක් ගෙන්වන ලදී.")
            except Exception as e:
                st.error(f"Sheet කියවීමට නොහැකි විය: {e}")

    with c2:
        st.markdown("**Excel (.xlsx) හෝ CSV (.csv) Upload**")
        tab_file = st.file_uploader("ලකුණු/දත්ත ගොනුව", type=["csv", "xlsx", "xls"])
        if tab_file:
            try:
                df_new = read_tabular_file(tab_file)
                st.session_state.exam_df = df_new
                st.success(f"'{tab_file.name}' සාර්ථකව කියවන ලදී ({len(df_new)} rows).")
            except Exception as e:
                st.error(f"ගොනුව කියවීමට නොහැකි විය: {e}")

    st.divider()
    st.markdown("**PDF ලේඛන Upload (AI සඳහා)**")
    pdf_files = st.file_uploader("PDF ගොනු තෝරන්න", type=["pdf"], accept_multiple_files=True)
    if pdf_files:
        for pf in pdf_files:
            try:
                st.session_state.pdf_texts[pf.name] = extract_pdf_text(pf)
            except Exception as e:
                st.error(f"{pf.name} කියවීමට නොහැකි විය: {e}")
        st.success(f"PDF ගොනු {len(st.session_state.pdf_texts)}ක් සූදානම්.")

    if not st.session_state.exam_df.empty:
        st.markdown("**ඇතුළත් කළ දත්ත වගුව**")
        st.dataframe(st.session_state.exam_df, use_container_width=True, hide_index=True)

with tab2:
    st.subheader("විභාග ප්‍රතිඵල විශ්ලේෂණය සහ ප්‍රස්තාර")
    df = st.session_state.exam_df
    if df.empty:
        st.info("පළමුව 'දත්ත ඇතුළත් කිරීම' tab එකෙන් Google Sheet / Excel / CSV දත්ත ඇතුළත් කරන්න.")
    else:
        cols = list(df.columns)
        col_student = st.selectbox("සිසුවාගේ නම තීරුව", cols, index=0)
        col_subject = st.selectbox("විෂය / කාණ්ඩ තීරුව", cols, index=min(1, len(cols) - 1))
        col_marks = st.selectbox("ලකුණු තීරුව", cols, index=min(2, len(cols) - 1))

        work = df.copy()
        work["_marks"] = pd.to_numeric(work[col_marks].astype(str).str.replace("%", "", regex=False).str.strip(), errors="coerce")
        work = work.dropna(subset=["_marks"])

        if work.empty:
            st.warning("තෝරාගත් ලකුණු තීරුවේ සංඛ්‍යාත්මක ලකුණු හමු නොවීය.")
        else:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("සාමාන්‍ය ලකුණ", f"{work['_marks'].mean():.2f}")
            m2.metric("වැඩිම ලකුණ", f"{work['_marks'].max():.2f}")
            m3.metric("අඩුම ලකුණ", f"{work['_marks'].min():.2f}")
            m4.metric("සටහන් ගණන", len(work))

            st.markdown("**විෂය අනුව සාමාන්‍ය ලකුණු (Bar Chart)**")
            subj_avg = work.groupby(col_subject)["_marks"].mean().sort_values(ascending=False)
            st.bar_chart(subj_avg)

            st.markdown("**සිසුන් අනුව මුළු / සාමාන්‍ය ලකුණු**")
            stu_avg = work.groupby(col_student)["_marks"].agg(["count", "mean", "max"]).sort_values("mean", ascending=False)
            st.dataframe(stu_avg, use_container_width=True)

with tab3:
    st.subheader("දත්ත මත ක්‍රියාත්මක වන AI සහායකයා")
    for h in st.session_state.chat_history:
        with st.chat_message("user"):
            st.write(h["q"])
        with st.chat_message("assistant"):
            st.write(h["a"])

    prompt = st.chat_input("උදා: පාලි විෂයේ සාමාන්‍ය ලකුණ කීයද? වැඩිම ලකුණ ගත්තේ කවුද?")
    if prompt:
        ctx_parts = []
        if not st.session_state.exam_df.empty:
            ctx_parts.append("වගු දත්ත:\n" + st.session_state.exam_df.head(200).to_csv(index=False))
        for fname, ftxt in st.session_state.pdf_texts.items():
            ctx_parts.append(f"PDF ({fname}):\n{ftxt[:6000]}")
        context_text = "\n\n".join(ctx_parts) or "දත්ත කිසිවක් upload කර නැත."

        with st.spinner("AI පිළිතුර සකස් කරමින්..."):
            ans = ask_ai(prompt, context_text, st.session_state.chat_history)
        st.session_state.chat_history.append({"q": prompt, "a": ans})
        st.rerun()

with tab4:
    st.subheader("PDF වාර්තා සෑදීම")
    report_title = st.text_input("වාර්තාවේ මාතෘකාව", value="Pirivena Exam Report")
    df = st.session_state.exam_df
    summary_lines = [f"Title: {report_title}"]
    if not df.empty:
        summary_lines.append(f"Total rows: {len(df)}")
    if st.session_state.chat_history:
        last_ai = st.session_state.chat_history[-1]["a"]
        summary_lines.append(f"Latest AI Note: {last_ai[:300]}")

    # 1. Printable HTML Report (සිංහල අකුරු හොඳින්ම පෙනෙන ලෙස Browser Print -> Save as PDF)
    html_rows = ""
    if not df.empty:
        headers = "".join(f"<th>{c}</th>" for c in df.columns)
        body_rows = ""
        for _, r in df.head(100).iterrows():
            body_rows += "<tr>" + "".join(f"<td>{r[c]}</td>" for c in df.columns) + "</tr>"
        html_rows = f"<table border='1' cellspacing='0' cellpadding='6'><thead><tr>{headers}</tr></thead><tbody>{body_rows}</tbody></table>"

    ai_html = "".join(
        f"<p><b>ප්‍රශ්නය:</b> {h['q']}<br><b>පිළිතුර:</b> {h['a']}</p>"
        for h in st.session_state.chat_history[-5:]
    )
    printable_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{report_title}</title>
<style>body{{font-family:sans-serif;padding:24px}}table{{width:100%;border-collapse:collapse}}</style>
</head><body>
<h2>{report_title}</h2>
{html_rows}
<h3>AI විශ්ලේෂණ සටහන්</h3>
{ai_html}
</body></html>"""

    c_dl1, c_dl2 = st.columns(2)
    with c_dl1:
        st.download_button(
            "📄 සිංහල සහිත Printable Report (.html -> Save as PDF)",
            data=printable_html.encode("utf-8"),
            file_name="pirivena_report.html",
            mime="text/html",
        )
    with c_dl2:
        pdf_bytes = build_pdf_report(report_title, summary_lines, df)
        st.download_button(
            "📥 PDF වාර්තාව බාගත කරන්න (.pdf)",
            data=pdf_bytes,
            file_name="pirivena_report.pdf",
            mime="application/pdf",
        )

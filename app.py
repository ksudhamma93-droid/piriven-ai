# -*- coding: utf-8 -*-
"""එක් පිරිවෙනක් සඳහා AI කාර්යාල කළමනාකරණ පද්ධතිය (Login රහිතව + Google Sheets/Excel/CSV Import + Exam Marks AI)."""
import io
import json
import os
import uuid
from datetime import date

import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader
from supabase import Client, create_client

APP_NAME = "AI පිරිවෙන් කාර්යාල කළමනාකරණ පද්ධතිය"
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "15"))

DEFAULT_USER_ID = "pirivena-main-office"

st.set_page_config(page_title=APP_NAME, page_icon="📚", layout="wide")


def env_or_secret(key: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(key, os.getenv(key, default))).strip()
    except Exception:
        return os.getenv(key, default).strip()


SUPABASE_URL = env_or_secret("SUPABASE_URL").rstrip("/")
if SUPABASE_URL.endswith("/rest/v1"):
    SUPABASE_URL = SUPABASE_URL[:-8]
SUPABASE_ANON_KEY = env_or_secret("SUPABASE_ANON_KEY")
GEMINI_API_KEY = env_or_secret("GEMINI_API_KEY")


def get_db() -> Client:
    if "supabase" not in st.session_state:
        st.session_state.supabase = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
    return st.session_state.supabase


def db():
    return get_db()


def uid():
    return DEFAULT_USER_ID


def select_rows(table: str, limit: int = 500):
    return (
        db()
        .table(table)
        .select("*")
        .eq("user_id", uid())
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
        .data
        or []
    )


def insert_row(table: str, payload: dict):
    payload["user_id"] = uid()
    return db().table(table).insert(payload).execute()


def delete_row(table: str, row_id: str):
    return db().table(table).delete().eq("id", row_id).eq("user_id", uid()).execute()


def update_row(table: str, row_id: str, payload: dict):
    return db().table(table).update(payload).eq("id", row_id).eq("user_id", uid()).execute()


def gemini_client():
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY සැකසුම් තුළ සකස් කර නැත.")
    return genai.Client(api_key=GEMINI_API_KEY)


def to_google_sheet_csv_url(url: str) -> str:
    """Google Sheet link එකක් කෙලින්ම CSV download link එකකට හරවයි."""
    url = url.strip()
    if "output=csv" in url or "format=csv" in url:
        return url
    if "docs.google.com/spreadsheets/d/" in url:
        if "/edit" in url:
            base = url.split("/edit")[0]
            gid = "0"
            if "gid=" in url:
                gid = url.split("gid=")[1].split("&")[0].split("#")[0]
            return f"{base}/export?format=csv&gid={gid}"
        if "/pubhtml" in url:
            return url.replace("/pubhtml", "/pub?output=csv")
    return url


def ai_reply(
    question: str,
    history: list,
    memories: list,
    events: list,
    tasks: list,
    students: list = None,
    exam_marks: list = None,
    doc_context: str = "",
) -> str:
    students = students or []
    exam_marks = exam_marks or []
    client = gemini_client()

    mem_text = "\n".join(f"- [{m.get('category')}] {m.get('content')}" for m in memories[:40])
    event_text = "\n".join(
        f"- {e.get('event_date')} {e.get('event_time') or ''}: {e.get('title')} ({e.get('details') or ''})"
        for e in events[:30]
    )
    task_text = "\n".join(
        f"- {t.get('title')} | {t.get('due_date') or 'දිනයක් නැත'} | {t.get('status')}"
        for t in tasks[:30]
    )
    stu_text = "\n".join(
        f"- [{s.get('student_no','')}] {s.get('name','')} | ශ්‍රේණිය: {s.get('grade','')}"
        for s in students[:100]
    )
    marks_text = "\n".join(
        f"- [{m.get('student_no','')}] {m.get('student_name','')} | {m.get('grade','')} | {m.get('term','')} | {m.get('subject','')}: {m.get('marks','')}"
        for m in exam_marks[:200]
    )

    system = f"""ඔබ ශ්‍රී ලංකාවේ එක් පිරිවෙනක කාර්යාල සහායක AI ය.
ගෞරවනීය, පැහැදිලි සිංහලෙන් පිළිතුරු දෙන්න. අවශ්‍ය විට ඉංග්‍රීසි/පාලි/හින්දි පද ද පැහැදිලි කරන්න.
පහත දත්ත පමණක් සත්‍ය පිරිවෙන් දත්ත ලෙස සලකන්න. දත්ත නැතිනම් නැති බව කියන්න. අනුමාන කර පුද්ගලික තොරතුරු නිර්මාණය නොකරන්න.
විභාග ලකුණු ගැන අසන විට පහත විභාග ලකුණු දත්ත භාවිත කර නිවැරදි ගණනය කිරීම් (සාමාන්‍ය, වැඩිම, අඩුම) දෙන්න.

දිගුකාලීන මතක:
{mem_text or 'මතක දත්ත නැත'}

රැස්වීම්/සිදුවීම්:
{event_text or 'සිදුවීම් නැත'}

කාර්යයන්:
{task_text or 'කාර්යයන් නැත'}

සිසුන්ගේ ලේඛනය:
{stu_text or 'සිසු දත්ත නැත'}

විභාග ලකුණු:
{marks_text or 'ලකුණු දත්ත නැත'}

ලේඛනවලින් ලබාගත් සන්දර්භය:
{doc_context[:12000]}
"""
    contents = []
    for item in history[-6:]:
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=item["q"])]))
        contents.append(types.Content(role="model", parts=[types.Part.from_text(text=item["a"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=question)]))
    result = client.models.generate_content(
        model=MODEL_NAME,
        contents=contents,
        config=types.GenerateContentConfig(system_instruction=system, temperature=0.2),
    )
    return (result.text or "").strip() or "පිළිතුරක් සකස් කළ නොහැකි විය."


def extract_proposals(message: str) -> dict:
    client = gemini_client()
    prompt = f"""පහත සිංහල පණිවිඩයෙන් පසුව මතක තබාගත යුතු කරුණු හඳුනාගන්න.
රැස්වීමක්/සිදුවීමක් තිබේ නම් event එකක්; කළ යුතු කාර්යයක් තිබේ නම් task එකක්; දිගුකාලීන ප්‍රයෝජනවත් කරුණක් නම් memory එකක් ලෙස යෝජනා කරන්න.
දිනය ISO YYYY-MM-DD ලෙස පමණක් දෙන්න. නිශ්චිත දිනයක් නැතිනම් date null කරන්න. අද දිනය {date.today().isoformat()}.
කිසිවක් නැතිනම් හිස් arrays දෙන්න. අනුමාන නොකරන්න.
JSON පමණක්:
{{"memories":[{{"category":"general","content":"..."}}],"events":[{{"title":"...","event_date":"YYYY-MM-DD or null","event_time":"HH:MM or null","details":"..."}}],"tasks":[{{"title":"...","due_date":"YYYY-MM-DD or null","details":"..."}}]}}
පණිවිඩය: {message}"""
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1),
    )
    try:
        return json.loads(response.text or "{}")
    except Exception:
        return {"memories": [], "events": [], "tasks": []}


def show_pending_proposals():
    pending = st.session_state.get("pending_proposals", {})
    if not pending or not any(pending.get(k) for k in ("memories", "events", "tasks")):
        return
    st.info("AI විසින් ඔබේ පණිවිඩයෙන් සුරැකිය හැකි තොරතුරු හඳුනාගෙන ඇත. සුරැකීමට පෙර පරීක්ෂා කරන්න.")
    for category, label in [("memories", "මතක"), ("events", "රැස්වීම් / සිදුවීම්"), ("tasks", "කාර්යයන්")]:
        for i, item in enumerate(pending.get(category, [])):
            with st.container(border=True):
                st.write(f"**{label} — යෝජනාව {i+1}**")
                st.json(item, expanded=True)
                c1, c2 = st.columns(2)
                if c1.button("අනුමත කර සුරකින්න", key=f"approve_{category}_{i}", type="primary"):
                    try:
                        if category == "memories":
                            insert_row("memories", {"category": item.get("category", "general"), "content": item.get("content", "")})
                        elif category == "events":
                            insert_row(
                                "events",
                                {
                                    "title": item.get("title", ""),
                                    "event_date": item.get("event_date"),
                                    "event_time": item.get("event_time"),
                                    "details": item.get("details", ""),
                                },
                            )
                        else:
                            insert_row(
                                "tasks",
                                {
                                    "title": item.get("title", ""),
                                    "due_date": item.get("due_date"),
                                    "details": item.get("details", ""),
                                    "status": "නොකළ",
                                },
                            )
                        pending[category][i]["_done"] = True
                        st.session_state.pending_proposals = pending
                        st.success("සුරකින ලදී.")
                        st.rerun()
                    except Exception as e:
                        st.error("සුරැකීමට නොහැකි විය. දත්ත ගබඩා සැකසුම් පරීක්ෂා කරන්න.")
                        st.caption(str(e)[:300])
                if c2.button("ප්‍රතික්ෂේප කරන්න", key=f"reject_{category}_{i}"):
                    pending[category][i]["_done"] = True
                    st.session_state.pending_proposals = pending
                    st.rerun()
    for k in ("memories", "events", "tasks"):
        pending[k] = [x for x in pending.get(k, []) if not x.get("_done")]
    st.session_state.pending_proposals = pending


def render_bulk_import_tab():
    st.subheader("📥 Google Sheets / Excel / CSV දත්ත ආයාත කිරීම")
    st.caption("Google Sheet link එකක් හෝ පරිගණකයේ/දුරකථනයේ ඇති Excel (.xlsx) / CSV (.csv) ගොනුවක් මඟින් ඕනෑම ලේඛනයකට එකවර දත්ත ඇතුළත් කරන්න.")

    table_options = {
        "සිසුන් (students)": {
            "table": "students",
            "fields": {
                "student_no": "ලියාපදිංචි අංකය",
                "name": "සිසුවාගේ නම (අනිවාර්යයි)",
                "grade": "ශ්‍රේණිය",
                "contact": "භාරකරුගේ අංකය",
            },
        },
        "විභාග ලකුණු (exam_marks)": {
            "table": "exam_marks",
            "fields": {
                "student_no": "ලියාපදිංචි අංකය",
                "student_name": "සිසුවාගේ නම (අනිවාර්යයි)",
                "grade": "ශ්‍රේණිය",
                "term": "වාරය / විභාගය",
                "subject": "විෂය (අනිවාර්යයි)",
                "marks": "ලකුණ (0-100)",
            },
        },
        "ගුරුවරුන් (teachers)": {
            "table": "teachers",
            "fields": {
                "name": "නම (අනිවාර්යයි)",
                "role": "තනතුර / විෂය",
                "phone": "දුරකථන අංකය",
            },
        },
        "පුස්තකාල පොත් (library_books)": {
            "table": "library_books",
            "fields": {
                "title": "පොතේ නම (අනිවාර්යයි)",
                "author": "කර්තෘ",
                "book_code": "ලියාපදිංචි අංකය",
                "availability": "තත්ත්වය (ලබාගත හැක)",
            },
        },
        "මුදල් සටහන් (finance_entries)": {
            "table": "finance_entries",
            "fields": {
                "entry_type": "වර්ගය (ආදායම/වියදම)",
                "amount": "මුදල",
                "description": "විස්තරය",
                "entry_date": "දිනය (YYYY-MM-DD)",
            },
        },
        "සිදුවීම් / රැස්වීම් (events)": {
            "table": "events",
            "fields": {
                "title": "සිදුවීම (අනිවාර්යයි)",
                "event_date": "දිනය (YYYY-MM-DD)",
                "event_time": "වේලාව",
                "details": "විස්තර",
            },
        },
        "කාර්යයන් (tasks)": {
            "table": "tasks",
            "fields": {
                "title": "කාර්යය (අනිවාර්යයි)",
                "due_date": "අවසන් දිනය (YYYY-MM-DD)",
                "details": "විස්තර",
                "status": "තත්ත්වය (නොකළ/සම්පූර්ණයි)",
            },
        },
    }

    target_label = st.selectbox("දත්ත දැමිය යුතු ලේඛනය තෝරන්න", list(table_options.keys()))
    target = table_options[target_label]
    source_type = st.radio(
        "දත්ත ලබාගන්නා ක්‍රමය",
        ["Google Sheet Link එකකින්", "Excel (.xlsx) හෝ CSV ගොනුවක් Upload කර"],
        horizontal=True,
    )

    df = None
    if source_type == "Google Sheet Link එකකින්":
        sheet_input = st.text_input(
            "Google Sheet URL එක මෙහි Paste කරන්න",
            placeholder="https://docs.google.com/spreadsheets/d/.../edit#gid=0",
            help="Google Sheet එකේ Share -> Anyone with the link (Viewer) හෝ File -> Share -> Publish to web (CSV) කර link එක දමන්න.",
        )
        if st.button("Sheet එක කියවන්න") and sheet_input.strip():
            try:
                csv_url = to_google_sheet_csv_url(sheet_input)
                st.session_state["import_df"] = pd.read_csv(csv_url).fillna("")
                st.success("Google Sheet එක සාර්ථකව කියවන ලදී!")
            except Exception as e:
                st.error("Google Sheet එක කියවීමට නොහැකි විය. Sheet එක 'Anyone with the link' හෝ 'Publish to web (CSV)' කර ඇත්දැයි පරීක්ෂා කරන්න.")
                st.caption(str(e)[:300])
        df = st.session_state.get("import_df")
    else:
        uploaded_file = st.file_uploader(
            "Excel (.xlsx) හෝ CSV (.csv) ගොනුවක් තෝරන්න",
            type=["csv", "xlsx", "xls"],
            key="bulk_importer",
        )
        if uploaded_file:
            try:
                if uploaded_file.name.lower().endswith(".csv"):
                    df = pd.read_csv(uploaded_file).fillna("")
                else:
                    df = pd.read_excel(uploaded_file).fillna("")
                st.session_state["import_df"] = df
            except Exception as e:
                st.error("ගොනුව කියවීමට නොහැකි විය. (.xlsx සඳහා openpyxl පැකේජය අවශ්‍ය විය හැක.)")
                st.caption(str(e)[:300])

    if df is not None and not df.empty:
        st.markdown(f"**හමු වූ පේළි ගණන: {len(df)}**")
        st.dataframe(df.head(5), use_container_width=True, hide_index=True)
        st.markdown("**Columns ගැළපීම (Sheet එකේ තියෙන column නම තෝරන්න)**")
        cols = ["-- නැත / හිස්ව තබන්න --"] + list(df.columns)
        mapping = {}
        for db_col, label in target["fields"].items():
            default_idx = 0
            for i, c in enumerate(cols):
                if c.lower().strip() == db_col.lower():
                    default_idx = i
                    break
            mapping[db_col] = st.selectbox(f"{label} →", cols, index=default_idx, key=f"map_{target['table']}_{db_col}")

        if st.button("🚀 Supabase වෙත දත්ත සියල්ල ඇතුළත් කරන්න", type="primary"):
            added = 0
            failed = 0
            for _, row in df.iterrows():
                payload = {}
                for db_col, sheet_col in mapping.items():
                    if sheet_col != "-- නැත / හිස්ව තබන්න --":
                        val = str(row[sheet_col]).strip()
                        if db_col == "amount":
                            try:
                                val = float(val.replace(",", ""))
                            except Exception:
                                val = 0.0
                        elif db_col == "marks":
                            try:
                                val = float(val.replace("%", "").strip())
                            except Exception:
                                val = 0.0
                        payload[db_col] = val if val != "" else None
                if target["table"] in ("students", "teachers") and not payload.get("name"):
                    continue
                if target["table"] == "exam_marks" and (not payload.get("student_name") or not payload.get("subject")):
                    continue
                if target["table"] in ("library_books", "events", "tasks") and not payload.get("title"):
                    continue
                if target["table"] == "library_books" and not payload.get("availability"):
                    payload["availability"] = "ලබාගත හැක"
                if target["table"] == "tasks" and not payload.get("status"):
                    payload["status"] = "නොකළ"
                if target["table"] == "finance_entries" and not payload.get("entry_type"):
                    payload["entry_type"] = "ආදායම"
                try:
                    insert_row(target["table"], payload)
                    added += 1
                except Exception:
                    failed += 1
            st.success(f"සාර්ථකව ඇතුළත් කළ පේළි: {added} | අසාර්ථක: {failed}")
            if "import_df" in st.session_state:
                del st.session_state["import_df"]
            st.rerun()


def dashboard():
    st.title("📚 " + APP_NAME)
    st.caption("දත්ත සුරැකීමේදී ඔබේ අනුමැතිය අවශ්‍යයි.")

    memories = select_rows("memories")
    events = select_rows("events")
    tasks = select_rows("tasks")
    students = select_rows("students")
    teachers = select_rows("teachers")
    docs = select_rows("documents")
    exam_marks = select_rows("exam_marks", limit=1000)

    c = st.columns(6)
    c[0].metric("මතක", len(memories))
    c[1].metric("සිදුවීම්", len(events))
    c[2].metric("කාර්යයන්", len(tasks))
    c[3].metric("සිසුන්", len(students))
    c[4].metric("ගුරුවරුන්", len(teachers))
    c[5].metric("විභාග ලකුණු", len(exam_marks))

    tabs = st.tabs([
        "AI සංවාදය",
        "දිනදර්ශනය",
        "මතක",
        "සිසුන්",
        "විභාග ලකුණු",
        "ගුරුවරුන්",
        "ලේඛන",
        "මුදල්",
        "පුස්තකාලය",
        "📥 දත්ත ආයාත (Import)",
    ])

    with tabs[0]:
        st.subheader("AI කාර්යාල සහායකයා")
        if "chat" not in st.session_state:
            st.session_state.chat = []
        for item in st.session_state.chat:
            with st.chat_message("user"):
                st.write(item["q"])
            with st.chat_message("assistant"):
                st.write(item["a"])
        question = st.chat_input("උදා: පාලි විෂයේ වැඩිම ලකුණ ගත් සිසුවා කවුද?")
        if question:
            try:
                with st.spinner("පිළිතුර සකස් කරමින්..."):
                    answer = ai_reply(
                        question,
                        st.session_state.chat,
                        memories,
                        events,
                        tasks,
                        students=students,
                        exam_marks=exam_marks,
                    )
                st.session_state.chat.append({"q": question, "a": answer})
                insert_row("chat_messages", {"question": question, "answer": answer})
                st.rerun()
            except Exception as e:
                st.error("AI සේවාව ක්‍රියාත්මක නොවීය. API සැකසුම් පරීක්ෂා කරන්න.")
                st.caption(str(e)[:400])
        show_pending_proposals()
        if st.session_state.get("chat"):
            last_q = st.session_state.chat[-1]["q"]
            if st.button("මෙම පණිවිඩයෙන් මතක/සිදුවීම්/කාර්යයන් හඳුනාගන්න"):
                try:
                    with st.spinner("තොරතුරු හඳුනාගනිමින්..."):
                        st.session_state.pending_proposals = extract_proposals(last_q)
                    st.rerun()
                except Exception as e:
                    st.error("තොරතුරු හඳුනාගැනීමට නොහැකි විය.")
                    st.caption(str(e)[:300])

    with tabs[1]:
        st.subheader("දිනදර්ශනය සහ කාර්යයන්")
        with st.expander("➕ සිදුවීමක් ඇතුළත් කරන්න", expanded=True):
            with st.form("event_form"):
                title = st.text_input("සිදුවීම / රැස්වීම")
                evdate = st.date_input("දිනය", value=date.today())
                evtime = st.time_input("වේලාව")
                details = st.text_area("විස්තර")
                if st.form_submit_button("සුරකින්න"):
                    if title.strip():
                        insert_row(
                            "events",
                            {
                                "title": title,
                                "event_date": evdate.isoformat(),
                                "event_time": evtime.strftime("%H:%M"),
                                "details": details,
                            },
                        )
                        st.success("සිදුවීම සුරකින ලදී.")
                        st.rerun()
        st.markdown("**ඉදිරි සිදුවීම්**")
        upcoming = [e for e in events if e.get("event_date") and e["event_date"] >= date.today().isoformat()]
        st.dataframe(
            pd.DataFrame(upcoming)[["title", "event_date", "event_time", "details"]]
            if upcoming
            else pd.DataFrame(columns=["title", "event_date", "event_time", "details"]),
            use_container_width=True,
            hide_index=True,
        )
        with st.expander("➕ කාර්යයක් එක් කරන්න"):
            with st.form("task_form"):
                task_title = st.text_input("කාර්යය")
                due = st.date_input("අවසන් දිනය", value=date.today(), key="task_date")
                task_details = st.text_area("විස්තර", key="task_details")
                if st.form_submit_button("කාර්යය සුරකින්න"):
                    if task_title.strip():
                        insert_row("tasks", {"title": task_title, "due_date": due.isoformat(), "details": task_details, "status": "නොකළ"})
                        st.rerun()
        st.dataframe(
            pd.DataFrame(tasks)[["title", "due_date", "status", "details"]]
            if tasks
            else pd.DataFrame(columns=["title", "due_date", "status", "details"]),
            use_container_width=True,
            hide_index=True,
        )
        for t in tasks:
            if t.get("status") != "සම්පූර්ණයි" and st.button(f"✓ සම්පූර්ණයි: {t.get('title','')}", key=f"taskdone_{t['id']}"):
                update_row("tasks", t["id"], {"status": "සම්පූර්ණයි"})
                st.rerun()

    with tabs[2]:
        st.subheader("AI දිගුකාලීන මතක")
        st.caption("AI යෝජනා කරන තොරතුරු ඔබ අනුමත කළ පසු පමණක් මෙහි සුරැකේ.")
        for m in memories:
            with st.container(border=True):
                st.write(f"**{m.get('category','')}** — {m.get('content','')}")
                if st.button("මතකයෙන් ඉවත් කරන්න", key=f"delmem_{m['id']}"):
                    delete_row("memories", m["id"])
                    st.rerun()

    with tabs[3]:
        st.subheader("සිසුන්ගේ ලේඛනය")
        with st.form("student_form"):
            name = st.text_input("සිසුවාගේ නම")
            grade = st.text_input("ශ්‍රේණිය")
            student_no = st.text_input("ලියාපදිංචි අංකය")
            contact = st.text_input("භාරකරුගේ සම්බන්ධතා අංකය")
            if st.form_submit_button("සිසුවා එක් කරන්න"):
                if name.strip():
                    insert_row("students", {"name": name, "grade": grade, "student_no": student_no, "contact": contact})
                    st.rerun()
        st.dataframe(
            pd.DataFrame(students)[["student_no", "name", "grade", "contact"]]
            if students
            else pd.DataFrame(columns=["student_no", "name", "grade", "contact"]),
            use_container_width=True,
            hide_index=True,
        )

    with tabs[4]:
        st.subheader("විභාග ලකුණු")
        with st.form("exam_mark_form"):
            m_no = st.text_input("ලියාපදිංචි අංකය", key="em_no")
            m_name = st.text_input("සිසුවාගේ නම", key="em_name")
            m_grade = st.text_input("ශ්‍රේණිය", key="em_grade")
            m_term = st.text_input("වාරය / විභාගය", key="em_term")
            m_sub = st.text_input("විෂය", key="em_sub")
            m_val = st.number_input("ලකුණ", min_value=0.0, max_value=100.0, step=1.0, key="em_val")
            if st.form_submit_button("ලකුණු සුරකින්න"):
                if m_name.strip() and m_sub.strip():
                    insert_row(
                        "exam_marks",
                        {
                            "student_no": m_no,
                            "student_name": m_name,
                            "grade": m_grade,
                            "term": m_term,
                            "subject": m_sub,
                            "marks": m_val,
                        },
                    )
                    st.success("ලකුණු සුරකින ලදී.")
                    st.rerun()
        st.dataframe(
            pd.DataFrame(exam_marks)[["student_no", "student_name", "grade", "term", "subject", "marks"]]
            if exam_marks
            else pd.DataFrame(columns=["student_no", "student_name", "grade", "term", "subject", "marks"]),
            use_container_width=True,
            hide_index=True,
        )

    with tabs[5]:
        st.subheader("ගුරුභවතුන්ගේ ලේඛනය")
        with st.form("teacher_form"):
            tname = st.text_input("නම", key="teacher_name")
            role = st.text_input("තනතුර / විෂය")
            phone = st.text_input("දුරකථන අංකය")
            if st.form_submit_button("ගුරුවරයා එක් කරන්න"):
                if tname.strip():
                    insert_row("teachers", {"name": tname, "role": role, "phone": phone})
                    st.rerun()
        st.dataframe(
            pd.DataFrame(teachers)[["name", "role", "phone"]]
            if teachers
            else pd.DataFrame(columns=["name", "role", "phone"]),
            use_container_width=True,
            hide_index=True,
        )

    with tabs[6]:
        st.subheader("PDF ලේඛන ගබඩාව")
        uploaded = st.file_uploader("PDF ලේඛනයක් තෝරන්න", type=["pdf"])
        if uploaded:
            raw = uploaded.getvalue()
            if len(raw) > MAX_UPLOAD_MB * 1024 * 1024:
                st.error(f"ගොනුව {MAX_UPLOAD_MB} MB සීමාව ඉක්මවයි.")
            else:
                try:
                    reader = PdfReader(io.BytesIO(raw))
                    extracted = "\n".join(f"[පිටුව {i+1}] {p.extract_text() or ''}" for i, p in enumerate(reader.pages))
                    ext = os.path.splitext(uploaded.name)[1].lower() or ".pdf"
                    file_path = f"{uid()}/{uuid.uuid4().hex}{ext}"
                    db().storage.from_("piriven-documents").upload(
                        file_path,
                        raw,
                        {"content-type": "application/pdf", "upsert": "false"},
                    )
                    insert_row("documents", {"file_name": uploaded.name, "storage_path": file_path, "extracted_text": extracted[:100000]})
                    st.success("PDF ලේඛනය සුරකින ලදී.")
                    st.rerun()
                except Exception as e:
                    st.error("PDF ගබඩා කිරීමට නොහැකි විය. Storage bucket සහ අවසර පරීක්ෂා කරන්න.")
                    st.caption(str(e)[:400])
        for d in docs:
            st.write(f"📄 {d.get('file_name')}")
            if st.button("මකන්න", key=f"deldoc_{d['id']}"):
                try:
                    db().storage.from_("piriven-documents").remove([d["storage_path"]])
                except Exception:
                    pass
                delete_row("documents", d["id"])
                st.rerun()

    with tabs[7]:
        st.subheader("ආදායම් සහ වියදම්")
        with st.form("finance_form"):
            ftype = st.selectbox("වර්ගය", ["ආදායම", "වියදම"])
            amount = st.number_input("මුදල (රු.)", min_value=0.0, step=100.0)
            description = st.text_input("විස්තරය")
            fdate = st.date_input("දිනය", value=date.today(), key="finance_date")
            if st.form_submit_button("ගිණුම් සටහන එක් කරන්න"):
                if amount > 0 and description.strip():
                    insert_row("finance_entries", {"entry_type": ftype, "amount": amount, "description": description, "entry_date": fdate.isoformat()})
                    st.rerun()
        finance = select_rows("finance_entries")
        if finance:
            fdf = pd.DataFrame(finance)
            income = fdf.loc[fdf.entry_type == "ආදායම", "amount"].sum()
            expense = fdf.loc[fdf.entry_type == "වියදම", "amount"].sum()
            a, b, c = st.columns(3)
            a.metric("ආදායම", f"රු. {income:,.2f}")
            b.metric("වියදම", f"රු. {expense:,.2f}")
            c.metric("ශේෂය", f"රු. {income-expense:,.2f}")
            st.dataframe(fdf[["entry_date", "entry_type", "description", "amount"]], use_container_width=True, hide_index=True)

    with tabs[8]:
        st.subheader("පුස්තකාල පොත් ලේඛනය")
        with st.form("book_form"):
            book = st.text_input("පොතේ නම")
            author = st.text_input("කර්තෘ")
            book_code = st.text_input("ලියාපදිංචි අංකය")
            if st.form_submit_button("පොත එක් කරන්න"):
                if book.strip():
                    insert_row("library_books", {"title": book, "author": author, "book_code": book_code, "availability": "ලබාගත හැක"})
                    st.rerun()
        books = select_rows("library_books")
        st.dataframe(
            pd.DataFrame(books)[["book_code", "title", "author", "availability"]]
            if books
            else pd.DataFrame(columns=["book_code", "title", "author", "availability"]),
            use_container_width=True,
            hide_index=True,
        )

    with tabs[9]:
        render_bulk_import_tab()


def main():
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        st.title("📚 " + APP_NAME)
        st.error("Supabase සැකසුම් තවම ඇතුළත් කර නැත.")
        st.code("SUPABASE_URL=...\nSUPABASE_ANON_KEY=...\nGEMINI_API_KEY=...")
        return

    with st.sidebar:
        st.success("පද්ධතිය සක්‍රියයි")
        st.caption(f"AI මාදිලිය: {MODEL_NAME}")
        st.divider()
        st.caption("දත්ත සුරැකීමට පෙර AI යෝජනා අනුමත කළ යුතුය.")

    dashboard()


if __name__ == "__main__":
    main()

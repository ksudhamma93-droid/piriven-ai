import io
import os
import re
import json
import glob
import uuid
import zlib
import base64
import hashlib
import asyncio
from urllib.parse import quote
import requests
import pandas as pd
import edge_tts
import streamlit as st
from bs4 import BeautifulSoup
from pypdf import PdfReader
from google import genai
from google.genai import types

MODEL_NAME = "gemini-3.5-flash-lite"

STORAGE_DIR = "stored_data"
PDF_DIR = os.path.join(STORAGE_DIR, "pdfs")
TABLE_DIR = os.path.join(STORAGE_DIR, "tables")
WEB_DIR = os.path.join(STORAGE_DIR, "websites")
OCR_CACHE_DIR = os.path.join(STORAGE_DIR, "ocr_cache")
REGISTRY_FILE = os.path.join(STORAGE_DIR, "registry.json")
NOTES_FILE = os.path.join(STORAGE_DIR, "notes.txt")

for d in [PDF_DIR, TABLE_DIR, WEB_DIR, OCR_CACHE_DIR]:
    os.makedirs(d, exist_ok=True)

st.set_page_config(
    page_title="පිරිවෙන් AI — කාර්යාල සහායකයා",
    page_icon="✨",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ==========================================
# Gemini-Inspired Modern Smart App CSS
# ==========================================
st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Sinhala:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Noto Sans Sinhala', 'Plus Jakarta Sans', sans-serif;
}

/* Main container spacing */
.block-container {
    max-width: 920px !important;
    padding-top: 1.8rem !important;
    padding-bottom: 6rem !important;
}

/* Hide default Streamlit footer & menu clutter */
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header[data-testid="stHeader"] {
    background: transparent;
}

/* Gemini Gradient Hero Banner */
.gemini-hero {
    padding: 0.6rem 0 1.2rem 0;
}
.gemini-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 0.82rem;
    font-weight: 600;
    padding: 4px 12px;
    border-radius: 999px;
    background: linear-gradient(135deg, rgba(66,133,244,0.12), rgba(155,114,203,0.14));
    color: #4285F4;
    border: 1px solid rgba(66,133,244,0.22);
    margin-bottom: 0.55rem;
}
.gemini-title {
    font-size: 2.15rem;
    font-weight: 700;
    line-height: 1.25;
    margin: 0;
    background: linear-gradient(90deg, #4285F4 0%, #9B72CB 50%, #D96570 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}
.gemini-subtitle {
    font-size: 1.02rem;
    opacity: 0.78;
    margin-top: 0.35rem;
}

/* Metric Cards as Sleek Glass Pills */
div[data-testid="stMetric"] {
    background: rgba(128, 128, 128, 0.06);
    border: 1px solid rgba(128, 128, 128, 0.16);
    border-radius: 18px;
    padding: 12px 16px;
    transition: transform 0.18s ease, box-shadow 0.18s ease;
}
div[data-testid="stMetric"]:hover {
    transform: translateY(-2px);
    box-shadow: 0 6px 18px rgba(66, 133, 244, 0.08);
}
div[data-testid="stMetricLabel"] {
    font-size: 0.82rem !important;
    opacity: 0.78;
}
div[data-testid="stMetricValue"] {
    font-size: 1.28rem !important;
    font-weight: 700 !important;
}

/* Chat Message Styling (Gemini Bubble Look) */
div[data-testid="stChatMessage"] {
    border-radius: 22px !important;
    padding: 1rem 1.25rem !important;
    margin-bottom: 0.85rem !important;
    border: 1px solid rgba(128, 128, 128, 0.14);
    background: rgba(128, 128, 128, 0.04);
}

/* Suggestion Chip Buttons */
div.stButton > button {
    border-radius: 999px !important;
    border: 1px solid rgba(128, 128, 128, 0.24) !important;
    padding: 0.45rem 1rem !important;
    font-size: 0.88rem !important;
    font-weight: 500 !important;
    transition: all 0.18s ease !important;
}
div.stButton > button:hover {
    border-color: #4285F4 !important;
    background: rgba(66, 133, 244, 0.08) !important;
    transform: translateY(-1px);
}

/* Bottom Chat Input Pill */
div[data-testid="stChatInput"] {
    border-radius: 28px !important;
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.08) !important;
}

/* Expander Rounded Look */
details {
    border-radius: 16px !important;
    border: 1px solid rgba(128, 128, 128, 0.16) !important;
    padding: 4px 10px;
}

@media (max-width: 640px) {
    .gemini-title { font-size: 1.65rem; }
    .block-container { padding-top: 1.1rem !important; }
}
</style>
""",
    unsafe_allow_html=True,
)

for k in ["k_docs", "k_prog", "k_tbl"]:
    if k not in st.session_state:
        st.session_state[k] = 0


def _get_secret(key: str, default: str = "") -> str:
    try:
        val = st.secrets.get(key, default)
        return str(val).strip() if val is not None else default
    except Exception:
        return default


def _make_unique_columns(df: pd.DataFrame) -> pd.DataFrame:
    seen: dict[str, int] = {}
    new_cols: list[str] = []
    for idx, col in enumerate(df.columns):
        base = str(col).strip()
        if not base or base.lower() == "nan":
            base = f"Col_{idx}"
        count = seen.get(base, 0) + 1
        seen[base] = count
        new_cols.append(base if count == 1 else f"{base}_{count}")
    out = df.copy()
    out.columns = new_cols
    return out


def extract_sheet_id(url: str) -> str:
    m_id = re.search(r"/d/([a-zA-Z0-9-_]+)", url or "")
    return m_id.group(1) if m_id else (url or "").strip()


# ==========================================
# Website Scanner Helper
# ==========================================
def scan_website_url(url: str) -> tuple[bool, str, str]:
    clean_url = (url or "").strip()
    if not clean_url:
        return False, "", "URL හිස්ය."
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
        )
    }
    try:
        resp = requests.get(clean_url, headers=headers, timeout=12)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or resp.encoding or "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")

        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()

        page_title = soup.title.string.strip() if soup.title and soup.title.string else clean_url

        table_blocks = []
        for idx, tbl in enumerate(soup.find_all("table"), start=1):
            rows_txt = []
            for tr in tbl.find_all("tr"):
                cells = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all(["th", "td"])]
                if any(cells):
                    rows_txt.append(" | ".join(cells))
            if rows_txt:
                table_blocks.append(f"[HTML වගුව {idx}]\n" + "\n".join(rows_txt))

        main_container = soup.body or soup
        raw_lines = []
        for line in main_container.get_text("\n", strip=True).splitlines():
            cleaned_line = " ".join(line.split())
            if cleaned_line and len(cleaned_line) > 1:
                raw_lines.append(cleaned_line)

        dedup_lines = []
        for ln in raw_lines:
            if not dedup_lines or dedup_lines[-1] != ln:
                dedup_lines.append(ln)

        body_text = "\n".join(dedup_lines)
        full_content = f"Title: {page_title}\nURL: {clean_url}\n\n{body_text}"
        if table_blocks:
            full_content += "\n\n=== HTML වගු ===\n" + "\n\n".join(table_blocks)

        return True, page_title, full_content[:45000]
    except Exception as e:
        return False, clean_url, f"ස්කෑන් දෝෂය: {e}"


# ==========================================
# Portable Data Pack (No GitHub Edit Needed)
# ==========================================
def pack_data_token(reg: dict, notes_txt: str) -> str:
    compact_sites = [
        {"title": w.get("title", ""), "url": w.get("url", "")}
        for w in reg.get("websites", [])
    ]
    compact_sheets = [
        {"title": s.get("title", ""), "url": s.get("url", "")}
        for s in reg.get("sheets", [])
    ]
    payload = {
        "s": compact_sheets,
        "w": compact_sites,
        "n": notes_txt or "",
    }
    raw_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = zlib.compress(raw_bytes, level=9)
    return base64.urlsafe_b64encode(compressed).decode("ascii").rstrip("=")


def unpack_data_token(token: str) -> dict | None:
    if not token or not isinstance(token, str):
        return None
    try:
        padded = token.strip() + "=" * ((4 - len(token.strip()) % 4) % 4)
        decompressed = zlib.decompress(base64.urlsafe_b64decode(padded.encode("ascii")))
        parsed = json.loads(decompressed.decode("utf-8"))
        if not isinstance(parsed, dict):
            return None
        return {
            "sheets": parsed.get("s", []),
            "websites": parsed.get("w", []),
            "notes": parsed.get("n", ""),
        }
    except Exception:
        return None


def load_notes_text() -> str:
    if os.path.exists(NOTES_FILE):
        try:
            with open(NOTES_FILE, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            pass
    return ""


def save_notes_text(txt: str) -> None:
    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        f.write(txt or "")


def load_registry_raw() -> dict:
    if os.path.exists(REGISTRY_FILE):
        try:
            with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {
                    "pdfs": data.get("pdfs", []),
                    "tables": data.get("tables", []),
                    "sheets": data.get("sheets", []),
                    "websites": data.get("websites", []),
                }
        except Exception:
            pass
    return {"pdfs": [], "tables": [], "sheets": [], "websites": []}


def save_registry_raw(reg: dict) -> None:
    with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)


def sync_token_to_url(reg: dict, notes_txt: str) -> str:
    token = pack_data_token(reg, notes_txt)
    try:
        st.query_params["d"] = token
    except Exception:
        pass
    return token


def save_registry(reg: dict) -> None:
    save_registry_raw(reg)
    sync_token_to_url(reg, load_notes_text())


def apply_unpacked_data_to_storage(unpacked: dict) -> None:
    reg = load_registry_raw()
    existing_sheet_ids = {extract_sheet_id(s.get("url", "")) for s in reg["sheets"]}
    for s in unpacked.get("sheets", []):
        u = (s.get("url") or "").strip()
        if u and "docs.google.com/spreadsheets" in u:
            sid = extract_sheet_id(u)
            if sid not in existing_sheet_ids:
                reg["sheets"].append(
                    {
                        "id": f"sht_{uuid.uuid4().hex[:8]}",
                        "title": (s.get("title") or "Google Sheet").strip(),
                        "url": u,
                    }
                )
                existing_sheet_ids.add(sid)

    existing_web_urls = {(w.get("url") or "").strip() for w in reg["websites"]}
    for w in unpacked.get("websites", []):
        u = (w.get("url") or "").strip()
        if u:
            if not u.startswith(("http://", "https://")):
                u = "https://" + u
            if u not in existing_web_urls:
                ok, fetched_title, content = scan_website_url(u)
                reg["websites"].append(
                    {
                        "id": f"web_{uuid.uuid4().hex[:8]}",
                        "title": (w.get("title") or fetched_title).strip(),
                        "url": u,
                        "chars": len(content) if ok else 0,
                        "content": content if ok else "",
                    }
                )
                existing_web_urls.add(u)

    save_registry_raw(reg)

    incoming_notes = (unpacked.get("notes") or "").strip()
    if incoming_notes:
        current_notes = load_notes_text().strip()
        if not current_notes:
            save_notes_text(incoming_notes)
        elif incoming_notes not in current_notes:
            save_notes_text(current_notes + "\n\n" + incoming_notes)


if "url_data_applied" not in st.session_state:
    st.session_state["url_data_applied"] = True
    qp_token = st.query_params.get("d", "")
    if qp_token:
        unpacked_qp = unpack_data_token(str(qp_token))
        if unpacked_qp:
            apply_unpacked_data_to_storage(unpacked_qp)


def safe_filename(name: str) -> str:
    base = os.path.basename(name)
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base)
    return cleaned or "file_item"


def save_uploaded_pdf(uploaded_file, category: str) -> dict:
    reg = load_registry_raw()
    raw = uploaded_file.getvalue()
    existing = next((x for x in reg["pdfs"] if x["orig_name"] == uploaded_file.name), None)
    if existing:
        with open(existing["path"], "wb") as f:
            f.write(raw)
        existing["category"] = category
        save_registry_raw(reg)
        return existing

    item_id = f"pdf_{uuid.uuid4().hex[:8]}"
    disk_name = f"{item_id}_{safe_filename(uploaded_file.name)}"
    disk_path = os.path.join(PDF_DIR, disk_name)
    with open(disk_path, "wb") as f:
        f.write(raw)

    entry = {
        "id": item_id,
        "orig_name": uploaded_file.name,
        "category": category,
        "path": disk_path,
    }
    reg["pdfs"].append(entry)
    save_registry_raw(reg)
    return entry


def delete_pdf_item(item_id: str) -> None:
    reg = load_registry_raw()
    kept = []
    for item in reg["pdfs"]:
        if item["id"] == item_id:
            if os.path.exists(item["path"]):
                try:
                    os.remove(item["path"])
                except Exception:
                    pass
        else:
            kept.append(item)
    reg["pdfs"] = kept
    save_registry_raw(reg)


def save_uploaded_table(uploaded_file) -> dict:
    reg = load_registry_raw()
    raw = uploaded_file.getvalue()
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    existing = next((x for x in reg["tables"] if x["orig_name"] == uploaded_file.name), None)
    if existing:
        with open(existing["path"], "wb") as f:
            f.write(raw)
        save_registry_raw(reg)
        return existing

    item_id = f"tbl_{uuid.uuid4().hex[:8]}"
    disk_name = f"{item_id}{ext if ext in ['.csv', '.xlsx', '.xls'] else '.csv'}"
    disk_path = os.path.join(TABLE_DIR, disk_name)
    with open(disk_path, "wb") as f:
        f.write(raw)

    entry = {
        "id": item_id,
        "orig_name": uploaded_file.name,
        "ext": ext,
        "path": disk_path,
    }
    reg["tables"].append(entry)
    save_registry_raw(reg)
    return entry


def delete_table_item(item_id: str) -> None:
    reg = load_registry_raw()
    kept = []
    for item in reg["tables"]:
        if item["id"] == item_id:
            if os.path.exists(item["path"]):
                try:
                    os.remove(item["path"])
                except Exception:
                    pass
        else:
            kept.append(item)
    reg["tables"] = kept
    save_registry_raw(reg)


def add_gsheet_item(title: str, url: str) -> bool:
    clean_url = (url or "").strip()
    if not clean_url or "docs.google.com/spreadsheets" not in clean_url:
        return False

    reg = load_registry_raw()
    new_id = extract_sheet_id(clean_url)

    for s in reg["sheets"]:
        if extract_sheet_id(s["url"]) == new_id:
            s["url"] = clean_url
            if title.strip():
                s["title"] = title.strip()
            save_registry(reg)
            return True

    item_id = f"sht_{uuid.uuid4().hex[:8]}"
    reg["sheets"].append(
        {
            "id": item_id,
            "title": title.strip() or f"Google Sheet #{len(reg['sheets']) + 1}",
            "url": clean_url,
        }
    )
    save_registry(reg)
    return True


def add_bulk_gsheets(raw_lines: str) -> int:
    added_count = 0
    for line in (raw_lines or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if "|" in line:
            title_part, url_part = [x.strip() for x in line.split("|", 1)]
        else:
            title_part, url_part = "", line
        if add_gsheet_item(title_part, url_part):
            added_count += 1
    return added_count


def delete_gsheet_item(item_id: str) -> None:
    reg = load_registry_raw()
    reg["sheets"] = [s for s in reg["sheets"] if s["id"] != item_id]
    save_registry(reg)


def delete_all_gsheets() -> None:
    reg = load_registry_raw()
    reg["sheets"] = []
    save_registry(reg)


def save_scanned_website(title: str, url: str) -> tuple[bool, str]:
    ok, fetched_title, content = scan_website_url(url)
    if not ok:
        return False, content

    clean_url = url.strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url

    reg = load_registry_raw()
    existing = next((w for w in reg["websites"] if w["url"] == clean_url), None)
    if existing:
        existing["title"] = title.strip() or fetched_title
        existing["chars"] = len(content)
        existing["content"] = content
        save_registry(reg)
        return True, f"යාවත්කාලීන කරන ලදී ({len(content)} අකුරු)."

    item_id = f"web_{uuid.uuid4().hex[:8]}"
    reg["websites"].append(
        {
            "id": item_id,
            "title": title.strip() or fetched_title,
            "url": clean_url,
            "chars": len(content),
            "content": content,
        }
    )
    save_registry(reg)
    return True, f"ස්කෑන් කර ගබඩා කරන ලදී ({len(content)} අකුරු)."


def add_bulk_websites(raw_lines: str) -> tuple[int, list[str]]:
    success_count = 0
    errors = []
    for line in (raw_lines or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if "|" in line:
            t_part, u_part = [x.strip() for x in line.split("|", 1)]
        else:
            t_part, u_part = "", line
        ok, msg = save_scanned_website(t_part, u_part)
        if ok:
            success_count += 1
        else:
            errors.append(f"{u_part}: {msg}")
    return success_count, errors


def rescan_all_websites() -> tuple[int, int]:
    reg = load_registry_raw()
    ok_cnt = 0
    fail_cnt = 0
    for w in reg["websites"]:
        ok, _ = save_scanned_website(w["title"], w["url"])
        if ok:
            ok_cnt += 1
        else:
            fail_cnt += 1
    return ok_cnt, fail_cnt


def delete_website_item(item_id: str) -> None:
    reg = load_registry_raw()
    reg["websites"] = [w for w in reg["websites"] if w["id"] != item_id]
    save_registry(reg)


# ==========================================
# Fast Cached Loaders & Multi-Tab Sheets
# ==========================================
def ocr_pdf_with_gemini(file_bytes: bytes, api_key: str) -> str:
    if not file_bytes or not api_key:
        return ""
    digest = hashlib.sha256(file_bytes).hexdigest()
    cache_path = os.path.join(OCR_CACHE_DIR, f"{digest}.txt")
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return f.read()

    client = genai.Client(api_key=api_key)
    prompt = (
        "මෙම PDF ලේඛනයේ ඇති සියලුම සිංහල, පාලි, ඉංග්‍රීසි පෙළ, නම්, දිනයන්, අංක සහ වගු තොරතුරු "
        "කිසිවක් සාරාංශ නොකර හෝ මඟ නොහැර නිවැරදිව පිටු අංක සහිතව ලියන්න."
    )
    resp = client.models.generate_content(
        model=MODEL_NAME,
        contents=[
            types.Part.from_bytes(data=file_bytes, mime_type="application/pdf"),
            prompt,
        ],
        config=types.GenerateContentConfig(temperature=0.1),
    )
    extracted = (resp.text or "").strip()
    if extracted:
        with open(cache_path, "w", encoding="utf-8") as f:
            f.write(extracted)
    return extracted


@st.cache_data(show_spinner=False)
def read_pdf_bytes(file_bytes: bytes, api_key: str = "") -> tuple[str, str]:
    if not file_bytes:
        return "", "හිස් ගොනුවකි"
    chunks = []
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        for idx, page in enumerate(reader.pages, start=1):
            txt = " ".join((page.extract_text() or "").split())
            if txt:
                chunks.append(f"[පිටුව {idx}] {txt}")
    except Exception:
        chunks = []

    pypdf_text = "\n\n".join(chunks)
    if len(pypdf_text.strip()) >= 80:
        return pypdf_text, f"Text PDF ({len(pypdf_text)} අකුරු)"

    if api_key:
        try:
            ocr_text = ocr_pdf_with_gemini(file_bytes, api_key)
            if ocr_text:
                return f"[Gemini Vision OCR]\n{ocr_text}", f"Vision OCR ({len(ocr_text)} අකුරු)"
        except Exception as e:
            return pypdf_text, f"OCR දෝෂය: {e}"

    return pypdf_text, "අකුරු අඩුයි (Scanned PDF නම් API Key ඇතුළත් කරන්න)"


def fix_shifted_header(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    unnamed_ratio = sum(str(c).startswith("Unnamed:") for c in df.columns) / max(len(df.columns), 1)
    if unnamed_ratio > 0.5 and len(df) > 1:
        for i in range(min(6, len(df))):
            row_vals = [str(v).strip() for v in df.iloc[i].tolist()]
            non_empty = [v for v in row_vals if v and v.lower() != "nan"]
            if len(non_empty) >= 2:
                new_df = df.iloc[i + 1 :].copy()
                new_df.columns = [v if v and v.lower() != "nan" else f"Col_{idx}" for idx, v in enumerate(row_vals)]
                return new_df.reset_index(drop=True)
    return df


def normalize_table_df(df: pd.DataFrame, source_label: str) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    df = df.dropna(how="all").copy()
    df = fix_shifted_header(df)
    if df.empty:
        return pd.DataFrame()

    df = _make_unique_columns(df)

    rename_map = {}
    for col in df.columns:
        c = str(col).strip()
        if c.upper() in ["STUDENT ID", "STDUNT ID"]:
            rename_map[col] = "Student_ID"
        elif c == "නම":
            rename_map[col] = "Name"
        elif c == "ශ්‍රේණිය":
            rename_map[col] = "Grade"
        elif c == "සිංහල":
            rename_map[col] = "Sinhala"
        elif c == "මුළු ලකුණු":
            rename_map[col] = "Total"
        elif c == "සාමාන්‍ය අගය":
            rename_map[col] = "Average"
        elif c == "ස්ථානය":
            rename_map[col] = "Rank"

    df = df.rename(columns=rename_map)
    df = _make_unique_columns(df)

    if "Name" in df.columns:
        df["Name"] = df["Name"].astype(str).str.strip()
        df = df[df["Name"].notna() & (df["Name"] != "") & (df["Name"] != "nan")].copy()
        df["Name"] = df["Name"].str.replace(r"\s+ඩ+$", "", regex=True)

    df = df.reset_index(drop=True)
    df["Source"] = source_label
    return df


@st.cache_data(show_spinner=False)
def read_table_file_cached(file_path: str, orig_name: str, mtime: float) -> list[pd.DataFrame]:
    _ = mtime
    if not os.path.exists(file_path):
        return []
    ext = os.path.splitext(file_path)[1].lower()
    label = orig_name.replace("Exam_Result_", "")
    frames = []

    try:
        if ext in [".xlsx", ".xls"]:
            excel_dict = pd.read_excel(file_path, sheet_name=None)
            for sheet_name, sdf in excel_dict.items():
                norm = normalize_table_df(sdf, f"{label} [{sheet_name}]")
                if not norm.empty:
                    frames.append(norm)
        else:
            df = pd.read_csv(file_path, on_bad_lines="skip")
            if "Name" not in df.columns and len(df.columns) >= 15:
                df_raw = pd.read_csv(file_path, header=None, on_bad_lines="skip")
                valid_rows = []
                for _, row in df_raw.iterrows():
                    name_val = str(row.iloc[0]).strip()
                    grade_val = str(row.iloc[1]).strip() if len(row) > 1 else ""
                    if name_val and name_val != "nan" and "ශ්‍රේණිය" in grade_val:
                        valid_rows.append(
                            {
                                "Student_ID": "",
                                "Name": name_val,
                                "Grade": grade_val,
                                "Sinhala": pd.to_numeric(row.iloc[3], errors="coerce") if len(row) > 3 else None,
                                "Total": pd.to_numeric(row.iloc[12], errors="coerce") if len(row) > 12 else None,
                                "Average": pd.to_numeric(row.iloc[13], errors="coerce") if len(row) > 13 else None,
                                "Rank": pd.to_numeric(row.iloc[14], errors="coerce") if len(row) > 14 else None,
                            }
                        )
                df = pd.DataFrame(valid_rows)
            norm = normalize_table_df(df, label)
            if not norm.empty:
                frames.append(norm)
    except Exception:
        return []

    return frames


def _parse_gviz_json_df(raw_text: str) -> pd.DataFrame:
    match = re.search(r"google\.visualization\.Query\.setResponse\((.*)\);?\s*$", raw_text.strip(), re.DOTALL)
    if not match:
        return pd.DataFrame()
    payload = json.loads(match.group(1))
    table = payload.get("table", {})
    cols_meta = table.get("cols", [])
    rows_meta = table.get("rows", [])
    if not rows_meta:
        return pd.DataFrame()

    headers = [(c.get("label") or c.get("id") or f"Col_{i}").strip() for i, c in enumerate(cols_meta)]
    parsed_rows = []
    for r in rows_meta:
        cells = r.get("c") or []
        row_dict = {}
        for i, h in enumerate(headers):
            cell = cells[i] if i < len(cells) and isinstance(cells[i], dict) else {}
            val = cell.get("f") if cell.get("f") is not None else cell.get("v")
            row_dict[h] = val
        parsed_rows.append(row_dict)
    return pd.DataFrame(parsed_rows)


@st.cache_data(ttl=300, show_spinner=False)
def _discover_gsheet_tabs_cached(sheet_id: str) -> list[tuple[str, str]]:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
        )
    }
    urls_to_try = [
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit",
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/pubhtml",
    ]
    found: list[tuple[str, str]] = []
    seen_gids: set[str] = set()

    for page_url in urls_to_try:
        try:
            resp = requests.get(page_url, headers=headers, timeout=8)
            if resp.status_code != 200 or not resp.text:
                continue
            html = resp.text

            for m in re.finditer(r'"sheetId"\s*:\s*(\d+)\s*,\s*"title"\s*:\s*"([^"]+)"', html):
                gid_val, title_val = m.group(1), m.group(2)
                if gid_val not in seen_gids:
                    seen_gids.add(gid_val)
                    found.append((title_val, gid_val))

            for m in re.finditer(r'"title"\s*:\s*"([^"]+)"[^}]{0,120}"sheetId"\s*:\s*(\d+)', html):
                title_val, gid_val = m.group(1), m.group(2)
                if gid_val not in seen_gids:
                    seen_gids.add(gid_val)
                    found.append((title_val, gid_val))

            if not found:
                soup = BeautifulSoup(html, "html.parser")
                for a in soup.find_all("a", href=True):
                    g_match = re.search(r"gid=(\d+)", a["href"])
                    label = " ".join(a.get_text(" ", strip=True).split())
                    if g_match and label:
                        gid_val = g_match.group(1)
                        if gid_val not in seen_gids:
                            seen_gids.add(gid_val)
                            found.append((label, gid_val))

            if found:
                break
        except Exception:
            continue

    return found


def _fetch_single_gsheet_tab(sheet_id: str, tab_title: str, gid: str) -> pd.DataFrame:
    csv_endpoints = [
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}",
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&gid={gid}",
    ]
    if tab_title:
        csv_endpoints.append(
            f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet={quote(tab_title)}"
        )

    for url in csv_endpoints:
        try:
            df = pd.read_csv(url, on_bad_lines="skip")
            if df is not None and not df.empty:
                return df
        except Exception:
            continue

    json_urls = [f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:json&gid={gid}"]
    if tab_title:
        json_urls.append(
            f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:json&sheet={quote(tab_title)}"
        )
    for j_url in json_urls:
        try:
            r = requests.get(j_url, timeout=8)
            if r.status_code == 200 and r.text:
                df_j = _parse_gviz_json_df(r.text)
                if not df_j.empty:
                    return df_j
        except Exception:
            continue

    return pd.DataFrame()


@st.cache_data(ttl=180, show_spinner=False)
def load_gsheet_df(url: str, title: str) -> tuple[pd.DataFrame, str]:
    if not url or "docs.google.com/spreadsheets" not in url:
        return pd.DataFrame(), "වලංගු නොවන URL"
    m_id = re.search(r"/d/([a-zA-Z0-9-_]+)", url)
    if not m_id:
        return pd.DataFrame(), "Sheet ID සොයාගත නොහැක"

    sheet_id = m_id.group(1)
    m_gid = re.search(r"gid=(\d+)", url)
    explicit_gid = m_gid.group(1) if m_gid else None

    discovered_tabs = _discover_gsheet_tabs_cached(sheet_id)
    if discovered_tabs:
        tab_targets = discovered_tabs
    elif explicit_gid is not None:
        tab_targets = [(f"Tab (gid={explicit_gid})", explicit_gid)]
    else:
        tab_targets = [("Sheet1", "0")]

    loaded_frames: list[pd.DataFrame] = []
    loaded_tab_names: list[str] = []

    for tab_name, gid_val in tab_targets:
        raw_df = _fetch_single_gsheet_tab(sheet_id, tab_name, gid_val)
        if raw_df is not None and not raw_df.empty:
            norm = normalize_table_df(raw_df, f"Google Sheet: {title} [{tab_name}]")
            if not norm.empty:
                loaded_frames.append(norm)
                loaded_tab_names.append(f"{tab_name} ({len(norm)})")

    if loaded_frames:
        combined = pd.concat(loaded_frames, ignore_index=True)
        status = f"OK — Tabs {len(loaded_frames)}: {', '.join(loaded_tab_names)} | මුළු පේළි {len(combined)}"
        return combined, status

    return pd.DataFrame(), "කියවිය නොහැක (Link 'Anyone with the link can view' දැයි පරීක්ෂා කරන්න)"


def build_table_analytics(frames: list[pd.DataFrame]) -> str:
    if not frames:
        return ""
    summary_lines = []
    for df in frames:
        if "Source" in df.columns and not df.empty:
            for src, sub_df in df.groupby("Source", sort=False):
                cols = [c for c in sub_df.columns if c != "Source"]
                line = f"• {src}: මුළු පේළි {len(sub_df)} | තීරු: {', '.join(map(str, cols))}"
                num_stats = []
                for col in cols:
                    if str(col).lower() in ["student_id", "id", "rank", "ස්ථානය", "අංකය"]:
                        continue
                    s = pd.to_numeric(sub_df[col], errors="coerce").dropna()
                    if len(s) >= 2:
                        num_stats.append(f"{col} (සාමාන්‍යය={s.mean():.1f}, උපරිම={s.max():.1f}, අවම={s.min():.1f})")
                if num_stats:
                    line += " | සංඛ්‍යාත්මක සාරාංශය: " + "; ".join(num_stats[:6])
                summary_lines.append(line)
    return "\n".join(summary_lines)


def deep_keyword_search(query: str, df_all: pd.DataFrame, text_sources: list[tuple[str, str]]) -> str:
    if not query or not query.strip():
        return ""

    raw_tokens = re.findall(r"[\u0D80-\u0DFFa-zA-Z0-9]+", query.lower())
    stop_words = {"මොනවද", "කවුද", "කීයද", "කොහෙද", "කවදාද", "ගැන", "කියන්න", "දෙන්න", "විස්තර", "ඇති", "තියෙන", "සහ", "හෝ"}
    tokens = [t for t in dict.fromkeys(raw_tokens) if len(t) >= 2 and t not in stop_words]
    if not tokens:
        return ""

    hits = []

    if not df_all.empty:
        safe_df = df_all.reset_index(drop=True)
        row_strings = safe_df.apply(
            lambda r: " | ".join("" if pd.isna(v) else str(v) for v in r.tolist()),
            axis=1,
        )
        row_lower = row_strings.str.lower()
        scores = pd.Series(0, index=safe_df.index, dtype="int64")
        for tok in tokens:
            scores += row_lower.str.contains(re.escape(tok), regex=True, na=False).astype("int64")
        matched_df = safe_df[scores > 0].copy()
        if not matched_df.empty:
            matched_df["_score"] = scores[scores > 0]
            matched_df = matched_df.sort_values(by="_score", ascending=False).drop(columns=["_score"]).head(80)
            hits.append("=== ප්‍රශ්නයට සෘජුව ගැළපෙන වගු පේළි (Exact Table Matches) ===\n" + matched_df.to_csv(index=False))

    text_snippets = []
    for src_name, full_txt in text_sources:
        if not full_txt:
            continue
        lines = [ln.strip() for ln in full_txt.splitlines() if ln.strip()]
        for idx, ln in enumerate(lines):
            ln_low = ln.lower()
            if any(tok in ln_low for tok in tokens):
                start = max(0, idx - 1)
                end = min(len(lines), idx + 2)
                snippet = " ".join(lines[start:end])
                text_snippets.append(f"[{src_name}] {snippet[:400]}")
                if len(text_snippets) >= 35:
                    break
        if len(text_snippets) >= 35:
            break

    if text_snippets:
        dedup_snips = list(dict.fromkeys(text_snippets))
        hits.append("=== ප්‍රශ්නයට ගැළපෙන ලේඛන / වෙබ් කොටස් (Exact Text Matches) ===\n" + "\n".join(dedup_snips))

    return "\n\n".join(hits)


# ==========================================
# Fast Sinhala Text-to-Speech (edge-tts)
# ==========================================
def clean_for_speech(text: str) -> str:
    cleaned = re.sub(r"[*#`~_>]", "", text)
    cleaned = re.sub(r"\n+", ". ", cleaned)
    cleaned = re.sub(r"(\d+)\.", r"\1,", cleaned)
    cleaned = cleaned.replace(":", " - ").replace(";", ", ")
    return re.sub(r"\s+", " ", cleaned).strip()[:2500]


async def _synth_mp3_bytes(text: str, voice: str, rate: str, pitch: str) -> bytes:
    spoken = clean_for_speech(text)
    if not spoken:
        return b""
    buf = io.BytesIO()
    tts = edge_tts.Communicate(text=spoken, voice=voice, rate=rate, pitch=pitch)
    async for chunk in tts.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    return buf.getvalue()


@st.cache_data(show_spinner=False)
def text_to_sinhala_audio_cached(text: str, voice: str, rate: str, pitch: str) -> bytes:
    try:
        return asyncio.run(asyncio.wait_for(_synth_mp3_bytes(text, voice, rate, pitch), timeout=15))
    except Exception:
        return b""


# ==========================================
# Sidebar: Data Studio & Controls
# ==========================================
api_key = _get_secret("GEMINI_API_KEY", "")

with st.sidebar:
    st.markdown("### ✨ පිරිවෙන් AI Studio")
    if api_key:
        st.success("Gemini AI සක්‍රියයි")
    else:
        api_key = st.text_input(
            "Gemini API Key:",
            value="",
            type="password",
            placeholder="AIza...",
        ).strip()

    if st.button("🔄 සියලුම දත්ත නැවුම් කරන්න", use_container_width=True):
        st.cache_data.clear()
        ok_w, _ = rescan_all_websites()
        st.success(f"Cache නැවුම් විය (Websites {ok_w})")
        st.rerun()

    st.divider()
    st.markdown("**🎙️ කටහඬ සැකසුම්**")
    voice_label = st.selectbox("කටහඬ:", ["සමීර (පිරිමි)", "තිලිණි (කාන්තා)"])
    voice_id = "si-LK-SameeraNeural" if "සමීර" in voice_label else "si-LK-ThiliniNeural"
    voice_pitch = "-2Hz" if "සමීර" in voice_label else "-1Hz"
    voice_rate = st.select_slider("කථන වේගය:", ["-10%", "-6%", "0%", "+5%"], value="+5%")
    auto_speak = st.checkbox("පිළිතුර කටහඬින් වාදනය කරන්න", value=True)

    st.divider()
    st.markdown("**➕ දත්ත එකතු කරන්න**")

    st.markdown("**Google Sheets (සියලුම Tabs ගනී):**")
    tab_single, tab_bulk = st.tabs(["තනි Sheet", "Sheets කිහිපයක්"])

    with tab_single:
        sheet_title_in = st.text_input("Sheet නම:", placeholder="උදා: 2026 වාර විභාග", key="s_title")
        sheet_url_in = st.text_input("Google Sheet URL:", placeholder="https://docs.google.com/spreadsheets/d/...", key="s_url")
        if st.button("💾 Google Sheet සුරකින්න", key="btn_save_single_sheet", use_container_width=True):
            if add_gsheet_item(sheet_title_in, sheet_url_in):
                st.cache_data.clear()
                st.success("Google Sheet ගබඩා විය.")
                st.rerun()
            else:
                st.warning("නිවැරදි Google Sheets URL එකක් දෙන්න.")

    with tab_bulk:
        bulk_sheets_in = st.text_area(
            "පේළියකට එක බැගින් (නම | URL):",
            height=90,
            placeholder="වාර විභාග | https://docs.google.com/spreadsheets/d/...",
            key="s_bulk",
        )
        if st.button("💾 Sheets සියල්ල සුරකින්න", key="btn_save_bulk_sheets", use_container_width=True):
            count = add_bulk_gsheets(bulk_sheets_in)
            if count > 0:
                st.cache_data.clear()
                st.success(f"Sheets {count} ක් ගබඩා විය.")
                st.rerun()
            else:
                st.warning("වලංගු URL හමු නොවීය.")

    st.markdown("**🌐 වෙබ් අඩවි (Websites):**")
    w_tab1, w_tab2 = st.tabs(["තනි Website", "Websites කිහිපයක්"])
    with w_tab1:
        web_title_in = st.text_input("නම (විකල්ප):", placeholder="පිරිවෙන් නිවේදන", key="w_title")
        web_url_in = st.text_input("Website URL:", placeholder="https://example.com", key="w_url")
        if st.button("🌐 Scan කර සුරකින්න", key="btn_scan_one_web", use_container_width=True):
            with st.spinner("ස්කෑන් වෙමින්..."):
                ok, msg = save_scanned_website(web_title_in, web_url_in)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

    with w_tab2:
        bulk_web_in = st.text_area("පේළියකට එක බැගින්:", height=85, placeholder="නිවේදන | https://example.com", key="w_bulk")
        if st.button("🌐 Websites සියල්ල Scan කරන්න", key="btn_scan_bulk_web", use_container_width=True):
            with st.spinner("ස්කෑන් වෙමින්..."):
                cnt, errs = add_bulk_websites(bulk_web_in)
            if cnt > 0:
                st.success(f"Websites {cnt} ක් ගබඩා විය.")
            for err in errs:
                st.warning(err)
            if cnt > 0:
                st.rerun()

    notes_box = st.text_area(
        "📝 කාර්යාල සටහන්:",
        value=load_notes_text(),
        height=85,
        placeholder="විශේෂ නිවේදන හෝ සටහන්...",
    )
    if notes_box != load_notes_text():
        save_notes_text(notes_box)
        sync_token_to_url(load_registry_raw(), notes_box)

    docs_uploads = st.file_uploader(
        "📄 ලිපි / චක්‍රලේඛ (PDF):",
        type=["pdf"],
        accept_multiple_files=True,
        key=f"up_docs_pdf_{st.session_state.k_docs}",
    )
    if docs_uploads:
        for f in docs_uploads:
            save_uploaded_pdf(f, "docs")
        st.session_state.k_docs += 1
        st.rerun()

    prog_uploads = st.file_uploader(
        "📅 වැඩසටහන් / කාලසටහන් (PDF):",
        type=["pdf"],
        accept_multiple_files=True,
        key=f"up_prog_pdf_{st.session_state.k_prog}",
    )
    if prog_uploads:
        for f in prog_uploads:
            save_uploaded_pdf(f, "programs")
        st.session_state.k_prog += 1
        st.rerun()

    table_uploads = st.file_uploader(
        "📊 Excel / CSV වගු ගොනු:",
        type=["xlsx", "xls", "csv"],
        accept_multiple_files=True,
        key=f"up_tables_{st.session_state.k_tbl}",
    )
    if table_uploads:
        for f in table_uploads:
            save_uploaded_table(f)
        st.session_state.k_tbl += 1
        st.rerun()

    st.divider()
    st.markdown("**🗑️ ගබඩා කළ දත්ත කළමනාකරණය**")
    reg_now = load_registry_raw()

    if reg_now["sheets"]:
        for s in reg_now["sheets"]:
            c1, c2 = st.columns([4, 1])
            c1.write(f"🔗 {s['title']}")
            if c2.button("✕", key=f"del_{s['id']}"):
                delete_gsheet_item(s["id"])
                st.cache_data.clear()
                st.rerun()
        if len(reg_now["sheets"]) > 1:
            if st.button("සියලුම Sheets මකන්න", key="del_all_sheets"):
                delete_all_gsheets()
                st.cache_data.clear()
                st.rerun()

    if reg_now["websites"]:
        for w in reg_now["websites"]:
            c1, c2 = st.columns([4, 1])
            c1.write(f"🌐 {w['title']}")
            if c2.button("✕", key=f"del_{w['id']}"):
                delete_website_item(w["id"])
                st.rerun()

    if reg_now["pdfs"]:
        for p in reg_now["pdfs"]:
            c1, c2 = st.columns([4, 1])
            c1.write(f"📄 {p['orig_name']}")
            if c2.button("✕", key=f"del_{p['id']}"):
                delete_pdf_item(p["id"])
                st.rerun()

    if reg_now["tables"]:
        for t in reg_now["tables"]:
            c1, c2 = st.columns([4, 1])
            c1.write(f"📊 {t['orig_name']}")
            if c2.button("✕", key=f"del_{t['id']}"):
                delete_table_item(t["id"])
                st.rerun()


# ==========================================
# Cached Knowledge Assembly
# ==========================================
@st.cache_data(ttl=120, show_spinner=False)
def assemble_knowledge_cached(reg_json: str, api_key: str, notes_txt: str) -> dict:
    reg = json.loads(reg_json)
    docs_chunks = []
    prog_chunks = []
    pdf_statuses = []
    text_sources = []

    for p in reg.get("pdfs", []):
        if os.path.exists(p["path"]):
            with open(p["path"], "rb") as f:
                txt, p_stat = read_pdf_bytes(f.read(), api_key)
            pdf_statuses.append((p["orig_name"], p_stat))
            if txt:
                block = f"=== PDF: {p['orig_name']} ===\n{txt[:25000]}"
                text_sources.append((f"PDF: {p['orig_name']}", txt))
                if p.get("category") == "programs":
                    prog_chunks.append(block)
                else:
                    docs_chunks.append(block)

    if not docs_chunks:
        for lp in sorted(glob.glob("*.pdf")):
            with open(lp, "rb") as f:
                txt, p_stat = read_pdf_bytes(f.read(), api_key)
            pdf_statuses.append((f"{lp} (Local)", p_stat))
            if txt:
                docs_chunks.append(f"=== Local PDF: {lp} ===\n{txt[:25000]}")
                text_sources.append((f"Local PDF: {lp}", txt))

    web_chunks = []
    for w in reg.get("websites", []):
        w_txt = (w.get("content") or "").strip()
        if not w_txt and w.get("url"):
            ok, _, scanned_txt = scan_website_url(w["url"])
            if ok:
                w_txt = scanned_txt
        if w_txt:
            web_chunks.append(f"=== Website: {w['title']} ({w['url']}) ===\n{w_txt[:20000]}")
            text_sources.append((f"Website: {w['title']}", w_txt))

    table_frames = []
    sheet_statuses = []

    for t in reg.get("tables", []):
        if os.path.exists(t["path"]):
            mtime = os.path.getmtime(t["path"])
            for tf in read_table_file_cached(t["path"], t["orig_name"], mtime):
                table_frames.append(tf)

    for s in reg.get("sheets", []):
        sdf, st_msg = load_gsheet_df(s["url"], s["title"])
        sheet_statuses.append((s["title"], s["url"], st_msg))
        if not sdf.empty:
            table_frames.append(sdf)

    df_combined = pd.concat(table_frames, ignore_index=True) if table_frames else pd.DataFrame()
    analytics_summary = build_table_analytics(table_frames)

    sample_table_csv = df_combined.head(400).to_csv(index=False) if not df_combined.empty else ""
    notes_section = f"\n[අතිරේක සටහන්]: {notes_txt.strip()}" if notes_txt.strip() else ""

    return {
        "pdf_statuses": pdf_statuses,
        "sheet_statuses": sheet_statuses,
        "total_rows": len(df_combined),
        "sample_table_csv": sample_table_csv,
        "analytics_summary": analytics_summary,
        "docs_text": ("\n\n".join(docs_chunks)[:35000]) + notes_section,
        "prog_text": "\n\n".join(prog_chunks)[:25000],
        "web_text": "\n\n".join(web_chunks)[:25000],
        "df_combined": df_combined,
        "text_sources": text_sources,
    }


reg_active = load_registry_raw()
kb = assemble_knowledge_cached(json.dumps(reg_active, ensure_ascii=False), api_key, notes_box)
df_combined_tables: pd.DataFrame = kb["df_combined"]
all_text_sources: list[tuple[str, str]] = kb["text_sources"]


def build_system_instruction(targeted_matches: str = "") -> str:
    return f"""
ඔබ ශ්‍රී ලංකාවේ පිරිවෙනක කාර්යාල කටයුතු සඳහා සහාය වන වේගවත්, නිවැරදි සිංහල AI සහායකයෙකි.
මහා සංඝරත්නයට, පරිවේණාධිපති හිමිපාණන්ට සහ කාර්යාල කාර්ය මණ්ඩලයට ගෞරවයෙන් පිළිතුරු දෙන්න.
පහත සියලුම මූලාශ්‍ර පරීක්ෂා කර සවිස්තරාත්මකව පිළිතුරු දී, අවසානයේ `[මූලාශ්‍රය: ...]` සඳහන් කරන්න.
මූලාශ්‍රවල නොමැති දෙයක් නම් එය ඇතුළත් කළ දත්තවල නොමැති බව පැහැදිලිව කියන්න.

{targeted_matches}

=== වගු සහ Google Sheets සාරාංශය ===
{kb["analytics_summary"] or "වගු සාරාංශ නැත."}

=== වගු දත්ත (පේළි 400 දක්වා) ===
{kb["sample_table_csv"] or "වගු / විභාග වාර්තා ගබඩා කර නැත."}

=== ලිපි ලේඛන සහ සටහන් ===
{kb["docs_text"] or "ලිපි ලේඛන PDF ගබඩා කර නැත."}

=== වැඩසටහන් සහ කාලසටහන් ===
{kb["prog_text"] or "වැඩසටහන් PDF ගබඩා කර නැත."}

=== ස්කෑන් කළ වෙබ් අඩවි ===
{kb["web_text"] or "වෙබ් අඩවි ස්කෑන් කර ගබඩා කර නැත."}
"""


if "messages" not in st.session_state:
    st.session_state.messages = []


def handle_turn(user_text: str = "", audio_bytes: bytes = None, audio_mime: str = "audio/wav"):
    if not api_key:
        st.warning("වම් පස Sidebar (`>`) විවෘත කර Gemini API Key එක ඇතුළත් කරන්න.")
        return

    client = genai.Client(api_key=api_key)

    contents = []
    for msg in st.session_state.messages[-4:]:
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=msg["q"])]))
        contents.append(types.Content(role="model", parts=[types.Part.from_text(text=msg["a"])]))

    current_parts = []
    if audio_bytes:
        current_parts.append(types.Part.from_bytes(data=audio_bytes, mime_type=audio_mime))

    prompt_text = (
        user_text.strip()
        if user_text and user_text.strip()
        else "ගබඩා කර ඇති ලිපි ලේඛන, වැඩසටහන්, වගු වාර්තා සහ Websites ඇසුරෙන් මෙම කටහඬ ප්‍රශ්නයට පිළිතුරු දෙන්න."
    )
    current_parts.append(types.Part.from_text(text=prompt_text))
    contents.append(types.Content(role="user", parts=current_parts))

    targeted_hits = deep_keyword_search(user_text, df_combined_tables, all_text_sources)
    sys_prompt = build_system_instruction(targeted_hits)

    try:
        with st.spinner("✨ සිතමින් පිළිතුර සකස් කරයි..."):
            resp = client.models.generate_content(
                model=MODEL_NAME,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=sys_prompt,
                    temperature=0.15,
                ),
            )
            reply = (resp.text or "").strip() or "පිළිතුරක් සකස් කළ නොහැකි විය."
    except Exception as e:
        st.error(f"දෝෂයක් ඇති විය: {e}")
        return

    mp3_bytes = text_to_sinhala_audio_cached(reply, voice_id, voice_rate, voice_pitch) if auto_speak else b""
    st.session_state.messages.append(
        {
            "q": user_text.strip() if user_text and user_text.strip() else "🎙️ [කටහඬ ප්‍රශ්නය]",
            "a": reply,
            "mp3": mp3_bytes,
        }
    )


# ==========================================
# Main Gemini-Style Smart Interface
# ==========================================
st.markdown(
    """
<div class="gemini-hero">
    <div class="gemini-badge">✨ Piriven AI Workspace</div>
    <h1 class="gemini-title">ආයුබෝවන්, පිරිවෙන් කාර්යාල සහායකයා</h1>
    <div class="gemini-subtitle">Google Sheets, ලිපි ලේඛන, වෙබ් අඩවි සහ කටහඬ හරහා ක්ෂණිකව තොරතුරු විමසන්න</div>
</div>
""",
    unsafe_allow_html=True,
)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Google Sheets", f"{len(reg_active['sheets'])} ක්")
m2.metric("මුළු වගු පේළි", f"{kb['total_rows']}")
m3.metric("Websites", f"{len(reg_active['websites'])} පිටු")
m4.metric("PDF / Excel", f"{len(reg_active['pdfs']) + len(reg_active['tables'])} ගොනු")

st.write("")

# Quick Gemini-style Suggestion Chips when chat is empty
if not st.session_state.messages:
    st.caption("✨ ඉක්මන් විමසුම් (එක් වරක් ඔබන්න):")
    c_s1, c_s2, c_s3 = st.columns(3)
    with c_s1:
        if st.button("📊 ගබඩා කළ Sheets සාරාංශය", use_container_width=True):
            handle_turn("ගබඩා කර ඇති සියලුම Google Sheets සහ වගු වල සාරාංශයක් පෙන්වන්න.")
            st.rerun()
    with c_s2:
        if st.button("📝 කාර්යාල සටහන් සහ නිවේදන", use_container_width=True):
            handle_turn("දැනට ඇතුළත් කර ඇති කාර්යාල සටහන් සහ නිවේදන මොනවාද?")
            st.rerun()
    with c_s3:
        if st.button("🌐 ස්කෑන් කළ වෙබ් තොරතුරු", use_container_width=True):
            handle_turn("ස්කෑන් කර ගබඩා කර ඇති වෙබ් අඩවි වල ඇති ප්‍රධාන තොරතුරු මොනවාද?")
            st.rerun()

# Compact Tools Bar (Share Link + Data Inspector)
current_token = pack_data_token(reg_active, notes_box)
share_url = f"https://piriven-ai-fnsmdqugwo26ygxcpavmng.streamlit.app/?d={current_token}"

with st.expander("🔗 වෙනත් Browser වලට දත්ත ගෙන යාම & දත්ත පරීක්ෂාව"):
    t_share, t_inspect = st.tabs(["📲 Browser Share Link / Code", "🔍 Data Inspector"])
    with t_share:
        st.caption("වෙනත් browser එකකින් හෝ phone එකෙන් දත්ත බැලීමට පහත link එක copy කර විවෘත කරන්න:")
        st.code(share_url, language="text")
        paste_code = st.text_input("හෝ Sync Code මෙහි paste කරන්න:", value="", key="paste_sync_code")
        if st.button("📥 Sync Code Load කරන්න", key="btn_load_sync_code"):
            unpacked_in = unpack_data_token(paste_code)
            if unpacked_in:
                apply_unpacked_data_to_storage(unpacked_in)
                st.cache_data.clear()
                st.success("දත්ත Load විය!")
                st.rerun()
            else:
                st.warning("වලංගු Sync Code එකක් දෙන්න.")

    with t_inspect:
        if kb["sheet_statuses"]:
            for st_title, _, st_msg in kb["sheet_statuses"]:
                st.write(f"- 🔗 **{st_title}**: {st_msg}")
        if reg_active["websites"]:
            for w in reg_active["websites"]:
                st.write(f"- 🌐 **{w['title']}** ({w.get('chars', 0)} අකුරු)")
        if kb["pdf_statuses"]:
            for p_name, p_st in kb["pdf_statuses"]:
                st.write(f"- 📄 **{p_name}**: {p_st}")
        if not df_combined_tables.empty:
            st.dataframe(df_combined_tables.head(25), use_container_width=True)

# Conversation Thread
for idx, item in enumerate(st.session_state.messages):
    with st.chat_message("user", avatar="👤"):
        st.write(item["q"])
    with st.chat_message("assistant", avatar="✨"):
        st.write(item["a"])
        if item.get("mp3"):
            st.audio(item["mp3"], format="audio/mp3", autoplay=(idx == len(st.session_state.messages) - 1))

if st.session_state.messages:
    col_clr, col_dl, _ = st.columns([1.3, 1.5, 2.2])
    with col_clr:
        if st.button("🗑️ නව සංවාදයක්"):
            st.session_state.messages = []
            st.rerun()
    with col_dl:
        chat_export_txt = "\n\n" + ("=" * 40 + "\n\n").join(
            [f"ප්‍රශ්නය: {m['q']}\n\nපිළිතුර:\n{m['a']}" for m in st.session_state.messages]
        )
        st.download_button(
            "📥 සංවාදය සුරකින්න",
            data=chat_export_txt.encode("utf-8"),
            file_name="piriven_ai_chat.txt",
            mime="text/plain",
        )

chat_submission = st.chat_input(
    "✨ පිරිවෙන් AI වෙතින් ඕනෑම දෙයක් අසන්න (හෝ Mic ඔබා කතා කරන්න)...",
    accept_audio=True,
    key="office_chat_input",
)

if chat_submission:
    sub_text = ""
    sub_audio = None
    sub_mime = "audio/wav"
    if isinstance(chat_submission, str):
        sub_text = chat_submission
    else:
        sub_text = getattr(chat_submission, "text", "") or ""
        audio_obj = getattr(chat_submission, "audio", None)
        if audio_obj is not None:
            sub_audio = audio_obj.getvalue()
            sub_mime = getattr(audio_obj, "type", None) or "audio/wav"
    handle_turn(user_text=sub_text, audio_bytes=sub_audio, audio_mime=sub_mime)
    st.rerun()

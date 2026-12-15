import io
import os
import re
import json
import uuid
import zlib
import base64
import hashlib
import asyncio
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
import pandas as pd
import edge_tts
import streamlit as st
from bs4 import BeautifulSoup
from pypdf import PdfReader
from google import genai
from google.genai import types
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

MODEL_NAME = "gemini-3.5-flash-lite"

STORAGE_DIR = "stored_data"
PDF_DIR = os.path.join(STORAGE_DIR, "pdfs")
TABLE_DIR = os.path.join(STORAGE_DIR, "tables")
WEB_DIR = os.path.join(STORAGE_DIR, "websites")
IMG_DIR = os.path.join(STORAGE_DIR, "images")
VID_DIR = os.path.join(STORAGE_DIR, "videos")
OCR_CACHE_DIR = os.path.join(STORAGE_DIR, "ocr_cache")
REGISTRY_FILE = os.path.join(STORAGE_DIR, "registry.json")
NOTES_FILE = os.path.join(STORAGE_DIR, "notes.txt")

for d in [PDF_DIR, TABLE_DIR, WEB_DIR, IMG_DIR, VID_DIR, OCR_CACHE_DIR]:
    os.makedirs(d, exist_ok=True)

st.set_page_config(
    page_title="පිරිවෙන් AI — විශ්ලේෂණ හා ශිෂ්‍ය සාධන පද්ධතිය",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==========================================
# Clean Layout CSS (Chat Input Always Visible)
# ==========================================
st.markdown(
"""
<style>
html, body, [class*="css"] {
    font-family: 'Noto Sans Sinhala', system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}

.block-container {
    max-width: 1180px !important;
    padding-top: 1.2rem !important;
    padding-bottom: 6.5rem !important;
}

#MainMenu, footer, div[data-testid="stToolbar"], div[data-testid="stDecoration"], div[data-testid="stStatusWidget"] {
    display: none !important;
    visibility: hidden !important;
}

header[data-testid="stHeader"] {
    background: transparent !important;
    visibility: visible !important;
    display: flex !important;
}

[data-testid="collapsedControl"],
button[kind="header"] {
    visibility: visible !important;
    display: flex !important;
    opacity: 1 !important;
    z-index: 999999 !important;
}

div[data-testid="stChatInput"] {
    visibility: visible !important;
    opacity: 1 !important;
    z-index: 99999 !important;
}

.app-header-box {
    padding: 1rem 1.25rem;
    border-radius: 16px;
    background: linear-gradient(120deg, rgba(37, 99, 235, 0.12), rgba(124, 58, 237, 0.12));
    border: 1px solid rgba(120, 130, 150, 0.22);
    margin-bottom: 1rem;
}

.app-title-main {
    font-size: 1.55rem;
    font-weight: 700;
    margin: 0;
}

.app-subtitle-main {
    font-size: 0.92rem;
    opacity: 0.8;
    margin-top: 0.25rem;
}

div[data-testid="stMetric"] {
    border: 1px solid rgba(120, 130, 150, 0.2);
    border-radius: 12px;
    padding: 0.65rem 0.85rem;
}

div[data-testid="stChatMessage"] {
    border-radius: 14px !important;
    padding: 0.8rem 1rem !important;
    margin-bottom: 0.65rem !important;
    border: 1px solid rgba(120, 130, 150, 0.18);
}
</style>
""",
    unsafe_allow_html=True,
)

for k in ["k_docs", "k_prog", "k_tbl", "k_img", "k_vid"]:
    if k not in st.session_state:
        st.session_state[k] = 0
if "runtime_api_key" not in st.session_state:
    st.session_state["runtime_api_key"] = ""
if "messages" not in st.session_state:
    st.session_state.messages = []
if "pending_report" not in st.session_state:
    st.session_state.pending_report = None


def _get_secret(key: str, default: str = "") -> str:
    try:
        val = st.secrets.get(key, default)
        return str(val).strip() if val is not None else default
    except Exception:
        return default


@st.cache_resource(show_spinner=False)
def get_gemini_client(key: str):
    return genai.Client(api_key=key)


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
# Sinhala PDF Report Builder
# ==========================================
@st.cache_resource(show_spinner=False)
def _ensure_sinhala_font() -> str:
    font_path = os.path.join(STORAGE_DIR, "NotoSansSinhala-Regular.ttf")
    if not os.path.exists(font_path):
        url = "https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSansSinhala/NotoSansSinhala-Regular.ttf"
        try:
            r = requests.get(url, timeout=8)
            if r.status_code == 200 and len(r.content) > 10000:
                with open(font_path, "wb") as f:
                    f.write(r.content)
        except Exception:
            pass
    if os.path.exists(font_path):
        try:
            if "NotoSinhala" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("NotoSinhala", font_path))
            return "NotoSinhala"
        except Exception:
            pass
    return "Helvetica"


def generate_report_pdf_bytes(title: str, body_markdown: str) -> bytes:
    font_name = _ensure_sinhala_font()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("SinhalaTitle", parent=styles["Heading1"], fontName=font_name, fontSize=14, leading=20, spaceAfter=10)
    heading_style = ParagraphStyle("SinhalaSub", parent=styles["Heading2"], fontName=font_name, fontSize=11.5, leading=16, spaceBefore=7, spaceAfter=5)
    body_style = ParagraphStyle("SinhalaBody", parent=styles["BodyText"], fontName=font_name, fontSize=10, leading=15, spaceAfter=4)

    def _esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    story = [Paragraph(_esc(title), title_style), Spacer(1, 6)]
    for raw_line in (body_markdown or "").splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 4))
            continue
        clean_md = re.sub(r"\*\*(.*?)\*\*", r"\1", line).replace("`", "")
        if clean_md.startswith("#"):
            story.append(Paragraph(_esc(clean_md.lstrip("#").strip()), heading_style))
        else:
            story.append(Paragraph(_esc(clean_md), body_style))

    doc.build(story)
    return buf.getvalue()


# ==========================================
# Website Scanner
# ==========================================
def scan_website_url(url: str) -> tuple[bool, str, str]:
    clean_url = (url or "").strip()
    if not clean_url:
        return False, "", "URL හිස්ය."
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125.0.0.0 Safari/537.36"}
    try:
        resp = requests.get(clean_url, headers=headers, timeout=8)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or resp.encoding or "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()

        page_title = soup.title.string.strip() if soup.title and soup.title.string else clean_url
        main_container = soup.body or soup
        dedup_lines = []
        for line in main_container.get_text("\n", strip=True).splitlines():
            cleaned_line = " ".join(line.split())
            if cleaned_line and len(cleaned_line) > 1 and (not dedup_lines or dedup_lines[-1] != cleaned_line):
                dedup_lines.append(cleaned_line)

        full_content = f"Title: {page_title}\nURL: {clean_url}\n\n" + "\n".join(dedup_lines)
        return True, page_title, full_content[:60000]
    except Exception as e:
        return False, clean_url, f"ස්කෑන් දෝෂය: {e}"


# ==========================================
# Portable Data Pack (Safe Single-Run)
# ==========================================
def unpack_data_token(token: str) -> dict | None:
    if not token or not isinstance(token, str):
        return None
    try:
        padded = token.strip() + "=" * ((4 - len(token.strip()) % 4) % 4)
        parsed = json.loads(zlib.decompress(base64.urlsafe_b64decode(padded.encode("ascii"))).decode("utf-8"))
        if not isinstance(parsed, dict):
            return None
        return {"sheets": parsed.get("s", []), "websites": parsed.get("w", []), "notes": parsed.get("n", "")}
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
                    "images": data.get("images", []),
                    "videos": data.get("videos", []),
                }
        except Exception:
            pass
    return {"pdfs": [], "tables": [], "sheets": [], "websites": [], "images": [], "videos": []}


def save_registry_raw(reg: dict) -> None:
    with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)


def apply_unpacked_data_to_storage(unpacked: dict) -> None:
    reg = load_registry_raw()
    existing_sheet_ids = {extract_sheet_id(s.get("url", "")) for s in reg["sheets"]}
    for s in unpacked.get("sheets", []):
        u = (s.get("url") or "").strip()
        if u and "docs.google.com/spreadsheets" in u:
            sid = extract_sheet_id(u)
            if sid not in existing_sheet_ids:
                reg["sheets"].append({"id": f"sht_{uuid.uuid4().hex[:8]}", "title": (s.get("title") or "Google Sheet").strip(), "url": u})
                existing_sheet_ids.add(sid)

    existing_web_urls = {(w.get("url") or "").strip() for w in reg["websites"]}
    for w in unpacked.get("websites", []):
        u = (w.get("url") or "").strip()
        if u:
            if not u.startswith(("http://", "https://")):
                u = "https://" + u
            if u not in existing_web_urls:
                reg["websites"].append({"id": f"web_{uuid.uuid4().hex[:8]}", "title": (w.get("title") or u).strip(), "url": u, "chars": 0, "content": ""})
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
    try:
        qp_token = st.query_params.get("d", "")
        if qp_token:
            unpacked_qp = unpack_data_token(str(qp_token))
            if unpacked_qp:
                apply_unpacked_data_to_storage(unpacked_qp)
    except Exception:
        pass


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(name))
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
    disk_path = os.path.join(PDF_DIR, f"{item_id}_{safe_filename(uploaded_file.name)}")
    with open(disk_path, "wb") as f:
        f.write(raw)
    entry = {"id": item_id, "orig_name": uploaded_file.name, "category": category, "path": disk_path}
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


def save_uploaded_image(uploaded_file) -> dict:
    reg = load_registry_raw()
    raw = uploaded_file.getvalue()
    ext = os.path.splitext(uploaded_file.name)[1].lower() or ".png"
    mime = uploaded_file.type or ("image/jpeg" if ext in [".jpg", ".jpeg"] else "image/png")
    existing = next((x for x in reg["images"] if x["orig_name"] == uploaded_file.name), None)
    if existing:
        with open(existing["path"], "wb") as f:
            f.write(raw)
        existing["mime"] = mime
        save_registry_raw(reg)
        return existing

    item_id = f"img_{uuid.uuid4().hex[:8]}"
    disk_path = os.path.join(IMG_DIR, f"{item_id}{ext}")
    with open(disk_path, "wb") as f:
        f.write(raw)
    entry = {"id": item_id, "orig_name": uploaded_file.name, "mime": mime, "path": disk_path}
    reg["images"].append(entry)
    save_registry_raw(reg)
    return entry


def delete_image_item(item_id: str) -> None:
    reg = load_registry_raw()
    kept = []
    for item in reg["images"]:
        if item["id"] == item_id:
            if os.path.exists(item["path"]):
                try:
                    os.remove(item["path"])
                except Exception:
                    pass
        else:
            kept.append(item)
    reg["images"] = kept
    save_registry_raw(reg)


def save_uploaded_video(uploaded_file) -> dict:
    reg = load_registry_raw()
    raw = uploaded_file.getvalue()
    ext = os.path.splitext(uploaded_file.name)[1].lower() or ".mp4"
    mime = uploaded_file.type or "video/mp4"
    existing = next((x for x in reg["videos"] if x.get("orig_name") == uploaded_file.name and x.get("type") == "file"), None)
    if existing:
        with open(existing["path"], "wb") as f:
            f.write(raw)
        existing["mime"] = mime
        save_registry_raw(reg)
        return existing

    item_id = f"vid_{uuid.uuid4().hex[:8]}"
    disk_path = os.path.join(VID_DIR, f"{item_id}{ext}")
    with open(disk_path, "wb") as f:
        f.write(raw)
    entry = {"id": item_id, "type": "file", "orig_name": uploaded_file.name, "mime": mime, "path": disk_path, "url": ""}
    reg["videos"].append(entry)
    save_registry_raw(reg)
    return entry


def add_video_link(title: str, url: str) -> bool:
    clean_url = (url or "").strip()
    if not clean_url:
        return False
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url
    reg = load_registry_raw()
    reg["videos"].append({"id": f"vid_{uuid.uuid4().hex[:8]}", "type": "link", "orig_name": title.strip() or clean_url, "mime": "video/url", "path": "", "url": clean_url})
    save_registry_raw(reg)
    return True


def delete_video_item(item_id: str) -> None:
    reg = load_registry_raw()
    kept = []
    for item in reg["videos"]:
        if item["id"] == item_id:
            if item.get("path") and os.path.exists(item["path"]):
                try:
                    os.remove(item["path"])
                except Exception:
                    pass
        else:
            kept.append(item)
    reg["videos"] = kept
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
    disk_path = os.path.join(TABLE_DIR, f"{item_id}{ext if ext in ['.csv', '.xlsx', '.xls'] else '.csv'}")
    with open(disk_path, "wb") as f:
        f.write(raw)
    entry = {"id": item_id, "orig_name": uploaded_file.name, "ext": ext, "path": disk_path}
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
            save_registry_raw(reg)
            return True

    reg["sheets"].append({"id": f"sht_{uuid.uuid4().hex[:8]}", "title": title.strip() or f"Google Sheet #{len(reg['sheets']) + 1}", "url": clean_url})
    save_registry_raw(reg)
    return True


def delete_gsheet_item(item_id: str) -> None:
    reg = load_registry_raw()
    reg["sheets"] = [s for s in reg["sheets"] if s["id"] != item_id]
    save_registry_raw(reg)


def save_scanned_website(title: str, url: str) -> tuple[bool, str]:
    ok, fetched_title, content = scan_website_url(url)
    if not ok:
        return False, content
    clean_url = url.strip() if url.strip().startswith(("http://", "https://")) else "https://" + url.strip()
    reg = load_registry_raw()
    existing = next((w for w in reg["websites"] if w["url"] == clean_url), None)
    if existing:
        existing["title"] = title.strip() or fetched_title
        existing["chars"] = len(content)
        existing["content"] = content
        save_registry_raw(reg)
        return True, f"යාවත්කාලීන කරන ලදී ({len(content)} අකුරු)."

    reg["websites"].append({"id": f"web_{uuid.uuid4().hex[:8]}", "title": title.strip() or fetched_title, "url": clean_url, "chars": len(content), "content": content})
    save_registry_raw(reg)
    return True, f"ස්කෑන් කර ගබඩා කරන ලදී ({len(content)} අකුරු)."


def rescan_all_websites() -> tuple[int, int]:
    reg = load_registry_raw()
    ok_cnt, fail_cnt = 0, 0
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
    save_registry_raw(reg)


# ==========================================
# Deep PDF, Image & Video Readers (Disk Cached)
# ==========================================
def describe_image_disk_cached(img_bytes: bytes, mime_type: str, api_key: str) -> str:
    if not img_bytes or not api_key:
        return ""
    digest = hashlib.sha256(img_bytes).hexdigest()
    cache_path = os.path.join(OCR_CACHE_DIR, f"img_{digest}.txt")
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return f.read()

    client = get_gemini_client(api_key)
    prompt = (
        "මෙම ඡායාරූපයේ ඇති සියලුම සිංහල, පාලි, ඉංග්‍රීසි අකුරු, නම්, දිනයන්, අංක, වගු සහ සියලුම විස්තර "
        "කිසිවක් අඩු නොකර සවිස්තරාත්මකව සිංහලෙන් ලියන්න."
    )
    resp = client.models.generate_content(
        model=MODEL_NAME,
        contents=[types.Part.from_bytes(data=img_bytes, mime_type=mime_type or "image/png"), prompt],
        config=types.GenerateContentConfig(temperature=0.1),
    )
    extracted = (resp.text or "").strip()
    if extracted:
        with open(cache_path, "w", encoding="utf-8") as f:
            f.write(extracted)
    return extracted


def describe_video_disk_cached(video_bytes: bytes, mime_type: str, api_key: str) -> str:
    if not video_bytes or not api_key:
        return ""
    digest = hashlib.sha256(video_bytes).hexdigest()
    cache_path = os.path.join(OCR_CACHE_DIR, f"vid_{digest}.txt")
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return f.read()

    if len(video_bytes) > 20 * 1024 * 1024:
        return "වීඩියෝ ගොනුව විශාලයි (වාදනය සඳහා ගබඩා කර ඇත)."

    client = get_gemini_client(api_key)
    prompt = "මෙම වීඩියෝවේ සියලුම දර්ශන, කතාබහ, තිරයේ අකුරු, දිනයන්, නම් සහ වැදගත් කරුණු සවිස්තරාත්මකව සිංහලෙන් ලියන්න."
    resp = client.models.generate_content(
        model=MODEL_NAME,
        contents=[types.Part.from_bytes(data=video_bytes, mime_type=mime_type or "video/mp4"), prompt],
        config=types.GenerateContentConfig(temperature=0.1),
    )
    extracted = (resp.text or "").strip()
    if extracted:
        with open(cache_path, "w", encoding="utf-8") as f:
            f.write(extracted)
    return extracted


def ocr_pdf_with_gemini(file_bytes: bytes, api_key: str) -> str:
    if not file_bytes or not api_key:
        return ""
    digest = hashlib.sha256(file_bytes).hexdigest()
    cache_path = os.path.join(OCR_CACHE_DIR, f"v2_{digest}.txt")
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return f.read()

    client = get_gemini_client(api_key)
    prompt = (
        "මෙම PDF ලේඛනයේ සෑම පිටුවකම ඇති සියලුම සිංහල, පාලි, ඉංග්‍රීසි පෙළ, නම්, දිනයන්, අංක, ලකුණු "
        "සහ වගු තොරතුරු කිසිවක් මඟ නොහැර පිටු අංක සහිතව සවිස්තරාත්මකව සිංහලෙන් ලියන්න."
    )
    resp = client.models.generate_content(
        model=MODEL_NAME,
        contents=[types.Part.from_bytes(data=file_bytes, mime_type="application/pdf"), prompt],
        config=types.GenerateContentConfig(temperature=0.05),
    )
    extracted = (resp.text or "").strip()
    if extracted:
        with open(cache_path, "w", encoding="utf-8") as f:
            f.write(extracted)
    return extracted


def _looks_garbled_legacy_font(text: str) -> bool:
    if not text:
        return True
    sinhala_chars = len(re.findall(r"[\u0D80-\u0DFF]", text))
    strange_symbols = len(re.findall(r"[¤¥¦§¨©ª«¬®¯°±²³´µ¶·¸¹º»¼½¾¿À-ÖØ-öø-ÿ]", text))
    return strange_symbols > 15 and sinhala_chars < 10


def read_pdf_bytes_fast(file_bytes: bytes, api_key: str = "") -> tuple[str, str]:
    if not file_bytes:
        return "", "හිස් ගොනුවකි"

    chunks = []
    empty_or_scanned_pages = 0
    total_pages = 0
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        total_pages = len(reader.pages)
        for idx, page in enumerate(reader.pages, start=1):
            txt = " ".join((page.extract_text() or "").split())
            if len(txt) < 35 or _looks_garbled_legacy_font(txt):
                empty_or_scanned_pages += 1
            if txt:
                chunks.append(f"[පිටුව {idx}] {txt}")
    except Exception:
        chunks = []
        empty_or_scanned_pages = 1

    pypdf_text = "\n\n".join(chunks)
    needs_vision_ocr = (
        len(pypdf_text.strip()) < 150
        or empty_or_scanned_pages > 0
        or _looks_garbled_legacy_font(pypdf_text)
    )

    if needs_vision_ocr and api_key:
        try:
            ocr_text = ocr_pdf_with_gemini(file_bytes, api_key)
            if ocr_text:
                return f"[Gemini Vision OCR]\n{ocr_text}", f"Vision OCR ({total_pages} පිටු)"
        except Exception as e:
            if pypdf_text:
                return pypdf_text, f"Text PDF ({len(pypdf_text)} අකුරු)"
            return "", f"OCR දෝෂය: {e}"

    if pypdf_text:
        return pypdf_text, f"Text PDF ({total_pages} පිටු)"

    return "", "කියවිය නොහැක"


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
    df = fix_shifted_header(df.dropna(how="all").copy())
    if df.empty:
        return pd.DataFrame()
    df = _make_unique_columns(df)
    if "Name" in df.columns:
        df["Name"] = df["Name"].astype(str).str.strip()
        df = df[df["Name"].notna() & (df["Name"] != "") & (df["Name"] != "nan")].copy()
    df = df.reset_index(drop=True)
    df["Source"] = source_label
    return df


@st.cache_data(ttl=1800, show_spinner=False)
def read_table_file_cached(file_path: str, orig_name: str, mtime: float) -> list[pd.DataFrame]:
    _ = mtime
    if not os.path.exists(file_path):
        return []
    ext = os.path.splitext(file_path)[1].lower()
    frames = []
    try:
        if ext in [".xlsx", ".xls"]:
            excel_dict = pd.read_excel(file_path, sheet_name=None)
            for sheet_name, sdf in excel_dict.items():
                norm = normalize_table_df(sdf, f"{orig_name} [{sheet_name}]")
                if not norm.empty:
                    frames.append(norm)
        else:
            df = pd.read_csv(file_path, on_bad_lines="skip")
            norm = normalize_table_df(df, orig_name)
            if not norm.empty:
                frames.append(norm)
    except Exception:
        return []
    return frames


@st.cache_data(ttl=1800, show_spinner=False)
def _discover_gsheet_tabs_cached(sheet_id: str) -> list[tuple[str, str]]:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125.0.0.0 Safari/537.36"}
    found: list[tuple[str, str]] = []
    seen_gids: set[str] = set()
    for page_url in [
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit",
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/pubhtml",
    ]:
        try:
            resp = requests.get(page_url, headers=headers, timeout=6)
            if resp.status_code == 200 and resp.text:
                for m in re.finditer(r'"sheetId"\s*:\s*(\d+)\s*,\s*"title"\s*:\s*"([^"]+)"', resp.text):
                    gid_val, title_val = m.group(1), m.group(2)
                    if gid_val not in seen_gids:
                        seen_gids.add(gid_val)
                        found.append((title_val, gid_val))
                if found:
                    break
        except Exception:
            continue
    return found


def _fetch_single_gsheet_tab(sheet_id: str, tab_title: str, gid: str) -> pd.DataFrame:
    for url in [
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}",
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&gid={gid}",
    ]:
        try:
            df = pd.read_csv(url, on_bad_lines="skip")
            if df is not None and not df.empty:
                return df
        except Exception:
            continue
    return pd.DataFrame()


@st.cache_data(ttl=1800, show_spinner=False)
def load_gsheet_df(url: str, title: str) -> tuple[pd.DataFrame, str]:
    if not url or "docs.google.com/spreadsheets" not in url:
        return pd.DataFrame(), "වලංගු නොවන URL"
    m_id = re.search(r"/d/([a-zA-Z0-9-_]+)", url)
    if not m_id:
        return pd.DataFrame(), "Sheet ID නැත"

    sheet_id = m_id.group(1)
    m_gid = re.search(r"gid=(\d+)", url)
    explicit_gid = m_gid.group(1) if m_gid else None

    if explicit_gid is not None:
        tab_targets = [(f"Tab ({explicit_gid})", explicit_gid)]
    else:
        discovered = _discover_gsheet_tabs_cached(sheet_id)
        tab_targets = discovered[:12] if discovered else [("Sheet1", "0")]

    loaded_frames: list[pd.DataFrame] = []
    with ThreadPoolExecutor(max_workers=min(4, max(1, len(tab_targets)))) as pool:
        f_map = {pool.submit(_fetch_single_gsheet_tab, sheet_id, t_name, gid_v): t_name for t_name, gid_v in tab_targets}
        for fut in as_completed(f_map):
            t_name = f_map[fut]
            try:
                raw_df = fut.result()
            except Exception:
                raw_df = pd.DataFrame()
            if raw_df is not None and not raw_df.empty:
                norm = normalize_table_df(raw_df, f"{title} [{t_name}]")
                if not norm.empty:
                    loaded_frames.append(norm)

    if loaded_frames:
        combined = pd.concat(loaded_frames, ignore_index=True)
        return combined, f"OK ({len(loaded_frames)} tabs, {len(combined)} පේළි)"
    return pd.DataFrame(), "කියවිය නොහැක"


# ==========================================
# Student Performance & Analytics Helpers
# ==========================================
def detect_numeric_columns(df: pd.DataFrame) -> list[str]:
    if df is None or df.empty:
        return []
    num_cols = []
    for col in df.columns:
        if col in ["Source", "_search_blob"]:
            continue
        series_num = pd.to_numeric(df[col], errors="coerce")
        valid_ratio = series_num.notna().sum() / max(len(df), 1)
        if valid_ratio >= 0.4 and series_num.notna().sum() >= 1:
            num_cols.append(col)
    return num_cols


def detect_label_column(df: pd.DataFrame, numeric_cols: list[str]) -> str | None:
    if df is None or df.empty:
        return None
    preferred = ["name", "student", "student_name", "ශිෂ්‍ය", "නම", "ශිෂ්‍යයා", "index", "id", "roll"]
    for col in df.columns:
        if col in numeric_cols or col in ["Source", "_search_blob"]:
            continue
        if any(p in str(col).lower() for p in preferred):
            return col
    for col in df.columns:
        if col not in numeric_cols and col not in ["Source", "_search_blob"]:
            return col
    return df.columns[0] if len(df.columns) > 0 else None


def build_numeric_stats_summary(df: pd.DataFrame) -> str:
    num_cols = detect_numeric_columns(df)
    if not num_cols or df.empty:
        return ""
    lines = ["=== සංඛ්‍යාත්මක / ශිෂ්‍ය සාධන සංඛ්‍යාලේඛන ==="]
    for col in num_cols[:10]:
        s = pd.to_numeric(df[col], errors="coerce").dropna()
        if s.empty:
            continue
        lines.append(
            f"- {col}: ගණන={len(s)}, එකතුව={s.sum():.2f}, සාමාන්‍යය={s.mean():.2f}, "
            f"උපරිමය={s.max():.2f}, අවමය={s.min():.2f}"
        )
    return "\n".join(lines)


def _extract_tokens(text: str) -> list[str]:
    raw_tokens = re.findall(r"[\u0D80-\u0DFFa-zA-Z0-9]+", (text or "").lower())
    stop_words = {
        "මොනවද", "කවුද", "කීයද", "කොහෙද", "කවදාද", "ගැන", "කියන්න", "දෙන්න",
        "විස්තර", "ඇති", "තියෙන", "සහ", "හෝ", "පෙන්වන්න", "බලන්න", "මේ", "ඒ",
        "pdf", "photo", "image", "video", "වීඩියෝ", "ඡායාරූප", "පින්තූර", "වාර්තාව",
    }
    return [t for t in dict.fromkeys(raw_tokens) if len(t) >= 2 and t not in stop_words]


def deep_keyword_search(query: str, df_all: pd.DataFrame, text_sources: list[tuple[str, str]]) -> str:
    tokens = _extract_tokens(query)
    hits = []

    stats_txt = build_numeric_stats_summary(df_all)
    if stats_txt:
        hits.append(stats_txt)

    if not df_all.empty:
        safe_df = df_all.reset_index(drop=True)
        drop_cols = [c for c in ["_score", "_search_blob"] if c in safe_df.columns]
        if tokens:
            row_lower = (
                safe_df["_search_blob"].astype(str)
                if "_search_blob" in safe_df.columns
                else safe_df.fillna("").astype(str).agg(" | ".join, axis=1).str.lower()
            )
            scores = pd.Series(0, index=safe_df.index, dtype="int64")
            for tok in tokens:
                scores += row_lower.str.contains(re.escape(tok), regex=True, na=False).astype("int64")
            matched_mask = scores > 0
            if matched_mask.any():
                matched_df = safe_df.loc[matched_mask].drop(columns=drop_cols).copy()
                matched_df["_score"] = scores.loc[matched_mask]
                matched_df = matched_df.sort_values(by="_score", ascending=False).drop(columns=["_score"]).head(150)
                hits.append("=== වගු ගැළපීම් (සවිස්තර) ===\n" + matched_df.to_csv(index=False))
        else:
            hits.append("=== වගු දත්ත (පේළි 150) ===\n" + safe_df.drop(columns=drop_cols).head(150).to_csv(index=False))

    text_snippets = []
    for src_name, full_txt in text_sources:
        if not full_txt:
            continue
        lines = [ln.strip() for ln in full_txt.splitlines() if ln.strip()]
        if tokens:
            for idx, ln in enumerate(lines):
                if any(tok in ln.lower() for tok in tokens):
                    snippet = " ".join(lines[max(0, idx - 2) : min(len(lines), idx + 5)])
                    text_snippets.append(f"[{src_name}] {snippet[:900]}")
                    if len(text_snippets) >= 80:
                        break
        else:
            text_snippets.append(f"[{src_name}] " + " ".join(lines[:25])[:1200])
        if len(text_snippets) >= 80:
            break

    if text_snippets:
        hits.append("=== PDF / ඡායාරූප / වීඩියෝ / වෙබ් සවිස්තර ගැළපීම් ===\n" + "\n".join(list(dict.fromkeys(text_snippets))))

    return "\n\n".join(hits)


def find_matching_attachments(query: str, reply: str, reg: dict, img_descriptions: dict, pdf_texts: dict, vid_descriptions: dict) -> dict:
    q_tokens = _extract_tokens(query)
    r_tokens = _extract_tokens(reply)
    tokens = list(dict.fromkeys(q_tokens + r_tokens))
    if not tokens:
        return {"images": [], "pdfs": [], "videos": []}

    matched_imgs = []
    for im in reg.get("images", []):
        if not os.path.isfile(im.get("path", "")):
            continue
        haystack = (im.get("orig_name", "") + " " + img_descriptions.get(im.get("id", ""), "")).lower()
        score = sum(1 for tok in tokens if tok in haystack)
        name_hit = any(tok in im.get("orig_name", "").lower() for tok in q_tokens)
        if name_hit or score >= 2 or (len(q_tokens) == 1 and q_tokens[0] in haystack):
            matched_imgs.append((score, im))
    matched_imgs.sort(key=lambda x: x[0], reverse=True)

    matched_pdfs = []
    for pf in reg.get("pdfs", []):
        if not os.path.isfile(pf.get("path", "")):
            continue
        haystack = (pf.get("orig_name", "") + " " + pdf_texts.get(pf.get("id", ""), "")).lower()
        score = sum(1 for tok in tokens if tok in haystack)
        if score >= 1:
            matched_pdfs.append((score, pf))
    matched_pdfs.sort(key=lambda x: x[0], reverse=True)

    matched_vids = []
    wants_video = any(w in (query or "").lower() for w in ["video", "වීඩියෝ", "විඩියෝ", "clip", "youtube"])
    for vd in reg.get("videos", []):
        if vd.get("type") == "file" and not os.path.isfile(vd.get("path", "")):
            continue
        haystack = (vd.get("orig_name", "") + " " + vid_descriptions.get(vd.get("id", ""), "")).lower()
        score = sum(1 for tok in tokens if tok in haystack)
        if score >= 1 or (wants_video and len(reg.get("videos", [])) <= 3):
            matched_vids.append((score, vd))
    matched_vids.sort(key=lambda x: x[0], reverse=True)

    return {
        "images": [x[1] for x in matched_imgs[:3]],
        "pdfs": [x[1] for x in matched_pdfs[:3]],
        "videos": [x[1] for x in matched_vids[:2]],
    }


def is_affirmative_pdf_reply(user_text: str) -> bool:
    t = re.sub(r"[.!?,\s]+", " ", (user_text or "").strip().lower()).strip()
    affirmatives = {
        "ඔව්", "ඔව් දෙන්න", "ඔව් හදන්න", "ඔව් pdf කරන්න", "හා", "හොඳයි",
        "හදන්න", "හදලා දෙන්න", "pdf කරන්න", "pdf කරලා දෙන්න", "pdf දෙන්න",
        "yes", "ok", "okay", "sure", "make pdf", "yes please",
    }
    return t in affirmatives or (len(t) <= 25 and any(k in t for k in ["ඔව්", "හදලා දෙන්න", "pdf කර", "yes"]))


def clean_for_speech(text: str) -> str:
    cleaned = re.sub(r"[*#`~_>]", "", text)
    cleaned = re.sub(r"\n+", ". ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()[:2200]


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


@st.cache_data(ttl=1800, show_spinner=False)
def text_to_sinhala_audio_cached(text: str, voice: str, rate: str, pitch: str) -> bytes:
    try:
        return asyncio.run(asyncio.wait_for(_synth_mp3_bytes(text, voice, rate, pitch), timeout=12))
    except Exception:
        return b""


def render_data_controls(location_prefix: str) -> str:
    secret_key = _get_secret("GEMINI_API_KEY", "")
    active_key = secret_key or st.session_state.get("runtime_api_key", "")

    if active_key:
        st.success("AI සක්‍රියයි")
    else:
        entered_key = st.text_input(
            "Gemini API Key:",
            value=st.session_state.get("runtime_api_key", ""),
            type="password",
            placeholder="AIza...",
            key=f"api_key_{location_prefix}",
        ).strip()
        if entered_key != st.session_state.get("runtime_api_key", ""):
            st.session_state["runtime_api_key"] = entered_key
            active_key = entered_key

    if st.button("🔄 දත්ත නැවුම් කරන්න", key=f"btn_refresh_{location_prefix}", use_container_width=True):
        st.cache_data.clear()
        rescan_all_websites()
        st.success("නැවුම් විය!")
        st.rerun()

    img_uploads = st.file_uploader(
        "🖼️ ඡායාරූප:",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key=f"up_imgs_{location_prefix}_{st.session_state.k_img}",
    )
    if img_uploads:
        for f in img_uploads:
            save_uploaded_image(f)
        st.session_state.k_img += 1
        st.rerun()

    vid_uploads = st.file_uploader(
        "🎬 වීඩියෝ:",
        type=["mp4", "mov", "webm", "mkv"],
        accept_multiple_files=True,
        key=f"up_vids_{location_prefix}_{st.session_state.k_vid}",
    )
    if vid_uploads:
        for f in vid_uploads:
            save_uploaded_video(f)
        st.session_state.k_vid += 1
        st.rerun()

    with st.expander("🔗 YouTube / Video Link", expanded=False):
        v_title_in = st.text_input("නම:", placeholder="වීඩියෝ නම", key=f"v_title_{location_prefix}")
        v_url_in = st.text_input("URL:", placeholder="https://youtu.be/...", key=f"v_url_{location_prefix}")
        if st.button("💾 Link සුරකින්න", key=f"btn_save_vid_link_{location_prefix}", use_container_width=True):
            if add_video_link(v_title_in, v_url_in):
                st.success("සුරැකුණා!")
                st.rerun()

    docs_uploads = st.file_uploader(
        "📄 ලිපි / චක්‍රලේඛ (PDF):",
        type=["pdf"],
        accept_multiple_files=True,
        key=f"up_docs_pdf_{location_prefix}_{st.session_state.k_docs}",
    )
    if docs_uploads:
        for f in docs_uploads:
            save_uploaded_pdf(f, "docs")
        st.session_state.k_docs += 1
        st.rerun()

    prog_uploads = st.file_uploader(
        "📅 වැඩසටහන් (PDF):",
        type=["pdf"],
        accept_multiple_files=True,
        key=f"up_prog_pdf_{location_prefix}_{st.session_state.k_prog}",
    )
    if prog_uploads:
        for f in prog_uploads:
            save_uploaded_pdf(f, "programs")
        st.session_state.k_prog += 1
        st.rerun()

    table_uploads = st.file_uploader(
        "📊 Excel / CSV (ශිෂ්‍ය ලකුණු / දත්ත):",
        type=["xlsx", "xls", "csv"],
        accept_multiple_files=True,
        key=f"up_tables_{location_prefix}_{st.session_state.k_tbl}",
    )
    if table_uploads:
        for f in table_uploads:
            save_uploaded_table(f)
        st.session_state.k_tbl += 1
        st.rerun()

    with st.expander("📊 Google Sheets", expanded=False):
        sheet_title_in = st.text_input("Sheet නම:", placeholder="වාර විභාග / ශිෂ්‍ය සාධනය", key=f"s_title_{location_prefix}")
        sheet_url_in = st.text_input("Sheet URL:", placeholder="https://docs.google.com/spreadsheets/d/...", key=f"s_url_{location_prefix}")
        if st.button("💾 Sheet සුරකින්න", key=f"btn_save_single_sheet_{location_prefix}", use_container_width=True):
            if add_gsheet_item(sheet_title_in, sheet_url_in):
                st.cache_data.clear()
                st.success("සුරැකුණා!")
                st.rerun()

    with st.expander("🌐 Websites", expanded=False):
        web_title_in = st.text_input("නම:", placeholder="නිවේදන", key=f"w_title_{location_prefix}")
        web_url_in = st.text_input("URL:", placeholder="https://example.com", key=f"w_url_{location_prefix}")
        if st.button("🌐 Scan කරන්න", key=f"btn_scan_one_web_{location_prefix}", use_container_width=True):
            with st.spinner("Scan වෙමින්..."):
                ok, msg = save_scanned_website(web_title_in, web_url_in)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

    current_notes = load_notes_text()
    notes_box = st.text_area(
        "📝 සටහන්:",
        value=current_notes,
        height=90,
        placeholder="කාර්යාල සටහන්, ශිෂ්‍ය විස්තර, නිවේදන...",
        key=f"notes_box_{location_prefix}",
    )
    if notes_box != current_notes:
        save_notes_text(notes_box)

    return active_key


# ==========================================
# Sidebar: Controls & Stored Items
# ==========================================
with st.sidebar:
    st.markdown("### 🎓 පිරිවෙන් AI Menu")
    sidebar_key = render_data_controls("sidebar")

    st.divider()
    st.markdown("**🎙️ කටහඬ**")
    voice_label = st.selectbox("කටහඬ:", ["සමීර (පිරිමි)", "තිලිණි (කාන්තා)"], key="sb_voice_label")
    voice_id = "si-LK-SameeraNeural" if "සමීර" in voice_label else "si-LK-ThiliniNeural"
    voice_pitch = "-2Hz" if "සමීර" in voice_label else "-1Hz"
    voice_rate = st.select_slider("වේගය:", ["-10%", "-6%", "0%", "+5%", "+10%"], value="+5%", key="sb_voice_rate")
    auto_speak = st.checkbox("Auto-TTS (හඬින් කියවන්න)", value=False, key="sb_auto_speak")

    st.divider()
    reg_now = load_registry_raw()
    for im in reg_now["images"]:
        c1, c2 = st.columns([4, 1])
        c1.caption(f"🖼️ {im['orig_name']}")
        if c2.button("✕", key=f"del_sb_{im['id']}"):
            delete_image_item(im["id"])
            st.rerun()
    for vd in reg_now["videos"]:
        c1, c2 = st.columns([4, 1])
        c1.caption(f"🎬 {vd['orig_name']}")
        if c2.button("✕", key=f"del_sb_{vd['id']}"):
            delete_video_item(vd["id"])
            st.rerun()
    for p in reg_now["pdfs"]:
        c1, c2 = st.columns([4, 1])
        c1.caption(f"📄 {p['orig_name']}")
        if c2.button("✕", key=f"del_sb_{p['id']}"):
            delete_pdf_item(p["id"])
            st.rerun()
    for s in reg_now["sheets"]:
        c1, c2 = st.columns([4, 1])
        c1.caption(f"🔗 {s['title']}")
        if c2.button("✕", key=f"del_sb_{s['id']}"):
            delete_gsheet_item(s["id"])
            st.cache_data.clear()
            st.rerun()
    for w in reg_now["websites"]:
        c1, c2 = st.columns([4, 1])
        c1.caption(f"🌐 {w['title']}")
        if c2.button("✕", key=f"del_sb_{w['id']}"):
            delete_website_item(w["id"])
            st.rerun()
    for t in reg_now["tables"]:
        c1, c2 = st.columns([4, 1])
        c1.caption(f"📊 {t['orig_name']}")
        if c2.button("✕", key=f"del_sb_{t['id']}"):
            delete_table_item(t["id"])
            st.rerun()


# ==========================================
# Rich Knowledge Assembly
# ==========================================
@st.cache_data(ttl=1800, show_spinner=False)
def assemble_knowledge_cached(reg_json: str, api_key: str, notes_txt: str) -> dict:
    reg = json.loads(reg_json)
    docs_chunks, prog_chunks, img_chunks, vid_chunks, web_chunks = [], [], [], [], []
    text_sources: list[tuple[str, str]] = []
    img_descriptions: dict[str, str] = {}
    pdf_texts: dict[str, str] = {}
    vid_descriptions: dict[str, str] = {}
    table_frames: list[pd.DataFrame] = []

    def _job_image(im: dict):
        if not os.path.isfile(im.get("path", "")):
            return None
        with open(im["path"], "rb") as f:
            raw = f.read()
        desc = describe_image_disk_cached(raw, im.get("mime", "image/png"), api_key) if api_key else ""
        return ("img", im, desc)

    def _job_video(vd: dict):
        if vd.get("type") == "file" and os.path.isfile(vd.get("path", "")):
            with open(vd["path"], "rb") as f:
                raw = f.read()
            desc = describe_video_disk_cached(raw, vd.get("mime", "video/mp4"), api_key) if api_key else ""
            return ("vid_file", vd, desc)
        elif vd.get("type") == "link":
            return ("vid_link", vd, vd.get("url", ""))
        return None

    def _job_pdf(p: dict):
        if not os.path.isfile(p.get("path", "")):
            return None
        with open(p["path"], "rb") as f:
            txt, _ = read_pdf_bytes_fast(f.read(), api_key)
        return ("pdf", p, txt)

    def _job_sheet(s: dict):
        sdf, _ = load_gsheet_df(s["url"], s["title"])
        return ("sheet", s, sdf)

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = []
        for im in reg.get("images", []):
            futures.append(pool.submit(_job_image, im))
        for vd in reg.get("videos", []):
            futures.append(pool.submit(_job_video, vd))
        for p in reg.get("pdfs", []):
            futures.append(pool.submit(_job_pdf, p))
        for s in reg.get("sheets", []):
            futures.append(pool.submit(_job_sheet, s))

        for fut in as_completed(futures):
            try:
                res = fut.result(timeout=15)
            except Exception:
                res = None
            if not res:
                continue
            kind = res[0]
            if kind == "img":
                _, im, desc = res
                img_descriptions[im["id"]] = desc
                block = f"=== Image: {im['orig_name']} ===\n{desc}"
                img_chunks.append(block)
                text_sources.append((f"Image: {im['orig_name']}", block))
            elif kind == "vid_file":
                _, vd, desc = res
                vid_descriptions[vd["id"]] = desc
                block = f"=== Video: {vd['orig_name']} ===\n{desc}"
                vid_chunks.append(block)
                text_sources.append((f"Video: {vd['orig_name']}", block))
            elif kind == "vid_link":
                _, vd, url_val = res
                vid_descriptions[vd["id"]] = url_val
                block = f"=== Video Link: {vd['orig_name']} ===\n{url_val}"
                vid_chunks.append(block)
                text_sources.append((f"Video Link: {vd['orig_name']}", block))
            elif kind == "pdf":
                _, p, txt = res
                pdf_texts[p["id"]] = txt
                if txt:
                    block = f"=== PDF: {p['orig_name']} ===\n{txt[:45000]}"
                    text_sources.append((f"PDF: {p['orig_name']}", txt))
                    if p.get("category") == "programs":
                        prog_chunks.append(block)
                    else:
                        docs_chunks.append(block)
            elif kind == "sheet":
                _, _, sdf = res
                if not sdf.empty:
                    table_frames.append(sdf)

    for w in reg.get("websites", []):
        w_txt = (w.get("content") or "").strip()
        if w_txt:
            web_chunks.append(f"=== Website: {w['title']} ===\n{w_txt[:25000]}")
            text_sources.append((f"Website: {w['title']}", w_txt))

    for t in reg.get("tables", []):
        if os.path.isfile(t.get("path", "")):
            for tf in read_table_file_cached(t["path"], t["orig_name"], os.path.getmtime(t["path"])):
                table_frames.append(tf)

    df_combined = pd.concat(table_frames, ignore_index=True) if table_frames else pd.DataFrame()
    if not df_combined.empty:
        df_combined["_search_blob"] = df_combined.fillna("").astype(str).agg(" | ".join, axis=1).str.lower()
        sample_cols = [c for c in df_combined.columns if c != "_search_blob"]
        sample_table_csv = df_combined[sample_cols].head(120).to_csv(index=False)
    else:
        sample_table_csv = ""

    notes_section = f"\n[සටහන්]: {notes_txt.strip()}" if notes_txt.strip() else ""

    return {
        "total_rows": len(df_combined),
        "sample_table_csv": sample_table_csv,
        "docs_text": ("\n\n".join(docs_chunks)[:45000]) + notes_section,
        "prog_text": "\n\n".join(prog_chunks)[:30000],
        "img_text": "\n\n".join(img_chunks)[:20000],
        "vid_text": "\n\n".join(vid_chunks)[:15000],
        "web_text": "\n\n".join(web_chunks)[:20000],
        "df_combined": df_combined,
        "text_sources": text_sources,
        "img_descriptions": img_descriptions,
        "pdf_texts": pdf_texts,
        "vid_descriptions": vid_descriptions,
    }


reg_active = load_registry_raw()
notes_active = load_notes_text()

st.markdown(
"""
<div class="app-header-box">
    <div class="app-title-main">🎓 පිරිවෙන් AI — විශ්ලේෂණ, ශිෂ්‍ය සාධන හා දත්ත පද්ධතිය</div>
    <div class="app-subtitle-main">සවිස්තරාත්මක තොරතුරු, දත්ත විශ්ලේෂණය, වගු සහ ප්‍රස්තාර එකම තැනකින්</div>
</div>
""",
    unsafe_allow_html=True,
)

with st.expander("⚙️ API Key & දත්ත එකතු කරන්න", expanded=False):
    main_key = render_data_controls("main")

api_key = sidebar_key or main_key or _get_secret("GEMINI_API_KEY", "") or st.session_state.get("runtime_api_key", "")

kb = assemble_knowledge_cached(json.dumps(reg_active, ensure_ascii=False), api_key, notes_active)
df_combined_tables: pd.DataFrame = kb["df_combined"]
all_text_sources: list[tuple[str, str]] = kb["text_sources"]

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("📊 Google Sheets", f"{len(reg_active['sheets'])}")
m2.metric("📋 වගු පේළි", f"{kb['total_rows']}")
m3.metric("📄 PDF ලේඛන", f"{len(reg_active['pdfs'])}")
m4.metric("🖼️ ඡායාරූප", f"{len(reg_active['images'])}")
m5.metric("🎬 වීඩියෝ", f"{len(reg_active['videos'])}")


def build_system_instruction(targeted_matches: str = "") -> str:
    return f"""
ඔබ ශ්‍රී ලංකාවේ පිරිවෙනක අධ්‍යාපන, පරිපාලන සහ ශිෂ්‍ය සාධන කටයුතු සඳහා සහාය වන සවිස්තරාත්මක සිංහල AI විශ්ලේෂකයෙකි.

නීති සහ උපදෙස්:
1. කෙටි හෝ අඩු විස්තර නොදී, ලබා දී ඇති මූලාශ්‍රවල ඇති සියලුම අදාළ කරුණු, නම්, අංක, දිනයන්, ලකුණු සහ විස්තර පැහැදිලිව, පිළිවෙළට (bullet points / වගු / සාරාංශ) සවිස්තරාත්මකව ලියන්න.
2. ශිෂ්‍ය සාධනය හෝ දත්ත විශ්ලේෂණය ගැන අසන විට: සාමාන්‍ය, උපරිම, අවම, සමත්/අසමත් හෝ කැපී පෙනෙන ශිෂ්‍යයන්/කරුණු පැහැදිලිව විශ්ලේෂණය කරන්න.
3. සෑම පිළිතුරක් අවසානයේම `[මූලාශ්‍රය: ...]` යොදන්න. මූලාශ්‍රවල නොමැති තොරතුරු අනුමාන කර නොලියන්න.
4. පරිශීලකයා වාර්තාවක්, විශ්ලේෂණයක්, සාරාංශයක් හෝ ලැයිස්තුවක් ඉල්ලුවහොත් පිළිතුර අවසානයේ මෙසේ අසන්න:
"📄 **මෙම වාර්තාව PDF ගොනුවක් ලෙස සකස් කර දෙන්නද?** (ඔව් / හදන්න යැයි කියන්න)"

{targeted_matches}

=== වගු දත්ත ===
{kb["sample_table_csv"] or "නැත"}

=== PDF ලේඛන සහ සටහන් ===
{kb["docs_text"] or "නැත"}

=== වැඩසටහන් PDF ===
{kb["prog_text"] or "නැත"}

=== ඡායාරූප විස්තර ===
{kb["img_text"] or "නැත"}

=== වීඩියෝ විස්තර ===
{kb["vid_text"] or "නැත"}

=== වෙබ් අඩවි ===
{kb["web_text"] or "නැත"}
"""


def handle_turn(user_text: str = "", audio_bytes: bytes = None, audio_mime: str = "audio/wav", attached_files=None):
    if not api_key:
        st.warning("Gemini API Key එක ඇතුළත් කරන්න (ඉහළ 'API Key & දත්ත එකතු කරන්න' හෝ වම් Menu එකෙන්).")
        return

    if user_text and st.session_state.get("pending_report") and is_affirmative_pdf_reply(user_text):
        rep = st.session_state["pending_report"]
        pdf_bytes_out = generate_report_pdf_bytes(rep["title"], rep["content"])
        reply_msg = f"**{rep['title']}** සවිස්තරාත්මක PDF වාර්තාව සකස් කර ඇත."
        mp3_bytes = text_to_sinhala_audio_cached(reply_msg, voice_id, voice_rate, voice_pitch) if auto_speak else b""
        st.session_state.messages.append(
            {
                "q": user_text.strip(),
                "a": reply_msg,
                "mp3": mp3_bytes if isinstance(mp3_bytes, (bytes, bytearray)) and len(mp3_bytes) > 0 else b"",
                "images": [],
                "pdfs": [],
                "videos": [],
                "generated_pdf": {"filename": f"piriven_report_{uuid.uuid4().hex[:5]}.pdf", "bytes": pdf_bytes_out},
            }
        )
        st.session_state["pending_report"] = None
        return

    client = get_gemini_client(api_key)

    contents = []
    for msg in st.session_state.messages[-6:]:
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=str(msg.get("q", "")))]))
        contents.append(types.Content(role="model", parts=[types.Part.from_text(text=str(msg.get("a", "")))]))

    current_parts = []
    attached_names = []
    if attached_files:
        for af in attached_files:
            raw_af = af.getvalue()
            mime_af = af.type or "application/octet-stream"
            attached_names.append(af.name)
            if raw_af and mime_af.startswith(("image/", "application/pdf", "audio/", "video/")):
                current_parts.append(types.Part.from_bytes(data=raw_af, mime_type=mime_af))

    if audio_bytes:
        current_parts.append(types.Part.from_bytes(data=audio_bytes, mime_type=audio_mime))

    prompt_text = (
        user_text.strip()
        if user_text and user_text.strip()
        else ("මෙම ගොනු සවිස්තරාත්මකව විශ්ලේෂණය කර සිංහලෙන් විස්තර ලියන්න." if attached_names else "ගබඩා කර ඇති දත්ත ඇසුරෙන් මෙම කටහඬ ප්‍රශ්නයට සවිස්තරව පිළිතුරු දෙන්න.")
    )
    current_parts.append(types.Part.from_text(text=prompt_text))
    contents.append(types.Content(role="user", parts=current_parts))

    targeted_hits = deep_keyword_search(user_text, df_combined_tables, all_text_sources)
    sys_prompt = build_system_instruction(targeted_hits)

    display_q = (
        user_text.strip()
        if user_text and user_text.strip()
        else ("📎 " + ", ".join(attached_names) if attached_names else "🎙️ [කටහඬ ප්‍රශ්නය]")
    )

    try:
        resp = client.models.generate_content(
            model=MODEL_NAME,
            contents=contents,
            config=types.GenerateContentConfig(system_instruction=sys_prompt, temperature=0.15),
        )
        reply = (resp.text or "").strip() or "පිළිතුරක් සකස් කළ නොහැකි විය."
    except Exception as e:
        st.error(f"දෝෂයක්: {e}")
        return

    report_triggers = ["වාර්තා", "වාර්තාව", "සාරාංශ", "ලැයිස්තු", "විශ්ලේෂණ", "සාධන", "report", "summary", "pdf"]
    if any(k in (user_text or "").lower() or k in reply.lower() for k in report_triggers):
        clean_body = re.sub(r"📄\s*\*\*මෙම වාර්තාව PDF.*$", "", reply, flags=re.MULTILINE).strip()
        st.session_state["pending_report"] = {
            "title": (user_text.strip()[:70] if user_text and user_text.strip() else "පිරිවෙන් සවිස්තර වාර්තාව"),
            "content": clean_body,
        }

    matched = find_matching_attachments(
        user_text or "",
        reply,
        reg_active,
        kb["img_descriptions"],
        kb["pdf_texts"],
        kb["vid_descriptions"],
    )

    mp3_bytes = text_to_sinhala_audio_cached(reply, voice_id, voice_rate, voice_pitch) if auto_speak else b""
    st.session_state.messages.append(
        {
            "q": display_q,
            "a": reply,
            "mp3": mp3_bytes if isinstance(mp3_bytes, (bytes, bytearray)) and len(mp3_bytes) > 0 else b"",
            "images": matched["images"],
            "pdfs": matched["pdfs"],
            "videos": matched["videos"],
            "generated_pdf": None,
        }
    )


# ==========================================
# Quick Analysis Buttons (Always Accessible)
# ==========================================
q_cols = st.columns(4)
with q_cols[0]:
    if st.button("📊 සවිස්තර වගු විශ්ලේෂණය", use_container_width=True):
        handle_turn("සියලුම Google Sheets සහ වගු වල ඇති දත්ත සවිස්තරාත්මකව විශ්ලේෂණය කර වාර්තාවක් දෙන්න.")
        st.rerun()
with q_cols[1]:
    if st.button("🎓 ශිෂ්‍ය සාධන වාර්තාව", use_container_width=True):
        handle_turn("ශිෂ්‍ය සාධනය, ලකුණු, සාමාන්‍ය, ඉහළම සහ අඩුම සාධන මට්ටම් සවිස්තරාත්මකව විශ්ලේෂණය කරන්න.")
        st.rerun()
with q_cols[2]:
    if st.button("📄 PDF ලේඛන සවිස්තරව", use_container_width=True):
        handle_turn("ගබඩා කර ඇති සියලුම PDF ලේඛනවල ඇති කරුණු, දිනයන්, නම් සහ විස්තර සවිස්තරාත්මකව ලියන්න.")
        st.rerun()
with q_cols[3]:
    if st.button("🖼️ වීඩියෝ & සටහන් විස්තර", use_container_width=True):
        handle_turn("ඡායාරූප, වීඩියෝ, කාර්යාල සටහන් සහ වෙබ් අඩවි වල ඇති සියලුම විස්තර පැහැදිලිව දෙන්න.")
        st.rerun()


# ==========================================
# Chat History (Always Visible)
# ==========================================
for idx, item in enumerate(st.session_state.messages):
    with st.chat_message("user", avatar="👤"):
        st.write(item["q"])
    with st.chat_message("assistant", avatar="🤖"):
        st.markdown(item["a"])

        if item.get("generated_pdf") and item["generated_pdf"].get("bytes"):
            gpdf = item["generated_pdf"]
            st.download_button(
                "📥 PDF වාර්තාව බාගත කරන්න",
                data=gpdf["bytes"],
                file_name=gpdf["filename"],
                mime="application/pdf",
                key=f"dl_gen_pdf_{idx}",
            )

        if item.get("images"):
            valid_imgs = []
            for im_obj in item["images"]:
                p = im_obj.get("path", "")
                if p and os.path.isfile(p):
                    try:
                        with open(p, "rb") as f_img:
                            b_img = f_img.read()
                        if b_img:
                            valid_imgs.append((im_obj.get("orig_name", "Image"), b_img))
                    except Exception:
                        pass
            if valid_imgs:
                st.caption("🖼️ අදාළ ඡායාරූප:")
                img_cols = st.columns(min(3, len(valid_imgs)))
                for i_col, (im_name, im_bytes) in zip(img_cols, valid_imgs):
                    with i_col:
                        st.image(im_bytes, caption=im_name, use_container_width=True)

        if item.get("videos"):
            for vd_obj in item["videos"]:
                st.write(f"**🎬 {vd_obj.get('orig_name', 'Video')}**")
                p = vd_obj.get("path", "")
                if vd_obj.get("type") == "file" and p and os.path.isfile(p):
                    try:
                        with open(p, "rb") as f_vid:
                            b_vid = f_vid.read()
                        if b_vid:
                            st.video(b_vid)
                    except Exception:
                        pass
                elif vd_obj.get("url"):
                    try:
                        st.video(vd_obj["url"])
                    except Exception:
                        pass

        if item.get("pdfs"):
            for pf_obj in item["pdfs"]:
                p = pf_obj.get("path", "")
                if p and os.path.isfile(p):
                    try:
                        with open(p, "rb") as pf_f:
                            pdf_bytes_dl = pf_f.read()
                        if pdf_bytes_dl:
                            st.download_button(
                                f"📥 {pf_obj.get('orig_name', 'Document.pdf')}",
                                data=pdf_bytes_dl,
                                file_name=pf_obj.get("orig_name", "Document.pdf"),
                                mime="application/pdf",
                                key=f"dl_pdf_{idx}_{pf_obj.get('id', idx)}",
                            )
                    except Exception:
                        pass

        if item.get("mp3") and len(item["mp3"]) > 0:
            try:
                st.audio(item["mp3"], format="audio/mp3", autoplay=False)
            except Exception:
                pass

if st.session_state.messages:
    if st.button("🧹 නව සංවාදයක් (New Chat)", key="btn_new_chat"):
        st.session_state.messages = []
        st.session_state.pending_report = None
        st.rerun()


# ==========================================
# Secondary Tabs: Student Performance & Raw Tables
# ==========================================
tab_perf, tab_tables = st.tabs([
    "🎓 ශිෂ්‍ය සාධනය & ප්‍රස්තාර",
    "📊 සියලු වගු දත්ත",
])

with tab_perf:
    st.subheader("🎓 ශිෂ්‍ය සාධනය සහ සංඛ්‍යාත්මක ප්‍රස්තාර")
    if df_combined_tables.empty:
        st.info("ශිෂ්‍ය සාධනය සහ ප්‍රස්තාර බැලීමට Excel (.xlsx/.csv) හෝ Google Sheet එකක් එකතු කරන්න.")
    else:
        clean_df = df_combined_tables.drop(columns=[c for c in ["_search_blob"] if c in df_combined_tables.columns]).copy()
        num_cols = detect_numeric_columns(clean_df)
        label_col = detect_label_column(clean_df, num_cols)

        if not num_cols:
            st.warning("වගුවල සංඛ්‍යාත්මක (ලකුණු/අගය) තීරු හමු නොවීය. පහත වගුව බලන්න.")
            st.dataframe(clean_df, use_container_width=True)
        else:
            c_sel1, c_sel2, c_sel3 = st.columns(3)
            selected_metric = c_sel1.selectbox("සාධන / ලකුණු තීරුව තෝරන්න:", num_cols, index=0)
            selected_label = c_sel2.selectbox(
                "ශිෂ්‍යයා / අයිතම තීරුව:",
                options=[c for c in clean_df.columns if c != "_search_blob"],
                index=([c for c in clean_df.columns if c != "_search_blob"].index(label_col) if label_col in clean_df.columns else 0),
            )
            chart_type = c_sel3.selectbox("ප්‍රස්තාර වර්ගය:", ["Bar Chart (තීරු ප්‍රස්තාරය)", "Line Chart (රේඛීය ප්‍රස්තාරය)"])

            perf_df = clean_df.copy()
            perf_df["_val"] = pd.to_numeric(perf_df[selected_metric], errors="coerce")
            perf_df = perf_df.dropna(subset=["_val"])

            if not perf_df.empty:
                s1, s2, s3, s4 = st.columns(4)
                s1.metric("සාමාන්‍යය", f"{perf_df['_val'].mean():.2f}")
                s2.metric("උපරිම අගය", f"{perf_df['_val'].max():.2f}")
                s3.metric("අවම අගය", f"{perf_df['_val'].min():.2f}")
                s4.metric("ඇතුළත් කිරීම් ගණන", f"{len(perf_df)}")

                chart_data = perf_df.groupby(selected_label, dropna=False)["_val"].mean().sort_values(ascending=False).head(30)
                st.markdown(f"#### 📈 {selected_metric} — සාධන ප්‍රස්තාරය")
                if "Bar" in chart_type:
                    st.bar_chart(chart_data)
                else:
                    st.line_chart(chart_data)

                pass_threshold = st.number_input("සමත් සීමාව / ඉලක්ක ලකුණ (Pass Mark):", value=50.0, step=1.0)
                passed_df = perf_df[perf_df["_val"] >= pass_threshold]
                failed_df = perf_df[perf_df["_val"] < pass_threshold]
                st.write(
                    f"**ඉලක්කයට ({pass_threshold}) හෝ ඊට ඉහළින්:** {len(passed_df)} | "
                    f"**ඉලක්කයට පහළින්:** {len(failed_df)}"
                )

                show_cols = [c for c in [selected_label, selected_metric, "Source"] if c in perf_df.columns]
                st.markdown("#### 📋 ශිෂ්‍ය සාධන ලැයිස්තුව (ඉහළ සිට පහළට)")
                st.dataframe(perf_df.sort_values(by="_val", ascending=False)[show_cols], use_container_width=True)

                if st.button("🤖 මෙම ශිෂ්‍ය සාධනය AI මගින් සවිස්තරව විශ්ලේෂණය කරන්න", key="btn_ai_perf"):
                    handle_turn(
                        f"'{selected_metric}' තීරුව ඇසුරෙන් '{selected_label}' අනුව ශිෂ්‍ය සාධනය සවිස්තරාත්මකව විශ්ලේෂණය කර, "
                        f"ඉහළම සාධනය, අවම සාධනය, සාමාන්‍යය සහ වැඩි අවධානයක් අවශ්‍ය අය පිළිබඳ වාර්තාවක් දෙන්න."
                    )
                    st.rerun()

with tab_tables:
    st.subheader("📊 සියලුම වගු සහ Google Sheets දත්ත")
    if df_combined_tables.empty:
        st.info("තවම වගු දත්ත එක් කර නොමැත.")
    else:
        view_df = df_combined_tables.drop(columns=[c for c in ["_search_blob"] if c in df_combined_tables.columns]).copy()
        search_q = st.text_input("🔍 වගුවලින් සොයන්න (නම, අංකය, මූලාශ්‍රය...):", placeholder="උදා: ශිෂ්‍ය නම හෝ පන්තිය...")
        if search_q.strip():
            mask = view_df.fillna("").astype(str).agg(" ".join, axis=1).str.lower().str.contains(re.escape(search_q.strip().lower()), regex=True, na=False)
            view_df = view_df[mask]
        st.caption(f"පෙන්වන පේළි ගණන: {len(view_df)}")
        st.dataframe(view_df, use_container_width=True)
        csv_bytes = view_df.to_csv(index=False).encode("utf-8-sig")
        st.download_button("📥 CSV ලෙස බාගත කරන්න", data=csv_bytes, file_name="piriven_data.csv", mime="text/csv")


# ==========================================
# Chat Input Bar (Always Visible at Bottom)
# ==========================================
chat_submission = st.chat_input(
    "මෙතැනින් ප්‍රශ්න අසන්න, විශ්ලේෂණය ඉල්ලන්න හෝ ගොනු අමුණන්න...",
    accept_file="multiple",
    file_type=["png", "jpg", "jpeg", "webp", "pdf"],
    accept_audio=True,
    key="office_chat_input",
)

if chat_submission:
    sub_text = ""
    sub_audio = None
    sub_mime = "audio/wav"
    sub_files = None
    if isinstance(chat_submission, str):
        sub_text = chat_submission
    else:
        sub_text = getattr(chat_submission, "text", "") or ""
        sub_files = getattr(chat_submission, "files", None)
        audio_obj = getattr(chat_submission, "audio", None)
        if audio_obj is not None:
            sub_audio = audio_obj.getvalue()
            sub_mime = getattr(audio_obj, "type", None) or "audio/wav"
    handle_turn(user_text=sub_text, audio_bytes=sub_audio, audio_mime=sub_mime, attached_files=sub_files)
    st.rerun()

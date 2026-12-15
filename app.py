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
# Clean Desktop & General Layout CSS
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
    padding-bottom: 3rem !important;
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
    if df is None or df

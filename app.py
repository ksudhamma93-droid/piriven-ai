import io
import os
import re
import json
import uuid
import zlib
import base64
import hashlib
import asyncio
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
import pandas as pd
import edge_tts
import streamlit as st
import streamlit.components.v1 as components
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
AUDIO_CACHE_DIR = os.path.join(STORAGE_DIR, "audio_cache")
REGISTRY_FILE = os.path.join(STORAGE_DIR, "registry.json")
NOTES_FILE = os.path.join(STORAGE_DIR, "notes.txt")
CHAT_HISTORY_FILE = os.path.join(STORAGE_DIR, "chat_history.json")

for d in [PDF_DIR, TABLE_DIR, WEB_DIR, IMG_DIR, VID_DIR, OCR_CACHE_DIR, AUDIO_CACHE_DIR]:
    os.makedirs(d, exist_ok=True)

_REGISTRY_LOCK = threading.Lock()
_CHAT_LOCK = threading.Lock()

st.set_page_config(
    page_title="පිරිවෙන් AI",
    page_icon="🤖",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# ==========================================
# PWA Manifest (Add to Home Screen)
# ==========================================
_manifest = {
    "name": "පිරිවෙන් AI",
    "short_name": "පිරිවෙන් AI",
    "start_url": ".",
    "display": "standalone",
    "background_color": "#0b1120",
    "theme_color": "#38bdf8",
}
_manifest_b64 = base64.b64encode(json.dumps(_manifest).encode("utf-8")).decode("ascii")

# ==========================================
# Responsive Mobile-First Theme CSS
# ==========================================
st.markdown(
    """
    <style>
    :root {
        --sat: env(safe-area-inset-top, 0px);
        --sab: env(safe-area-inset-bottom, 0px);
        --bg-main: #0b1120;
        --bg-elev: #111a2e;
        --bg-card: rgba(30, 41, 59, 0.72);
        --bg-user: rgba(79, 70, 229, 0.24);
        --border-subtle: rgba(148, 163, 184, 0.18);
        --text-main: #f1f5f9;
        --text-muted: #94a3b8;
        --accent-1: #38bdf8;
        --accent-2: #818cf8;
        --accent-3: #f472b6;
        --drawer-w: 320px;
    }

    @media (max-width: 640px) {
        :root { --drawer-w: min(88vw, 330px); }
    }
    @media (min-width: 641px) and (max-width: 1024px) {
        :root { --drawer-w: 360px; }
    }

    html, body, [data-testid="stAppViewContainer"] {
        background:
            radial-gradient(circle at 15% 0%, rgba(56, 189, 248, 0.14), transparent 45%),
            radial-gradient(circle at 88% 12%, rgba(244, 114, 182, 0.12), transparent 42%),
            var(--bg-main) !important;
        color: var(--text-main) !important;
        font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans Sinhala', sans-serif;
        -webkit-tap-highlight-color: transparent;
        -webkit-text-size-adjust: 100%;
        overscroll-behavior-y: contain;
    }

    .block-container {
        max-width: 720px !important;
        padding-top: calc(4.5rem + var(--sat)) !important;
        padding-bottom: calc(7.6rem + var(--sab)) !important;
        padding-left: clamp(0.75rem, 3vw, 1.25rem) !important;
        padding-right: clamp(0.75rem, 3vw, 1.25rem) !important;
    }

    #MainMenu, footer, div[data-testid="stToolbar"], div[data-testid="stDecoration"], div[data-testid="stStatusWidget"] {
        display: none !important;
    }

    header[data-testid="stHeader"] {
        background: transparent !important;
        height: 0 !important;
        min-height: 0 !important;
        overflow: visible !important;
    }

    [data-testid="collapsedControl"],
    [data-testid="stSidebarCollapsedControl"] {
        opacity: 0.01 !important;
        position: fixed !important;
        top: calc(0.6rem + var(--sat)) !important;
        left: 0.75rem !important;
        width: 46px !important;
        height: 46px !important;
        z-index: 999997 !important;
    }

    /* Fixed Top App Bar */
    .piriven-topbar {
        position: fixed;
        top: 0;
        left: 0;
        right: 0;
        padding: calc(0.55rem + var(--sat)) 0.9rem 0.55rem 0.9rem;
        display: flex;
        align-items: center;
        justify-content: space-between;
        background: rgba(11, 17, 32, 0.86);
        backdrop-filter: blur(16px);
        -webkit-backdrop-filter: blur(16px);
        border-bottom: 1px solid var(--border-subtle);
        z-index: 999990;
    }

    .piriven-topbar-left {
        display: flex;
        align-items: center;
        gap: 10px;
    }

    .piriven-menu-btn {
        width: 42px;
        height: 42px;
        border-radius: 13px;
        border: 1px solid rgba(129, 140, 248, 0.45);
        background: rgba(56, 189, 248, 0.14);
        color: var(--text-main);
        font-size: 1.2rem;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        cursor: pointer;
        transition: transform 0.12s ease;
    }

    .piriven-menu-btn:active {
        transform: scale(0.94);
    }

    .piriven-brand {
        display: flex;
        align-items: center;
        gap: 8px;
    }

    .piriven-brand-badge {
        width: 30px;
        height: 30px;
        border-radius: 10px;
        background: linear-gradient(135deg, var(--accent-1), var(--accent-2), var(--accent-3));
        color: #fff;
        font-weight: 800;
        font-size: 0.95rem;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 6px 16px rgba(129, 140, 248, 0.35);
    }

    .piriven-title {
        font-size: 1rem;
        font-weight: 700;
        color: var(--text-main);
    }

    .piriven-status {
        font-size: 0.7rem;
        font-weight: 600;
        padding: 4px 10px;
        border-radius: 999px;
        background: rgba(34, 197, 94, 0.15);
        color: #86efac;
        border: 1px solid rgba(34, 197, 94, 0.28);
    }

    .piriven-status.off {
        background: rgba(251, 191, 36, 0.15);
        color: #fde047;
        border-color: rgba(251, 191, 36, 0.3);
    }

    .piriven-status.offline {
        background: rgba(248, 113, 113, 0.18);
        color: #fca5a5;
        border-color: rgba(248, 113, 113, 0.35);
    }

    .offline-banner {
        padding: 0.65rem 0.85rem;
        border-radius: 16px;
        margin-bottom: 0.75rem;
        background: rgba(248, 113, 113, 0.14);
        border: 1px solid rgba(248, 113, 113, 0.35);
        color: #fecaca;
        font-size: 0.84rem;
        line-height: 1.4;
    }

    /* Responsive Sidebar / Drawer */
    section[data-testid="stSidebar"] {
        width: var(--drawer-w) !important;
        min-width: var(--drawer-w) !important;
        max-width: var(--drawer-w) !important;
        background: var(--bg-elev) !important;
        border-right: 1px solid var(--border-subtle) !important;
        z-index: 999999 !important;
        box-shadow: 16px 0 40px rgba(0, 0, 0, 0.52) !important;
    }

    .piriven-backdrop {
        display: none;
        position: fixed;
        inset: 0;
        background: rgba(2, 6, 23, 0.58);
        backdrop-filter: blur(2px);
        z-index: 999994;
    }
    @media (max-width: 1024px) {
        body.piriven-drawer-open .piriven-backdrop {
            display: block;
        }
    }

    /* Greeting Hero */
    .piriven-hero {
        margin: 1.4rem 0 1rem 0;
        padding: 1.6rem 1.1rem;
        border-radius: 24px;
        text-align: center;
        background: linear-gradient(180deg, rgba(30, 41, 59, 0.65), rgba(15, 23, 42, 0.45));
        border: 1px solid var(--border-subtle);
    }

    .piriven-hero-title {
        font-size: clamp(1.45rem, 5vw, 1.9rem);
        font-weight: 800;
        background: linear-gradient(90deg, var(--accent-1), var(--accent-2), var(--accent-3));
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.35rem;
    }

    .piriven-hero-sub {
        font-size: 0.9rem;
        color: var(--text-muted);
    }

    /* Chat Bubbles */
    div[data-testid="stChatMessage"] {
        border-radius: 20px !important;
        padding: 0.85rem 1rem !important;
        margin-bottom: 0.7rem !important;
        background: var(--bg-card) !important;
        border: 1px solid var(--border-subtle) !important;
    }

    div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
        background: var(--bg-user) !important;
        border-color: rgba(129, 140, 248, 0.35) !important;
    }

    div.stButton > button, div.stDownloadButton > button {
        border-radius: 15px !important;
        min-height: 44px !important;
        font-weight: 600 !important;
        background: rgba(30, 41, 59, 0.78) !important;
        color: var(--text-main) !important;
        border: 1px solid var(--border-subtle) !important;
    }

    div.stButton > button:active {
        transform: scale(0.98) !important;
    }

    /* Bottom Dock */
    div[data-testid="stBottom"] > div {
        background: rgba(11, 17, 32, 0.92) !important;
        backdrop-filter: blur(16px);
        -webkit-backdrop-filter: blur(16px);
        border-top: 1px solid var(--border-subtle) !important;
        padding-top: 0.35rem !important;
        padding-bottom: calc(0.35rem + var(--sab)) !important;
    }

    div[data-testid="stChatInput"] {
        border-radius: 26px !important;
        border: 1.5px solid rgba(129, 140, 248, 0.5) !important;
    }

    div[data-testid="stChatInput"] textarea {
        font-size: 16px !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# PWA manifest + Drawer toggle + Backdrop sync + Network status sync + Auto-scroll
components.html(
    f"""
    <script>
    (function() {{
        try {{
            const doc = window.parent.document;
            if (!doc.querySelector('link[rel="manifest"]')) {{
                const link = doc.createElement('link');
                link.rel = 'manifest';
                link.href = 'data:application/manifest+json;base64,{_manifest_b64}';
                doc.head.appendChild(link);
            }}
            const metaTheme = doc.querySelector('meta[name="theme-color"]') || doc.createElement('meta');
            metaTheme.name = 'theme-color';
            metaTheme.content = '#0b1120';
            doc.head.appendChild(metaTheme);

            const findToggle = () =>
                doc.querySelector('[data-testid="stSidebarCollapsedControl"] button') ||
                doc.querySelector('[data-testid="collapsedControl"] button') ||
                doc.querySelector('button[data-testid="stBaseButton-header"]') ||
                doc.querySelector('[data-testid="stSidebar"] button[kind="header"]');

            const syncDrawerClass = () => {{
                const sb = doc.querySelector('section[data-testid="stSidebar"]');
                const isOpen = sb && (
                    sb.getAttribute('aria-expanded') === 'true' ||
                    sb.getAttribute('data-collapsed') === 'false'
                );
                doc.body.classList.toggle('piriven-drawer-open', Boolean(isOpen));
            }};

            const syncNetStatus = () => {{
                const online = navigator.onLine;
                const badge = doc.getElementById('piriven-net-badge');
                const banner = doc.getElementById('piriven-offline-banner');
                if (badge) {{
                    const hasKey = badge.dataset.hasKey === '1';
                    badge.classList.remove('offline', 'off');
                    if (!online) {{
                        badge.classList.add('offline');
                        badge.textContent = 'Offline';
                    }} else if (!hasKey) {{
                        badge.classList.add('off');
                        badge.textContent = 'Key Needed';
                    }} else {{
                        badge.textContent = 'AI Ready';
                    }}
                }}
                if (banner) {{
                    banner.style.display = online ? 'none' : 'block';
                }}
                const url = new URL(window.parent.location.href);
                const currentQP = url.searchParams.get('net');
                const nextQP = online ? '1' : '0';
                if (currentQP !== nextQP) {{
                    url.searchParams.set('net', nextQP);
                    window.parent.history.replaceState({{}}, '', url.toString());
                }}
            }};

            const bindUI = () => {{
                const btn = doc.getElementById('piriven-menu-btn');
                if (btn && !btn.dataset.bound) {{
                    btn.dataset.bound = '1';
                    btn.addEventListener('click', () => {{
                        const t = findToggle();
                        if (t) t.click();
                        setTimeout(syncDrawerClass, 60);
                    }});
                }}
                const backdrop = doc.getElementById('piriven-backdrop');
                if (backdrop && !backdrop.dataset.bound) {{
                    backdrop.dataset.bound = '1';
                    backdrop.addEventListener('click', () => {{
                        const t = findToggle();
                        if (t) t.click();
                        setTimeout(syncDrawerClass, 60);
                    }});
                }}
                syncDrawerClass();
                syncNetStatus();
            }};

            window.parent.addEventListener('online', syncNetStatus);
            window.parent.addEventListener('offline', syncNetStatus);

            bindUI();
            const obs = new MutationObserver(() => {{
                bindUI();
                const main = doc.querySelector('[data-testid="stMain"]');
                if (main) main.scrollTop = main.scrollHeight;
            }});
            obs.observe(doc.body, {{ childList: true, subtree: true }});
        }} catch (e) {{}}
    }})();
    </script>
    """,
    height=0,
)

for k in ["k_docs", "k_prog", "k_tbl", "k_img", "k_vid"]:
    if k not in st.session_state:
        st.session_state[k] = 0
if "runtime_api_key" not in st.session_state:
    st.session_state["runtime_api_key"] = ""


def _is_online_client() -> bool:
    try:
        net_qp = st.query_params.get("net", "1")
        return str(net_qp) != "0"
    except Exception:
        return True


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
# Persistent Chat History (stored_data/)
# ==========================================
def _save_audio_asset(mp3_bytes: bytes) -> str:
    if not mp3_bytes:
        return ""
    digest = hashlib.sha256(mp3_bytes).hexdigest()
    path = os.path.join(AUDIO_CACHE_DIR, f"tts_{digest}.mp3")
    if not os.path.exists(path):
        tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "wb") as f:
            f.write(mp3_bytes)
        os.replace(tmp_path, path)
    return path


def load_chat_history() -> list[dict]:
    with _CHAT_LOCK:
        if not os.path.exists(CHAT_HISTORY_FILE):
            return []
        try:
            with open(CHAT_HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, list):
                return []
            cleaned = []
            for item in data:
                if not isinstance(item, dict):
                    continue
                mp3_path = item.get("mp3_path", "")
                mp3_bytes = b""
                if mp3_path and os.path.isfile(mp3_path):
                    try:
                        with open(mp3_path, "rb") as af:
                            mp3_bytes = af.read()
                    except Exception:
                        mp3_path = ""
                        mp3_bytes = b""
                else:
                    mp3_path = ""
                cleaned.append(
                    {
                        "id": item.get("id", uuid.uuid4().hex[:8]),
                        "ts": item.get("ts", ""),
                        "q": str(item.get("q", "")),
                        "a": str(item.get("a", "")),
                        "mp3": mp3_bytes,
                        "mp3_path": mp3_path,
                        "images": item.get("images", []) if isinstance(item.get("images"), list) else [],
                        "pdfs": item.get("pdfs", []) if isinstance(item.get("pdfs"), list) else [],
                        "videos": item.get("videos", []) if isinstance(item.get("videos"), list) else [],
                        "generated_pdf": None,
                    }
                )
            return cleaned
        except Exception:
            return []


def save_chat_history(messages: list[dict]) -> None:
    with _CHAT_LOCK:
        serializable = []
        for item in messages or []:
            mp3_bytes = item.get("mp3")
            mp3_path = item.get("mp3_path", "")
            if isinstance(mp3_bytes, (bytes, bytearray)) and len(mp3_bytes) > 0:
                mp3_path = _save_audio_asset(bytes(mp3_bytes))
            elif mp3_path and not os.path.isfile(mp3_path):
                mp3_path = ""
            serializable.append(
                {
                    "id": item.get("id", uuid.uuid4().hex[:8]),
                    "ts": item.get("ts") or datetime.now().isoformat(timespec="seconds"),
                    "q": str(item.get("q", "")),
                    "a": str(item.get("a", "")),
                    "mp3_path": mp3_path,
                    "images": item.get("images", []),
                    "pdfs": item.get("pdfs", []),
                    "videos": item.get("videos", []),
                }
            )
        tmp_path = f"{CHAT_HISTORY_FILE}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(serializable, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, CHAT_HISTORY_FILE)


def clear_chat_history() -> None:
    with _CHAT_LOCK:
        if os.path.exists(CHAT_HISTORY_FILE):
            try:
                os.remove(CHAT_HISTORY_FILE)
            except Exception:
                pass


# ==========================================
# Sinhala PDF Report Builder
# ==========================================
@st.cache_resource(show_spinner=False)
def _ensure_sinhala_font() -> str:
    font_path = os.path.join(STORAGE_DIR, "NotoSansSinhala-Regular.ttf")
    if not os.path.exists(font_path):
        url = "https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSansSinhala/NotoSansSinhala-Regular.ttf"
        try:
            r = requests.get(url, timeout=6)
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
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("SinhalaTitle", parent=styles["Heading1"], fontName=font_name, fontSize=14, leading=20, spaceAfter=10)
    heading_style = ParagraphStyle("SinhalaSub", parent=styles["Heading2"], fontName=font_name, fontSize=11.5, leading=16, spaceBefore=7, spaceAfter=5)
    body_style = ParagraphStyle("SinhalaBody", parent=styles["BodyText"], fontName=font_name, fontSize=10, leading=15, spaceAfter=4)

    def _esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    story = [Paragraph(_esc(title), title_style), Spacer(1, 5)]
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

    headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) Chrome/125.0.0.0 Mobile Safari/537.36"}
    try:
        resp = requests.get(clean_url, headers=headers, timeout=5)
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
        return True, page_title, full_content[:25000]
    except Exception as e:
        return False, clean_url, f"ස්කෑන් දෝෂය: {e}"


# ==========================================
# Portable Data Pack & Storage (Thread-Safe)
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
    with _REGISTRY_LOCK:
        tmp_path = f"{NOTES_FILE}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(txt or "")
        os.replace(tmp_path, NOTES_FILE)


def load_registry_raw() -> dict:
    with _REGISTRY_LOCK:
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
    with _REGISTRY_LOCK:
        tmp_path = f"{REGISTRY_FILE}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(reg, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, REGISTRY_FILE)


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
def describe_image_disk_cached(img_bytes: bytes, mime_type: str, api_key: str, is_online: bool = True) -> str:
    if not img_bytes:
        return ""
    digest = hashlib.sha256(img_bytes).hexdigest()
    cache_path = os.path.join(OCR_CACHE_DIR, f"img_{digest}.txt")
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return f.read()
    if not api_key or not is_online:
        return ""

    client = get_gemini_client(api_key)
    prompt = "මෙම ඡායාරූපයේ ඇති සියලුම සිංහල, පාලි, ඉංග්‍රීසි අකුරු, නම්, දිනයන්, අංක, වගු සහ විස්තර පැහැදිලිව සිංහලෙන් ලියන්න."
    try:
        resp = client.models.generate_content(
            model=MODEL_NAME,
            contents=[types.Part.from_bytes(data=img_bytes, mime_type=mime_type or "image/png"), prompt],
        )
        extracted = (resp.text or "").strip()
        if extracted:
            with open(cache_path, "w", encoding="utf-8") as f:
                f.write(extracted)
        return extracted
    except Exception:
        return ""


def describe_video_disk_cached(video_bytes: bytes, mime_type: str, api_key: str, is_online: bool = True) -> str:
    if not video_bytes:
        return ""
    digest = hashlib.sha256(video_bytes).hexdigest()
    cache_path = os.path.join(OCR_CACHE_DIR, f"vid_{digest}.txt")
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return f.read()
    if not api_key or not is_online:
        return ""

    if len(video_bytes) > 15 * 1024 * 1024:
        return "වීඩියෝ ගොනුව විශාලයි (වාදනය සඳහා ගබඩා කර ඇත)."

    client = get_gemini_client(api_key)
    prompt = "මෙම වීඩියෝවේ දර්ශන, කතාබහ, තිරයේ අකුරු සහ වැදගත් කරුණු සිංහලෙන් විස්තර කරන්න."
    try:
        resp = client.models.generate_content(
            model=MODEL_NAME,
            contents=[types.Part.from_bytes(data=video_bytes, mime_type=mime_type or "video/mp4"), prompt],
        )
        extracted = (resp.text or "").strip()
        if extracted:
            with open(cache_path, "w", encoding="utf-8") as f:
                f.write(extracted)
        return extracted
    except Exception:
        return ""


def ocr_pdf_with_gemini(file_bytes: bytes, api_key: str, is_online: bool = True) -> str:
    if not file_bytes:
        return ""
    digest = hashlib.sha256(file_bytes).hexdigest()
    cache_path = os.path.join(OCR_CACHE_DIR, f"v2_{digest}.txt")
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return f.read()
    if not api_key or not is_online:
        return ""

    client = get_gemini_client(api_key)
    prompt = (
        "මෙම PDF ලේඛනයේ සෑම පිටුවකම ඇති සියලුම සිංහල, පාලි, ඉංග්‍රීසි පෙළ, නම්, දිනයන්, අංක "
        "සහ වගු තොරතුරු කිසිවක් මඟ නොහැර පිටු අංක සහිතව සිංහලෙන් ලියන්න."
    )
    resp = client.models.generate_content(
        model=MODEL_NAME,
        contents=[types.Part.from_bytes(data=file_bytes, mime_type="application/pdf"), prompt],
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


def read_pdf_bytes_fast(file_bytes: bytes, api_key: str = "", is_online: bool = True) -> tuple[str, str]:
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

    if needs_vision_ocr and api_key and is_online:
        try:
            ocr_text = ocr_pdf_with_gemini(file_bytes, api_key, is_online=is_online)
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
    headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) Chrome/125.0.0.0 Mobile Safari/537.36"}
    found: list[tuple[str, str]] = []
    seen_gids: set[str] = set()
    for page_url in [
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit",
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/pubhtml",
    ]:
        try:
            resp = requests.get(page_url, headers=headers, timeout=4)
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
        tab_targets = discovered[:8] if discovered else [("Sheet1", "0")]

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
    if not tokens:
        return ""
    hits = []

    if not df_all.empty:
        safe_df = df_all.reset_index(drop=True)
        row_lower = safe_df["_search_blob"].astype(str) if "_search_blob" in safe_df.columns else safe_df.fillna("").astype(str).agg(" | ".join, axis=1).str.lower()
        scores = pd.Series(0, index=safe_df.index, dtype="int64")
        for tok in tokens:
            scores += row_lower.str.contains(re.escape(tok), regex=True, na=False).astype("int64")
        matched_mask = scores > 0
        if matched_mask.any():
            drop_cols = [c for c in ["_score", "_search_blob"] if c in safe_df.columns]
            matched_df = safe_df.loc[matched_mask].drop(columns=drop_cols).copy()
            matched_df["_score"] = scores.loc[matched_mask]
            matched_df = matched_df.sort_values(by="_score", ascending=False).drop(columns=["_score"]).head(60)
            hits.append("=== වගු ගැළපීම් ===\n" + matched_df.to_csv(index=False))

    text_snippets = []
    for src_name, full_txt in text_sources:
        if not full_txt:
            continue
        lines = [ln.strip() for ln in full_txt.splitlines() if ln.strip()]
        for idx, ln in enumerate(lines):
            if any(tok in ln.lower() for tok in tokens):
                snippet = " ".join(lines[max(0, idx - 1) : min(len(lines), idx + 3)])
                text_snippets.append(f"[{src_name}] {snippet[:500]}")
                if len(text_snippets) >= 35:
                    break
        if len(text_snippets) >= 35:
            break

    if text_snippets:
        hits.append("=== PDF / ඡායාරූප / වීඩියෝ / වෙබ් ගැළපීම් ===\n" + "\n".join(list(dict.fromkeys(text_snippets))))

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
        "images": [x[1] for x in matched_imgs[:2]],
        "pdfs": [x[1] for x in matched_pdfs[:2]],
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
    return re.sub(r"\s+", " ", cleaned).strip()[:1800]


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


def _run_coro_sync(coro, timeout: float = 10.0):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(asyncio.wait_for(coro, timeout=timeout))

    def _runner():
        return asyncio.run(asyncio.wait_for(coro, timeout=timeout))

    with ThreadPoolExecutor(max_workers=1) as ex:
        return ex.submit(_runner).result(timeout=timeout + 2)


@st.cache_data(ttl=1800, show_spinner=False)
def text_to_sinhala_audio_cached(text: str, voice: str, rate: str, pitch: str, is_online: bool = True) -> bytes:
    digest = hashlib.sha256(f"{voice}|{rate}|{pitch}|{text}".encode("utf-8")).hexdigest()
    disk_mp3 = os.path.join(AUDIO_CACHE_DIR, f"tts_{digest}.mp3")
    if os.path.exists(disk_mp3):
        try:
            with open(disk_mp3, "rb") as f:
                return f.read()
        except Exception:
            pass
    if not is_online:
        return b""
    try:
        data = _run_coro_sync(_synth_mp3_bytes(text, voice, rate, pitch), timeout=10.0) or b""
        if data:
            _save_audio_asset(data)
        return data
    except Exception:
        return b""


def render_sidebar_controls(is_online: bool) -> str:
    secret_key = _get_secret("GEMINI_API_KEY", "")
    active_key = secret_key or st.session_state.get("runtime_api_key", "")

    with st.expander("▸ 🔑 API Key & සැකසුම්", expanded=not bool(active_key)):
        if not is_online:
            st.warning("Offline mode: Cached දත්ත සහ chat history පමණි.")
        if active_key:
            st.success("AI සක්‍රියයි")
        else:
            entered_key = st.text_input(
                "Gemini API Key:",
                value=st.session_state.get("runtime_api_key", ""),
                type="password",
                placeholder="AIza...",
                key="sb_api_key",
            ).strip()
            if entered_key != st.session_state.get("runtime_api_key", ""):
                st.session_state["runtime_api_key"] = entered_key
                active_key = entered_key

        if st.button("🔄 දත්ත නැවුම් කරන්න", key="btn_refresh_sb", use_container_width=True, disabled=not is_online):
            st.cache_data.clear()
            rescan_all_websites()
            st.success("නැවුම් විය!")
            st.rerun()

    with st.expander("▸ 💬 සංවාද ඉතිහාසය", expanded=False):
        msg_cnt = len(st.session_state.get("messages", []))
        st.caption(f"සුරැකුණු පණිවිඩ: {msg_cnt} • stored_data/chat_history.json")
        if msg_cnt > 0:
            export_payload = json.dumps(
                [{"q": m.get("q", ""), "a": m.get("a", ""), "ts": m.get("ts", "")} for m in st.session_state.messages],
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8")
            st.download_button(
                "📤 History JSON බාගත කරන්න",
                data=export_payload,
                file_name="piriven_chat_history.json",
                mime="application/json",
                key="btn_export_hist",
                use_container_width=True,
            )
        if st.button("🗑️ History මකන්න", key="btn_clear_hist", use_container_width=True):
            st.session_state.messages = []
            st.session_state.pending_report = None
            clear_chat_history()
            st.rerun()

    with st.expander("▸ ➕ දත්ත ඇතුළත් කරන්න", expanded=False):
        img_uploads = st.file_uploader(
            "🖼️ ඡායාරූප:",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            key=f"up_imgs_sb_{st.session_state.k_img}",
        )
        if img_uploads:
            for f in img_uploads:
                save_uploaded_image(f)
            st.cache_data.clear()
            st.session_state.k_img += 1
            st.rerun()

        vid_uploads = st.file_uploader(
            "🎬 වීඩියෝ:",
            type=["mp4", "mov", "webm", "mkv"],
            accept_multiple_files=True,
            key=f"up_vids_sb_{st.session_state.k_vid}",
        )
        if vid_uploads:
            for f in vid_uploads:
                save_uploaded_video(f)
            st.cache_data.clear()
            st.session_state.k_vid += 1
            st.rerun()

        with st.expander("▸ 🔗 YouTube / Video Link", expanded=False):
            v_title_in = st.text_input("නම:", placeholder="වීඩියෝ නම", key="v_title_sb")
            v_url_in = st.text_input("URL:", placeholder="https://youtu.be/...", key="v_url_sb")
            if st.button("💾 Link සුරකින්න", key="btn_save_vid_link_sb", use_container_width=True):
                if add_video_link(v_title_in, v_url_in):
                    st.cache_data.clear()
                    st.success("සුරැකුණා!")
                    st.rerun()

        docs_uploads = st.file_uploader(
            "📄 ලිපි / චක්‍රලේඛ (PDF):",
            type=["pdf"],
            accept_multiple_files=True,
            key=f"up_docs_pdf_sb_{st.session_state.k_docs}",
        )
        if docs_uploads:
            for f in docs_uploads:
                save_uploaded_pdf(f, "docs")
            st.cache_data.clear()
            st.session_state.k_docs += 1
            st.rerun()

        prog_uploads = st.file_uploader(
            "📅 වැඩසටහන් (PDF):",
            type=["pdf"],
            accept_multiple_files=True,
            key=f"up_prog_pdf_sb_{st.session_state.k_prog}",
        )
        if prog_uploads:
            for f in prog_uploads:
                save_uploaded_pdf(f, "programs")
            st.cache_data.clear()
            st.session_state.k_prog += 1
            st.rerun()

        table_uploads = st.file_uploader(
            "📊 Excel / CSV:",
            type=["xlsx", "xls", "csv"],
            accept_multiple_files=True,
            key=f"up_tables_sb_{st.session_state.k_tbl}",
        )
        if table_uploads:
            for f in table_uploads:
                save_uploaded_table(f)
            st.cache_data.clear()
            st.session_state.k_tbl += 1
            st.rerun()

        with st.expander("▸ 📊 Google Sheets", expanded=False):
            sheet_title_in = st.text_input("Sheet නම:", placeholder="වාර විභාග", key="s_title_sb")
            sheet_url_in = st.text_input("Sheet URL:", placeholder="https://docs.google.com/spreadsheets/d/...", key="s_url_sb")
            if st.button("💾 Sheet සුරකින්න", key="btn_save_sheet_sb", use_container_width=True):
                if add_gsheet_item(sheet_title_in, sheet_url_in):
                    st.cache_data.clear()
                    st.success("සුරැකුණා!")
                    st.rerun()

        with st.expander("▸ 🌐 Websites", expanded=False):
            web_title_in = st.text_input("නම:", placeholder="නිවේදන", key="w_title_sb")
            web_url_in = st.text_input("URL:", placeholder="https://example.com", key="w_url_sb")
            if st.button("🌐 Scan කරන්න", key="btn_scan_web_sb", use_container_width=True, disabled=not is_online):
                with st.spinner("Scan වෙමින්..."):
                    ok, msg = save_scanned_website(web_title_in, web_url_in)
                if ok:
                    st.cache_data.clear()
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

        current_notes = load_notes_text()
        notes_box = st.text_area(
            "📝 සටහන්:",
            value=current_notes,
            height=75,
            placeholder="කාර්යාල සටහන්...",
            key="notes_box_sb",
        )
        if notes_box != current_notes:
            save_notes_text(notes_box)
            st.cache_data.clear()

    reg_now = load_registry_raw()
    total_files = (
        len(reg_now["images"])
        + len(reg_now["videos"])
        + len(reg_now["pdfs"])
        + len(reg_now["sheets"])
        + len(reg_now["websites"])
        + len(reg_now["tables"])
    )

    with st.expander(f"▸ 📁 ගබඩා කළ ෆයිල් ({total_files})", expanded=False):
        for im in reg_now["images"]:
            c1, c2 = st.columns([4, 1])
            c1.caption(f"🖼️ {im['orig_name']}")
            if c2.button("✕", key=f"del_sb_{im['id']}"):
                delete_image_item(im["id"])
                st.cache_data.clear()
                st.rerun()
        for vd in reg_now["videos"]:
            c1, c2 = st.columns([4, 1])
            c1.caption(f"🎬 {vd['orig_name']}")
            if c2.button("✕", key=f"del_sb_{vd['id']}"):
                delete_video_item(vd["id"])
                st.cache_data.clear()
                st.rerun()
        for p in reg_now["pdfs"]:
            c1, c2 = st.columns([4, 1])
            c1.caption(f"📄 {p['orig_name']}")
            if c2.button("✕", key=f"del_sb_{p['id']}"):
                delete_pdf_item(p["id"])
                st.cache_data.clear()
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
                st.cache_data.clear()
                st.rerun()
        for t in reg_now["tables"]:
            c1, c2 = st.columns([4, 1])
            c1.caption(f"📊 {t['orig_name']}")
            if c2.button("✕", key=f"del_sb_{t['id']}"):
                delete_table_item(t["id"])
                st.cache_data.clear()
                st.rerun()

    with st.expander("▸ 🎙️ කටහඬ සැකසුම්", expanded=False):
        st.selectbox("කටහඬ:", ["සමීර (පිරිමි)", "තිලිණි (කාන්තා)"], key="sb_voice_label")
        st.select_slider("වේගය:", ["-10%", "-6%", "0%", "+5%", "+10%"], value="+5%", key="sb_voice_rate")
        st.checkbox("Auto-TTS (හඬින් කියවන්න)", value=False, key="sb_auto_speak")

    return active_key


if "messages" not in st.session_state:
    st.session_state.messages = load_chat_history()
if "pending_report" not in st.session_state:
    st.session_state.pending_report = None

is_online = _is_online_client()

with st.sidebar:
    st.markdown("### 🤖 පිරිවෙන් AI")
    sidebar_key = render_sidebar_controls(is_online)

voice_label = st.session_state.get("sb_voice_label", "සමීර (පිරිමි)")
voice_id = "si-LK-SameeraNeural" if "සමීර" in voice_label else "si-LK-ThiliniNeural"
voice_pitch = "-2Hz" if "සමීර" in voice_label else "-1Hz"
voice_rate = st.session_state.get("sb_voice_rate", "+5%")
auto_speak = bool(st.session_state.get("sb_auto_speak", False))


@st.cache_data(ttl=1800, show_spinner=False)
def assemble_knowledge_cached(reg_json: str, api_key: str, notes_txt: str, online_flag: bool) -> dict:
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
        desc = describe_image_disk_cached(raw, im.get("mime", "image/png"), api_key, is_online=online_flag)
        return ("img", im, desc)

    def _job_video(vd: dict):
        if vd.get("type") == "file" and os.path.isfile(vd.get("path", "")):
            with open(vd["path"], "rb") as f:
                raw = f.read()
            desc = describe_video_disk_cached(raw, vd.get("mime", "video/mp4"), api_key, is_online=online_flag)
            return ("vid_file", vd, desc)
        if vd.get("type") == "link":
            return ("vid_link", vd, vd.get("url", ""))
        return None

    def _job_pdf(p: dict):
        if not os.path.isfile(p.get("path", "")):
            return None
        with open(p["path"], "rb") as f:
            txt, _ = read_pdf_bytes_fast(f.read(), api_key, is_online=online_flag)
        return ("pdf", p, txt)

    def _job_sheet(s: dict):
        if not online_flag:
            return ("sheet", s, pd.DataFrame())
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
                res = fut.result(timeout=12)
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
                    block = f"=== PDF: {p['orig_name']} ===\n{txt[:25000]}"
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
            web_chunks.append(f"=== Website: {w['title']} ===\n{w_txt[:12000]}")
            text_sources.append((f"Website: {w['title']}", w_txt))

    for t in reg.get("tables", []):
        if os.path.isfile(t.get("path", "")):
            for tf in read_table_file_cached(t["path"], t["orig_name"], os.path.getmtime(t["path"])):
                table_frames.append(tf)

    df_combined = pd.concat(table_frames, ignore_index=True) if table_frames else pd.DataFrame()
    if not df_combined.empty:
        df_combined["_search_blob"] = df_combined.fillna("").astype(str).agg(" | ".join, axis=1).str.lower()
        sample_cols = [c for c in df_combined.columns if c != "_search_blob"]
        sample_table_csv = df_combined[sample_cols].head(50).to_csv(index=False)
    else:
        sample_table_csv = ""

    notes_section = f"\n[සටහන්]: {notes_txt.strip()}" if notes_txt.strip() else ""

    return {
        "total_rows": len(df_combined),
        "sample_table_csv": sample_table_csv,
        "docs_text": ("\n\n".join(docs_chunks)[:20000]) + notes_section,
        "prog_text": "\n\n".join(prog_chunks)[:14000],
        "img_text": "\n\n".join(img_chunks)[:10000],
        "vid_text": "\n\n".join(vid_chunks)[:8000],
        "web_text": "\n\n".join(web_chunks)[:10000],
        "df_combined": df_combined,
        "text_sources": text_sources,
        "img_descriptions": img_descriptions,
        "pdf_texts": pdf_texts,
        "vid_descriptions": vid_descriptions,
    }


reg_active = load_registry_raw()
notes_active = load_notes_text()
api_key = sidebar_key or _get_secret("GEMINI_API_KEY", "") or st.session_state.get("runtime_api_key", "")

kb = assemble_knowledge_cached(json.dumps(reg_active, ensure_ascii=False), api_key, notes_active, is_online)
df_combined_tables: pd.DataFrame = kb["df_combined"]
all_text_sources: list[tuple[str, str]] = kb["text_sources"]


def build_system_instruction(targeted_matches: str = "") -> str:
    return f"""
ඔබ ශ්‍රී ලංකාවේ පිරිවෙනක කාර්යාල කටයුතු සඳහා සහාය වන වේගවත් සිංහල AI සහායකයෙකි.
ගෞරවයෙන්, පැහැදිලිව සහ කෙටියෙන් පිළිතුරු දෙන්න. අවසානයේ `[මූලාශ්‍රය: ...]` දමන්න.
මූලාශ්‍රවල නොමැති දෙයක් නම් එය දත්තවල නොමැති බව කියන්න.

වාර්තා PDF කිරීම:
පරිශීලකයා වාර්තාවක්, සාරාංශයක් හෝ ලැයිස්තුවක් ඉල්ලුවහොත් පිළිතුර අවසානයේ මෙසේ අසන්න:
"📄 **මෙම වාර්තාව PDF ගොනුවක් ලෙස සකස් කර දෙන්නද?** (ඔව් / හදන්න යැයි කියන්න)"

{targeted_matches[:12000]}

=== වගු දත්ත ===
{(kb["sample_table_csv"] or "නැත")[:6000]}

=== PDF ලේඛන සහ සටහන් ===
{(kb["docs_text"] or "නැත")[:8000]}

=== වැඩසටහන් PDF ===
{(kb["prog_text"] or "නැත")[:4000]}

=== ඡායාරූප ===
{(kb["img_text"] or "නැත")[:2500]}

=== වීඩියෝ ===
{(kb["vid_text"] or "නැත")[:1500]}

=== වෙබ් අඩවි ===
{(kb["web_text"] or "නැත")[:2000]}
"""


def handle_turn(user_text: str = "", audio_bytes: bytes = None, audio_mime: str = "audio/wav", attached_files=None):
    if not is_online:
        st.warning("ඔබ දැනට Offline සිටී. සුරැකුණු සංවාද සහ ගොනු බැලිය හැක; නව AI පිළිතුරු සඳහා අන්තර්ජාල සම්බන්ධතාව අවශ්‍යයි.")
        return

    if not api_key:
        st.warning("ඉහළ වම් ☰ බොත්තම ඔබා Gemini API Key එක ඇතුළත් කරන්න.")
        return

    if user_text and st.session_state.get("pending_report") and is_affirmative_pdf_reply(user_text):
        rep = st.session_state["pending_report"]
        pdf_bytes_out = generate_report_pdf_bytes(rep["title"], rep["content"])
        reply_msg = f"**{rep['title']}** PDF වාර්තාව සකස් කර ඇත."
        mp3_bytes = text_to_sinhala_audio_cached(reply_msg, voice_id, voice_rate, voice_pitch, is_online=is_online) if auto_speak else b""
        st.session_state.messages.append(
            {
                "id": uuid.uuid4().hex[:8],
                "ts": datetime.now().isoformat(timespec="seconds"),
                "q": user_text.strip(),
                "a": reply_msg,
                "mp3": mp3_bytes if isinstance(mp3_bytes, (bytes, bytearray)) and len(mp3_bytes) > 0 else b"",
                "mp3_path": "",
                "images": [],
                "pdfs": [],
                "videos": [],
                "generated_pdf": {"filename": f"piriven_report_{uuid.uuid4().hex[:5]}.pdf", "bytes": pdf_bytes_out},
            }
        )
        save_chat_history(st.session_state.messages)
        st.session_state["pending_report"] = None
        return

    client = get_gemini_client(api_key)

    contents = []
    for msg in st.session_state.messages[-4:]:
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
        else ("මෙම ගොනු විශ්ලේෂණය කර සිංහලෙන් විස්තර කරන්න." if attached_names else "ගබඩා කර ඇති දත්ත ඇසුරෙන් මෙම කටහඬ ප්‍රශ්නයට පිළිතුරු දෙන්න.")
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
            config=types.GenerateContentConfig(system_instruction=sys_prompt),
        )
        reply = (resp.text or "").strip() or "පිළිතුරක් සකස් කළ නොහැකි විය."
    except Exception as e:
        st.error(f"දෝෂයක් (ජාල/API): {e}")
        return

    report_triggers = ["වාර්තා", "වාර්තාව", "සාරාංශ", "ලැයිස්තු", "report", "summary", "pdf ගොනුවක් ලෙස"]
    if any(k in (user_text or "").lower() or k in reply.lower() for k in report_triggers):
        clean_body = re.sub(r"📄\s*\*\*මෙම වාර්තාව PDF.*$", "", reply, flags=re.MULTILINE).strip()
        st.session_state["pending_report"] = {
            "title": (user_text.strip()[:60] if user_text and user_text.strip() else "පිරිවෙන් කාර්යාල වාර්තාව"),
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

    mp3_bytes = text_to_sinhala_audio_cached(reply, voice_id, voice_rate, voice_pitch, is_online=is_online) if auto_speak else b""
    st.session_state.messages.append(
        {
            "id": uuid.uuid4().hex[:8],
            "ts": datetime.now().isoformat(timespec="seconds"),
            "q": display_q,
            "a": reply,
            "mp3": mp3_bytes if isinstance(mp3_bytes, (bytes, bytearray)) and len(mp3_bytes) > 0 else b"",
            "mp3_path": "",
            "images": matched["images"],
            "pdfs": matched["pdfs"],
            "videos": matched["videos"],
            "generated_pdf": None,
        }
    )
    save_chat_history(st.session_state.messages)


# ==========================================
# Fixed Top App Bar + Backdrop
# ==========================================
has_key_flag = "1" if api_key else "0"
if not is_online:
    status_cls = "offline"
    status_txt = "Offline"
elif api_key:
    status_cls = ""
    status_txt = "AI Ready"
else:
    status_cls = "off"
    status_txt = "Key Needed"

st.markdown(
    f"""
    <div id="piriven-backdrop" class="piriven-backdrop"></div>
    <div class="piriven-topbar">
        <div class="piriven-topbar-left">
            <button id="piriven-menu-btn" class="piriven-menu-btn" type="button" aria-label="Menu">☰</button>
            <div class="piriven-brand">
                <div class="piriven-brand-badge">🤖</div>
                <div class="piriven-title">පිරිවෙන් AI</div>
            </div>
        </div>
        <div id="piriven-net-badge" data-has-key="{has_key_flag}" class="piriven-status {status_cls}">{status_txt}</div>
    </div>
    <div id="piriven-offline-banner" class="offline-banner" style="display: {'none' if is_online else 'block'};">
        Offline mode: සුරැකුණු සංවාද සහ <code>stored_data/</code> ගොනු පමණක් පෙන්වයි.
    </div>
    """,
    unsafe_allow_html=True,
)

# ==========================================
# Main Screen: Greeting + Crash-Safe Chat
# ==========================================
if not st.session_state.messages:
    st.markdown(
        """
        <div class="piriven-hero">
            <div class="piriven-hero-title">ආයුබෝවන්</div>
            <div class="piriven-hero-sub">පහළ තීරුවෙන් අසන්න • ෆයිල් සහ සැකසුම් සඳහා ☰ ඔබන්න</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns(2)
    with c1:
        if st.button("📊 වගු සාරාංශය", key="chip_tbl", use_container_width=True, disabled=not is_online):
            handle_turn("සියලුම Google Sheets සහ වගු වල සාරාංශ වාර්තාවක් දෙන්න.")
            st.rerun()
    with c2:
        if st.button("📄 PDF සාරාංශය", key="chip_pdf", use_container_width=True, disabled=not is_online):
            handle_turn("ගබඩා කර ඇති PDF ලේඛනවල වැදගත් කරුණු සාරාංශ කරන්න.")
            st.rerun()

for idx, item in enumerate(st.session_state.messages):
    try:
        with st.chat_message("user", avatar="👤"):
            st.write(item.get("q", ""))
        with st.chat_message("assistant", avatar="🤖"):
            st.write(item.get("a", ""))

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
                    img_cols = st.columns(min(2, len(valid_imgs)))
                    for i_col, (im_name, im_bytes) in zip(img_cols, valid_imgs):
                        with i_col:
                            st.image(im_bytes, caption=im_name, use_container_width=True)

            if item.get("videos"):
                for vd_obj in item["videos"]:
                    st.write(f"**{vd_obj.get('orig_name', 'Video')}**")
                    p = vd_obj.get("path", "")
                    if vd_obj.get("type") == "file" and p and os.path.isfile(p):
                        try:
                            with open(p, "rb") as f_vid:
                                b_vid = f_vid.read()
                            if b_vid:
                                st.video(b_vid)
                        except Exception:
                            pass
                    elif vd_obj.get("url") and is_online:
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

            mp3_data = item.get("mp3")
            if isinstance(mp3_data, (bytes, bytearray)) and len(mp3_data) > 0:
                try:
                    st.audio(bytes(mp3_data), format="audio/mp3", autoplay=False)
                except Exception:
                    pass
    except Exception as err:
        st.caption(f"⚠️ පණිවිඩය පෙන්වීමේ දෝෂයක්: {err}")

if st.session_state.messages:
    if st.button("🔄 නව සංවාදයක්", key="btn_new_chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.pending_report = None
        clear_chat_history()
        st.rerun()

chat_submission = st.chat_input(
    "පිරිවෙන් AI වෙතින් අසන්න..." if is_online else "Offline • සුරැකුණු දත්ත පමණි",
    accept_file="multiple",
    file_type=["png", "jpg", "jpeg", "webp", "pdf"],
    accept_audio=True,
    disabled=not is_online,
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

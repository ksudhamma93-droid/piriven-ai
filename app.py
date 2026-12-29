<!DOCTYPE html>
<html lang="si">
<!--
════════════════════════════════════════════════════════════════════════
  🪷 පිරිවෙන් AI දැනුම් පද්ධතිය සහ සහායකයා — SINGLE FILE EDITION
  Hybrid RAG (Firestore + Google Search Grounding) · සිංහල UI
════════════════════════════════════════════════════════════════════════

  📋 SETUP (විනාඩි 10)

  1) Firebase project එකක් සාදන්න → console.firebase.google.com
     · Authentication → Email/Password  enable
     · Firestore Database → Production mode → create
     · Project settings → Web app → config copy කරන්න
     · පහත FIREBASE_CONFIG එකට paste කරන්න

  2) ඇඩ්මින් ගිණුම
     · Authentication → Users → Add user (ඊමේල් + මුරපදය)
     · UID copy කරන්න
     · Firestore → collection "admins" → doc id = UID → {email: "..."}

  3) Firestore Rules (Firebase Console → Rules)
     ────────────────────────────────────────
     rules_version = '2';
     service cloud.firestore {
       match /databases/{database}/documents {
         function isAdmin() {
           return request.auth != null
             && exists(/databases/$(database)/documents/admins/$(request.auth.uid));
         }
         match /documents/{docId} {
           allow read: if true;
           allow create, update, delete: if isAdmin();
         }
         match /admins/{uid} {
           allow read: if request.auth != null && request.auth.uid == uid;
           allow write: if false;
         }
         match /settings/public {
           allow read: if true;
           allow write: if isAdmin();
         }
       }
     }
     ────────────────────────────────────────

  4) Gemini API key — aistudio.google.com/apikey
     ඇඩ්මින් පැනලය → ⚙️ සැකසුම් → API Key එකට paste කරන්න

  5) GitHub Pages
     · ෆයිල් එක repo root එකට push කරන්න
     · Settings → Pages → Source: main / root → Save
     · https://<user>.github.io/<repo>/ ලෙස live වේ

  ⚠️ ආරක්ෂාව: API Key එක Firestore හි settings/public එකේ තියෙන නිසා
     දැනගත් කෙනෙකුට එය දැකිය හැක. ඒ නිසා —
     · Gemini API key එකක් වෙනම හදලා daily quota එක limit කරන්න
     · හෝ Cloudflare Worker proxy එකක් පාවිච්චි කරන්න (worker.js comment පහළ)
-->
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>පිරිවෙන් AI දැනුම් පද්ධතිය</title>

<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Sinhala:wght@400;500;600;700&display=swap" rel="stylesheet" />

<script src="https://cdn.jsdelivr.net/npm/@tailwindcss/browser@4"></script>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/dompurify@3/dist/purify.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/papaparse@5.4.1/papaparse.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js"></script>

<style>
  :root{
    --maroon-950:#2A0606; --maroon-900:#3F0A0A; --maroon-800:#5A1111;
    --maroon-700:#7A1C1C; --maroon-600:#9B2A2A;
    --gold-600:#A8861B; --gold-500:#C9A227; --gold-400:#E3BC55; --gold-300:#F3D98C;
    --cream-50:#FDFAF3; --cream-100:#F8F1E2; --cream-200:#EFE3C9;
  }
  *{ -webkit-tap-highlight-color: transparent; }
  html,body{ font-family:"Noto Sans Sinhala", system-ui, -apple-system, sans-serif; }
  body{ background:var(--cream-50); color:var(--maroon-900); }
  .nav-link{ display:inline-flex; align-items:center; gap:.4rem; padding:.5rem .9rem;
    border-radius:.75rem; font-size:.9rem; font-weight:500; color:var(--maroon-700); transition:.15s; }
  .nav-link:hover{ background:var(--cream-200); }
  .nav-link[aria-current="page"]{ background:var(--maroon-800); color:var(--cream-50); }
  .btn{ display:inline-flex; align-items:center; justify-content:center; gap:.45rem;
    padding:.6rem 1.1rem; border-radius:.75rem; font-weight:600; font-size:.9rem;
    cursor:pointer; border:none; transition:.15s; white-space:nowrap; }
  .btn-primary{ background:var(--maroon-800); color:var(--cream-50); }
  .btn-primary:hover{ background:var(--maroon-700); }
  .btn-gold{ background:var(--gold-500); color:var(--maroon-950); }
  .btn-gold:hover{ background:var(--gold-400); }
  .btn-ghost{ background:transparent; color:var(--maroon-700); border:1px solid var(--cream-200); }
  .btn-ghost:hover{ background:var(--cream-100); }
  .btn:disabled{ opacity:.5; cursor:not-allowed; }
  .field{ width:100%; padding:.65rem .85rem; border-radius:.7rem;
    border:1px solid var(--cream-200); background:#fff;
    font-family:inherit; font-size:.9rem; color:var(--maroon-900); }
  .field:focus{ outline:2px solid var(--gold-400); outline-offset:-1px; border-color:var(--gold-400); }
  .label{ display:block; font-size:.78rem; font-weight:600; color:var(--maroon-700); margin-bottom:.3rem; }
  .card{ background:#fff; border:1px solid var(--cream-200);
    border-radius:1rem; box-shadow:0 1px 2px rgba(42,6,6,.05); }
  .chip{ display:inline-flex; align-items:center; gap:.3rem;
    padding:.35rem .75rem; border-radius:999px; font-size:.78rem;
    background:var(--cream-100); color:var(--maroon-700);
    border:1px solid var(--cream-200); cursor:pointer; transition:.15s; }
  .chip:hover{ background:var(--cream-200); }
  .chip[aria-pressed="true"]{ background:var(--maroon-800); color:var(--cream-50); border-color:var(--maroon-800); }
  .md{ font-size:.95rem; line-height:1.75; }
  .md h1,.md h2,.md h3{ font-weight:700; color:var(--maroon-800); margin:1rem 0 .5rem; }
  .md h1{ font-size:1.25rem; } .md h2{ font-size:1.1rem; } .md h3{ font-size:1rem; }
  .md p{ margin:.5rem 0; }
  .md ul,.md ol{ margin:.5rem 0 .5rem 1.25rem; }
  .md ul{ list-style:disc; } .md ol{ list-style:decimal; }
  .md li{ margin:.2rem 0; }
  .md a{ color:var(--gold-600); text-decoration:underline; word-break:break-word; }
  .md code{ background:var(--cream-100); padding:.1rem .35rem; border-radius:.35rem; font-size:.85em; }
  .md pre{ background:var(--maroon-950); color:#f5e9d0; padding:.85rem; border-radius:.6rem; overflow-x:auto; }
  .md pre code{ background:transparent; color:inherit; padding:0; }
  .md blockquote{ border-left:3px solid var(--gold-400); padding-left:.75rem; color:var(--maroon-700); margin:.6rem 0; }
  .md table{ border-collapse:collapse; width:100%; font-size:.85rem; }
  .md th,.md td{ border:1px solid var(--cream-200); padding:.4rem .5rem; text-align:left; }
  .dots span{ display:inline-block; width:6px; height:6px; margin:0 2px; border-radius:50%;
    background:var(--gold-500); animation:bounce 1.2s infinite; }
  .dots span:nth-child(2){ animation-delay:.15s } .dots span:nth-child(3){ animation-delay:.3s }
  @keyframes bounce{ 0%,60%,100%{ transform:translateY(0); opacity:.4 } 30%{ transform:translateY(-4px); opacity:1 } }
  .toast{ animation:slideIn .25s ease-out; }
  @keyframes slideIn{ from{ transform:translateX(20px); opacity:0 } to{ transform:none; opacity:1 } }
  ::-webkit-scrollbar{ width:8px; height:8px; }
  ::-webkit-scrollbar-thumb{ background:var(--cream-200); border-radius:4px; }
  ::-webkit-scrollbar-thumb:hover{ background:var(--gold-300); }
</style>
</head>
<body class="min-h-screen antialiased">

<div id="setup-banner" class="hidden border-b-2 border-gold-500 bg-maroon-900 px-4 py-3 text-center text-sm text-cream-50">
  ⚠️ Firebase config එක <code class="rounded bg-black/30 px-1">FIREBASE_CONFIG</code> එකට ඇතුළත් කරන්න.
</div>

<header class="sticky top-0 z-40 border-b border-cream-200 bg-white/90 backdrop-blur">
  <div class="mx-auto flex max-w-7xl items-center gap-3 px-4 py-2.5">
    <a href="#/chat" class="flex items-center gap-2.5">
      <span class="grid h-10 w-10 place-items-center rounded-xl bg-maroon-800 text-lg shadow-sm">🪷</span>
      <span class="leading-tight">
        <span class="block text-[15px] font-bold text-maroon-900">පිරිවෙන් AI</span>
        <span class="hidden text-[11px] text-maroon-700/70 sm:block">දැනුම් පද්ධතිය සහ සහායකයා</span>
      </span>
    </a>
    <nav class="ml-auto hidden items-center gap-1 md:flex">
      <a href="#/chat" data-route="chat" class="nav-link">🤖 සහායකයා</a>
      <a href="#/library" data-route="library" class="nav-link">📚 පුස්තකාලය</a>
      <a href="#/admin" data-route="admin" class="nav-link">🔐 ඇඩ්මින්</a>
    </nav>
    <button id="nav-toggle" class="ml-auto rounded-lg p-2 text-maroon-800 md:hidden" aria-label="මෙනුව">☰</button>
  </div>
  <nav id="nav-mobile" class="hidden border-t border-cream-200 bg-white px-4 py-2 md:hidden">
    <a href="#/chat" data-route="chat" class="nav-link block">🤖 සහායකයා</a>
    <a href="#/library" data-route="library" class="nav-link block">📚 පුස්තකාලය</a>
    <a href="#/admin" data-route="admin" class="nav-link block">🔐 ඇඩ්මින්</a>
  </nav>
</header>

<main>
  <section id="view-chat" class="view mx-auto flex h-[calc(100dvh-65px)] max-w-4xl flex-col px-4">
    <div id="chat-scroll" class="flex-1 space-y-4 overflow-y-auto py-6"></div>
    <div class="border-t border-cream-200 bg-cream-50 pb-4 pt-3">
      <form id="chat-form" class="flex items-end gap-2">
        <textarea id="chat-input" rows="1" placeholder="ප්‍රශ්නයක් අසන්න… (උදා: 2026 ධර්ම පරීක්ෂණ චක්‍රලේඛයේ කරුණු මොනවද?)"
          class="field max-h-40 flex-1 resize-none"></textarea>
        <button type="submit" id="chat-send" class="btn btn-primary h-[46px] px-4">යවන්න ➤</button>
      </form>
      <div class="mt-2 flex flex-wrap items-center gap-3 text-xs text-maroon-700/80">
        <label class="flex cursor-pointer items-center gap-1.5">
          <input type="checkbox" id="web-toggle" class="accent-[#C9A227]" checked />
          🌐 වෙබ් සෙවුම (Google Search Grounding)
        </label>
        <span id="chat-status" class="text-maroon-700/60"></span>
      </div>
    </div>
  </section>

  <section id="view-library" class="view mx-auto hidden max-w-7xl px-4 py-8">
    <div class="mb-6">
      <h1 class="text-2xl font-bold text-maroon-900">📚 දත්ත පුස්තකාලය</h1>
      <p class="mt-1 text-sm text-maroon-700/80">චක්‍රලේඛ · විෂය නිර්දේශ · ගුරු මාර්ගෝපදේශ · නිවේදන</p>
    </div>
    <div class="card mb-5 p-4">
      <input id="lib-search" class="field mb-3" placeholder="🔍 මාතෘකාව, අන්තර්ගතය හෝ ටැග් අනුව සොයන්න…" />
      <div id="lib-cats" class="flex flex-wrap gap-2"></div>
    </div>
    <div id="lib-count" class="mb-3 text-sm text-maroon-700/70"></div>
    <div id="lib-grid" class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"></div>
  </section>

  <section id="view-admin" class="view mx-auto hidden max-w-6xl px-4 py-8">
    <div id="admin-root"></div>
  </section>
</main>

<div id="modal" class="fixed inset-0 z-50 hidden items-center justify-center bg-maroon-950/60 p-4 backdrop-blur-sm">
  <div class="card flex max-h-[85vh] w-full max-w-3xl flex-col overflow-hidden">
    <div id="modal-head" class="flex items-start justify-between gap-4 border-b border-cream-200 p-5"></div>
    <div id="modal-body" class="flex-1 overflow-y-auto p-5"></div>
    <div id="modal-foot" class="flex flex-wrap gap-2 border-t border-cream-200 p-4"></div>
  </div>
</div>

<div id="toasts" class="fixed bottom-4 right-4 z-[60] space-y-2"></div>

<script type="module">
import { initializeApp } from "https://www.gstatic.com/firebasejs/12.11.0/firebase-app.js";
import { getAuth, signInWithEmailAndPassword, signOut, onAuthStateChanged }
  from "https://www.gstatic.com/firebasejs/12.11.0/firebase-auth.js";
import { getFirestore, collection, doc, getDoc, getDocs, setDoc,
         updateDoc, deleteDoc, query, orderBy, limit, writeBatch, addDoc }
  from "https://www.gstatic.com/firebasejs/12.11.0/firebase-firestore.js";

/* ═══════════════════════════════════════════════
   ① CONFIG — මෙතන ඔබේ Firebase අගයන් දාන්න
   ═══════════════════════════════════════════════ */
const FIREBASE_CONFIG = {
  apiKey:            "YOUR_API_KEY",
  authDomain:        "YOUR_PROJECT.firebaseapp.com",
  projectId:         "YOUR_PROJECT",
  storageBucket:     "YOUR_PROJECT.appspot.com",
  messagingSenderId: "000000000000",
  appId:             "1:000000000000:web:xxxxxxxxxxxxxxxx"
};

const CATS = [
  { id:'circular', si:'චක්‍රලේඛ',        icon:'📜' },
  { id:'syllabus', si:'විෂය නිර්දේශ',      icon:'📘' },
  { id:'teacher',  si:'ගුරු මාර්ගෝපදේශ',   icon:'🧑‍🏫' },
  { id:'notice',   si:'නිවේදන',           icon:'📢' },
  { id:'exam',     si:'විභාග',            icon:'📝' },
  { id:'other',    si:'වෙනත්',            icon:'📦' },
];
const catOf = id => CATS.find(c => c.id === id) || CATS[CATS.length - 1];

const LS_DOCS = 'pirivena_docs_v1';
const LS_TTL  = 10 * 60 * 1000;

const SYSTEM_PROMPT = `ඔබ "පිරිවෙන් AI දැනුම් සහායකයා" — ශ්‍රී ලංකාවේ පිරිවෙන් අධ්‍යාපන පද්ධතිය පිළිබඳ විශේෂඥ AI සහායකයෙකි.

පිළිතුරු සපයන ක්‍රමය:
1. පළමුව "අභ්‍යන්තර දැනුම් මූලාශ්‍ර" පරීක්ෂා කරන්න. අදාළ තොරතුරු එහි ඇත්නම් එය පදනම් කරගෙන පිළිතුරු දෙන්න. එවිට අදාළ මූලාශ්‍ර අංකය [1], [2] ලෙස යෙදන්න.
2. අභ්‍යන්තර මූලාශ්‍රවල නොමැති හෝ නවතම තොරතුරු අවශ්‍ය නම් Google Search භාවිත කරන්න. වෙබ් අඩවියෙන් ලබාගත් තොරතුරු සඳහා අදාළ URL එක සඳහන් කරන්න.
3. මූලාශ්‍රයක් නොදැක්වීමෙන් තොරතුරු ඉදිරිපත් නොකරන්න. අනුමාන නොකරන්න.
4. පිළිතුර අවසානයේ "📚 මූලාශ්‍ර" කොටසක් දාන්න — අභ්‍යන්තර: [1] මාතෘකාව · වෙබ්: URL.

භාෂාව: සිංහල. සරල, පැහැදිලි, ව්‍යුහගත (මාතෘකා, බුලට් ලකුණු) ආකාරයෙන් ලියන්න.
නිල පාරිභාෂිත වචන (චක්‍රලේඛ, විෂය නිර්දේශ, පිරිවෙන්, සද්ධර්මාචාර්ය, ධර්මාචාර්ය, විභාග) නිවැරදිව භාවිත කරන්න.`;

/* ═══════════════════════════════════════════════
   ② HELPERS
   ═══════════════════════════════════════════════ */
const $  = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c]));

function toast(msg, type = 'ok') {
  const bg = type === 'err' ? 'bg-[#8B1A1A]' : type === 'warn' ? 'bg-[#A8861B]' : 'bg-maroon-800';
  const el = document.createElement('div');
  el.className = `toast ${bg} max-w-xs rounded-xl px-4 py-3 text-sm text-cream-50 shadow-lg`;
  el.textContent = msg;
  $('#toasts').appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; setTimeout(() => el.remove(), 250); }, 3500);
}

const fmtDate = iso => {
  if (!iso) return '';
  try { return new Date(iso).toLocaleDateString('si-LK', { year:'numeric', month:'short', day:'numeric' }); }
  catch { return String(iso).slice(0, 10); }
};

function renderMD(text) {
  if (!text) return '';
  let html = '';
  try { html = marked.parse(text, { breaks: true, gfm: true }); }
  catch { html = esc(text).replace(/\n/g, '<br>'); }
  return DOMPurify.sanitize(html);
}

/* ═══════════════════════════════════════════════
   ③ STATE
   ═══════════════════════════════════════════════ */
const state = {
  docs: [],
  publicSettings: { model: '', grounding: true, proxyUrl: '', geminiKey: '', siteName: 'පිරිවෙන් AI' },
  user: null,
  isAdmin: false,
  chat: [],
  busy: false,
  libCat: 'all',
  editingId: null,
};

let app, auth, db;

/* ═══════════════════════════════════════════════
   ④ FIREBASE BOOT
   ═══════════════════════════════════════════════ */
const configured = !FIREBASE_CONFIG.apiKey.startsWith('YOUR_');
if (!configured) {
  $('#setup-banner').classList.remove('hidden');
} else {
  app  = initializeApp(FIREBASE_CONFIG);
  auth = getAuth(app);
  db   = getFirestore(app);
}

/* ═══════════════════════════════════════════════
   ⑤ DATA LOADING
   ═══════════════════════════════════════════════ */
async function loadPublicSettings() {
  if (!db) return;
  try {
    const snap = await getDoc(doc(db, 'settings', 'public'));
    if (snap.exists()) Object.assign(state.publicSettings, snap.data());
  } catch (e) { console.warn('settings/public', e); }
}

async function loadDocs({ force = false } = {}) {
  if (!db) return;
  if (!force) {
    try {
      const c = JSON.parse(localStorage.getItem(LS_DOCS) || 'null');
      if (c && Date.now() - c.ts < LS_TTL && Array.isArray(c.docs)) {
        state.docs = c.docs; return;
      }
    } catch {}
  }
  const snap = await getDocs(query(collection(db, 'documents'), orderBy('createdAt', 'desc'), limit(2000)));
  state.docs = snap.docs.map(d => ({ id: d.id, ...d.data() }));
  try { localStorage.setItem(LS_DOCS, JSON.stringify({ ts: Date.now(), docs: state.docs })); } catch {}
}

function invalidateDocs() { try { localStorage.removeItem(LS_DOCS); } catch {} }

/* ═══════════════════════════════════════════════
   ⑥ ROUTING
   ═══════════════════════════════════════════════ */
function route() {
  const r = (location.hash.replace(/^#\/?/, '') || 'chat').split('?')[0];
  const view = ['chat', 'library', 'admin'].includes(r) ? r : 'chat';
  $$('.view').forEach(v => v.classList.add('hidden'));
  $('#view-' + view).classList.remove('hidden');
  $$('[data-route]').forEach(a =>
    a.setAttribute('aria-current', a.dataset.route === view ? 'page' : 'false'));
  $('#nav-mobile').classList.add('hidden');
  if (view === 'library') renderLibrary();
  if (view === 'admin')   renderAdmin();
  if (view === 'chat')    { renderChat(); setTimeout(() => $('#chat-input')?.focus(), 50); }
}

/* ═══════════════════════════════════════════════
   ⑦ RETRIEVAL (Hybrid RAG — internal part)
   ═══════════════════════════════════════════════ */
const STOP = new Set(['මොකද','මොනවද','කොහොමද','කීයද','කවුද','කොහෙද','කවදද','ගැන','සඳහා',
  'සහ','හෝ','නම්','යන','මේ','ඒ','මම','ඔයා','විස්තර','කියන්න','දෙන්න','පෙන්වන්න',
  'බලන්න','සියලු','හැම','the','is','are','was','were','a','an','of','to','in','on','at',
  'for','and','or','what','how','when','where','who','about','tell','me','give','show','list','please']);

function tokenize(q) {
  const raw = (q.toLowerCase().match(/[\u0D80-\u0DFF]{2,}|[a-z0-9]{2,}/g) || []);
  return [...new Set(raw.filter(w => !STOP.has(w)))].slice(0, 25);
}

function countOcc(hay, needle) {
  if (!needle) return 0;
  let n = 0, i = 0;
  while ((i = hay.indexOf(needle, i)) !== -1) { n++; i += needle.length; }
  return n;
}

function scoreDoc(d, terms) {
  const title = (d.title || '').toLowerCase();
  const body  = (d.content || '').toLowerCase();
  const tags  = (d.tags || []).join(' ').toLowerCase();
  let s = 0;
  for (const t of terms) {
    s += countOcc(title, t) * 8;
    s += countOcc(body, t)  * 2;
    s += countOcc(tags, t)  * 5;
  }
  return s;
}

function retrieveDocs(q, k = 6) {
  if (!state.docs.length) return [];
  const terms = tokenize(q);
  const scored = state.docs
    .map(d => ({ d, s: scoreDoc(d, terms) }))
    .filter(x => x.s > 0)
    .sort((a, b) => b.s - a.s)
    .slice(0, k);
  return scored.length ? scored.map(x => x.d) : state.docs.slice(0, 4);
}

/* ═══════════════════════════════════════════════
   ⑧ GEMINI LAYER
   ═══════════════════════════════════════════════ */
let _models = { key: '', list: null };

function modelRank(m) {
  if (m === 'gemini-flash-latest') return 0;
  if (/^gemini-3\.\d+-flash$/.test(m)) return 1;
  if (m === 'gemini-2.5-flash') return 2;
  if (m === 'gemini-2.0-flash') return 3;
  if (/flash/.test(m)) return 4;
  return 5;
}

async function getModelList() {
  const proxy = (state.publicSettings.proxyUrl || '').trim().replace(/\/$/, '');
  const key   = (state.publicSettings.geminiKey || '').trim();
  const ck    = proxy || key;
  if (_models.key === ck && _models.list) return _models.list;

  let list = [];
  try {
    const url = proxy
      ? `${proxy}/models`
      : `https://generativelanguage.googleapis.com/v1beta/models?key=${encodeURIComponent(key)}`;
    const r = await fetch(url);
    if (r.ok) {
      const data = await r.json();
      list = (data.models || [])
        .filter(m => (m.supportedGenerationMethods || []).includes('generateContent'))
        .map(m => m.name.replace(/^models\//, ''))
        .filter(n => !/embedding|aqa|imagen|veo|learnlm|tts|image/i.test(n));
    }
  } catch (e) { /* fallback below */ }

  if (!list.length) list = ['gemini-flash-latest','gemini-3.5-flash','gemini-2.5-flash','gemini-2.0-flash'];
  list.sort((a, b) => modelRank(a) - modelRank(b));
  const pinned = state.publicSettings.model;
  if (pinned && list.includes(pinned)) list = [pinned, ...list.filter(m => m !== pinned)];
  _models = { key: ck, list };
  return list;
}

function buildGeminiBody(question, docs, useWeb) {
  let ctx = '';
  docs.forEach((d, i) => {
    const meta = [
      d.docNo ? `අංකය: ${d.docNo}` : '',
      d.date ? `දිනය: ${d.date}` : '',
      catOf(d.category).si,
    ].filter(Boolean).join(' · ');
    ctx += `\n[${i + 1}] ${d.title}\n(${meta})\n${(d.content || '').slice(0, 12000)}\n`;
  });
  const userText = `### අභ්‍යන්තර දැනුම් මූලාශ්‍ර\n${ctx || '(නොමැත)\n'}\n### ප්‍රශ්නය\n${question}`;
  const body = {
    systemInstruction: { parts: [{ text: SYSTEM_PROMPT }] },
    contents: [{ role: 'user', parts: [{ text: userText }] }],
    generationConfig: { temperature: 0.25, topP: 0.9, maxOutputTokens: 8192 },
  };
  if (useWeb) body.tools = [{ google_search: {} }];
  return body;
}

async function* parseSSE(res) {
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const lines = buf.split('\n');
    buf = lines.pop() || '';
    for (let line of lines) {
      line = line.trim();
      if (!line.startsWith('data:')) continue;
      const payload = line.slice(5).trim();
      if (!payload || payload === '[DONE]') continue;
      let json;
      try { json = JSON.parse(payload); } catch { continue; }
      const cand = json.candidates?.[0];
      if (!cand) continue;
      const parts = cand.content?.parts || [];
      for (const p of parts) if (p.text) yield { text: p.text };
      if (cand.groundingMetadata) yield { meta: cand.groundingMetadata };
    }
  }
}

async function openStream(body) {
  const proxy = (state.publicSettings.proxyUrl || '').trim().replace(/\/$/, '');
  const key   = (state.publicSettings.geminiKey || '').trim();
  if (!proxy && !key) {
    throw new Error('Gemini API Key හෝ Proxy URL සකසා නැත. ඇඩ්මින් පැනලය → සැකසුම් වෙත යන්න.');
  }
  const models = await getModelList();
  let lastErr;
  for (const model of models) {
    try {
      const url = proxy
        ? `${proxy}/gemini?model=${encodeURIComponent(model)}&stream=1`
        : `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:streamGenerateContent?alt=sse&key=${encodeURIComponent(key)}`;
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const t = await res.text().catch(() => '');
        lastErr = new Error(`${model}: HTTP ${res.status} — ${t.slice(0, 200)}`);
        continue;
      }
      return { model, stream: parseSSE(res) };
    } catch (e) { lastErr = e; }
  }
  throw lastErr || new Error('Gemini වෙත සම්බන්ධ විය නොහැක');
}

/* ═══════════════════════════════════════════════
   ⑨ CHAT
   ═══════════════════════════════════════════════ */
function emptyChatHTML() {
  const chips = [
    '2026 ධර්ම පරීක්ෂණ චක්‍රලේඛයේ කරුණු මොනවද?',
    'පිරිවෙන් ගුරුවරයෙකුට අවශ්‍ය සුදුසුකම් මොනවද?',
    'අලුත්ම විෂය නිර්දේශය කවදා සිට ක්‍රියාත්මකද?',
    'පිරිවෙන් විභාග කාලසටහන',
  ];
  return `<div class="flex h-full flex-col items-center justify-center text-center">
    <div class="mb-4 grid h-16 w-16 place-items-center rounded-2xl bg-maroon-800 text-3xl shadow">🪷</div>
    <h1 class="text-xl font-bold text-maroon-900 sm:text-2xl">පිරිවෙන් AI සහායකයා</h1>
    <p class="mt-2 max-w-md text-sm leading-relaxed text-maroon-700/80">
      අභ්‍යන්තර දැනුම් ගබඩාව සහ නිල වෙබ් අඩවි එකට සසඳා සිංහලෙන් නිවැරදි පිළිතුරු ලබා දෙනවා.
      සෑම පිළිතුරකටම මූලාශ්‍ර සහිතයි.
    </p>
    <div class="mt-6 flex flex-wrap justify-center gap-2">
      ${chips.map(c => `<button data-action="suggest" data-q="${esc(c)}" class="chip">${esc(c)}</button>`).join('')}
    </div>
  </div>`;
}

function bubbleHTML(m) {
  if (m.role === 'user') {
    return `<div class="flex justify-end">
      <div class="max-w-[88%] rounded-2xl rounded-br-sm bg-maroon-800 px-4 py-2.5 text-[15px] leading-relaxed text-cream-50 shadow-sm">
        ${esc(m.content).replace(/\n/g, '<br>')}</div></div>`;
  }
  const body = m.pending && !m.content
    ? `<div class="dots py-1"><span></span><span></span><span></span></div>`
    : `<div class="md" ${m.pending ? 'id="stream-md"' : ''}>${renderMD(m.content)}</div>`;
  let cites = '';
  if (!m.pending) {
    const inner = (m.sources || []).length
      ? `<div class="mt-3 border-t border-cream-200 pt-3">
          <p class="mb-1.5 text-[11px] font-bold uppercase tracking-wide text-maroon-700">📚 අභ්‍යන්තර මූලාශ්‍ර</p>
          <div class="flex flex-wrap gap-1.5">
            ${m.sources.map((s, i) => `<button data-action="open-doc" data-id="${s.id}"
              class="chip">[${i + 1}] ${esc((s.title || '').slice(0, 42))}</button>`).join('')}
          </div></div>` : '';
    const web = (m.webSources || []).length
      ? `<div class="mt-2 border-t border-cream-200 pt-3">
          <p class="mb-1.5 text-[11px] font-bold uppercase tracking-wide text-maroon-700">🌐 වෙබ් මූලාශ්‍ර</p>
          <ul class="space-y-1">
            ${m.webSources.map(w => `<li class="truncate text-xs">
              <a href="${esc(w.uri)}" target="_blank" rel="noopener nofollow"
                 class="text-[#A8861B] underline">${esc(w.title || w.uri)}</a></li>`).join('')}
          </ul></div>` : '';
    cites = inner + web;
  }
  return `<div class="flex gap-2.5">
    <div class="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-gold-500/20 text-sm">🪷</div>
    <div class="card min-w-0 flex-1 px-4 py-3">${body}${cites}</div></div>`;
}

function renderChat() {
  const scroll = $('#chat-scroll');
  if (!state.chat.length) { scroll.innerHTML = emptyChatHTML(); return; }
  scroll.innerHTML = state.chat.map(bubbleHTML).join('');
  scroll.scrollTop = scroll.scrollHeight;
  $('#web-toggle').checked = state.publicSettings.grounding !== false;
}

async function sendMessage(text) {
  text = (text || '').trim();
  if (!text || state.busy) return;
  state.busy = true;
  $('#chat-send').disabled = true;
  $('#chat-input').value = '';
  $('#chat-input').style.height = 'auto';
  state.chat.push({ role: 'user', content: text });
  const msg = { role: 'assistant', content: '', sources: [], webSources: [], pending: true };
  state.chat.push(msg);
  renderChat();

  const useWeb = $('#web-toggle').checked;
  const statusEl = $('#chat-status');
  try {
    const docs = retrieveDocs(text);
    msg.sources = docs.map(d => ({ id: d.id, title: d.title || 'ලේඛනය' }));
    statusEl.textContent = `🔎 අභ්‍යන්තර මූලාශ්‍ර ${docs.length}ක් සොයාගත්තා…`;
    const body = buildGeminiBody(text, docs, useWeb);
    const { model, stream } = await openStream(body);
    statusEl.textContent = `🤖 ${model} — පිළිතුරු ලියමින්…`;
    const metaSeen = new Map();
    for await (const chunk of stream) {
      if (chunk.text) {
        msg.content += chunk.text;
        const el = $('#stream-md');
        if (el) { el.innerHTML = renderMD(msg.content); }
        const sc = $('#chat-scroll');
        sc.scrollTop = sc.scrollHeight;
      }
      if (chunk.meta?.groundingChunks) {
        for (const ch of chunk.meta.groundingChunks) {
          const w = ch.web;
          if (w?.uri && !metaSeen.has(w.uri)) metaSeen.set(w.uri, { uri: w.uri, title: w.title || w.uri });
        }
      }
    }
    msg.webSources = [...metaSeen.values()];
    if (!msg.content) msg.content = '⚠️ පිළිතුරක් ලැබුණේ නැත. නැවත උත්සාහ කරන්න.';
  } catch (e) {
    msg.content = '❌ **දෝෂය:** ' + (e.message || String(e));
  } finally {
    msg.pending = false;
    state.busy = false;
    $('#chat-send').disabled = false;
    statusEl.textContent = '';
    renderChat();
  }
}

/* ═══════════════════════════════════════════════
   ⑩ LIBRARY
   ═══════════════════════════════════════════════ */
function renderLibrary() {
  const q = ($('#lib-search')?.value || '').trim().toLowerCase();
  const cat = state.libCat;
  let list = state.docs;
  if (cat !== 'all') list = list.filter(d => (d.category || 'other') === cat);
  if (q) {
    list = list.filter(d =>
      ((d.title || '') + ' ' + (d.content || '') + ' ' + (d.tags || []).join(' '))
        .toLowerCase().includes(q));
  }
  const counts = {};
  state.docs.forEach(d => { const c = d.category || 'other'; counts[c] = (counts[c] || 0) + 1; });
  $('#lib-cats').innerHTML = [
    `<button class="chip" data-action="lib-cat" data-cat="all" aria-pressed="${cat === 'all'}">🗂️ සියල්ල (${state.docs.length})</button>`,
    ...CATS.map(c => `<button class="chip" data-action="lib-cat" data-cat="${c.id}" aria-pressed="${cat === c.id}">${c.icon} ${c.si} (${counts[c.id] || 0})</button>`)
  ].join('');
  $('#lib-count').textContent = `📄 ලේඛන ${list.length}ක් හමුවිය`;
  $('#lib-grid').innerHTML = list.length ? list.map(d => {
    const c = catOf(d.category);
    const snippet = (d.content || '').replace(/\s+/g, ' ').slice(0, 140);
    return `<article class="card flex flex-col p-4 transition hover:shadow-md">
      <div class="mb-2 flex items-center gap-2">
        <span class="rounded-lg bg-cream-100 px-2 py-0.5 text-[11px] font-semibold text-maroon-700">${c.icon} ${c.si}</span>
        <span class="ml-auto text-[11px] text-maroon-700/60">${fmtDate(d.date || d.createdAt)}</span>
      </div>
      <h3 class="mb-1 line-clamp-2 text-[15px] font-bold leading-snug text-maroon-900">${esc(d.title || 'මාතෘකාව නොමැත')}</h3>
      ${d.docNo ? `<p class="mb-1 text-[11px] text-maroon-700/70">අංකය: ${esc(d.docNo)}</p>` : ''}
      <p class="mb-3 line-clamp-3 flex-1 text-[13px] leading-relaxed text-maroon-700/80">${esc(snippet)}</p>
      <div class="flex gap-2">
        <button class="btn btn-primary flex-1 py-1.5 text-xs" data-action="open-doc" data-id="${d.id}">කියවන්න</button>
        ${d.pdfUrl ? `<a href="${esc(d.pdfUrl)}" target="_blank" rel="noopener" class="btn btn-ghost py-1.5 text-xs">📕 PDF</a>` : ''}
      </div>
    </article>`;
  }).join('') : `<div class="col-span-full py-16 text-center text-sm text-maroon-700/60">🔍 ගැලපෙන ලේඛන නොමැත.</div>`;
}

/* ═══════════════════════════════════════════════
   ⑪ DOC MODAL
   ═══════════════════════════════════════════════ */
function openDocModal(id) {
  const d = state.docs.find(x => x.id === id);
  if (!d) return;
  const c = catOf(d.category);
  $('#modal-head').innerHTML = `
    <div class="min-w-0">
      <span class="rounded-lg bg-cream-100 px-2 py-0.5 text-[11px] font-semibold text-maroon-700">${c.icon} ${c.si}</span>
      <h2 class="mt-2 text-lg font-bold leading-snug text-maroon-900">${esc(d.title || '')}</h2>
      <p class="mt-1 text-xs text-maroon-700/70">
        ${d.docNo ? 'අංකය: ' + esc(d.docNo) + ' · ' : ''}
        ${d.date ? 'දිනය: ' + esc(d.date) + ' · ' : ''}${fmtDate(d.createdAt)}
      </p>
    </div>
    <button class="btn btn-ghost px-3 py-1.5" data-action="close-modal">✕</button>`;
  $('#modal-body').innerHTML = `<div class="md">${renderMD(d.content || '(අන්තර්ගතය නොමැත)')}</div>`;
  $('#modal-foot').innerHTML = `
    ${d.pdfUrl ? `<a href="${esc(d.pdfUrl)}" target="_blank" rel="noopener" class="btn btn-gold">📕 PDF බාගන්න</a>` : ''}
    ${d.sourceUrl ? `<a href="${esc(d.sourceUrl)}" target="_blank" rel="noopener" class="btn btn-ghost">🔗 මූලාශ්‍ර වෙබ් අඩවිය</a>` : ''}
    <button class="btn btn-ghost" data-action="download-doc" data-id="${d.id}">⬇️ .md බාගන්න</button>
    <button class="btn btn-primary" data-action="ask-doc" data-id="${d.id}">💬 මේ ගැන අහන්න</button>`;
  const m = $('#modal');
  m.classList.remove('hidden'); m.classList.add('flex');
}

function closeModal() {
  const m = $('#modal');
  m.classList.add('hidden'); m.classList.remove('flex');
}

/* ═══════════════════════════════════════════════
   ⑫ ADMIN
   ═══════════════════════════════════════════════ */
function renderAdmin() {
  const root = $('#admin-root');
  if (!configured) {
    root.innerHTML = `<div class="card p-8 text-center text-sm text-maroon-700">Firebase config එක සකසා නැත.</div>`;
    return;
  }
  if (!state.user) {
    root.innerHTML = loginHTML();
    bindLogin();
    return;
  }
  if (!state.isAdmin) {
    root.innerHTML = `<div class="card mx-auto max-w-md p-8 text-center">
        <div class="mb-3 text-4xl">🚫</div>
        <h2 class="text-lg font-bold text-maroon-900">ඇඩ්මින් අවසර නැත</h2>
        <p class="mt-2 text-sm text-maroon-700/80">
          <code class="rounded bg-cream-100 px-1">${esc(state.user.email || '')}</code>
          ට ඇඩ්මින් අවසර නොමැත. Firestore හි <code class="rounded bg-cream-100 px-1">admins/{uid}</code> ලේඛනයක් සාදන්න.
        </p>
        <button class="btn btn-ghost mt-5" data-action="sign-out">🚪 ඉවත් වන්න</button>
      </div>`;
    return;
  }
  root.innerHTML = dashboardHTML();
  bindAdmin();
  renderAdminDocList();
  fillSettings();
}

function loginHTML() {
  return `<div class="card mx-auto max-w-md p-8">
    <div class="mb-5 text-center">
      <div class="mx-auto mb-3 grid h-14 w-14 place-items-center rounded-2xl bg-maroon-800 text-2xl">🔐</div>
      <h2 class="text-lg font-bold text-maroon-900">ඇඩ්මින් පිවිසුම</h2>
      <p class="mt-1 text-xs text-maroon-700/70">Firebase Authentication (Email / Password)</p>
    </div>
    <form id="login-form" class="space-y-3">
      <div><label class="label">ඊමේල්</label>
        <input id="login-email" type="email" class="field" required autocomplete="username" /></div>
      <div><label class="label">මුරපදය</label>
        <input id="login-pass" type="password" class="field" required autocomplete="current-password" /></div>
      <button type="submit" class="btn btn-primary w-full">පිවිසෙන්න</button>
      <p id="login-err" class="text-center text-xs text-[#8B1A1A]"></p>
    </form></div>`;
}

function bindLogin() {
  $('#login-form').addEventListener('submit', async e => {
    e.preventDefault();
    $('#login-err').textContent = '';
    try {
      await signInWithEmailAndPassword(auth, $('#login-email').value.trim(), $('#login-pass').value);
    } catch (err) {
      $('#login-err').textContent = 'පිවිසීම අසාර්ථකයි — ' + (err.code || err.message);
    }
  });
}

function dashboardHTML() {
  return `
  <div class="mb-6 flex flex-wrap items-center gap-3">
    <div>
      <h1 class="text-2xl font-bold text-maroon-900">🔐 ඇඩ්මින් පුවරුව</h1>
      <p class="text-xs text-maroon-700/70">${esc(state.user.email || '')}</p>
    </div>
    <button class="btn btn-ghost ml-auto" data-action="sign-out">🚪 ඉවත් වන්න</button>
  </div>

  <div class="mb-5 flex flex-wrap gap-2">
    <button class="chip" data-action="tab" data-tab="docs" aria-pressed="true">📝 දත්ත</button>
    <button class="chip" data-action="tab" data-tab="import" aria-pressed="false">📥 ආනයනය</button>
    <button class="chip" data-action="tab" data-tab="web" aria-pressed="false">🌐 වෙබ් අඩවි</button>
    <button class="chip" data-action="tab" data-tab="settings" aria-pressed="false">⚙️ සැකසුම්</button>
  </div>

  <div id="tab-docs" class="tab-panel">
    <div class="card mb-5 p-5">
      <h3 class="mb-4 text-base font-bold text-maroon-900" id="doc-form-title">✏️ නව ලේඛනයක්</h3>
      <form id="doc-form" class="space-y-3">
        <input type="hidden" id="doc-id" />
        <div class="grid gap-3 sm:grid-cols-2">
          <div><label class="label">මාතෘකාව *</label><input id="doc-title" class="field" required /></div>
          <div><label class="label">ප්‍රවර්ගය</label>
            <select id="doc-category" class="field">
              ${CATS.map(c => `<option value="${c.id}">${c.icon} ${c.si}</option>`).join('')}
            </select></div>
        </div>
        <div class="grid gap-3 sm:grid-cols-3">
          <div><label class="label">චක්‍රලේඛ අංකය</label><input id="doc-no" class="field" placeholder="උදා: 2026/12" /></div>
          <div><label class="label">දිනය</label><input id="doc-date" type="date" class="field" /></div>
          <div><label class="label">ටැග් (කොමාවෙන්)</label><input id="doc-tags" class="field" placeholder="ධර්ම පරීක්ෂණ, විභාග" /></div>
        </div>
        <div><label class="label">අන්තර්ගතය *</label>
          <textarea id="doc-content" class="field min-h-[160px] resize-y" required></textarea></div>
        <div class="grid gap-3 sm:grid-cols-2">
          <div><label class="label">PDF සබැඳිය (optional)</label>
            <input id="doc-pdf" class="field" placeholder="https://…/file.pdf" /></div>
          <div><label class="label">මූලාශ්‍ර වෙබ් අඩවිය (optional)</label>
            <input id="doc-source" class="field" placeholder="https://…" /></div>
        </div>
        <div class="flex flex-wrap gap-2 pt-1">
          <button type="submit" class="btn btn-primary">💾 සුරකින්න</button>
          <button type="button" class="btn btn-ghost" data-action="reset-form">↺ හිස් කරන්න</button>
        </div>
      </form>
    </div>

    <div class="card p-5">
      <h3 class="mb-4 text-base font-bold text-maroon-900">
        📋 ලේඛන ලැයිස්තුව <span id="doc-total" class="text-sm font-normal text-maroon-700/60"></span>
      </h3>
      <div class="overflow-x-auto">
        <table class="w-full text-left text-sm">
          <thead class="border-b border-cream-200 text-xs text-maroon-700/70">
            <tr><th class="py-2 pr-3">මාතෘකාව</th><th class="py-2 pr-3">ප්‍රවර්ගය</th>
                <th class="py-2 pr-3">මූලාශ්‍රය</th><th class="py-2 pr-3">දිනය</th>
                <th class="py-2 text-right">ක්‍රියා</th></tr>
          </thead>
          <tbody id="admin-doc-list"></tbody>
        </table>
      </div>
    </div>
  </div>

  <div id="tab-import" class="tab-panel hidden space-y-5">
    <div class="card p-5">
      <h3 class="mb-1 text-base font-bold text-maroon-900">📄 CSV / Google Sheet</h3>
      <p class="mb-3 text-xs text-maroon-700/70">
        තීරු නම්: <code>title</code>, <code>content</code>, <code>category</code>,
        <code>docNo</code>, <code>date</code>, <code>pdfUrl</code>, <code>tags</code> (සිංහල නම් — මාතෘකාව, අන්තර්ගතය — ද වැඩ කරයි)
      </p>
      <div class="grid gap-3 sm:grid-cols-2">
        <div><label class="label">CSV ගොනුව</label>
          <input id="csv-file" type="file" accept=".csv,text/csv" class="field" /></div>
        <div><label class="label">හෝ Google Sheet Published CSV URL</label>
          <div class="flex gap-2">
            <input id="csv-url" class="field" placeholder="https://docs.google.com/spreadsheets/…/pub?output=csv" />
            <button class="btn btn-ghost" data-action="load-csv-url">ලබාගන්න</button>
          </div></div>
      </div>
      <p id="csv-info" class="mt-3 text-xs text-maroon-700/80"></p>
      <button class="btn btn-primary mt-3" data-action="import-csv" disabled id="csv-import-btn">💾 ඇතුළත් කරන්න</button>
    </div>

    <div class="card p-5">
      <h3 class="mb-1 text-base font-bold text-maroon-900">📕 PDF ගොනුවකින් පෙළ උපුටා ගැනීම</h3>
      <p class="mb-3 text-xs text-maroon-700/70">PDF.js මඟින් බ්‍රවුසරයේම අකුරු කියවනවා (server එකක් අවශ්‍ය නැත).</p>
      <input id="pdf-file" type="file" accept="application/pdf" class="field" />
      <p id="pdf-info" class="mt-3 text-xs text-maroon-700/80"></p>
      <button class="btn btn-primary mt-3" data-action="import-pdf" disabled id="pdf-import-btn">💾 ඇතුළත් කරන්න</button>
    </div>
  </div>

  <div id="tab-web" class="tab-panel hidden space-y-5">
    <div class="card p-5">
      <h3 class="mb-1 text-base font-bold text-maroon-900">🌐 වෙබ් අඩවියකින් තොරතුරු ලබාගැනීම</h3>
      <p class="mb-3 text-xs text-maroon-700/70">
        උදා: <code>https://www.moe.gov.lk/…</code> · <code>https://www.doenets.lk/…</code> · <code>https://pirivena.moe.gov.lk/…</code>
      </p>
      <div class="grid gap-3 sm:grid-cols-3">
        <div class="sm:col-span-2"><label class="label">URL</label>
          <input id="site-url" class="field" placeholder="https://…" /></div>
        <div><label class="label">මාතෘකාව (optional)</label>
          <input id="site-title" class="field" /></div>
      </div>
      <div class="mt-3 flex gap-2">
        <button class="btn btn-primary" data-action="scrape-url">📥 ලබාගන්න</button>
        <span id="site-info" class="self-center text-xs text-maroon-700/80"></span>
      </div>
    </div>
  </div>

  <div id="tab-settings" class="tab-panel hidden space-y-5">
    <div class="card p-5">
      <h3 class="mb-4 text-base font-bold text-maroon-900">⚙️ සැකසුම්</h3>
      <div class="space-y-4">
        <div>
          <label class="label">Gemini API Key</label>
          <input id="set-key" type="password" class="field" placeholder="AIza…" />
          <p class="mt-1 text-[11px] text-maroon-700/60">
            💡 <code>aistudio.google.com/apikey</code> වෙතින් ලබාගන්න. daily quota limit කරන ලද key එකක් පාවිච්චි කරන්න.
          </p>
        </div>
        <div>
          <label class="label">Cloudflare Worker Proxy URL (optional — වඩාත් ආරක්ෂිතයි)</label>
          <input id="set-proxy" class="field" placeholder="https://pirivena-ai.workers.dev" />
          <p class="mt-1 text-[11px] text-maroon-700/60">
            මෙය සකසා ඇත්නම්, API key එක worker එකේ ආරක්ෂිතව තියෙනවා.
          </p>
        </div>
        <div class="grid gap-3 sm:grid-cols-2">
          <div><label class="label">Model (හිස් නම් auto-select)</label>
            <input id="set-model" class="field" placeholder="gemini-flash-latest" /></div>
          <div class="flex items-end">
            <label class="flex cursor-pointer items-center gap-2 text-sm">
              <input id="set-grounding" type="checkbox" class="accent-[#C9A227]" checked />
              🌐 Google Search Grounding සක්‍රීය
            </label></div>
        </div>
        <div class="flex flex-wrap gap-2 pt-1">
          <button class="btn btn-primary" data-action="save-settings">💾 සුරකින්න</button>
          <button class="btn btn-ghost" data-action="test-gemini">🧪 සම්බන්ධතාවය පරීක්ෂා කරන්න</button>
        </div>
        <p id="set-info" class="text-xs text-maroon-700/80"></p>
      </div>
    </div>
  </div>`;
}

function renderAdminDocList() {
  const tb = $('#admin-doc-list');
  if (!tb) return;
  $('#doc-total').textContent = `(${state.docs.length})`;
  tb.innerHTML = state.docs.slice(0, 200).map(d => `<tr class="border-b border-cream-100">
    <td class="max-w-[280px] truncate py-2 pr-3 font-medium">${esc(d.title || '')}</td>
    <td class="py-2 pr-3 text-xs">${catOf(d.category).icon} ${catOf(d.category).si}</td>
    <td class="py-2 pr-3 text-xs text-maroon-700/70">${esc(d.source || 'manual')}</td>
    <td class="py-2 pr-3 text-xs text-maroon-700/70">${fmtDate(d.date || d.createdAt)}</td>
    <td class="py-2 text-right">
      <button class="chip" data-action="edit-doc" data-id="${d.id}">✏️</button>
      <button class="chip" data-action="delete-doc" data-id="${d.id}">🗑</button>
    </td></tr>`).join('') ||
    `<tr><td colspan="5" class="py-8 text-center text-sm text-maroon-700/60">ලේඛන නොමැත</td></tr>`;
}

function resetDocForm() {
  $('#doc-form').reset();
  $('#doc-id').value = '';
  $('#doc-form-title').textContent = '✏️ නව ලේඛනයක්';
  state.editingId = null;
}

function loadDocIntoForm(id) {
  const d = state.docs.find(x => x.id === id);
  if (!d) return;
  state.editingId = id;
  $('#doc-id').value = id;
  $('#doc-title').value = d.title || '';
  $('#doc-category').value = d.category || 'other';
  $('#doc-no').value = d.docNo || '';
  $('#doc-date').value = (d.date || '').slice(0, 10);
  $('#doc-tags').value = (d.tags || []).join(', ');
  $('#doc-content').value = d.content || '';
  $('#doc-pdf').value = d.pdfUrl || '';
  $('#doc-source').value = d.sourceUrl || '';
  $('#doc-form-title').textContent = '✏️ ලේඛනය සංස්කරණය';
  $('#doc-form').scrollIntoView({ behavior: 'smooth', block: 'center' });
}

async function saveDocForm(e) {
  e.preventDefault();
  const id = $('#doc-id').value;
  const payload = {
    title:     $('#doc-title').value.trim(),
    category:  $('#doc-category').value,
    docNo:     $('#doc-no').value.trim(),
    date:      $('#doc-date').value,
    tags:      $('#doc-tags').value.split(',').map(s => s.trim()).filter(Boolean),
    content:   $('#doc-content').value.trim(),
    pdfUrl:    $('#doc-pdf').value.trim(),
    sourceUrl: $('#doc-source').value.trim(),
    updatedAt: new Date().toISOString(),
  };
  if (!payload.title || !payload.content) { toast('මාතෘකාව සහ අන්තර්ගතය අවශ්‍යයි', 'err'); return; }
  try {
    if (id) {
      await updateDoc(doc(db, 'documents', id), payload);
      toast('✅ යාවත්කාලීන විය');
    } else {
      await addDoc(collection(db, 'documents'), {
        ...payload, source: 'manual', createdAt: new Date().toISOString(),
      });
      toast('✅ එකතු විය');
    }
    invalidateDocs();
    await loadDocs({ force: true });
    resetDocForm();
    renderAdminDocList();
  } catch (err) { toast('❌ ' + err.message, 'err'); }
}

async function deleteDocById(id) {
  if (!confirm('මෙම ලේඛනය මකා දැමීමට අවශ්‍යද?')) return;
  try {
    await deleteDoc(doc(db, 'documents', id));
    invalidateDocs();
    await loadDocs({ force: true });
    renderAdminDocList();
    toast('🗑 මකා දැමුවා');
  } catch (e) { toast('❌ ' + e.message, 'err'); }
}

/* ═══════════════════════════════════════════════
   ⑬ INGESTION
   ═══════════════════════════════════════════════ */
const PROXIES = [
  u => `https://r.jina.ai/${u}`,
  u => `https://api.allorigins.win/raw?url=${encodeURIComponent(u)}`,
  u => u,
];

async function fetchText(url, timeout = 60000) {
  let lastErr;
  for (const build of PROXIES) {
    try {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), timeout);
      const r = await fetch(build(url), { signal: ctrl.signal });
      clearTimeout(timer);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const text = await r.text();
      if (text && text.length > 30) return text;
    } catch (e) { lastErr = e; }
  }
  throw lastErr || new Error('ලබාගත නොහැක');
}

function stripHTML(html) {
  const doc = new DOMParser().parseFromString(html, 'text/html');
  doc.querySelectorAll('script,style,nav,footer,header,aside,noscript').forEach(n => n.remove());
  return (doc.body?.innerText || '').replace(/\n{3,}/g, '\n\n').trim();
}

function normalizeKey(k) { return String(k).toLowerCase().replace(/[\s_-]/g, ''); }

const FIELD_ALIASES = {
  title:   ['title','මාතෘකාව','name','නම','subject','විෂය','heading'],
  content: ['content','අන්තර්ගතය','description','විස්තර','details','text','body','විස්තරය'],
  category:['category','ප්‍රවර්ගය','type','වර්ගය'],
  docNo:   ['docno','අංකය','number','ref','reference','refno','යොමුව'],
  date:    ['date','දිනය','published','publisheddate'],
  pdfUrl:  ['pdfurl','pdf','link','සබැඳිය','file'],
  tags:    ['tags','ටැග්','keywords','tag'],
};

function findField(obj, aliases) {
  const keys = Object.keys(obj);
  for (const a of aliases) {
    const hit = keys.find(k => normalizeKey(k) === normalizeKey(a));
    if (hit) return obj[hit];
  }
  return undefined;
}

function rowsToDocPayloads(rows) {
  return rows.map(row => {
    const values = Object.values(row).filter(v => v !== '' && v != null);
    if (!values.length) return null;
    let title = String(findField(row, FIELD_ALIASES.title) ?? values[0] ?? '').trim();
    let content = findField(row, FIELD_ALIASES.content);
    if (content == null || String(content).trim() === '') {
      content = Object.entries(row).map(([k, v]) => `${k}: ${v}`).join('\n');
    }
    const rawCat = String(findField(row, FIELD_ALIASES.category) ?? '').toLowerCase();
    const cat = CATS.find(c => c.id === rawCat || rawCat.includes(c.si) || rawCat.includes(c.id)) || CATS[CATS.length - 1];
    const tagsRaw = findField(row, FIELD_ALIASES.tags);
    const tags = tagsRaw ? String(tagsRaw).split(/[,;|]/).map(s => s.trim()).filter(Boolean) : [];
    return {
      title: title || 'ලේඛනය',
      content: String(content).trim(),
      category: cat.id,
      docNo: String(findField(row, FIELD_ALIASES.docNo) ?? ''),
      date: String(findField(row, FIELD_ALIASES.date) ?? '').slice(0, 10),
      pdfUrl: String(findField(row, FIELD_ALIASES.pdfUrl) ?? ''),
      tags,
      source: 'csv',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };
  }).filter(Boolean);
}

async function batchInsert(payloads) {
  let inserted = 0;
  for (let i = 0; i < payloads.length; i += 400) {
    const batch = writeBatch(db);
    payloads.slice(i, i + 400).forEach(p => batch.set(doc(collection(db, 'documents')), p));
    await batch.commit();
    inserted += Math.min(400, payloads.length - i);
  }
  invalidateDocs();
  await loadDocs({ force: true });
  return inserted;
}

let csvPayloads = [];

function handleCsvText(text, label) {
  const parsed = Papa.parse(text.trim(), { header: true, skipEmptyLines: true });
  if (parsed.errors.length && !parsed.data.length) { toast('CSV කියවීමේ දෝෂයක්', 'err'); return; }
  csvPayloads = rowsToDocPayloads(parsed.data);
  $('#csv-info').textContent = `📊 ${label}: පේළි ${parsed.data.length} → ලේඛන ${csvPayloads.length}ක්`;
  $('#csv-import-btn').disabled = csvPayloads.length === 0;
}

async function importPdfFile(file) {
  const buf = await file.arrayBuffer();
  const pdf = await pdfjsLib.getDocument({ data: buf }).promise;
  let text = '';
  for (let i = 1; i <= pdf.numPages; i++) {
    const page = await pdf.getPage(i);
    const tc = await page.getTextContent();
    let pageText = '';
    for (const item of tc.items) pageText += item.str + (item.hasEOL ? '\n' : '');
    text += `\n--- පිටුව ${i} ---\n${pageText}\n`;
  }
  return { text: text.trim(), pages: pdf.numPages };
}

async function scrapeAndSave(url, titleOverride = '') {
  const raw = await fetchText(url);
  let text = raw;
  let title = titleOverride;
  if (/^Title:\s/m.test(raw.slice(0, 500))) {
    const m = raw.match(/^Title:\s*(.+)$/m);
    if (m && !title) title = m[1].trim();
  }
  if (raw.trim().startsWith('<')) {
    const doc = new DOMParser().parseFromString(raw, 'text/html');
    if (!title) title = doc.querySelector('title')?.textContent?.trim() || url;
    text = stripHTML(raw);
  }
  if (!title) title = url;
  text = text.slice(0, 60000);
  await addDoc(collection(db, 'documents'), {
    title, content: text, category: 'notice',
    docNo: '', date: '', tags: ['වෙබ්'],
    pdfUrl: '', sourceUrl: url,
    source: 'web', createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  });
  invalidateDocs();
  await loadDocs({ force: true });
  return { title, chars: text.length };
}

/* ═══════════════════════════════════════════════
   ⑭ SETTINGS SAVE / TEST
   ═══════════════════════════════════════════════ */
function fillSettings() {
  $('#set-proxy').value = state.publicSettings.proxyUrl || '';
  $('#set-model').value = state.publicSettings.model || '';
  $('#set-grounding').checked = state.publicSettings.grounding !== false;
  $('#set-key').value = state.publicSettings.geminiKey || '';
}

async function saveSettings() {
  try {
    await setDoc(doc(db, 'settings', 'public'), {
      proxyUrl:  $('#set-proxy').value.trim(),
      model:     $('#set-model').value.trim(),
      grounding: $('#set-grounding').checked,
      geminiKey: $('#set-key').value.trim(),
      siteName:  state.publicSettings.siteName || 'පිරිවෙන් AI',
    }, { merge: true });
    Object.assign(state.publicSettings, {
      proxyUrl:  $('#set-proxy').value.trim(),
      model:     $('#set-model').value.trim(),
      grounding: $('#set-grounding').checked,
      geminiKey: $('#set-key').value.trim(),
    });
    _models = { key: '', list: null };
    toast('✅ සැකසුම් සුරකින ලදී');
  } catch (e) { toast('❌ ' + e.message, 'err'); }
}

async function testGemini() {
  const el = $('#set-info');
  el.textContent = '⏳ පරීක්ෂා කරමින්…';
  try {
    _models = { key: '', list: null };
    const models = await getModelList();
    el.textContent = `✅ Models ${models.length}ක් හමුවිය. ප්‍රථමයා: ${models[0]}`;
  } catch (e) { el.textContent = '❌ ' + e.message; }
}

/* ═══════════════════════════════════════════════
   ⑮ EVENT DELEGATION
   ═══════════════════════════════════════════════ */
document.addEventListener('click', async e => {
  const el = e.target.closest('[data-action]');
  if (!el) return;
  const { action, id } = el.dataset;
  switch (action) {
    case 'suggest':
      $('#chat-input').value = el.dataset.q;
      $('#chat-form').requestSubmit();
      break;
    case 'open-doc': openDocModal(id); break;
    case 'close-modal': closeModal(); break;
    case 'download-doc': {
      const d = state.docs.find(x => x.id === id);
      if (!d) break;
      const md = `# ${d.title}\n\n${d.date ? 'දිනය: ' + d.date + '\n' : ''}${d.docNo ? 'අංකය: ' + d.docNo + '\n' : ''}\n${d.content}`;
      const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = (d.title || 'document').replace(/[^\w\u0D80-\u0DFF]+/g, '_') + '.md';
      a.click();
      break;
    }
    case 'ask-doc': {
      const d = state.docs.find(x => x.id === id);
      closeModal();
      location.hash = '#/chat';
      setTimeout(() => {
        $('#chat-input').value = `"${d?.title || ''}" ගැන විස්තර කියන්න`;
        $('#chat-input').focus();
      }, 200);
      break;
    }
    case 'lib-cat': state.libCat = el.dataset.cat; renderLibrary(); break;
    case 'sign-out': await signOut(auth); break;
    case 'tab': {
      $$('[data-action="tab"]').forEach(b => b.setAttribute('aria-pressed', b === el ? 'true' : 'false'));
      $$('.tab-panel').forEach(p => p.classList.add('hidden'));
      $('#tab-' + el.dataset.tab).classList.remove('hidden');
      break;
    }
    case 'reset-form': resetDocForm(); break;
    case 'edit-doc': loadDocIntoForm(id); break;
    case 'delete-doc': await deleteDocById(id); break;
    case 'load-csv-url': {
      const url = $('#csv-url').value.trim();
      if (!url) { toast('URL එකක් දෙන්න', 'warn'); break; }
      el.disabled = true; el.textContent = '⏳…';
      try {
        const text = await fetchText(url);
        handleCsvText(text, 'Google Sheet');
      } catch (err) { toast('❌ ' + err.message, 'err'); }
      el.disabled = false; el.textContent = 'ලබාගන්න';
      break;
    }
    case 'import-csv': {
      if (!csvPayloads.length) break;
      el.disabled = true; el.textContent = '⏳ ඇතුළත් කරමින්…';
      try {
        const n = await batchInsert(csvPayloads);
        toast(`✅ ලේඛන ${n}ක් ඇතුළත් විය`);
        csvPayloads = [];
        $('#csv-info').textContent = '';
        renderAdminDocList();
      } catch (err) { toast('❌ ' + err.message, 'err'); }
      el.disabled = false; el.textContent = '💾 ඇතුළත් කරන්න';
      break;
    }
    case 'import-pdf': {
      const file = $('#pdf-file').files?.[0];
      if (!file) break;
      el.disabled = true; el.textContent = '⏳ උපුටා ගනිමින්…';
      try {
        const { text, pages } = await importPdfFile(file);
        if (text.length < 50) throw new Error('PDF එකේ පෙළක් හමු නොවීය (scan කළ PDF ද?)');
        await addDoc(collection(db, 'documents'), {
          title: file.name.replace(/\.pdf$/i, ''),
          content: text, category: 'other', docNo: '', date: '',
          tags: [], pdfUrl: '', sourceUrl: '',
          source: 'pdf', createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
        });
        invalidateDocs();
        await loadDocs({ force: true });
        toast(`✅ PDF එකෙන් අකුරු ${text.length.toLocaleString()} (පිටු ${pages}) ඇතුළත් විය`);
        $('#pdf-info').textContent = '';
        renderAdminDocList();
      } catch (err) { toast('❌ ' + err.message, 'err'); }
      el.disabled = false; el.textContent = '💾 ඇතුළත් කරන්න';
      break;
    }
    case 'scrape-url': {
      const url = $('#site-url').value.trim();
      if (!url) { toast('URL එකක් දෙන්න', 'warn'); break; }
      el.disabled = true; el.textContent = '⏳ ලබාගනිමින්…';
      $('#site-info').textContent = '';
      try {
        const res = await scrapeAndSave(url, $('#site-title').value.trim());
        $('#site-info').textContent = `✅ "${res.title}" — අකුරු ${res.chars.toLocaleString()}`;
        $('#site-url').value = ''; $('#site-title').value = '';
        renderAdminDocList();
      } catch (err) { $('#site-info').textContent = '❌ ' + err.message; }
      el.disabled = false; el.textContent = '📥 ලබාගන්න';
      break;
    }
    case 'save-settings': await saveSettings(); break;
    case 'test-gemini': await testGemini(); break;
  }
});

/* ═══════════════════════════════════════════════
   ⑯ BINDINGS
   ═══════════════════════════════════════════════ */
function bindAdmin() {
  const form = $('#doc-form');
  if (form) form.addEventListener('submit', saveDocForm);
  const csvFile = $('#csv-file');
  if (csvFile) csvFile.addEventListener('change', async () => {
    const f = csvFile.files?.[0];
    if (!f) return;
    handleCsvText(await f.text(), f.name);
  });
  const pdfFile = $('#pdf-file');
  if (pdfFile) pdfFile.addEventListener('change', async () => {
    const f = pdfFile.files?.[0];
    if (!f) return;
    $('#pdf-info').textContent = '⏳ PDF කියවමින්…';
    try {
      const { text, pages } = await importPdfFile(f);
      $('#pdf-info').textContent = `📕 ${f.name} — පිටු ${pages}, අකුරු ${text.length.toLocaleString()}`;
      $('#pdf-import-btn').disabled = text.length < 50;
    } catch (e) {
      $('#pdf-info').textContent = '❌ ' + e.message;
      $('#pdf-import-btn').disabled = true;
    }
  });
}

/* ═══════════════════════════════════════════════
   ⑰ BOOT
   ═══════════════════════════════════════════════ */
async function boot() {
  if (window.marked) marked.setOptions({ breaks: true, gfm: true });
  if (window.DOMPurify) {
    DOMPurify.addHook('afterSanitizeAttributes', node => {
      if (node.tagName === 'A') {
        node.setAttribute('target', '_blank');
        node.setAttribute('rel', 'noopener nofollow');
      }
    });
  }
  if (window.pdfjsLib) {
    pdfjsLib.GlobalWorkerOptions.workerSrc =
      'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
  }
  $('#nav-toggle').addEventListener('click', () => $('#nav-mobile').classList.toggle('hidden'));
  window.addEventListener('hashchange', route);
  const form  = $('#chat-form');
  const input = $('#chat-input');
  form.addEventListener('submit', e => { e.preventDefault(); sendMessage(input.value); });
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
  });
  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 160) + 'px';
  });
  $('#lib-search').addEventListener('input', renderLibrary);
  $('#modal').addEventListener('click', e => { if (e.target.id === 'modal') closeModal(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });

  if (configured) {
    onAuthStateChanged(auth, async user => {
      state.user = user;
      state.isAdmin = false;
      if (user) {
        try {
          const s = await getDoc(doc(db, 'admins', user.uid));
          state.isAdmin = s.exists();
        } catch (e) { console.warn(e); }
        _models = { key: '', list: null };
      }
      if (location.hash.startsWith('#/admin')) renderAdmin();
    });
  }
  await loadPublicSettings();
  try { await loadDocs(); } catch (e) { console.warn('docs', e); }
  route();
}

boot();
</script>

<!--
════════════════════════════════════════════════════════════════════════
  OPTIONAL: Cloudflare Worker proxy (worker.js) — ආරක්ෂාව වැඩි කිරීමට
════════════════════════════════════════════════════════════════════════

  Deploy:  npm i -g wrangler && wrangler login
           wrangler init pirivena-ai  →  worker.js එකට paste
           wrangler secret put GEMINI_API_KEY  →  key එක paste
           wrangler deploy

  ලැබෙන URL එක (https://pirivena-ai.<sub>.workers.dev) ඇඩ්මින්
  සැකසුම් වල "Proxy URL" එකට දාන්න. එවිට API Key එක බ්‍රවුසරයට
  නොයයි — Firestore එකේ settings/public හි geminiKey හිස් කරන්න පුළුවන්.

  ────────────────────────────────────────────────────────────────────
  // worker.js
  const CORS = {
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Headers': 'Content-Type',
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
  };
  const BASE = 'https://generativelanguage.googleapis.com/v1beta';
  export default {
    async fetch(request, env) {
      const url = new URL(request.url);
      if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
      if (!env.GEMINI_API_KEY) return json({ error: 'GEMINI_API_KEY secret missing' }, 500);
      try {
        if (url.pathname === '/models' && request.method === 'GET') {
          const r = await fetch(`${BASE}/models?key=${env.GEMINI_API_KEY}`);
          return new Response(await r.text(), { status: r.status,
            headers: { 'Content-Type': 'application/json', ...CORS } });
        }
        if (url.pathname === '/gemini' && request.method === 'POST') {
          const model = url.searchParams.get('model') || 'gemini-flash-latest';
          const stream = url.searchParams.get('stream') === '1';
          if (!/^[a-zA-Z0-9._-]+$/.test(model)) return json({ error: 'invalid model' }, 400);
          const upstream = stream
            ? `${BASE}/models/${model}:streamGenerateContent?alt=sse&key=${env.GEMINI_API_KEY}`
            : `${BASE}/models/${model}:generateContent?key=${env.GEMINI_API_KEY}`;
          const r = await fetch(upstream, { method: 'POST',
            headers: { 'Content-Type': 'application/json' }, body: await request.text() });
          if (stream && r.body) return new Response(r.body, { status: r.status,
            headers: { 'Content-Type': 'text/event-stream; charset=utf-8',
                       'Cache-Control': 'no-cache', ...CORS } });
          return new Response(await r.text(), { status: r.status,
            headers: { 'Content-Type': 'application/json', ...CORS } });
        }
        return json({ error: 'Not found' }, 404);
      } catch (e) { return json({ error: String(e) }, 500); }
    }
  };
  function json(obj, status = 200) {
    return new Response(JSON.stringify(obj), { status,
      headers: { 'Content-Type': 'application/json', ...CORS } });
  }
  ────────────────────────────────────────────────────────────────────
-->
</body>
</html>

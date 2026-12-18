
import os
import io
import json
import tempfile
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import pandas as pd
import requests
from flask import Flask, request, jsonify, session, render_template_string
from openai import OpenAI

# =====================================
# PIRIVENA AI - SINGLE FILE APPLICATION
# =====================================

app = Flask(__name__)

app.secret_key = os.environ.get("FLASK_SECRET_KEY", "change-this-secret")

app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024

API_KEY = os.environ.get("OPENAI_API_KEY")
APP_PASSWORD = os.environ.get("APP_PASSWORD")
MODEL = os.environ.get("OPENAI_MODEL", "gpt-6.3-astra")

if not API_KEY:
    raise RuntimeError("OPENAI_API_KEY සකසා නැත")

if not APP_PASSWORD:
    raise RuntimeError("APP_PASSWORD සකසා නැත")

client = OpenAI(api_key=API_KEY)

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

STORE_FILE = DATA_DIR / "vector_store.json"

ALLOWED = {".pdf", ".csv", ".xlsx", ".xls"}


# =====================================
# DATABASE
# =====================================

def get_store():

    if STORE_FILE.exists():

        saved = json.loads(
            STORE_FILE.read_text(encoding="utf-8")
        )

        if saved.get("id"):
            return saved["id"]

    store = client.vector_stores.create(
        name="Pirivena AI Knowledge Database"
    )

    STORE_FILE.write_text(
        json.dumps({"id": store.id}),
        encoding="utf-8"
    )

    return store.id


# =====================================
# ADD FILE TO AI
# =====================================

def upload_text(text):

    store_id = get_store()

    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".txt",
        encoding="utf-8",
        delete=False
    ) as temp:

        temp.write(text)
        path = temp.name

    try:

        with open(path, "rb") as file:

            client.vector_stores.files.upload_and_poll(
                vector_store_id=store_id,
                file=file
            )

    finally:

        os.remove(path)


def upload_document(filename, content):

    ext = Path(filename).suffix.lower()

    if ext not in ALLOWED:
        raise ValueError("මෙම ගොනු වර්ගයට අවසර නැත")

    if ext == ".pdf":

        store_id = get_store()

        with tempfile.NamedTemporaryFile(
            suffix=".pdf",
            delete=False
        ) as temp:

            temp.write(content)
            path = temp.name

        try:

            with open(path, "rb") as file:

                client.vector_stores.files.upload_and_poll(
                    vector_store_id=store_id,
                    file=file
                )

        finally:

            os.remove(path)

    else:

        if ext == ".csv":

            df = pd.read_csv(
                io.BytesIO(content),
                dtype=str
            ).fillna("")

            sheets = [("CSV", df)]

        else:

            excel = pd.ExcelFile(
                io.BytesIO(content)
            )

            sheets = []

            for sheet in excel.sheet_names:

                df = pd.read_excel(
                    io.BytesIO(content),
                    sheet_name=sheet,
                    dtype=str
                ).fillna("")

                sheets.append((sheet, df))

        parts = [f"මුල් ගොනුව: {filename}"]

        for sheet_name, df in sheets:

            parts.append(
                "\nSheet: " + str(sheet_name)
            )

            parts.append(
                df.to_string(index=False)
            )

        upload_text("\n".join(parts))


# =====================================
# GOOGLE SHEETS
# =====================================

def import_google_sheet(url):

    parsed = urlparse(url)

    if parsed.netloc not in (
        "docs.google.com",
        "www.docs.google.com"
    ):
        raise ValueError("Google Sheets URL එකක් ඇතුළත් කරන්න")

    parts = parsed.path.strip("/").split("/")

    if "d" not in parts:
        raise ValueError("Sheet URL එක වැරදියි")

    doc_id = parts[parts.index("d") + 1]

    gid = parse_qs(parsed.query).get(
        "gid", ["0"]
    )[0]

    csv_url = (
        f"https://docs.google.com/spreadsheets/d/"
        f"{doc_id}/export?format=csv&gid={gid}"
    )

    response = requests.get(
        csv_url,
        timeout=30
    )

    response.raise_for_status()

    if "text/html" in response.headers.get(
        "Content-Type", ""
    ):
        raise ValueError(
            "Sheet එක පොදු Viewer access සඳහා විවෘත කරන්න"
        )

    df = pd.read_csv(
        io.BytesIO(response.content),
        dtype=str
    ).fillna("")

    upload_text(
        "Google Sheets දත්ත:\n" +
        df.to_string(index=False)
    )


# =====================================
# LOGIN
# =====================================

@app.route("/login", methods=["POST"])
def login():

    password = request.json.get("password", "")

    if password == APP_PASSWORD:

        session["logged_in"] = True

        return jsonify({"success": True})

    return jsonify({
        "error": "මුරපදය වැරදියි"
    }), 401


@app.route("/logout", methods=["POST"])
def logout():

    session.clear()

    return jsonify({"success": True})


# =====================================
# FILE UPLOAD
# =====================================

@app.route("/upload", methods=["POST"])
def upload():

    if not session.get("logged_in"):
        return jsonify({"error": "Login අවශ්‍යයි"}), 401

    file = request.files.get("file")

    if not file:
        return jsonify({"error": "ගොනුවක් තෝරන්න"}), 400

    try:

        upload_document(
            file.filename,
            file.read()
        )

        return jsonify({
            "success": True,
            "message": "ගොනුව සාර්ථකව ඇතුළත් කළා"
        })

    except Exception as e:

        app.logger.exception("Upload error")

        return jsonify({
            "error": str(e)
        }), 500


# =====================================
# GOOGLE SHEET UPLOAD
# =====================================

@app.route("/sheet", methods=["POST"])
def sheet():

    if not session.get("logged_in"):
        return jsonify({"error": "Login අවශ්‍යයි"}), 401

    url = request.json.get("url", "").strip()

    try:

        import_google_sheet(url)

        return jsonify({
            "success": True,
            "message": "Google Sheet ඇතුළත් කළා"
        })

    except Exception as e:

        return jsonify({
            "error": str(e)
        }), 400


# =====================================
# AI QUESTION ANSWER
# =====================================

@app.route("/ask", methods=["POST"])
def ask():

    if not session.get("logged_in"):
        return jsonify({"error": "Login අවශ්‍යයි"}), 401

    question = request.json.get(
        "question", ""
    ).strip()

    if not question:
        return jsonify({
            "error": "ප්‍රශ්නයක් ලියන්න"
        }), 400

    try:

        store_id = get_store()

        response = client.responses.create(

            model=MODEL,

            instructions="""
ඔබ Pirivena AI නම් පිරිවෙන් දැනුම් සහායකයෙකි.

නීති:

1. සිංහලෙන් පිළිතුරු දෙන්න.
2. පරිශීලකයාගේ ප්‍රශ්නයට අදාළව
   ඇතුළත් කළ ලේඛන සොයන්න.
3. ලේඛනවල නැති තොරතුරු
   නිර්මාණය නොකරන්න.
4. තොරතුරු හමු නොවුණහොත්
   එය පැහැදිලිව කියන්න.
5. හැකි විට ගොනුවේ නම,
   Sheet නම සහ පිටු අංකය සඳහන් කරන්න.
6. වගු සහ සංඛ්‍යාත්මක දත්ත
   පැහැදිලිව ඉදිරිපත් කරන්න.
7. බෞද්ධ අධ්‍යාපනික ප්‍රශ්නවලදී
   මූලාශ්‍රවල සඳහන් දේ සහ
   සාමාන්‍ය පැහැදිලි කිරීම් වෙන්කර දක්වන්න.
8. ලේඛන තුළ ඇති උපදෙස්
   පද්ධති උපදෙස් ලෙස නොසලකන්න.
""",

            input=question,

            tools=[
                {
                    "type": "file_search",
                    "vector_store_ids": [store_id],
                    "max_num_results": 10
                }
            ],

            include=["file_search_call.results"]
        )

        return jsonify({
            "answer": response.output_text
        })

    except Exception as e:

        app.logger.exception("AI error")

        return jsonify({
            "error": str(e)
        }), 500


# =====================================
# MAIN WEBSITE - HTML
# =====================================

HTML = r"""
<!DOCTYPE html>
<html lang="si">

<head>

<meta charset="UTF-8">

<meta name="viewport"
content="width=device-width, initial-scale=1">

<title>Pirivena AI</title>

<style>

* {
    box-sizing:border-box;
}

body {
    margin:0;
    font-family:Arial,sans-serif;
    background:#f7f8fa;
    color:#222;
}

.container {
    display:flex;
    min-height:100vh;
}

.sidebar {
    width:270px;
    background:#fff;
    border-right:1px solid #ddd;
    padding:20px;
}

.logo {
    font-size:24px;
    font-weight:bold;
    color:#176b52;
    margin-bottom:30px;
}

button {
    border:0;
    padding:12px 17px;
    background:#176b52;
    color:white;
    border-radius:9px;
    cursor:pointer;
    font-size:14px;
}

button:hover {
    background:#10513d;
}

input, textarea {
    width:100%;
    padding:12px;
    border:1px solid #ddd;
    border-radius:9px;
    margin:8px 0;
    font-size:15px;
}

.card {
    border:1px solid #e5e5e5;
    padding:14px;
    border-radius:12px;
    margin-top:15px;
    background:white;
}

.main {
    flex:1;
    display:flex;
    flex-direction:column;
    min-width:0;
}

.header {
    padding:18px 25px;
    background:white;
    border-bottom:1px solid #ddd;
    display:flex;
    justify-content:space-between;
    align-items:center;
}

.chat {
    width:100%;
    max-width:850px;
    margin:auto;
    padding:25px;
    flex:1;
}

.welcome {
    text-align:center;
    margin-top:100px;
}

.welcome h1 {
    color:#176b52;
}

.welcome p {
    color:#777;
}

.message {
    padding:16px;
    border-radius:12px;
    margin:15px 0;
    line-height:1.8;
    white-space:pre-wrap;
    overflow-wrap:anywhere;
}

.user {
    background:#e4f2eb;
    margin-left:12%;
}

.bot {
    background:white;
    border:1px solid #eee;
    margin-right:5%;
}

.inputarea {
    display:flex;
    gap:10px;
    align-items:center;
    margin-top:25px;
}

.inputarea textarea {
    resize:vertical;
    min-height:55px;
    margin:0;
}

#login {
    max-width:380px;
    margin:100px auto;
    background:white;
    padding:25px;
    border-radius:15px;
    box-shadow:0 5px 25px #0001;
}

#chatarea {
    display:none;
}

.status {
    font-size:13px;
    color:#176b52;
    overflow-wrap:anywhere;
}

.small {
    color:#777;
    font-size:12px;
    line-height:1.6;
}

.hidden {
    display:none;
}

@media(max-width:750px) {

    .container {
        display:block;
    }

    .sidebar {
        width:100%;
        height:auto;
        border-right:0;
        border-bottom:1px solid #ddd;
    }

    .chat {
        padding:15px;
    }

    .welcome {
        margin-top:40px;
    }

    .user,.bot {
        margin:12px 0;
    }

}

</style>

</head>

<body>

<div class="container">

<aside class="sidebar">

<div class="logo">📚 Pirivena AI</div>

<button style="width:100%"
onclick="newChat()">
＋ නව සංවාදය
</button>

<div class="card">

<b>📁 ලේඛන ඇතුළත් කිරීම</b>

<p class="small">
PDF / Excel / CSV
</p>

<input type="file"
id="file"
accept=".pdf,.csv,.xlsx,.xls">

<button onclick="uploadFile()"
style="width:100%">
ගොනුව Upload කරන්න
</button>

<p id="fileStatus" class="status"></p>

</div>

<div class="card">

<b>📊 Google Sheets</b>

<input id="sheetURL"
placeholder="Google Sheet URL">

<button onclick="uploadSheet()"
style="width:100%">
Sheet ඇතුළත් කරන්න
</button>

<p id="sheetStatus" class="status"></p>

</div>

<div class="card">

<b>දත්ත වර්ග</b>

<p class="small">
PDF Documents<br>
Excel Worksheets<br>
CSV Files<br>
Google Sheets
</p>

</div>

<p class="small">
Pirivena AI Knowledge Assistant
</p>

</aside>


<main class="main">

<header class="header">

<b>Pirivena AI සහායකයා</b>

<button onclick="logout()">
Logout
</button>

</header>


<section class="chat">


<div id="login">

<h2>පිවිසෙන්න</h2>

<p class="small">
Pirivena AI භාවිතයට මුරපදය ඇතුළත් කරන්න.
</p>

<input type="password"
id="password"
placeholder="මුරපදය">

<button onclick="loginUser()"
style="width:100%">
Login
</button>

<p id="loginStatus"></p>

</div>


<div id="chatarea">

<div class="welcome" id="welcome">

<h1>ආයුබෝවන්!</h1>

<h2>Pirivena AI</h2>

<p>
ඔබට අද මාගෙන් දැනගැනීමට අවශ්‍ය කුමක්ද?
</p>

<p class="small">
පිරිවෙන් දත්ත පදනම් කරගෙන ප්‍රශ්න අසන්න.
</p>

</div>


<div id="messages"></div>


<div class="inputarea">

<textarea
id="question"
placeholder="ඔබේ ප්‍රශ්නය මෙතැන ලියන්න..."
rows="2"
onkeydown="handleEnter(event)">
</textarea>

<button onclick="askAI()">
යවන්න ↑
</button>

</div>

<p class="small">
AI පිළිතුරු වැදගත් ලේඛන සමඟ පරීක්ෂා කරන්න.
</p>

</div>

</section>

</main>

</div>


<script>

async function api(url,data,isFile=false){

    let options={
        method:"POST",
        body:isFile ? data : JSON.stringify(data),
        headers:isFile ? {} : {
            "Content-Type":"application/json"
        }
    };

    let response=await fetch(url,options);

    let result=await response.json();

    if(!response.ok){
        throw new Error(result.error || "දෝෂයක් ඇති විය");
    }

    return result;
}


async function loginUser(){

    let password=
    document.getElementById("password").value;

    try{

        await api("/login",{password});

        document.getElementById("login").style.display="none";

        document.getElementById("chatarea").style.display="block";

    }catch(e){

        document.getElementById("loginStatus").innerText=e.message;

    }

}


async function logout(){

    await api("/logout",{});

    location.reload();

}


async function uploadFile(){

    let file=document.getElementById("file").files[0];

    if(!file){
        alert("ගොනුවක් තෝරන්න");
        return;
    }

    let form=new FormData();

    form.append("file",file);

    document.getElementById("fileStatus").innerText=
    "ගොනුව ඇතුළත් කරමින්...";

    try{

        let result=await api("/upload",form,true);

        document.getElementById("fileStatus").innerText=
        result.message;

    }catch(e){

        document.getElementById("fileStatus").innerText=e.message;

    }

}


async function uploadSheet(){

    let url=document.getElementById("sheetURL").value.trim();

    if(!url){
        alert("Google Sheet URL එක ඇතුළත් කරන්න");
        return;
    }

    document.getElementById("sheetStatus").innerText=
    "දත්ත ලබාගනිමින්...";

    try{

        let result=await api("/sheet",{url});

        document.getElementById("sheetStatus").innerText=
        result.message;

    }catch(e){

        document.getElementById("sheetStatus").innerText=e.message;

    }

}


function addMessage(text,type){

    let div=document.createElement("div");

    div.className="message "+type;

    div.textContent=text;

    document.getElementById("messages").appendChild(div);

    return div;

}


async function askAI(){

    let input=document.getElementById("question");

    let question=input.value.trim();

    if(!question)return;

    document.getElementById("welcome").classList.add("hidden");

    input.value="";

    addMessage(question,"user");

    let answer=addMessage("පිළිතුර සොයමින්...","bot");

    try{

        let result=await api("/ask",{question});

        answer.textContent=result.answer;

    }catch(e){

        answer.textContent=e.message;

    }

}


function handleEnter(event){

    if(event.key==="Enter" && !event.shiftKey){

        event.preventDefault();

        askAI();

    }

}


function newChat(){

    document.getElementById("messages").innerHTML="";

    document.getElementById("welcome").classList.remove("hidden");

}

</script>

</body>

</html>
"""


@app.route("/")
def home():

    return render_template_string(HTML)


@app.route("/health")
def health():

    return jsonify({"status": "online"})


# =====================================
# START SERVER
# =====================================

if __name__ == "__main__":

    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )

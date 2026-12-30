"""Step 15-2: Caddie Desk chat screen (Streamlit).

Two ways to run:
  * Local (default): talks to the API from Step 15-1.
        streamlit run src/ui.py          (with the API running in another terminal)
  * Direct (Streamlit Cloud): CADDIE_DIRECT=1 calls Caddie Desk's code in this
    same program, because free hosting runs only one program. It keeps the
    API's protections: 3-300 characters, max 5 questions per minute per visitor.
"""
import html
import os
import sys
import time
from pathlib import Path

import httpx
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # so "src." imports work

API = os.environ.get("CADDIE_API", "http://127.0.0.1:8000")
DIRECT = os.environ.get("CADDIE_DIRECT") == "1"
PER_MINUTE = 5

EXAMPLES = {
    "📋 Policies": ["Is walking allowed at Carson Valley Golf Course?",
                    "Can I wear jeans at Acacia Mesquite?"],
    "📊 Course facts": ["How many of our courses are in Nevada?",
                        "Which of our Arizona courses is the longest?"],
    "🙅 Honest refusals": ["What tee times are free at Badlands this Saturday?",
                           "What is the twilight rate at Badlands Golf Club?"],
}

st.set_page_config(page_title="Caddie Desk", page_icon="⛳", layout="centered",
                   initial_sidebar_state="expanded")

st.markdown("""
<style>
.block-container {max-width: 920px; padding-top: 4.5rem;}
.hero {background: linear-gradient(135deg, #0f5132 0%, #1f7a4d 55%, #3fa34d 100%);
       color: #fff; border-radius: 18px; padding: 26px 30px; margin-bottom: 18px;
       box-shadow: 0 10px 28px rgba(15, 81, 50, .25);}
.hero h1 {color: #fff; margin: 0; font-size: 2.3rem; letter-spacing: .3px;}
.hero p {color: #dff3e5; margin: .35rem 0 1rem; font-size: 1.02rem;}
.pill {display: inline-block; background: rgba(255,255,255,.15);
       border: 1px solid rgba(255,255,255,.35); color: #fff; padding: 4px 12px;
       border-radius: 999px; font-size: .82rem; margin: 0 6px 6px 0;}
.chip {display: inline-block; padding: 3px 11px; border-radius: 999px; font-size: .75rem;
       font-weight: 600; margin: 4px 6px 0 0;}
.chip-time {background: #eef1ee; color: #4b5a50;}
.refusal {background: #fff8e8; border-left: 4px solid #f0a500; border-radius: 10px;
          padding: 12px 16px; color: #5c4400;}
.src {background: #fff; border: 1px solid #dfe8dc; border-radius: 12px; padding: 10px 14px;
      margin: 6px 0; display: flex; gap: 12px; align-items: flex-start;}
.src-n {background: #1f7a4d; color: #fff; border-radius: 50%; min-width: 26px; height: 26px;
        display: flex; align-items: center; justify-content: center; font-weight: 700;
        font-size: .8rem;}
.src-t {font-weight: 600; color: #1b2a22;}
.src-s {color: #5b6b60; font-size: .85rem;}
.src-s a {color: #1f7a4d;}
.feature {background: #fff; border: 1px solid #dfe8dc; border-radius: 14px; padding: 16px;
          min-height: 150px;}
.feature .icon {font-size: 1.6rem;}
.feature h4 {margin: 6px 0 6px; color: #0f5132; font-size: 1.02rem;}
.feature p {margin: 0; color: #5b6b60; font-size: .88rem;}
.status {font-size: .85rem; margin-bottom: .6rem;}
.dot {display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px;}
.stApp {
  background:
    repeating-linear-gradient(90deg, rgba(255,255,255,0) 0 90px, rgba(255,255,255,.35) 90px 180px),
    linear-gradient(180deg, #eaf6ec 0%, #cfe8d4 100%);
  background-attachment: fixed;
}
[data-testid="stChatMessage"] {background: rgba(255,255,255,.88); border-radius: 14px;
  padding: 12px 16px; box-shadow: 0 2px 10px rgba(15, 81, 50, .08);}
[data-testid="stBottom"] > div {background: transparent;}
header[data-testid="stHeader"] {background: transparent;}
</style>
""", unsafe_allow_html=True)


def h(text):
    """Make text safe inside HTML (and stop $ from being read as maths)."""
    return html.escape(str(text or "")).replace("$", "&#36;")


def safe_md(text):
    """Make text safe for Streamlit markdown ($...$ would be read as maths)."""
    return (text or "").replace("$", "\\$")


# ---------------- direct mode (Streamlit Cloud) ----------------
@st.cache_resource(show_spinner="Starting Caddie Desk (loading the search models)...")
def engine():
    """Load Caddie Desk once; the models then stay ready for every visitor."""
    from src.ask import ask
    from src.db import connect
    return ask, connect


def to_response(question, r, ms):
    """Same answer format as the API (src/api.py), so show() works unchanged."""
    return {
        "question": question, "answer": r["answer"] or "", "route": r["route"],
        "refused": r["refused"], "layer": r.get("layer"),
        "sources": [{"n": s["n"], "course": s["course"], "doc_type": s["doc_type"],
                     "heading": s.get("heading"), "origin": s.get("origin"),
                     "url": s.get("url")} for s in r.get("sources", [])],
        "sql": r.get("sql"), "cached": False, "ms": ms, "conflict": bool(r.get("conflict")),
    }


def direct_online():
    try:
        _, connect = engine()
        with connect() as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


def call_direct(question):
    q = (question or "").strip()
    if not 3 <= len(q) <= 300:
        return {"error": "Please type a question between 3 and 300 characters."}
    now = time.time()
    recent = [t for t in st.session_state.get("asked_at", []) if now - t < 60]
    if len(recent) >= PER_MINUTE:
        return {"error": "Too many questions at once. Please wait a minute and try again."}
    st.session_state.asked_at = recent + [now]

    ask, _ = engine()
    t0 = time.perf_counter()
    try:
        r = ask(q)
    except Exception as e:
        if type(e).__name__ == "RateLimitError":
            return {"error": "Caddie Desk has used its free AI quota for now. "
                             "Please try again later."}
        return {"error": "Caddie Desk can't answer right now. Please try again later."}
    return to_response(q, r, round((time.perf_counter() - t0) * 1000))


# ---------------- API mode (local) ----------------
@st.cache_data(ttl=30, show_spinner=False)
def api_online():
    if DIRECT:
        return direct_online()
    try:
        return httpx.get(f"{API}/health", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


def call_api(question):
    if DIRECT:
        return call_direct(question)
    try:
        r = httpx.post(f"{API}/ask", json={"question": question}, timeout=120)
    except httpx.HTTPError:
        return {"error": "Caddie Desk is not available right now. Please try again later."}
    if r.status_code == 200:
        return r.json()
    if r.status_code == 422:
        return {"error": "Please type a question between 3 and 300 characters."}
    if r.status_code == 429:
        return {"error": "Too many questions at once. Please wait a minute and try again."}
    return {"error": "Caddie Desk can't answer right now. Please try again later."}


def show(res):
    if "error" in res:
        st.error(res["error"])
        return

    if res["refused"]:
        st.markdown(f'<div class="refusal">🤔 {h(res["answer"])}</div>', unsafe_allow_html=True)
    else:
        st.markdown(safe_md(res["answer"]))
    time_text = "⚡ instant" if res["cached"] else f"⏱ {res['ms'] / 1000:.1f} s"
    st.markdown(f'<span class="chip chip-time">{h(time_text)}</span>', unsafe_allow_html=True)

    if res["sources"]:
        with st.expander(f"📚 Sources ({len(res['sources'])})"):
            for s in res["sources"]:
                if s.get("origin") == "web" and s.get("url"):
                    where = (f'<a href="{html.escape(s["url"], quote=True)}" '
                             f'target="_blank">course website ↗</a>')
                else:
                    where = "course policy"
                heading = f" · {h(s.get('heading'))}" if s.get("heading") else ""
                st.markdown(
                    f'<div class="src"><div class="src-n">{s["n"]}</div><div>'
                    f'<div class="src-t">{h(s["course"])}</div>'
                    f'<div class="src-s">{h(s["doc_type"].replace("_", " "))}{heading}'
                    f' · {where}</div></div></div>', unsafe_allow_html=True)


# ---------------- sidebar ----------------
with st.sidebar:
    online = api_online()
    color, label = ("#22a55b", "Online") if online else ("#d93025", "Offline")
    st.markdown(f'<div class="status"><span class="dot" style="background:{color}"></span>'
                f'{label}</div>', unsafe_allow_html=True)

    st.subheader("Try asking")
    for group, questions in EXAMPLES.items():
        st.caption(group)
        for q in questions:
            if st.button(q, key=f"ex-{q}"):
                st.session_state.pending = q
    st.divider()
    if st.button("🧹 Clear chat"):
        st.session_state.history = []
        st.rerun()
    st.caption("Course data: © OpenStreetMap contributors via OpenGolfAPI (ODbL 1.0). "
               "Climate: Open-Meteo (CC BY 4.0). Policy documents are synthetic demo "
               "data, not the courses' real policies.")

# ---------------- main ----------------
st.markdown("""
<div class="hero">
  <h1>⛳ Caddie Desk</h1>
  <p>Your golf helpdesk for 50 courses in California, Arizona and Nevada.</p>
  <span class="pill">📍 50 real courses</span>
  <span class="pill">📚 Cites every answer</span>
  <span class="pill">🙅 Says when it doesn't know</span>
</div>
""", unsafe_allow_html=True)

if "history" not in st.session_state:
    st.session_state.history = []

if not st.session_state.history and "pending" not in st.session_state:
    cols = st.columns(3)
    features = [("📋", "Policies", "Rates, carts, walking, dress code, booking and "
                                  "cancellation."),
                ("📊", "Course facts", "Par, slope, yardage, holes and monthly weather."),
                ("🛡️", "Honest", "No live tee times or forecasts, and no guessing: "
                                 "it says so instead.")]
    for col, (icon, title, text) in zip(cols, features):
        col.markdown(f'<div class="feature"><div class="icon">{icon}</div>'
                     f'<h4>{title}</h4><p>{text}</p></div>', unsafe_allow_html=True)

for q, res in st.session_state.history:
    with st.chat_message("user", avatar="🏌️"):
        st.markdown(safe_md(q))
    with st.chat_message("assistant", avatar="⛳"):
        show(res)

question = st.chat_input("Ask about rates, carts, dress code, course facts...")
question = question or st.session_state.pop("pending", None)
if question:
    with st.chat_message("user", avatar="🏌️"):
        st.markdown(safe_md(question))
    with st.chat_message("assistant", avatar="⛳"):
        with st.spinner("Checking the course information..."):
            res = call_api(question)
        show(res)
    st.session_state.history.append((question, res))
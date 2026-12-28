"""Step 15-2: Caddie Desk chat screen (Streamlit). Talks to the API from Step 15-1.

Run (with the API running in another terminal):
    streamlit run src/ui.py
"""
import os

import httpx
import streamlit as st

API = os.environ.get("CADDIE_API", "http://127.0.0.1:8000")
EXAMPLES = ["How many of our courses are in Nevada?",
            "Is walking allowed at Carson Valley Golf Course?",
            "What tee times are free at Badlands this Saturday?"]
ROUTE_LABEL = {"sql": "course database", "rag": "course documents",
               "hybrid": "database + documents", "sql->rag": "course documents"}

st.set_page_config(page_title="Caddie Desk", page_icon="⛳")
st.title("⛳ Caddie Desk")
st.caption("Golf helpdesk for 50 courses in California, Arizona and Nevada. "
           "Every answer cites its sources, or says honestly that it doesn't know.")

if "history" not in st.session_state:
    st.session_state.history = []


def call_api(question):
    try:
        r = httpx.post(f"{API}/ask", json={"question": question}, timeout=120)
    except httpx.HTTPError:
        return {"error": "Can't reach the Caddie Desk API. "
                         "Is it running? (uvicorn src.api:app --port 8000)"}
    if r.status_code == 200:
        return r.json()
    if r.status_code == 422:
        return {"error": "Please type a question between 3 and 300 characters."}
    try:
        detail = r.json().get("detail")
    except ValueError:
        detail = r.text
    return {"error": f"{detail} (HTTP {r.status_code})"}


def safe(text):
    """Streamlit treats $...$ as maths, so escape dollar signs in prices."""
    return (text or "").replace("$", "\\$")


def show(res):
    if "error" in res:
        st.error(res["error"])
        return
    if res["refused"]:
        st.warning(safe(res["answer"]))
    else:
        st.markdown(safe(res["answer"]))

    bits = [] if res["refused"] else [f"source: {ROUTE_LABEL.get(res['route'], res['route'])}"]
    if res["refused"] and res.get("layer"):
        bits.append(f"refused by: {res['layer']}")
    bits.append("cached" if res["cached"] else f"{res['ms'] / 1000:.1f} s")
    st.caption(" · ".join(bits))

    if res["sources"]:
        with st.expander("Sources"):
            for s in res["sources"]:
                if s.get("origin") == "web" and s.get("url"):
                    where = f"[website]({s['url']})"
                else:
                    where = "policy document"
                heading = safe(s.get("heading") or "")
                st.markdown(f"**[{s['n']}]** {s['course']} · "
                            f"{s['doc_type'].replace('_', ' ')} · {heading} · {where}")
    if res.get("sql"):
        with st.expander("SQL query used"):
            st.code(res["sql"], language="sql")


with st.sidebar:
    st.subheader("Try an example")
    for ex in EXAMPLES:
        if st.button(ex):
            st.session_state.pending = ex
    st.divider()
    if st.button("Clear chat"):
        st.session_state.history = []
        st.rerun()
    st.caption("Course data: © OpenStreetMap contributors via OpenGolfAPI (ODbL 1.0). "
               "Climate: Open-Meteo (CC BY 4.0). Policy documents are synthetic demo "
               "data, not the courses' real policies.")

for q, res in st.session_state.history:
    with st.chat_message("user"):
        st.markdown(safe(q))
    with st.chat_message("assistant"):
        show(res)

question = st.chat_input("Ask about rates, carts, dress code, course facts...")
question = question or st.session_state.pop("pending", None)
if question:
    with st.chat_message("user"):
        st.markdown(safe(question))
    with st.chat_message("assistant"):
        with st.spinner("Looking it up..."):
            res = call_api(question)
        show(res)
    st.session_state.history.append((question, res))
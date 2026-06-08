"""Note Agent — Document Search Page (Conversational)"""
import streamlit as st
import httpx
import os
import time

BACKEND_URL = os.environ.get("BACKEND_URL", "http://backend:8000")
LEVEL_LABELS = {1: "PUBLIC", 2: "INTERNAL", 3: "CONFIDENTIAL", 4: "EXECUTIVE"}
LEVEL_EMOJI = {1: "", 2: "", 3: "", 4: ""}

st.set_page_config(page_title="Search — Note Agent", page_icon="", layout="wide")

import sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
try:
    from theme import apply_theme
    apply_theme()
except ImportError:
    pass

if "token" not in st.session_state:
  st.warning("Please log in from the main page first.")
  st.stop()

user = st.session_state["user"]
with st.sidebar:
  st.markdown(f"### {user['full_name']}")
  st.caption(f"{LEVEL_EMOJI[user['clearance_level']]} {LEVEL_LABELS[user['clearance_level']]}")
  if st.button("Sign Out", use_container_width=True):
    for key in list(st.session_state.keys()):
      del st.session_state[key]
    st.rerun()

st.markdown("## Document Search")
st.caption("Query the secure three-checkpoint RAG pipeline")

# Initialize chat history
if "chat_history" not in st.session_state:
    st.session_state["chat_history"] = []

query_to_run = None

# If chat history is empty, show the suggestions
if not st.session_state["chat_history"]:
    with st.expander("Suggested Demo Queries for your Clearance Level", expanded=True):
        st.markdown("Click a query to instantly run it:")
        
        # Check session state cache
        cache_key = f"suggestions_{user['user_id']}"
        if cache_key not in st.session_state:
            with st.spinner(" Generating AI suggestions based on your clearance..."):
                try:
                    s_resp = httpx.get(
                        f"{BACKEND_URL}/suggest",
                        headers={"Authorization": f"Bearer {st.session_state['token']}"},
                        timeout=15,
                    )
                    if s_resp.status_code == 200:
                        st.session_state[cache_key] = s_resp.json().get("suggestions", [])
                    else:
                        st.session_state[cache_key] = ["What documents do I have access to?"]
                except Exception as e:
                    st.session_state[cache_key] = ["What documents do I have access to?"]
                    
        for q in st.session_state[cache_key]:
            if st.button(q, key=q):
                query_to_run = q

# Display chat messages from history on app rerun
for message in st.session_state["chat_history"]:
    with st.chat_message(message["role"]):
        if message["role"] == "assistant" and "result" in message:
            result = message["result"]
            elapsed = message["elapsed"]
            if result.get("violation_detected"):
                st.error(message["content"])
            else:
                st.markdown(message["content"])
            
            with st.expander("Security Trace"):
                # Checkpoint status
                c1, c2, c3 = st.columns(3)
                with c1:
                    st.success("**CP1: Auth Gateway** — Identity verified")
                with c2:
                    n = len(result.get("sources", []))
                    st.success(f"**CP2: Retriever** — {n} chunks via RLS")
                with c3:
                    if result.get("violation_detected"):
                        st.error("**CP3: Auditor** — VIOLATION!")
                    else:
                        st.success("**CP3: Auditor** — No leakage")
                        
                if result.get("sources"):
                    st.markdown("**Sources:**")
                    for src in result["sources"]:
                        lvl = src["security_level"]
                        st.caption(f"{LEVEL_EMOJI[lvl]} {src['document_name']} — similarity: {src['similarity']:.3f}")

                st.caption(f"Latency: {elapsed:.2f}s · Audit ID: {result.get('audit_id', 'N/A')}")
        else:
            st.markdown(message["content"])

# Accept user input
user_input = st.chat_input("Message Note Agent...")

# Only process if there's actual input to avoid empty triggers
if user_input or query_to_run:
    active_query = query_to_run if query_to_run else user_input
    
    # Add user message to chat history
    st.session_state["chat_history"].append({"role": "user", "content": active_query})
    
    # Display user message in chat message container
    with st.chat_message("user"):
        st.markdown(active_query)

    # Display assistant response in chat message container
    with st.chat_message("assistant"):
        with st.spinner("Processing through 3 checkpoints..."):
            start = time.time()
            try:
                resp = httpx.post(
                    f"{BACKEND_URL}/query",
                    json={"query": active_query},
                    headers={"Authorization": f"Bearer {st.session_state['token']}"},
                    timeout=60,
                )
                elapsed = time.time() - start

                if resp.status_code == 200:
                    result = resp.json()
                    
                    if result.get("violation_detected"):
                        response_text = f"**REDACTED**\n\n{result['response']}"
                        st.error(response_text)
                    else:
                        response_text = result['response']
                        st.markdown(response_text)
                    
                    with st.expander("Security Trace"):
                        c1, c2, c3 = st.columns(3)
                        with c1:
                            st.success("**CP1: Auth Gateway** — Identity verified")
                        with c2:
                            n = len(result.get("sources", []))
                            st.success(f"**CP2: Retriever** — {n} chunks via RLS")
                        with c3:
                            if result.get("violation_detected"):
                                st.error("**CP3: Auditor** — VIOLATION!")
                            else:
                                st.success("**CP3: Auditor** — No leakage")

                        if result.get("sources"):
                            st.markdown("**Sources:**")
                            for src in result["sources"]:
                                lvl = src["security_level"]
                                st.caption(f"{LEVEL_EMOJI[lvl]} {src['document_name']} — similarity: {src['similarity']:.3f}")

                        st.caption(f"Latency: {elapsed:.2f}s · Audit ID: {result.get('audit_id', 'N/A')}")
                    
                    # Add assistant response to chat history
                    st.session_state["chat_history"].append({
                        "role": "assistant", 
                        "content": response_text,
                        "result": result,
                        "elapsed": elapsed
                    })
                    
                    # Force a rerun to clear query_to_run state if we came from a button
                    if query_to_run:
                        st.rerun()
                else:
                    st.error(f"Query failed: {resp.status_code}")
                    st.session_state["chat_history"].append({"role": "assistant", "content": f"Query failed: {resp.status_code}"})
            except Exception as e:
                st.error(f"Error: {e}")
                st.session_state["chat_history"].append({"role": "assistant", "content": f"Error: {e}"})

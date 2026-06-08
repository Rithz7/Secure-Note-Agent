"""Note Agent — My Documents Page"""
import streamlit as st
import httpx
import os

BACKEND_URL = os.environ.get("BACKEND_URL", "http://backend:8000")
LEVEL_LABELS = {1: "PUBLIC", 2: "INTERNAL", 3: "CONFIDENTIAL", 4: "EXECUTIVE"}
LEVEL_EMOJI = {1: "", 2: "", 3: "", 4: ""}

st.set_page_config(page_title="My Documents — Note Agent", page_icon="", layout="wide")

import sys
import os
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

st.markdown("## My Accessible Documents")
st.caption("Documents you are authorized to view based on your clearance level and role assignments.")

# Fetch accessible workspaces for the upload form
ws_resp = httpx.get(
    f"{BACKEND_URL}/workspaces",
    headers={"Authorization": f"Bearer {st.session_state['token']}"},
    timeout=5,
)
workspaces = ws_resp.json() if ws_resp.status_code == 200 else []

with st.expander("Upload New Document", expanded=False):
    st.markdown("Upload a document to the vector store. Your clearance level dictates the maximum security level you can assign.")
    
    with st.form("upload_form", clear_on_submit=True):
        upload_file = st.file_uploader("Document File (PDF or DOCX)", type=["pdf", "docx"])
        doc_name = st.text_input("Document Title")
        
        # Filter security levels based on clearance
        allowed_levels = {k: v for k, v in LEVEL_LABELS.items() if k <= user['clearance_level']}
        sec_level = st.selectbox("Security Classification", options=list(allowed_levels.keys()), format_func=lambda x: f"L{x} - {allowed_levels[x]}")
        
        ws_options = {w["workspace_id"]: w["workspace_name"] for w in workspaces}
        ws_id = st.selectbox("Target Workspace", options=list(ws_options.keys()), format_func=lambda x: ws_options[x]) if ws_options else None
        
        submitted = st.form_submit_button("Upload and Process")
        
        if submitted:
            if not upload_file or not doc_name or not ws_id:
                st.error("Please fill in all fields and select a file.")
            else:
                with st.spinner("Uploading and generating vector embeddings..."):
                    files = {"file": (upload_file.name, upload_file, "application/pdf" if upload_file.name.endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
                    data = {
                        "document_name": doc_name,
                        "security_level": str(sec_level),
                        "workspace_id": ws_id
                    }
                    
                    try:
                        res = httpx.post(
                            f"{BACKEND_URL}/upload",
                            headers={"Authorization": f"Bearer {st.session_state['token']}"},
                            data=data,
                            files=files,
                            timeout=60.0
                        )
                        if res.status_code == 200:
                            st.success(f"Successfully uploaded '{doc_name}' ({res.json().get('chunk_count', 0)} chunks processed).")
                        else:
                            st.error(f"Upload failed: {res.json().get('detail', res.text)}")
                    except Exception as e:
                        st.error(f"Connection error: {str(e)}")

resp = httpx.get(
  f"{BACKEND_URL}/documents",
  headers={"Authorization": f"Bearer {st.session_state['token']}"},
  timeout=10,
)

if resp.status_code == 200:
  docs = resp.json()
  if docs:
    # Group by security level
    by_level = {}
    for doc in docs:
      lvl = doc["security_level"]
      by_level.setdefault(lvl, []).append(doc["document_name"])

    LEVEL_NAMES = {1: "L1_PUBLIC", 2: "L2_INTERNAL", 3: "L3_CONFIDENTIAL", 4: "L4_EXECUTIVE"}

    for lvl in sorted(by_level.keys()):
      st.markdown(f"### {LEVEL_EMOJI[lvl]} {LEVEL_LABELS[lvl]} (L{lvl})")
      for name in by_level[lvl]:
        safe_name = name.replace(" ", "_").replace("/", "-").replace("(", "").replace(")", "").replace(":", "")
        base_path = f"sample_documents/{LEVEL_NAMES[lvl]}/{safe_name}"
        
        col1, col2, col3, _ = st.columns([5, 1, 1, 1])
        with col1:
          st.markdown(f"**{name}**")
        with col2:
          try:
            with open(f"{base_path}.pdf", "rb") as f:
              st.download_button("PDF", f, file_name=f"{safe_name}.pdf", key=f"pdf_{safe_name}")
          except FileNotFoundError:
            st.caption("PDF missing")
        with col3:
          try:
            with open(f"{base_path}.docx", "rb") as f:
              st.download_button("DOCX", f, file_name=f"{safe_name}.docx", key=f"docx_{safe_name}")
          except FileNotFoundError:
            st.caption("DOCX missing")
      st.write("")

    st.metric("Total Accessible Documents", len(docs))
  else:
    st.info("No documents found for your clearance level.")
else:
  st.error("Failed to load documents.")

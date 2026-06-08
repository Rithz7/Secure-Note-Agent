"""Note Agent — Formal BLP Verification (Weeks 1–2: Formal Models)"""
import streamlit as st
import httpx
import os

BACKEND_URL = os.environ.get("BACKEND_URL", "http://backend:8000")
LEVEL_LABELS = {1: "PUBLIC", 2: "INTERNAL", 3: "CONFIDENTIAL", 4: "EXECUTIVE"}
LEVEL_EMOJI = {1: "", 2: "", 3: "", 4: ""}

TEST_ACCOUNTS_EMAILS = {
  "Alex Intern": "intern@acmecorp.com",
  "David Kim (VP Eng)": "david.kim@acmecorp.com",
  "Amanda Foster (CHRO)": "amanda.foster@acmecorp.com",
  "Sarah Chen (CEO)": "sarah.chen@acmecorp.com",
  "System Admin": "admin@acmecorp.com",
}

st.set_page_config(page_title="Formal Verification — Note Agent", page_icon="", layout="wide")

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

st.markdown("## Formal BLP Verification")
st.caption("Loads the live system state into the formal BLP state machine and verifies all security axioms.")

with st.expander("📘 Theory: Bell-LaPadula Security Properties"):
  st.markdown("""
  **Simple Security Property (ss-property):** A state `σ` satisfies ss-property iff
  for every `(s, o, read) ∈ σ`: `λ(s) ≥ λ(o)`. *No Read Up.*

  ***-Property (star-property):** A state `σ` satisfies *-property iff
  for every `(s, o, write) ∈ σ`: `λ(s) ≤ λ(o)`. *No Write Down.*

  **Tranquility Property:** The security labels of objects cannot change
  after creation. `∀o, ∀t: λ(o, t) = λ(o, t₀)`

  **Basic Security Theorem (BST):** If the initial state `σ₀` is secure,
  and every state transition preserves security, then every reachable
  state is secure.
  """)

st.markdown("---")

# Run verification
if st.button("🔍 Run BLP Verification", type="primary"):
  with st.spinner("Loading live state into formal model..."):
    resp = httpx.get(
      f"{BACKEND_URL}/security/verify",
      headers={"Authorization": f"Bearer {st.session_state['token']}"},
      timeout=30,
    )

  if resp.status_code == 200:
    result = resp.json()

    st.markdown("### Verification Results")

    c1, c2, c3 = st.columns(3)
    with c1:
      if result["simple_security_holds"]:
        st.success(" Simple Security\n\n(No Read Up)")
      else:
        st.error("❌ Simple Security\n\nVIOLATED")
    with c2:
      if result["star_property_holds"]:
        st.success(" *-Property\n\n(No Write Down)")
      else:
        st.error("❌ *-Property\n\nVIOLATED")
    with c3:
      if result["tranquility_holds"]:
        st.success(" Tranquility\n\n(Labels Immutable)")
      else:
        st.error("❌ Tranquility\n\nVIOLATED")

    c1, c2 = st.columns(2)
    c1.metric("Subjects (Users)", result["total_subjects"])
    c2.metric("Objects (Documents)", result["total_objects"])

    # Access Matrix
    st.markdown("### Access Matrix")
    st.caption("Every (subject, object) pair evaluated through the formal BLP + RBAC predicate.")

    matrix = result["access_matrix"]
    granted = [a for a in matrix if a["granted"]]
    denied = [a for a in matrix if not a["granted"]]

    tab1, tab2 = st.tabs([f" Granted ({len(granted)})", f"❌ Denied ({len(denied)})"])

    with tab1:
      for a in granted:
        st.markdown(f"- **{a['subject']}** ({a['subject_clearance']}) → "
              f"**{a['object']}** ({a['object_classification']}): {a['reason']}")

    with tab2:
      for a in denied[:50]: # Limit display
        st.markdown(f"- **{a['subject']}** ({a['subject_clearance']}) → "
              f"**{a['object']}** ({a['object_classification']}): ❌ {a['reason']}")
  else:
    st.error(f"Verification failed: {resp.status_code} — {resp.text}")

st.markdown("---")

# Simulate Access
st.markdown("### 🎯 Simulate Access Attempt")
st.caption("Pick a user and a document to see the formal BLP evaluation step-by-step.")

col1, col2 = st.columns(2)
with col1:
  subject_name = st.selectbox("Subject (User):", list(TEST_ACCOUNTS_EMAILS.keys()))
with col2:
  # Fetch documents for the dropdown
  doc_resp = httpx.get(
    f"{BACKEND_URL}/security/lattice",
    headers={"Authorization": f"Bearer {st.session_state['token']}"},
    timeout=10,
  )
  doc_names = []
  if doc_resp.status_code == 200:
    doc_names = [o["document_name"] for o in doc_resp.json()["objects"]]
  doc_name = st.selectbox("Object (Document):", doc_names if doc_names else ["Loading..."])

if st.button("Simulate"):
  with st.spinner("Evaluating..."):
    resp = httpx.post(
      f"{BACKEND_URL}/security/simulate",
      json={
        "subject_email": TEST_ACCOUNTS_EMAILS[subject_name],
        "document_name": doc_name,
        "operation": "read",
      },
      headers={"Authorization": f"Bearer {st.session_state['token']}"},
      timeout=10,
    )

  if resp.status_code == 200:
    sim = resp.json()
    if sim["granted"]:
      st.success(f" **ACCESS GRANTED**: {sim['subject']} → {sim['object_name']}")
    else:
      st.error(f"❌ **ACCESS DENIED**: {sim['subject']} → {sim['object_name']}")

    st.markdown(f"**BLP Check:** {sim['blp_check']}")
    st.markdown(f"**RBAC Check:** {sim['rbac_check']}")
    st.markdown(f"**Verdict:** {sim['reason']}")
  else:
    st.error(f"Simulation failed: {resp.status_code}")

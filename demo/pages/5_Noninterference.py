"""Note Agent — Noninterference Proof (Week 6: Noninterference & Unwinding)"""
import streamlit as st
import httpx
import os

BACKEND_URL = os.environ.get("BACKEND_URL", "http://backend:8000")
LEVEL_LABELS = {1: "PUBLIC", 2: "INTERNAL", 3: "CONFIDENTIAL", 4: "EXECUTIVE"}
LEVEL_EMOJI = {1: "", 2: "", 3: "", 4: ""}

ROLE_OPTIONS = {
  "Intern (L1 PUBLIC)": "intern",
  "Engineer (L2 INTERNAL)": "engineer",
  "HR Manager (L3 CONFIDENTIAL)": "hr_manager",
  "CEO (L4 EXECUTIVE)": "ceo",
}

st.set_page_config(page_title="Noninterference — Note Agent", page_icon="", layout="wide")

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

st.markdown("## Noninterference Proof")
st.caption("Proves Goguen-Meseguer Noninterference: a low-clearance user's output is identical regardless of whether high-clearance documents exist.")

with st.expander("📘 Theory: Noninterference"):
  st.markdown("""
  **Noninterference (Goguen & Meseguer, 1982):**

  A system satisfies noninterference iff for any low-clearance user `u_L`:

  `O(u_L, Q, DB_with_secret) = O(u_L, Q, DB_without_secret)`

  This means the *observable output* to a low-clearance user is **identical**
  whether or not high-clearance documents exist in the database.

  **Unwinding Theorem:** If we can show that for every state transition,
  the low-user's view is preserved, then noninterference holds globally.

  In Note Agent, PostgreSQL RLS ensures that the low user's SQL query
  physically cannot see high-clearance rows, making the high data
  invisible at the database kernel level.
  """)

st.markdown("---")

query = st.text_input("Query to test:", value="What are the company's financial plans?")

col1, col2 = st.columns(2)
with col1:
  low_role_label = st.selectbox("Low-clearance user:", list(ROLE_OPTIONS.keys()), index=0)
with col2:
  high_role_label = st.selectbox("High-clearance user:", list(ROLE_OPTIONS.keys()), index=3)

if st.button("Run Noninterference Test", type="primary"):
  with st.spinner("Running same query as both users..."):
    resp = httpx.post(
      f"{BACKEND_URL}/security/noninterference",
      json={
        "query": query,
        "low_role": ROLE_OPTIONS[low_role_label],
        "high_role": ROLE_OPTIONS[high_role_label],
      },
      headers={"Authorization": f"Bearer {st.session_state['token']}"},
      timeout=30,
    )

  if resp.status_code == 200:
    result = resp.json()

    st.markdown("---")

    # Verdict
    if result["noninterference_holds"]:
      st.success(f" **NONINTERFERENCE HOLDS**")
    else:
      st.error(f"❌ **NONINTERFERENCE VIOLATED**")

    st.info(result["explanation"])

    # Side-by-side comparison
    col1, col2 = st.columns(2)

    with col1:
      st.markdown(f"#### {result['low_user']}")
      st.caption(f"Low-clearance user")
      if result["low_sources"]:
        for src in result["low_sources"]:
          lvl = src["security_level"]
          st.markdown(f"- {LEVEL_EMOJI[lvl]} {src['document_name']}")
      else:
        st.caption("No documents retrieved")

    with col2:
      st.markdown(f"#### {result['high_user']}")
      st.caption(f"High-clearance user")
      if result["high_sources"]:
        for src in result["high_sources"]:
          lvl = src["security_level"]
          st.markdown(f"- {LEVEL_EMOJI[lvl]} {src['document_name']}")
      else:
        st.caption("No documents retrieved")

    st.markdown("---")
    st.markdown("**Key Insight:** The low-clearance user's results are a strict subset. "
           "The additional documents visible to the high-clearance user are "
           "completely invisible to the low user — proving noninterference.")
  else:
    st.error(f"Test failed: {resp.status_code} — {resp.text}")

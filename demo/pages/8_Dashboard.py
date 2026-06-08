"""Note Agent — Security Dashboard (Week 8: Assurance & Evaluation)"""
import streamlit as st
import httpx
import os

BACKEND_URL = os.environ.get("BACKEND_URL", "http://backend:8000")
LEVEL_LABELS = {1: "PUBLIC", 2: "INTERNAL", 3: "CONFIDENTIAL", 4: "EXECUTIVE"}

st.set_page_config(page_title="Dashboard — Note Agent", page_icon="", layout="wide")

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
  if st.button("Sign Out", use_container_width=True):
    for key in list(st.session_state.keys()):
      del st.session_state[key]
    st.rerun()

st.markdown("## Security Dashboard")
st.caption("Real-time security metrics and policy enforcement rates. Admin only.")

if not user.get("is_admin", False):
  st.warning(" This page requires System Admin privileges.")
  st.stop()

with st.expander("📘 Theory: Security Assurance (Orange Book)"):
  st.markdown("""
  **TCSEC / Orange Book Evaluation Criteria:**

  Security assurance requires continuous monitoring and auditing:
  - **Accountability:** Every access attempt is logged
  - **Audit:** Violations are flagged and recorded
  - **Assurance:** Metrics demonstrate policy enforcement effectiveness

  The dashboard below shows real-time metrics from the audit subsystem,
  demonstrating that the Trusted Computing Base (TCB) is functioning correctly.
  """)

resp = httpx.get(
  f"{BACKEND_URL}/security/metrics",
  headers={"Authorization": f"Bearer {st.session_state['token']}"},
  timeout=10,
)

if resp.status_code == 200:
  data = resp.json()

  # Top-level metrics
  c1, c2, c3 = st.columns(3)
  c1.metric("Total Queries", data["total_queries"])
  c2.metric("Violations Detected", data["total_violations"])
  c3.metric("Violation Rate", f"{data['violation_rate']}%")

  st.markdown("---")

  # Queries by clearance level
  col1, col2 = st.columns(2)

  with col1:
    st.markdown("### Queries by Clearance Level")
    if data["queries_by_level"]:
      chart_data = {}
      for level_str, count in data["queries_by_level"].items():
        level = int(level_str)
        label = f"L{level} {LEVEL_LABELS.get(level, 'UNKNOWN')}"
        chart_data[label] = count
      st.bar_chart(chart_data)
    else:
      st.info("No query data yet.")

  with col2:
    st.markdown("### Recent Violations")
    if data["recent_violations"]:
      for v in data["recent_violations"]:
        with st.container(border=True):
          st.markdown(f" **{v.get('query', 'N/A')[:80]}**")
          st.caption(f"User: {v.get('user', 'N/A')} · {v.get('time', 'N/A')}")
          if v.get("severity"):
            st.caption(f"Severity: {v['severity']}")
    else:
      st.success("No violations detected. System is operating cleanly.")

  # Top blocked
  if data["top_blocked_docs"]:
    st.markdown("### Most Frequently Blocked Chunks")
    for doc in data["top_blocked_docs"]:
      st.markdown(f"- Chunk `{doc['chunk_id'][:8]}...` — blocked {doc['count']} time(s)")
else:
  st.error(f"Failed to load metrics: {resp.status_code}")

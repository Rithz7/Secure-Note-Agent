"""Note Agent — Security Lattice Visualizer (Weeks 1–2: Lattice-Based Access Control)"""
import streamlit as st
import httpx
import os

BACKEND_URL = os.environ.get("BACKEND_URL", "http://backend:8000")
LEVEL_LABELS = {1: "PUBLIC", 2: "INTERNAL", 3: "CONFIDENTIAL", 4: "EXECUTIVE"}
LEVEL_EMOJI = {1: "", 2: "", 3: "", 4: ""}
LEVEL_COLORS = {1: "#4CAF50", 2: "#2196F3", 3: "#FF9800", 4: "#F44336"}

st.set_page_config(page_title="Security Lattice — Note Agent", page_icon="", layout="wide")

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

st.markdown("## Security Lattice Visualizer")
st.caption("The BLP model is built on a lattice (L, ≤). This page plots all subjects and objects onto the lattice.")

resp = httpx.get(
  f"{BACKEND_URL}/security/lattice",
  headers={"Authorization": f"Bearer {st.session_state['token']}"},
  timeout=10,
)

if resp.status_code == 200:
  data = resp.json()
  subjects = data["subjects"]
  objects = data["objects"]

  # Theory explanation
  with st.expander("📘 Theory: Lattice-Based Access Control"):
    st.markdown("""
    **Definition:** A security lattice `(L, ≤)` is a partially ordered set where:
    - `L = {PUBLIC, INTERNAL, CONFIDENTIAL, EXECUTIVE}`
    - `≤` is the dominance relation: `PUBLIC ≤ INTERNAL ≤ CONFIDENTIAL ≤ EXECUTIVE`

    **BLP Simple Security:** Subject `s` can read object `o` iff `λ(s) ≥ λ(o)`
    (clearance dominates classification).

    **Combined Predicate:** `access(u, o) = TRUE iff λ(u) ≥ λ(o) AND role(u) ∩ roles(o) ≠ ∅`
    """)

  st.markdown("---")

  # Render lattice levels from top to bottom
  for level in [4, 3, 2, 1]:
    label = LEVEL_LABELS[level]
    emoji = LEVEL_EMOJI[level]

    st.markdown(f"### {emoji} Level {level}: {label}")

    col1, col2 = st.columns(2)

    with col1:
      st.markdown("**Subjects (Users)**")
      level_subjects = [s for s in subjects if s["clearance_level"] == level]
      if level_subjects:
        for s in level_subjects:
          is_current = s["name"] == user["full_name"]
          marker = " ← **YOU**" if is_current else ""
          roles_str = ", ".join(s["roles"]) if s["roles"] else "none"
          st.markdown(f"- **{s['name']}**{marker} — roles: `{roles_str}`")
      else:
        st.caption("No users at this level")

    with col2:
      st.markdown("**Objects (Documents)**")
      level_objects = [o for o in objects if o["security_level"] == level]
      if level_objects:
        for o in level_objects:
          accessible = user["clearance_level"] >= level
          icon = "" if accessible else ""
          st.markdown(f"- {icon} {o['document_name']} — owner: `{o['owner_role']}`")
      else:
        st.caption("No documents at this level")

    if level > 1:
      st.markdown("⬆️ *dominates*")
      st.markdown("---")

  # Summary
  st.markdown("### Summary")
  accessible_count = sum(1 for o in objects if o["security_level"] <= user["clearance_level"])
  blocked_count = len(objects) - accessible_count
  c1, c2, c3 = st.columns(3)
  c1.metric("Your Clearance", f"L{user['clearance_level']} {LEVEL_LABELS[user['clearance_level']]}")
  c2.metric("Accessible Documents", f"{accessible_count} / {len(objects)}")
  c3.metric("Blocked Documents", blocked_count)
else:
  st.error("Failed to load lattice data.")

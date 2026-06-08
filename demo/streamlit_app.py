"""
Note Agent — Streamlit Multi-Page App (Entry Point / Login)
"""
import streamlit as st
import httpx
import os
from typing import Optional

BACKEND_URL = os.environ.get("BACKEND_URL", "http://backend:8000")

LEVEL_LABELS = {1: "PUBLIC", 2: "INTERNAL", 3: "CONFIDENTIAL", 4: "EXECUTIVE"}
LEVEL_EMOJI = {1: "", 2: "", 3: "", 4: ""}

TEST_ACCOUNTS = {
  "Alex Intern (L1 PUBLIC)": ("intern@acmecorp.com", "intern123"),
  "David Kim - VP Eng (L2 INTERNAL)": ("david.kim@acmecorp.com", "eng123"),
  "Amanda Foster - CHRO (L3 CONFIDENTIAL)": ("amanda.foster@acmecorp.com", "hr123"),
  "Sarah Chen - CEO (L4 EXECUTIVE)": ("sarah.chen@acmecorp.com", "exec123"),
  "System Admin (L4 EXECUTIVE)": ("admin@acmecorp.com", "admin123"),
}

def login(email: str, password: str) -> Optional[dict]:
  try:
    resp = httpx.post(f"{BACKEND_URL}/auth/login", json={"email": email, "password": password}, timeout=10)
    if resp.status_code == 200:
      return resp.json()
    return None
  except Exception as e:
    st.error(f"Connection error: {e}")
    return None


st.set_page_config(page_title="Note Agent", page_icon="", layout="wide")

import sys
import os
sys.path.append(os.path.dirname(__file__))
try:
    from theme import apply_theme
    apply_theme()
except ImportError:
    pass

if "token" not in st.session_state:
  # ---- Login Landing Page ----
  st.write("")
  col1, col2, col3 = st.columns([1, 2, 1])
  with col2:
    st.markdown("## Note Agent")
    st.markdown("**Secure Enterprise Document Retrieval**")
    st.caption("Bell-LaPadula + RBAC Access Control · ECS 235B Project")
    st.write("")

    with st.container(border=True):
      tab1, tab2 = st.tabs([" Sign In", "📝 Sign Up"])
      
      with tab1:
        st.markdown("#### Log In")
        email = st.text_input("Email", placeholder="user@acmecorp.com")
        password = st.text_input("Password", type="password")
        
        if st.button("Log In", type="primary", use_container_width=True):
          if not email or not password:
            st.warning("Please enter both email and password.")
          else:
            result = login(email, password)
            if result:
              st.session_state["token"] = result["access_token"]
              st.session_state["user"] = result
              st.rerun()
            else:
              st.error("Login failed. Please check your credentials.")
              
      with tab2:
        st.markdown("#### Create Account")
        
        su_name = st.text_input("Full Name", placeholder="Jane Doe")
        su_email = st.text_input("Email", placeholder="jane.doe@acmecorp.com", key="signup_email")
        su_password = st.text_input("Password", type="password", key="signup_password")
        
        dept_options = {
          "Engineering": {"clearance": 2, "roles": ["engineer", "public_viewer"]},
          "HR": {"clearance": 3, "roles": ["hr_manager", "public_viewer"]},
          "Finance": {"clearance": 3, "roles": ["finance_analyst", "public_viewer"]},
          "Executive": {"clearance": 4, "roles": ["executive", "public_viewer"]},
          "Intern": {"clearance": 1, "roles": ["public_viewer"]}
        }
        su_dept = st.selectbox("Department", list(dept_options.keys()))
        
        su_admin = st.checkbox("System Admin Privileges")
        
        if st.button("Sign Up", type="primary", use_container_width=True):
          if not su_name or not su_email or not su_password:
            st.warning("Please fill in Name, Email, and Password.")
          else:
            payload = {
              "full_name": su_name,
              "email": su_email,
              "password": su_password,
              "department": su_dept,
              "clearance_level": dept_options[su_dept]["clearance"],
              "is_admin": su_admin,
              "roles": dept_options[su_dept]["roles"]
            }
            try:
              su_resp = httpx.post(f"{BACKEND_URL}/auth/signup", json=payload, timeout=10)
              if su_resp.status_code == 201:
                st.success(f"Account created successfully! You can now sign in.")
              else:
                st.error(f"Sign Up failed: {su_resp.json().get('detail', 'Unknown error')}")
            except Exception as e:
              st.error(f"Connection error: {e}")
    st.markdown("---")
    st.markdown("##### Security Architecture")
    c1, c2, c3 = st.columns(3)
    with c1:
      st.markdown("**CP1: Auth Gateway**")
      st.caption("JWT verification, BLP subject labeling")
    with c2:
      st.markdown("**CP2: Secure Retriever**")
      st.caption("pgvector + PostgreSQL Row-Level Security")
    with c3:
      st.markdown("**CP3: Response Auditor**")
      st.caption("*-Property enforcement via cosine similarity")
else:
  # ---- Authenticated: Show sidebar + redirect hint ----
  user = st.session_state["user"]
  level = user["clearance_level"]

  with st.sidebar:
    st.markdown(f"### {user['full_name']}")
    st.markdown(f"**Clearance:** {LEVEL_EMOJI[level]} {LEVEL_LABELS[level]}")
    st.markdown(f"**Department:** {user['department']}")
    st.divider()
    if st.button("Sign Out", use_container_width=True):
      for key in list(st.session_state.keys()):
        del st.session_state[key]
      st.rerun()

  st.markdown("## Note Agent")
  st.success(f"Welcome back, **{user['full_name']}**! Use the sidebar to navigate between pages.")
  st.markdown("---")
  st.markdown("##### Available Pages")
  st.markdown("""
  - ** Search** — Query the secure RAG pipeline
  - ** My Documents** — View documents you have access to
  - ** Attack Tests** — Run pre-configured security test scenarios
  - ** Security Lattice** — Visualize the BLP security lattice
  - ** Noninterference** — Prove noninterference property
  - ** Formal Verification** — Verify BLP axioms against live state
  - ** Covert Channels** — Timing side-channel analysis
  - ** Dashboard** — Security metrics *(admin only)*
  """)

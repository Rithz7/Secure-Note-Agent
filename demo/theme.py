import streamlit as st

def apply_theme():
    if "light_mode" not in st.session_state:
        st.session_state["light_mode"] = False
        
    with st.sidebar:
        light_mode = st.toggle("☀️ Light Mode", value=st.session_state["light_mode"], key="global_theme_toggle")
        
        if light_mode != st.session_state["light_mode"]:
            st.session_state["light_mode"] = light_mode
            st.rerun()

    if st.session_state["light_mode"]:
        st.markdown("""
            <style>
                /* Main Background */
                .stApp {
                    background-color: #ffffff !important;
                }
                /* Sidebar Background */
                [data-testid="stSidebar"] {
                    background-color: #f0f2f6 !important;
                }
                /* Text colors */
                .stApp, .stApp p, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp h6, .stApp span, .stApp label, .stApp div {
                    color: #31333F !important;
                }
                /* Inputs, buttons, and expanders */
                input, textarea, .stSelectbox div, [data-baseweb="select"] > div, .stTextInput > div > div > input, [data-testid="stExpander"] {
                    background-color: #ffffff !important;
                    color: #31333F !important;
                    border-color: #cccccc !important;
                }
                /* Buttons */
                button {
                    background-color: #ffffff !important;
                    color: #31333F !important;
                    border-color: #cccccc !important;
                }
                /* Primary buttons (red) */
                button[kind="primary"] {
                    background-color: #ff4b4b !important;
                    color: #ffffff !important;
                    border-color: #ff4b4b !important;
                }
                button[kind="primary"] div, button[kind="primary"] p {
                    color: #ffffff !important;
                }
                /* Code blocks and JSON */
                pre, code, [data-testid="stCodeBlock"] {
                    background-color: #f0f2f6 !important;
                    color: #31333F !important;
                }
                /* Header / Top decoration */
                [data-testid="stHeader"] {
                    background-color: #ffffff !important;
                }
                /* Bottom chat container */
                [data-testid="stBottom"], [data-testid="stBottomBlockContainer"], [data-testid="stChatInputContainer"] {
                    background-color: #ffffff !important;
                }
            </style>
        """, unsafe_allow_html=True)

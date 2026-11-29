"""AgriVision: farmer crop, plant-health, equipment, insurance and community assistant.

Run with:  streamlit run app.py
"""
from __future__ import annotations

import time

import streamlit as st

import db
from views import assistant_page, community, crop, equipment, insurance, leaf
from views.common import api_key, current_farmer

st.set_page_config(page_title="AgriVision", page_icon="🌿", layout="wide")

PAGES = {
    "🏠 Home": None,
    "🍃 Leaf Doctor": leaf,
    "🌾 Crop Planner": crop,
    "🤖 Farm Assistant": assistant_page,
    "🚜 Equipment Rental": equipment,
    "🛡️ Crop Insurance": insurance,
    "👨‍🌾 Farmer Community": community,
}
HOME_CARDS = [
    ("🍃 Leaf Doctor", "Pick your crop, upload a leaf photo and get the likely condition, treatment and fertilizer."),
    ("🌾 Crop Planner", "Live weather plus soil nutrients and pH give you the best crops for your farm."),
    ("🤖 Farm Assistant", "Ask any farming question or attach a photo. Works offline too."),
    ("🚜 Equipment Rental", "Find and rent tractors, harvesters and sprayers, or list your own."),
    ("🛡️ Crop Insurance", "Eligibility, documents, application steps and claim procedures."),
    ("👨‍🌾 Farmer Community", "Share crop problems with photos and get suggestions from other farmers and experts."),
]
MAX_FAILED_LOGINS = 5
LOCK_SECONDS = 30


@st.cache_resource
def _initialise_database() -> bool:
    db.init_db()
    return True


def _go(page: str) -> None:
    st.session_state["nav_page"] = page


# --------------------------------------------------------------------------- #
# Sign in / sign up
# --------------------------------------------------------------------------- #
def _sign_in_form() -> None:
    with st.form("farmer_signin"):
        email = st.text_input("Email", type="email", key="signin_email")
        password = st.text_input(
            "Password",
            type="password",
            placeholder="Enter your password",
            key="signin_password",
        )
        submitted = st.form_submit_button("Sign in", type="primary", width="stretch")
    if not submitted:
        return
    wait = st.session_state.get("lock_until", 0) - time.time()
    if wait > 0:
        st.error(f"Too many failed attempts. Try again in {int(wait) + 1} seconds.")
        return
    if len(email) > 254:
        st.error("Email must be 254 characters or fewer.")
        return
    if len(password) > 128:
        st.error("Password must be 128 characters or fewer.")
        return
    if not email.strip() or not password:
        st.error("Enter your email and password.")
        return
    farmer = db.authenticate_farmer(email.strip(), password)
    if farmer is None:
        failures = st.session_state.get("login_failures", 0) + 1
        st.session_state["login_failures"] = failures
        if failures >= MAX_FAILED_LOGINS:
            st.session_state["lock_until"] = time.time() + LOCK_SECONDS
            st.session_state["login_failures"] = 0
        st.error("Email or password is incorrect.")
        return
    st.session_state["login_failures"] = 0
    st.session_state["farmer"] = farmer
    st.rerun()


def _sign_up_form() -> None:
    with st.form("farmer_signup"):
        name = st.text_input("Full name", placeholder="Your name", key="signup_name")
        email = st.text_input("Email", type="email", key="signup_email")
        password = st.text_input(
            "Password",
            type="password",
            placeholder="At least 8 characters",
            key="signup_password",
        )
        confirm = st.text_input(
            "Confirm password",
            type="password",
            placeholder="Re-enter your password",
            key="signup_confirm_password",
        )
        submitted = st.form_submit_button("Create profile", type="primary", width="stretch")
    if not submitted:
        return
    name, email = name.strip(), email.strip()
    if not name or not email or not password:
        st.error("Enter your name, email and password.")
    elif len(name) > 80:
        st.error("Name must be 80 characters or fewer.")
    elif len(email) > 254:
        st.error("Email must be 254 characters or fewer.")
    elif len(password) > 128 or len(confirm) > 128:
        st.error("Passwords must be 128 characters or fewer.")
    elif not db.EMAIL_PATTERN.fullmatch(email):
        st.error("Enter a valid email address.")
    elif len(password) < 8:
        st.error("Password must contain at least 8 characters.")
    elif password != confirm:
        st.error("The passwords do not match.")
    elif not db.create_farmer_account(name, email, password):
        st.error("An account already exists for this email. Please sign in.")
    else:
        st.success("Your farmer profile has been created. Open the Sign in tab to continue.")


def _auth_screen() -> None:
    with st.container(horizontal=True, horizontal_alignment="center"):
        with st.container(width=560):
            st.title("🌿 AgriVision India", text_alignment="center")
            st.caption(
                "Sign in to explore healthier crops and smarter farm decisions.",
                text_alignment="center",
            )
            sign_in, sign_up = st.tabs(["Sign in", "Sign up"])
            with sign_in:
                _sign_in_form()
            with sign_up:
                _sign_up_form()
            st.caption(
                "Your account stays on this device. Passwords are securely hashed.",
                text_alignment="center",
            )


# --------------------------------------------------------------------------- #
# Main app
# --------------------------------------------------------------------------- #
def _sidebar(farmer: dict) -> str:
    with st.sidebar:
        st.markdown(f"### 🌿 AgriVision\n**{farmer['name']}**  \n{farmer['email']}")
        page = st.radio("Go to", list(PAGES), key="nav_page", label_visibility="collapsed")
        st.caption("🟢 AI assistant connected" if api_key("groq") else "🟡 AI assistant offline")
        with st.expander("👤 My profile"):
            profile = db.get_profile(farmer["id"])
            role = st.selectbox("I am a", db.ROLES, index=db.ROLES.index(profile["role"]) if profile["role"] in db.ROLES else 0,
                                key="profile_role")
            district = st.text_input("District / town", value=profile["district"], key="profile_district")
            phone = st.text_input("Phone", value=profile["phone"], key="profile_phone")
            if st.button("Save profile", key="profile_save"):
                db.update_profile(farmer["id"], role, district, phone)
                st.success("Profile saved.")
        if st.button("Sign out", key="signout"):
            for key in [k for k in st.session_state if k not in ("login_failures", "lock_until")]:
                del st.session_state[key]
            st.rerun()
    return page


def _home(farmer: dict) -> None:
    st.title(f"Welcome, {farmer['name'].split()[0]}")
    st.caption("Leaf health, crop planning, equipment, insurance and practical farming support in one place.")
    for row in range(0, len(HOME_CARDS), 3):
        cols = st.columns(3)
        for col, (label, text) in zip(cols, HOME_CARDS[row:row + 3]):
            with col.container(border=True):
                st.markdown(f"#### {label}")
                st.write(text)
                st.button("Open", key=f"home_open_{label}", on_click=_go, args=(label,))


def main() -> None:
    try:
        _initialise_database()
    except Exception as exc:
        st.error("The local database could not be opened. Make sure the `data` folder is writable.")
        st.exception(exc)
        st.stop()

    if "farmer" not in st.session_state:
        _auth_screen()
        st.stop()

    farmer = current_farmer()
    page = _sidebar(farmer)
    module = PAGES.get(page)
    try:
        if module is None:
            _home(farmer)
        else:
            module.render()
    except Exception as exc:  # show a readable error instead of a blank page
        st.error("Something went wrong on this page. The details below can help fix it.")
        st.exception(exc)


main()

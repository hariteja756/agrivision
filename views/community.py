"""Farmer Community: share crop problems with photos, ask questions and get suggestions."""
from __future__ import annotations

import streamlit as st

import assistant
import crop_model
import db
from gemini_client import read_uploaded_image
from views.common import ai_provider, api_key, current_farmer, model_name, set_flash, show_flash, show_image

PAGE_SIZE = 8
CROP_CHOICES = ["General"] + [c.title() for c in crop_model.CROP_NAMES] + ["Other"]


def _badge(role: str) -> str:
    return " 🎓 *Agriculture expert (self-declared)*" if role == "Agriculture expert" else ""


def _new_post(farmer: dict) -> None:
    with st.expander("➕ Ask a question or share a crop problem", expanded=db.count_posts() == 0):
        with st.form("community_post_form", clear_on_submit=True):
            crop = st.selectbox("Crop", CROP_CHOICES)
            title = st.text_input("Title", max_chars=150, placeholder="Yellow spots on my cotton leaves")
            body = st.text_area("Describe the problem (when it started, weather, what you tried)", max_chars=4000)
            photos = st.file_uploader("Photos (up to 3)", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
            if st.form_submit_button("Post", type="primary"):
                if len(photos) > 3:
                    st.error("Please attach at most 3 photos.")
                else:
                    try:
                        db.create_post(farmer["id"], crop, title, body, [p.getvalue() for p in photos])
                        set_flash("success", "Your post is live. Other farmers and experts can now reply.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))


def _ai_suggestion(post: dict) -> None:
    images = db.post_images(post["id"])
    image_bytes = image_mime = None
    if images:
        try:
            image_bytes, image_mime = read_uploaded_image(images[0])
        except ValueError:
            image_bytes = image_mime = None
    question = (f"A farmer posted in the community about {post['crop']}: '{post['title']}'. {post['body']} "
                "Give 3-5 short, practical suggestions and say what extra information would help.")
    provider = ai_provider()
    reply = assistant.ask([], question, api_key=api_key(provider), model=model_name(provider),
                          image_data=image_bytes, image_mime=image_mime,
                          context="Reply as a helpful suggestion on a farmer community post.",
                          provider=provider)
    if reply.source not in {"gemini", "groq"}:
        set_flash("warning", reply.warning or "AI suggestions need an API key. See the Farm Assistant page.")
        return
    db.add_reply(post["id"], None, reply.text, is_ai=True)


def _post_card(post: dict, farmer: dict) -> None:
    with st.container(border=True):
        status = "✅ Solved" if post["solved"] else "❓ Open"
        st.markdown(f"#### {post['title']}")
        st.caption(f"{status} · 🌱 {post['crop']} · {post['author_name']}{_badge(post['author_role'])} · "
                   f"{db.format_when(post['created_at'])} · 💬 {post['reply_count']}")
        st.write(post["body"])
        images = db.post_images(post["id"])
        if images:
            cols = st.columns(len(images))
            for col, img in zip(cols, images):
                with col:
                    show_image(img)

        replies = db.list_replies(post["id"])
        with st.expander(f"Replies ({len(replies)}) and answer"):
            for r in replies:
                who = "🤖 AgriMitra AI suggestion" if r["is_ai"] else f"**{r['author_name']}**{_badge(r['author_role'])}"
                st.markdown(f"{who} · {db.format_when(r['created_at'])}")
                st.write(r["body"])
                c1, c2, _ = st.columns([1, 1, 3])
                if c1.button(f"👍 Helpful ({r['helpful']})", key=f"helpful_{r['id']}"):
                    db.toggle_helpful(r["id"], farmer["id"])
                    st.rerun()
                if r["author_id"] == farmer["id"] and c2.button("Delete", key=f"del_reply_{r['id']}"):
                    db.delete_reply(r["id"], farmer["id"])
                    st.rerun()
                st.divider()
            with st.form(f"reply_form_{post['id']}", clear_on_submit=True):
                text = st.text_area("Your suggestion", max_chars=4000, key=f"reply_text_{post['id']}")
                if st.form_submit_button("Reply"):
                    try:
                        db.add_reply(post["id"], farmer["id"], text)
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

        a, b, c = st.columns(3)
        if a.button("🤖 Get AI suggestion", key=f"ai_{post['id']}"):
            with st.spinner("Asking AgriMitra..."):
                _ai_suggestion(post)
            st.rerun()
        if post["author_id"] == farmer["id"]:
            label = "Reopen" if post["solved"] else "✅ Mark solved"
            if b.button(label, key=f"solve_{post['id']}"):
                db.set_solved(post["id"], farmer["id"], not post["solved"])
                st.rerun()
            if c.button("🗑️ Delete post", key=f"del_post_{post['id']}"):
                db.delete_post(post["id"], farmer["id"])
                st.rerun()


def render() -> None:
    farmer = current_farmer()
    st.header("👨‍🌾 Farmer Community")
    st.caption("Share crop problems, upload images, ask questions and get suggestions from other farmers and experts.")
    show_flash()
    _new_post(farmer)

    f1, f2, f3 = st.columns([2, 2, 3])
    crop = f1.selectbox("Crop", ["All"] + CROP_CHOICES, key="community_crop")
    status = f2.selectbox("Status", ["All", "Open", "Solved"], key="community_status")
    text = f3.text_input("Search posts", key="community_search")
    limit = st.session_state.setdefault("community_limit", PAGE_SIZE)

    posts = db.list_posts(crop, status, text, limit=limit + 1)
    if not posts:
        st.info("No posts yet. Be the first to ask a question.")
        return
    for post in posts[:limit]:
        _post_card(post, farmer)
    if len(posts) > limit and st.button("Load more", key="community_more"):
        st.session_state["community_limit"] = limit + PAGE_SIZE
        st.rerun()
    st.caption("Be kind and stay on topic. Advice from other members is not professional advice; for severe problems "
               "contact your agriculture officer or Krishi Vigyan Kendra.")

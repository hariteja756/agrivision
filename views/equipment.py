"""Equipment Rental page: find, list and book tractors, harvesters, sprayers and more."""
from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

import db
from views.common import current_farmer, rupees, set_flash, show_flash, show_image

STATUS_ICON = {"Pending": "🟡", "Confirmed": "🟢", "Declined": "🔴", "Cancelled": "⚪"}


def _per(unit: str) -> str:
    return "hour" if unit == "hour" else "day"


def _booking_form(item: dict, farmer: dict, profile: dict) -> None:
    unit = item["price_unit"]
    with st.form(f"book_form_{item['id']}"):
        start = st.date_input("Start date" if unit == "day" else "Date", min_value=date.today(),
                              value=date.today() + timedelta(days=1), key=f"book_start_{item['id']}")
        end, hours = start, None
        if unit == "day":
            end = st.date_input("End date", min_value=date.today(), value=start, key=f"book_end_{item['id']}")
        else:
            hours = st.number_input("Hours needed", min_value=1.0, max_value=float(db.HOURLY_CAPACITY_PER_DAY),
                                    value=4.0, step=1.0, key=f"book_hours_{item['id']}")
        phone = st.text_input("Your phone number", value=profile.get("phone", ""), key=f"book_phone_{item['id']}")
        note = st.text_area("Note to the owner (field location, fuel, operator...)", max_chars=500,
                            key=f"book_note_{item['id']}")
        if st.form_submit_button("Request booking", type="primary"):
            try:
                booking_id = db.create_booking(item["id"], farmer["id"], start, end, hours, phone, note)
                qty, total = db.booking_quote(item["price"], unit, start, end if unit == "day" else start, hours)
                set_flash("success", f"Request #{booking_id} sent. Estimated cost {rupees(total)} "
                                     f"({qty:g} {_per(unit)}{'s' if qty != 1 else ''}). The owner will confirm it.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))


def _find_tab(farmer: dict, profile: dict) -> None:
    c1, c2, c3, c4 = st.columns([2, 2, 2, 2])
    category = c1.selectbox("Type", ["All"] + db.EQUIPMENT_CATEGORIES, key="eq_category")
    location = c2.text_input("Town / district", key="eq_location")
    max_price = c3.number_input("Max price (₹)", min_value=0, value=0, step=100, key="eq_max_price",
                                help="0 means no limit")
    text = c4.text_input("Search", key="eq_text", placeholder="e.g. 45 HP")
    items = db.search_equipment(category, location, max_price or None, text)
    if not items:
        st.info("No equipment matches these filters. Try a wider search or list your own machine.")
        return
    st.caption(f"{len(items)} listing(s)")
    for item in items:
        with st.container(border=True):
            img_col, info_col = st.columns([1, 3])
            with img_col:
                if item["image"]:
                    show_image(bytes(item["image"]))
                else:
                    st.markdown("## 🚜")
            with info_col:
                st.markdown(f"#### {item['name']}")
                st.markdown(f"**{rupees(item['price'])} / {_per(item['price_unit'])}** · {item['category']} · 📍 {item['location']}")
                if item["description"]:
                    st.write(item["description"])
                if item["is_sample"]:
                    st.caption("Sample listing for demonstration. Booking is disabled.")
                else:
                    st.caption(f"Owner: {item['owner_name'] or 'Unknown'} · 📞 {item['contact_phone']}")
            if item["is_sample"]:
                continue
            if item["owner_id"] == farmer["id"]:
                st.caption("This is your listing.")
                continue
            with st.expander("Request booking"):
                _booking_form(item, farmer, profile)


def _list_tab(farmer: dict, profile: dict) -> None:
    st.subheader("List your equipment for rent")
    with st.form("equipment_form", clear_on_submit=True):
        name = st.text_input("Equipment name", max_chars=120, placeholder="Mahindra 575 DI tractor (45 HP)")
        category = st.selectbox("Type", db.EQUIPMENT_CATEGORIES)
        description = st.text_area("Description (condition, attachments, operator, terms)", max_chars=1000)
        c1, c2, c3 = st.columns(3)
        location = c1.text_input("Town / district", value=profile.get("district", ""))
        price = c2.number_input("Price (₹)", min_value=0.0, value=500.0, step=50.0)
        unit = c3.radio("Charged per", ["hour", "day"], horizontal=True)
        phone = st.text_input("Contact phone", value=profile.get("phone", ""))
        photo = st.file_uploader("Photo (optional)", type=["jpg", "jpeg", "png", "webp"])
        if st.form_submit_button("List equipment", type="primary"):
            try:
                db.add_equipment(farmer["id"], name, category, description, location, price, unit, phone,
                                 photo.getvalue() if photo else None)
                set_flash("success", "Your equipment is now listed.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    mine = db.my_equipment(farmer["id"])
    if mine:
        st.subheader("My listings")
        for item in mine:
            with st.container(border=True):
                st.markdown(f"**{item['name']}** · {item['category']} · {rupees(item['price'])}/{_per(item['price_unit'])} · 📍 {item['location']}")
                a, b = st.columns(2)
                available = bool(item["available"])
                if a.button("⏸️ Pause listing" if available else "▶️ Make available", key=f"eq_toggle_{item['id']}"):
                    db.set_equipment_available(item["id"], farmer["id"], not available)
                    st.rerun()
                if b.button("🗑️ Delete", key=f"eq_delete_{item['id']}"):
                    db.delete_equipment(item["id"], farmer["id"])
                    st.rerun()
                if not available:
                    st.caption("Paused: hidden from search.")


def _my_bookings_tab(farmer: dict) -> None:
    bookings = db.bookings_for_renter(farmer["id"])
    if not bookings:
        st.info("You have not requested any equipment yet.")
        return
    for b in bookings:
        with st.container(border=True):
            dates = b["start_date"] if b["start_date"] == b["end_date"] else f"{b['start_date']} to {b['end_date']}"
            st.markdown(f"{STATUS_ICON.get(b['status'], '')} **{b['equipment_name']}** · {b['status']}")
            st.caption(f"{dates} · {b['quantity']:g} {_per(b['price_unit'])}(s) · {rupees(b['total_cost'])} · 📍 {b['location']}")
            if b["status"] in ("Pending", "Confirmed"):
                if b["owner_phone"]:
                    st.caption(f"Owner: {b['owner_name'] or 'Owner'} · 📞 {b['owner_phone']}")
                if st.button("Cancel request", key=f"cancel_booking_{b['id']}"):
                    try:
                        db.update_booking_status(b["id"], farmer["id"], "Cancelled")
                    except ValueError as exc:
                        set_flash("error", str(exc))
                    st.rerun()


def _requests_tab(farmer: dict) -> None:
    bookings = db.bookings_for_owner(farmer["id"])
    if not bookings:
        st.info("No one has requested your equipment yet.")
        return
    for b in bookings:
        with st.container(border=True):
            dates = b["start_date"] if b["start_date"] == b["end_date"] else f"{b['start_date']} to {b['end_date']}"
            st.markdown(f"{STATUS_ICON.get(b['status'], '')} **{b['equipment_name']}** · {b['status']}")
            st.caption(f"{b['renter_name']} · 📞 {b['renter_phone']} · {dates} · {b['quantity']:g} {_per(b['price_unit'])}(s) · {rupees(b['total_cost'])}")
            if b["note"]:
                st.write(f"“{b['note']}”")
            actions = st.columns(2)
            if b["status"] == "Pending":
                if actions[0].button("✅ Confirm", key=f"confirm_booking_{b['id']}"):
                    try:
                        db.update_booking_status(b["id"], farmer["id"], "Confirmed")
                    except ValueError as exc:
                        set_flash("error", str(exc))
                    st.rerun()
                if actions[1].button("❌ Decline", key=f"decline_booking_{b['id']}"):
                    db.update_booking_status(b["id"], farmer["id"], "Declined")
                    st.rerun()
            elif b["status"] == "Confirmed":
                if actions[0].button("Cancel booking", key=f"owner_cancel_{b['id']}"):
                    db.update_booking_status(b["id"], farmer["id"], "Cancelled")
                    st.rerun()


def render() -> None:
    farmer = current_farmer()
    profile = db.get_profile(farmer["id"])
    st.header("🚜 Equipment Rental")
    st.caption("Find and rent tractors, harvesters, sprayers and other agricultural equipment, or earn from your own.")
    show_flash()
    tabs = st.tabs(["Find & rent", "List my equipment", "My bookings", "Requests for my equipment"])
    with tabs[0]:
        _find_tab(farmer, profile)
    with tabs[1]:
        _list_tab(farmer, profile)
    with tabs[2]:
        _my_bookings_tab(farmer)
    with tabs[3]:
        _requests_tab(farmer)
    st.caption("Safety: meet the owner, inspect the machine, and agree on price, fuel, operator and deposit before paying. "
               "AgriVision connects farmers but does not handle payments or guarantee equipment condition.")

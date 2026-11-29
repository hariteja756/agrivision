"""Crop Insurance Assistant: eligibility, documents, application steps, claims and a Q&A chat."""
from __future__ import annotations

import streamlit as st

import insurance_data as ins
from views.chat import render_chat

CHAT_CONTEXT = ("The farmer is on the Crop Insurance page. Focus on crop insurance in India (PMFBY and weather-based "
                "schemes): eligibility, required documents, application steps and claim procedures. Premium caps are "
                "2% Kharif, 1.5% Rabi and 5% annual commercial/horticultural crops; loss must be reported within 72 hours "
                f"(helpline {ins.HELPLINE}). Remind the farmer that crops covered, sum insured and cut-off dates vary by "
                "state and season, and that availability depends on the state, so they should confirm locally.")


def _overview() -> None:
    st.info(f"Crop insurance protects your income when weather, pests or disease damage your crop. "
            f"Official portal: **{ins.PORTAL}** · Helpline: **{ins.HELPLINE}** (Krishi Rakshak). "
            "Rules, crops covered and dates vary by state and season, so confirm locally.")
    for scheme in ins.SCHEMES:
        with st.container(border=True):
            st.markdown(f"#### {scheme['name']}")
            st.write(scheme["summary"])
            st.markdown("**Covers**\n" + "\n".join(f"- {c}" for c in scheme["covers"]))
            st.markdown("**Does not cover**\n" + "\n".join(f"- {c}" for c in scheme["not_covered"]))
    st.markdown("### What you pay (maximum share of sum insured)")
    cols = st.columns(len(ins.PREMIUM_RATES))
    for col, (label, rate) in zip(cols, ins.PREMIUM_RATES.items()):
        col.metric(label, f"{rate:g}%")
    st.markdown("### Frequently asked questions")
    for question, answer in ins.FAQS:
        with st.expander(question):
            st.write(answer)


def _eligibility() -> None:
    st.markdown("### Who can get crop insurance?")
    st.markdown("\n".join(f"- {line}" for line in ins.ELIGIBILITY))
    st.markdown("### Quick eligibility check")
    with st.form("insurance_eligibility"):
        c1, c2 = st.columns(2)
        farmer_type = c1.selectbox("You are a", ["Owner-cultivator", "Tenant / sharecropper"])
        state_runs = c2.selectbox("Is PMFBY running in your state this season?", ["Yes", "No", "Not sure"], index=2)
        crop_notified = c1.selectbox("Is your crop notified for your village?", ["Yes", "No", "Not sure"], index=2)
        before_cutoff = c2.selectbox("Is the cut-off date still ahead?", ["Yes", "No", "Not sure"], index=2)
        land = c1.checkbox("I have my land record (or lease)", value=True)
        bank = c2.checkbox("I have a bank account", value=True)
        aadhaar = c1.checkbox("I have Aadhaar", value=True)
        sown = c2.checkbox("I have sown, or am about to sow, the crop", value=True)
        submitted = st.form_submit_button("Check eligibility", type="primary")
    if submitted:
        result = ins.check_eligibility(state_runs_pmfby=state_runs, crop_notified=crop_notified, farmer_type=farmer_type,
                                       has_land_proof=land, has_bank_account=bank, has_aadhaar=aadhaar,
                                       crop_sown_or_planned=sown, before_cutoff=before_cutoff)
        verdict = str(result["verdict"])
        (st.error if result["blockers"] else st.warning if result["todo"] else st.success)(verdict)
        for line in result["blockers"]:
            st.markdown(f"- ❌ {line}")
        for line in result["todo"]:
            st.markdown(f"- ☑️ {line}")
        st.caption("This is a guide, not an official decision. The insurer and your state agriculture department decide.")


def _documents_and_apply() -> None:
    st.markdown("### Documents checklist")
    done = 0
    for i, (name, why) in enumerate(ins.DOCUMENTS):
        if st.checkbox(f"**{name}**: {why}", key=f"ins_doc_{i}"):
            done += 1
    st.progress(done / len(ins.DOCUMENTS), text=f"{done} of {len(ins.DOCUMENTS)} ready")
    checklist = "AgriVision crop insurance checklist\n" + "\n".join(
        f"[{'x' if st.session_state.get(f'ins_doc_{i}') else ' '}] {n}" for i, (n, _) in enumerate(ins.DOCUMENTS))
    st.download_button("⬇️ Download checklist", checklist, file_name="crop_insurance_checklist.txt")
    st.markdown("### How to apply")
    for i, step in enumerate(ins.APPLICATION_STEPS, start=1):
        st.markdown(f"**{i}.** {step}")


def _claims() -> None:
    st.markdown("### How to claim for crop loss")
    st.warning(f"For localised calamities and post-harvest losses, report the loss within **{ins.REPORT_WINDOW_HOURS} hours** "
               f"through the Crop Insurance app, helpline **{ins.HELPLINE}**, your bank, the insurer or the agriculture office.")
    for claim in ins.CLAIM_TYPES:
        with st.expander(claim["name"], expanded=claim is ins.CLAIM_TYPES[0]):
            st.caption(claim["who"])
            for i, step in enumerate(claim["steps"], start=1):
                st.markdown(f"**{i}.** {step}")
    st.markdown("### Tips")
    st.markdown("\n".join(f"- {t}" for t in ins.CLAIM_TIPS))


def _calculator() -> None:
    st.markdown("### Farmer premium calculator")
    st.caption("Sum insured per hectare is notified by your state for each crop. Ask your bank or agriculture office.")
    c1, c2, c3 = st.columns(3)
    category = c1.selectbox("Crop category", list(ins.PREMIUM_RATES), key="ins_calc_cat")
    sum_insured = c2.number_input("Sum insured (₹ per hectare)", min_value=0.0, value=50000.0, step=1000.0, key="ins_calc_si")
    area_ha = c3.number_input("Area (hectares)", min_value=0.0, value=1.0, step=0.25, key="ins_calc_area",
                              help="1 acre is about 0.405 hectare")
    rate = ins.PREMIUM_RATES[category]
    result = ins.farmer_premium(sum_insured, area_ha, rate)
    m1, m2 = st.columns(2)
    m1.metric("Total sum insured", f"₹{result['sum_insured']:,.0f}")
    m2.metric(f"You pay ({rate:g}%)", f"₹{result['premium']:,.0f}")
    st.caption("The Centre and State pay the remaining premium. The real amount is shown at enrolment.")


def render() -> None:
    st.header("🛡️ Crop Insurance Assistant")
    st.caption("Understand eligibility, documents, application steps and claim procedures.")
    tabs = st.tabs(["Overview", "Eligibility", "Documents & apply", "Claims", "Premium", "Ask the assistant"])
    with tabs[0]:
        _overview()
    with tabs[1]:
        _eligibility()
    with tabs[2]:
        _documents_and_apply()
    with tabs[3]:
        _claims()
    with tabs[4]:
        _calculator()
    with tabs[5]:
        render_chat("insurance", context=CHAT_CONTEXT, placeholder="Ask about crop insurance...",
                    suggestions=["Am I eligible?", "Documents needed?", "How do I claim?"], allow_photo=False,
                    empty_hint="Ask anything about crop insurance. Answers are general; confirm details with your agriculture office.")

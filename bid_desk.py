import datetime
import io
import json
import urllib.parse
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Bid Desk", page_icon="📞", layout="wide")

# --- Session State Initialization ---
if "project" not in st.session_state:
    st.session_state.project = {
        "name": "",
        "location": "",
        "bids_due": "",
        "your_phone": "",
        "scope": "",
        "plans_link": "",
        "your_name": "",
        "company": "",
        "your_email": "",
    }

if "calls" not in st.session_state:
    st.session_state.calls = []  # List of dicts

if "active_idx" not in st.session_state:
    st.session_state.active_idx = 0

STATUS_OPTIONS = ["Pending", "Bidding", "No Bid", "Voicemail / No Answer", "Sent Invite"]
STATUS_COLORS = {
    "Pending": "⚪",
    "Bidding": "🟢",
    "No Bid": "🔴",
    "Voicemail / No Answer": "🟡",
    "Sent Invite": "🔵",
}


def parse_bulk_input(raw_text: str) -> list[dict]:
    """Parse pasted CSV or tab-separated (Excel) lines into call list entries."""
    new_entries = []
    for line in raw_text.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        delimiter = "\t" if "\t" in line else ","
        parts = [p.strip() for p in line.split(delimiter)]
        # Pad to 5 columns: company, contact, phone, email, trade
        while len(parts) < 5:
            parts.append("")
        # Skip header row if pasted from Excel
        if parts[0].lower() == "company" and parts[1].lower() == "contact":
            continue
        new_entries.append(
            {
                "company": parts[0],
                "contact": parts[1],
                "phone": parts[2],
                "email": parts[3],
                "trade": parts[4],
                "status": "Pending",
                "notes": "",
                "logged_at": "",
            }
        )
    return new_entries


def build_phone_script(proj: dict, lead: dict) -> str:
    contact = lead["contact"] or "there"
    your_name = proj["your_name"] or "[Your Name]"
    your_company = proj["company"] or "[Your Company]"
    proj_name = proj["name"] or "[Project Name]"
    location = proj["location"] or "[Location]"
    trade = lead["trade"] or proj["scope"] or "[Trade/Scope]"
    bids_due = proj["bids_due"] or "[Bids Due Date]"
    your_phone = proj["your_phone"] or "[Your Phone]"

    return (
        f"Hi {contact}, this is {your_name} with {your_company}. "
        f"We're bidding {proj_name} in {location} and looking for {trade} pricing. "
        f"Bids are due {bids_due}. Are you interested in taking a look at the plans? "
        f"I can send the link right over—and my direct number is {your_phone}."
    )


def build_email_script(proj: dict, lead: dict) -> tuple[str, str]:
    proj_name = proj["name"] or "[Project Name]"
    trade = lead["trade"] or proj["scope"] or "your trade"
    subject = f"Invitation to Bid: {proj_name} ({trade})"

    contact = lead["contact"] or "Team"
    location = proj["location"] or "[Location]"
    bids_due = proj["bids_due"] or "[Bids Due Date]"
    scope = proj["scope"] or trade
    plans_link = proj["plans_link"] or "[Plans Link]"
    your_name = proj["your_name"] or "[Your Name]"
    your_company = proj["company"] or "[Your Company]"
    your_phone = proj["your_phone"] or "[Your Phone]"
    your_email = proj["your_email"] or "[Your Email]"

    body = (
        f"Hi {contact},\n\n"
        f"{your_company} is bidding {proj_name} located in {location}, and we'd love to get a quote from {lead['company'] or 'your team'} for {scope}.\n\n"
        f"- Bids Due: {bids_due}\n"
        f"- Plans & Specs: {plans_link}\n\n"
        f"Please reply to let us know if you'll be bidding, or call me directly at {your_phone} with any questions.\n\n"
        f"Thanks,\n"
        f"{your_name}\n"
        f"{your_company}\n"
        f"{your_phone} | {your_email}"
    )
    return subject, body


def log_call(idx: int, status: str, notes: str = ""):
    st.session_state.calls[idx]["status"] = status
    st.session_state.calls[idx]["notes"] = notes
    st.session_state.calls[idx]["logged_at"] = datetime.datetime.now().strftime("%H:%M:%S")
    # Auto-advance to next pending lead if available
    next_pending = next(
        (i for i in range(idx + 1, len(st.session_state.calls)) if st.session_state.calls[i]["status"] == "Pending"),
        None,
    )
    if next_pending is not None:
        st.session_state.active_idx = next_pending
    elif idx + 1 < len(st.session_state.calls):
        st.session_state.active_idx = idx + 1


# --- Header ---
st.title("📞 Bid desk")
st.caption(
    "Paste your call list, work it top to bottom, and log every call in one click. "
    "The invite scripts fill themselves in from the project details."
)

# --- Sidebar: Save / Load Session ---
with st.sidebar:
    st.header("Session Data")
    st.caption("Data stays in this session. Export a backup anytime.")
    backup_payload = json.dumps(
        {"project": st.session_state.project, "calls": st.session_state.calls},
        indent=2,
    )
    st.download_button(
        "⬇️ Save Session (JSON)",
        data=backup_payload,
        file_name="bid_desk_session.json",
        mime="application/json",
        use_container_width=True,
    )
    uploaded = st.file_uploader("⬆️ Load Session (JSON)", type=["json"])
    if uploaded is not None:
        try:
            data = json.load(uploaded)
            st.session_state.project = data.get("project", st.session_state.project)
            st.session_state.calls = data.get("calls", [])
            st.session_state.active_idx = 0
            st.success("Session loaded.")
        except Exception as e:
            st.error(f"Could not load file: {e}")

    if st.session_state.calls:
        csv_df = pd.DataFrame(st.session_state.calls)
        st.download_button(
            "📊 Export Call Log (CSV)",
            data=csv_df.to_csv(index=False).encode("utf-8"),
            file_name="bid_desk_call_log.csv",
            mime="text/csv",
            use_container_width=True,
        )

# --- Section 1: Project ---
with st.expander("📋 Project Details", expanded=not bool(st.session_state.project["name"])):
    c1, c2 = st.columns(2)
    with c1:
        st.session_state.project["name"] = st.text_input("Project name", value=st.session_state.project["name"])
        st.session_state.project["bids_due"] = st.text_input("Bids due", value=st.session_state.project["bids_due"])
        st.session_state.project["scope"] = st.text_input("Scope", value=st.session_state.project["scope"])
        st.session_state.project["your_name"] = st.text_input("Your name", value=st.session_state.project["your_name"])
        st.session_state.project["your_email"] = st.text_input("Your email", value=st.session_state.project["your_email"])
    with c2:
        st.session_state.project["location"] = st.text_input("Location", value=st.session_state.project["location"])
        st.session_state.project["your_phone"] = st.text_input("Your phone", value=st.session_state.project["your_phone"])
        st.session_state.project["plans_link"] = st.text_input("Plans link", value=st.session_state.project["plans_link"])
        st.session_state.project["company"] = st.text_input("Company", value=st.session_state.project["company"])

# --- Section 2: Tally ---
st.subheader("Tally")
total = len(st.session_state.calls)
counts = {s: sum(1 for c in st.session_state.calls if c["status"] == s) for s in STATUS_OPTIONS}

m1, m2, m3, m4, m5, m6 = st.columns(6)
m1.metric("Total", total)
m2.metric("⚪ Pending", counts["Pending"])
m3.metric("🟢 Bidding", counts["Bidding"])
m4.metric("🔴 No Bid", counts["No Bid"])
m5.metric("🟡 VM / No Ans", counts["Voicemail / No Answer"])
m6.metric("🔵 Sent Invite", counts["Sent Invite"])

if total > 0:
    worked = total - counts["Pending"]
    st.progress(worked / total, text=f"{worked} of {total} worked ({int(worked / total * 100)}%)")

st.divider()

# --- Section 3: Call List ---
st.subheader("Call list")

tab_work, tab_add = st.tabs(["📞 Work Queue", "➕ Add / Paste Contacts"])

with tab_add:
    with st.form("single_add_form", clear_on_submit=True):
        st.markdown("**Add a single contact**")
        r1c1, r1c2 = st.columns(2)
        company = r1c1.text_input("Company")
        contact = r1c2.text_input("Contact")
        r2c1, r2c2, r2c3 = st.columns(3)
        phone = r2c1.text_input("Phone")
        trade = r2c2.text_input("Trade")
        email = r2c3.text_input("Email")
        if st.form_submit_button("Add to call list"):
            if company or contact or phone:
                st.session_state.calls.append(
                    {
                        "company": company,
                        "contact": contact,
                        "phone": phone,
                        "email": email,
                        "trade": trade,
                        "status": "Pending",
                        "notes": "",
                        "logged_at": "",
                    }
                )
                st.success(f"Added {company or contact}.")
                st.rerun()
            else:
                st.warning("Enter at least a company, contact, or phone number.")

    st.markdown("---")
    st.markdown("**Or paste many at once:** `company, contact, phone, email, trade`, one per line. Pasting from Excel works.")
    bulk_text = st.text_area(
        "Bulk paste",
        height=150,
        label_visibility="collapsed",
        placeholder="Acme Electric\tJane Doe\t555-0100\tjane@acme.com\tElectrical",
    )
    if st.button("Import pasted list", type="primary"):
        parsed = parse_bulk_input(bulk_text)
        if parsed:
            st.session_state.calls.extend(parsed)
            st.success(f"Imported {len(parsed)} contacts.")
            st.rerun()
        else:
            st.warning("No valid rows found.")

with tab_work:
    if not st.session_state.calls:
        st.info("Your call list is empty. Switch to the **Add / Paste Contacts** tab to load contacts.")
    else:
        left_col, right_col = st.columns([1.1, 1.4], gap="large")

        with left_col:
            st.markdown("**Queue (top to bottom)**")
            filter_status = st.selectbox("Filter", ["All"] + STATUS_OPTIONS, label_visibility="collapsed")
            for idx, item in enumerate(st.session_state.calls):
                if filter_status != "All" and item["status"] != filter_status:
                    continue
                icon = STATUS_COLORS.get(item["status"], "⚪")
                label = f"{icon} {item['company'] or 'Unnamed'} — {item['contact'] or 'No contact'} ({item['trade'] or 'General'})"
                is_selected = idx == st.session_state.active_idx
                if st.button(
                    label,
                    key=f"select_{idx}",
                    type="primary" if is_selected else "secondary",
                    use_container_width=True,
                ):
                    st.session_state.active_idx = idx
                    st.rerun()

        with right_col:
            idx = min(st.session_state.active_idx, len(st.session_state.calls) - 1)
            lead = st.session_state.calls[idx]

            st.markdown(f"### {lead['company'] or 'Unnamed Company'}")
            st.markdown(
                f"**Contact:** {lead['contact'] or '—'} | "
                f"**Trade:** {lead['trade'] or '—'} | "
                f"**Status:** {STATUS_COLORS[lead['status']]} {lead['status']}"
            )
            st.markdown(
                f"**Phone:** [{lead['phone']}](tel:{lead['phone']}) | "
                f"**Email:** {lead['email'] or '—'}"
            )

            notes = st.text_input("Call notes", value=lead["notes"], key=f"notes_{idx}")

            # One-click logging buttons
            st.markdown("**Log call (one click):**")
            b1, b2, b3, b4 = st.columns(4)
            if b1.button("🟢 Bidding", use_container_width=True):
                log_call(idx, "Bidding", notes)
                st.rerun()
            if b2.button("🟡 VM / No Ans", use_container_width=True):
                log_call(idx, "Voicemail / No Answer", notes)
                st.rerun()
            if b3.button("🔵 Sent Invite", use_container_width=True):
                log_call(idx, "Sent Invite", notes)
                st.rerun()
            if b4.button("🔴 No Bid", use_container_width=True):
                log_call(idx, "No Bid", notes)
                st.rerun()

            st.divider()

            # Auto-filled scripts
            st.markdown("**Phone script**")
            st.info(build_phone_script(st.session_state.project, lead))

            subj, body = build_email_script(st.session_state.project, lead)
            st.markdown("**Email invite**")
            st.code(f"Subject: {subj}\n\n{body}", language=None)

            if lead["email"]:
                mailto = (
                    f"mailto:{urllib.parse.quote(lead['email'])}"
                    f"?subject={urllib.parse.quote(subj)}"
                    f"&body={urllib.parse.quote(body)}"
                )
                st.link_button("✉️ Open in Email Client", mailto, use_container_width=True)

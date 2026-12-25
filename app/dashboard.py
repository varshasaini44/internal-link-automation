import csv
import html
import io
import re
import sys
from pathlib import Path

# Ensure project root is on sys.path when launched via `streamlit run app/dashboard.py`
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from workflow.approvals import get_opportunities, update_opportunity_status

st.set_page_config(
    page_title="Internal Link Approval Dashboard",
    page_icon="🔗",
    layout="wide",
)


def highlight_anchor(paragraph: str, anchor: str) -> str:
    """Safely highlight the verbatim anchor phrase inside the paragraph."""
    safe_para = html.escape(paragraph or "")
    safe_anchor = html.escape(anchor or "")
    if not safe_anchor:
        return safe_para

    pattern = re.compile(re.escape(safe_anchor), re.IGNORECASE)
    return pattern.sub(
        lambda m: (
            f"<mark style='background-color:#fde68a; padding:2px 5px; "
            f"border-radius:4px; font-weight:600; color:#111827;'>{m.group(0)}</mark>"
        ),
        safe_para,
        count=1,
    )


def opportunities_to_csv(rows: list[dict]) -> str:
    """Convert opportunities into a downloadable CSV string."""
    output = io.StringIO()
    fields = [
        "source_url",
        "destination_url",
        "suggested_anchor",
        "paragraph_index",
        "suggested_sentence",
        "relevance_score",
        "semantic_score",
        "priority",
        "approval_status",
        "reason",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


st.title("🔗 Internal Link Automation — Approval Dashboard")

# Load all opportunities once for KPI counts & filter options
all_opps = get_opportunities()

if not all_opps:
    st.warning("No link opportunities found in Supabase yet. Run `python -m engine.pipeline` first.")
    st.stop()

# Top KPI row
total_count = len(all_opps)
pending_count = sum(1 for o in all_opps if o.get("approval_status") == "Pending")
approved_count = sum(1 for o in all_opps if o.get("approval_status") == "Approved")
rejected_count = sum(1 for o in all_opps if o.get("approval_status") == "Rejected")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Opportunities", total_count)
c2.metric("Pending Review", pending_count)
c3.metric("Approved", approved_count)
c4.metric("Rejected", rejected_count)

# Sidebar filters
st.sidebar.header("Filters")
domains = ["All"] + sorted({o["domain"] for o in all_opps if o.get("domain")})
selected_domain = st.sidebar.selectbox("Domain", domains)
selected_status = st.sidebar.selectbox(
    "Approval Status",
    ["Pending", "Approved", "Rejected", "All"],
    index=0,
)
selected_priority = st.sidebar.selectbox(
    "Priority",
    ["All", "High", "Medium", "Low"],
)
search_query = st.sidebar.text_input("Search URL or Anchor", "").strip().lower()

# Export approved links button in sidebar
approved_opps = [o for o in all_opps if o.get("approval_status") == "Approved"]
st.sidebar.divider()
st.sidebar.download_button(
    label=f"⬇️ Export Approved CSV ({len(approved_opps)})",
    data=opportunities_to_csv(approved_opps),
    file_name="approved_internal_links.csv",
    mime="text/csv",
    disabled=len(approved_opps) == 0,
    use_container_width=True,
)

# Apply filters
filtered = [
    o
    for o in all_opps
    if (selected_domain == "All" or o.get("domain") == selected_domain)
    and (selected_status == "All" or o.get("approval_status") == selected_status)
    and (selected_priority == "All" or o.get("priority") == selected_priority)
    and (
        not search_query
        or search_query in (o.get("source_url") or "").lower()
        or search_query in (o.get("destination_url") or "").lower()
        or search_query in (o.get("suggested_anchor") or "").lower()
    )
]

st.subheader(f"Showing {len(filtered)} opportunities ({selected_status})")

if not filtered:
    st.info("No opportunities match your current filters.")
    st.stop()

# Render review cards
for opp in filtered:
    src_id = opp["source_page_id"]
    dst_id = opp["destination_page_id"]
    card_key = f"{src_id}_{dst_id}"
    status = opp.get("approval_status", "Pending")
    priority = opp.get("priority", "Medium")

    with st.container(border=True):
        top_left, top_right = st.columns([4, 2])
        with top_left:
            st.markdown(f"**Source:** [{opp['source_url']}]({opp['source_url']})")
            st.markdown(f"**Destination:** [{opp['destination_url']}]({opp['destination_url']})")
        with top_right:
            st.markdown(
                f"**Score:** `{opp.get('relevance_score', 0)}` &nbsp;|&nbsp; "
                f"**Semantic:** `{opp.get('semantic_score', 0)}`  \n"
                f"**Priority:** `{priority}` &nbsp;|&nbsp; **Status:** `{status}`"
            )

        # Contextual paragraph preview with highlighted anchor
        highlighted = highlight_anchor(
            opp.get("suggested_sentence", ""),
            opp.get("suggested_anchor", ""),
        )
        st.markdown(
            f"<div style='background-color:#f9fafb; color:#111827; padding:12px; "
            f"border-left:4px solid #3b82f6; border-radius:4px; margin:8px 0;'>"
            f"<small style='color:#6b7280;'>Paragraph #{opp.get('paragraph_index', 0)}</small><br/>"
            f"{highlighted}</div>",
            unsafe_allow_html=True,
        )

        if opp.get("reason"):
            st.caption(f"**Why this link helps:** {opp['reason']}")

        # Editable anchor + action buttons
        anchor_col, btn_approve, btn_reject, btn_reset = st.columns([3, 1, 1, 1])
        with anchor_col:
            edited_anchor = st.text_input(
                "Anchor text",
                value=opp.get("suggested_anchor", ""),
                key=f"anchor_{card_key}",
                label_visibility="collapsed",
            )
        with btn_approve:
            if st.button("✅ Approve", key=f"approve_{card_key}", use_container_width=True):
                update_opportunity_status(src_id, dst_id, "Approved", edited_anchor)
                st.rerun()
        with btn_reject:
            if st.button("❌ Reject", key=f"reject_{card_key}", use_container_width=True):
                update_opportunity_status(src_id, dst_id, "Rejected", edited_anchor)
                st.rerun()
        with btn_reset:
            if st.button("↩️ Pending", key=f"pending_{card_key}", use_container_width=True):
                update_opportunity_status(src_id, dst_id, "Pending", edited_anchor)
                st.rerun()
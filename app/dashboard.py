import csv
import hmac
import html
import io
import os
import re
import sys
from pathlib import Path

# Ensure project root is on sys.path when launched via `streamlit run app/dashboard.py`
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import streamlit as st
from workflow.analytics import compute_link_equity, fetch_crawled_pages
from workflow.approvals import get_opportunities, update_opportunity_status
from workflow.handoff import notify_approved_link
from workflow.verification import verify_approved_links

st.set_page_config(
    page_title="Internal Link Approval Dashboard",
    page_icon="🔗",
    layout="wide",
)


def get_admin_password() -> str:
    """Read ADMIN_PASSWORD from Streamlit Secrets (cloud) or .env (local)."""
    try:
        secret_pw = st.secrets.get("ADMIN_PASSWORD", "")
        if secret_pw:
            return str(secret_pw)
    except Exception:
        pass
    return os.getenv("ADMIN_PASSWORD", "")


def render_admin_gate() -> bool:
    """Render sidebar login/logout control and return whether admin mode is active."""
    if "is_admin" not in st.session_state:
        st.session_state["is_admin"] = False

    admin_password = get_admin_password()

    st.sidebar.header("🔐 Admin Access")
    if not admin_password:
        st.sidebar.warning("Read-only mode (`ADMIN_PASSWORD` not configured).")
        st.session_state["is_admin"] = False
        return False

    if st.session_state["is_admin"]:
        st.sidebar.success("Admin mode unlocked")
        if st.sidebar.button("🔒 Lock Admin Mode", use_container_width=True):
            st.session_state["is_admin"] = False
            st.rerun()
        return True

    st.sidebar.caption("Viewing in read-only demo mode. Unlock to approve, reject, or verify links.")
    with st.sidebar.form("admin_login_form", clear_on_submit=True):
        entered_pw = st.text_input("Admin Password", type="password")
        submitted = st.form_submit_button("🔓 Unlock", use_container_width=True)
        if submitted:
            if hmac.compare_digest(entered_pw, admin_password):
                st.session_state["is_admin"] = True
                st.rerun()
            else:
                st.error("Incorrect password.")

    return False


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


def render_live_badge(impl_status: str, verified_at: str | None) -> str:
    """Return a styled HTML badge for the live verification status."""
    styles = {
        "Implemented": ("#dcfce7", "#166534", "✅ Implemented"),
        "Missing": ("#fef3c7", "#92400e", "⚠️ Missing"),
        "Fetch Error": ("#fee2e2", "#991b1b", "⛔ Fetch Error"),
        "Not Checked": ("#f3f4f6", "#374151", "⏳ Not Checked"),
    }
    bg, fg, label = styles.get(impl_status or "Not Checked", styles["Not Checked"])
    ts_html = ""
    if verified_at:
        short_ts = str(verified_at)[:16].replace("T", " ") + " UTC"
        ts_html = f" <span style='color:#6b7280; font-size:0.8em;'>({short_ts})</span>"
    return (
        f"<span style='background-color:{bg}; color:{fg}; padding:2px 8px; "
        f"border-radius:12px; font-size:0.82em; font-weight:600;'>{label}</span>{ts_html}"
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
        "implementation_status",
        "verified_at",
        "reason",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


st.title("🔗 Internal Link Automation — Approval Dashboard")

if st.session_state.get("flash_msg"):
    st.toast(st.session_state.pop("flash_msg"))

# Admin unlock / read-only gate in sidebar
is_admin = render_admin_gate()
st.sidebar.divider()

if not is_admin:
    st.info(
        "👀 **Read-Only Demo Mode** — Browse opportunities, analytics, and export CSVs freely. "
        "Unlock Admin Access in the sidebar to approve, reject, or run live verification."
    )

# Load all opportunities once for KPI counts & filter options
all_opps = get_opportunities()

if not all_opps:
    st.warning("No link opportunities found in Supabase yet. Run `python -m engine.pipeline` first.")
    st.stop()

# Sidebar filters
st.sidebar.header("Filters")
domains = ["All"] + sorted({o["domain"] for o in all_opps if o.get("domain")})
selected_domain = st.sidebar.selectbox("Domain", domains)
selected_status = st.sidebar.selectbox(
    "Approval Status",
    ["Pending", "Approved", "Rejected", "All"],
    index=0,
)
selected_impl = st.sidebar.selectbox(
    "Live Status",
    ["All", "Implemented", "Missing", "Not Checked", "Fetch Error"],
)
selected_priority = st.sidebar.selectbox(
    "Priority",
    ["All", "High", "Medium", "Low"],
)
search_query = st.sidebar.text_input("Search URL or Anchor", "").strip().lower()

# Scope opportunities by selected domain for KPIs & analytics
domain_opps = [
    o for o in all_opps if selected_domain == "All" or o.get("domain") == selected_domain
]

# Top KPI row
total_count = len(domain_opps)
pending_count = sum(1 for o in domain_opps if o.get("approval_status") == "Pending")
approved_count = sum(1 for o in domain_opps if o.get("approval_status") == "Approved")
rejected_count = sum(1 for o in domain_opps if o.get("approval_status") == "Rejected")
implemented_count = sum(
    1 for o in domain_opps if o.get("implementation_status") == "Implemented"
)

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total Opportunities", total_count)
c2.metric("Pending Review", pending_count)
c3.metric("Approved", approved_count)
c4.metric("Rejected", rejected_count)
c5.metric("Implemented (Live)", implemented_count)

# Export & Live Verification actions in sidebar
approved_opps = [o for o in domain_opps if o.get("approval_status") == "Approved"]
st.sidebar.divider()
st.sidebar.download_button(
    label=f"⬇️ Export Approved CSV ({len(approved_opps)})",
    data=opportunities_to_csv(approved_opps),
    file_name="approved_internal_links.csv",
    mime="text/csv",
    disabled=len(approved_opps) == 0,
    use_container_width=True,
)

if is_admin:
    target_domain = None if selected_domain == "All" else selected_domain
    if st.sidebar.button(
        f"🔍 Verify Approved Links ({len(approved_opps)})",
        disabled=len(approved_opps) == 0,
        use_container_width=True,
    ):
        with st.spinner("Crawling approved source pages to check live HTML..."):
            summary = verify_approved_links(domain=target_domain, delay=0.5)
        st.sidebar.success(
            f"Checked {summary['total']}: {summary['implemented']} live, "
            f"{summary['missing']} missing, {summary['errors']} errors."
        )
        st.rerun()

# Two main workspace tabs
tab_queue, tab_analytics = st.tabs(
    ["🔗 Approval Queue", "📊 Orphan Pages & Link Equity"]
)

# ======================== TAB 1: APPROVAL QUEUE ========================
with tab_queue:
    filtered = [
        o
        for o in domain_opps
        if (selected_status == "All" or o.get("approval_status") == selected_status)
        and (
            selected_impl == "All"
            or (o.get("implementation_status") or "Not Checked") == selected_impl
        )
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
    else:
        for opp in filtered:
            src_id = opp["source_page_id"]
            dst_id = opp["destination_page_id"]
            card_key = f"{src_id}_{dst_id}"
            status = opp.get("approval_status", "Pending")
            priority = opp.get("priority", "Medium")
            impl_status = opp.get("implementation_status") or "Not Checked"
            verified_at = opp.get("verified_at")

            with st.container(border=True):
                top_left, top_right = st.columns([4, 2])
                with top_left:
                    st.markdown(f"**Source:** [{opp['source_url']}]({opp['source_url']})")
                    st.markdown(
                        f"**Destination:** [{opp['destination_url']}]({opp['destination_url']})"
                    )
                with top_right:
                    st.markdown(
                        f"**Score:** `{opp.get('relevance_score', 0)}` &nbsp;|&nbsp; "
                        f"**Semantic:** `{opp.get('semantic_score', 0)}`  \n"
                        f"**Priority:** `{priority}` &nbsp;|&nbsp; **Status:** `{status}`"
                    )
                    st.markdown(
                        render_live_badge(impl_status, verified_at),
                        unsafe_allow_html=True,
                    )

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

                anchor_col, btn_approve, btn_reject, btn_reset = st.columns([3, 1, 1, 1])
                with anchor_col:
                    edited_anchor = st.text_input(
                        "Anchor text",
                        value=opp.get("suggested_anchor", ""),
                        key=f"anchor_{card_key}",
                        label_visibility="collapsed",
                        disabled=not is_admin,
                    )
                with btn_approve:
                    if st.button(
                        "✅ Approve",
                        key=f"approve_{card_key}",
                        use_container_width=True,
                        disabled=not is_admin,
                    ) and is_admin:
                        update_opportunity_status(src_id, dst_id, "Approved", edited_anchor)
                        handoff_msgs = notify_approved_link(opp, edited_anchor)
                        st.session_state["flash_msg"] = "Approved! " + (
                            " | ".join(handoff_msgs) if handoff_msgs else ""
                        )
                        st.rerun()
                with btn_reject:
                    if st.button(
                        "❌ Reject",
                        key=f"reject_{card_key}",
                        use_container_width=True,
                        disabled=not is_admin,
                    ) and is_admin:
                        update_opportunity_status(src_id, dst_id, "Rejected", edited_anchor)
                        st.rerun()
                with btn_reset:
                    if st.button(
                        "↩️ Pending",
                        key=f"pending_{card_key}",
                        use_container_width=True,
                        disabled=not is_admin,
                    ) and is_admin:
                        update_opportunity_status(src_id, dst_id, "Pending", edited_anchor)
                        st.rerun()

# ======================== TAB 2: ANALYTICS & ORPHAN PAGES ========================
with tab_analytics:
    pages = fetch_crawled_pages(selected_domain)

    if not pages:
        st.info("No crawled pages found in Supabase `pages` table for this domain.")
    else:
        metrics = compute_link_equity(pages, domain_opps)
        df_pages = pd.DataFrame(metrics["page_rows"])
        df_orphans = pd.DataFrame(metrics["orphan_rows"])

        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Crawled Pages", metrics["total_pages"])
        a2.metric("Orphan / Unlinked Pages", metrics["orphan_count"])
        a3.metric("Orphans with AI Rescue Opps", metrics["rescuable_orphan_count"])
        impl_rate = (
            round((implemented_count / approved_count) * 100, 1)
            if approved_count > 0
            else 0.0
        )
        a4.metric("Implementation Rate", f"{impl_rate}%")

        if not metrics["has_live_graph"]:
            st.caption(
                "Note: Crawled pages do not store a live outbound link graph yet, so "
                "'Orphan / Unlinked Pages' currently flags crawled pages with 0 approved or live incoming links."
            )

        st.divider()

        # Priority & Live Status Breakdown
        col_left, col_right = st.columns(2)
        with col_left:
            st.subheader("Opportunities by Priority")
            priority_counts = (
                pd.Series([o.get("priority", "Medium") for o in domain_opps])
                .value_counts()
                .reindex(["High", "Medium", "Low"], fill_value=0)
            )
            st.bar_chart(priority_counts)

        with col_right:
            st.subheader("Top Target Pages (Most AI Inlink Opps)")
            top_targets = (
                df_pages[df_pages["AI Inlink Opps"] > 0]
                .sort_values("AI Inlink Opps", ascending=False)
                .head(10)[["URL", "AI Inlink Opps", "Approved Inlinks"]]
                .set_index("URL")
            )
            if not top_targets.empty:
                st.bar_chart(top_targets["AI Inlink Opps"])
            else:
                st.info("No target page opportunities yet.")

        st.divider()

        # Top Donor Hubs vs Orphan Pages Table
        st.subheader("🚨 Orphan Pages Needing Internal Links")
        only_rescuable = st.checkbox(
            "Show only orphan pages with ready AI link opportunities",
            value=True,
        )
        orphan_view = (
            df_orphans[df_orphans["AI Inlink Opps"] > 0]
            if (only_rescuable and not df_orphans.empty)
            else df_orphans
        )

        if not orphan_view.empty:
            orphan_view = orphan_view.sort_values("AI Inlink Opps", ascending=False)
            st.dataframe(
                orphan_view[
                    ["URL", "Title", "Live Inlinks", "AI Inlink Opps", "Approved Inlinks"]
                ],
                use_container_width=True,
                hide_index=True,
            )
            st.download_button(
                label=f"⬇️ Export Orphan Pages CSV ({len(orphan_view)})",
                data=orphan_view.to_csv(index=False),
                file_name="orphan_pages_audit.csv",
                mime="text/csv",
            )
        else:
            st.success("No orphan pages match this filter.")

        st.divider()

        st.subheader("🌐 Full Page Link-Equity Table")
        st.dataframe(
            df_pages.sort_values("AI Inlink Opps", ascending=False)[
                [
                    "URL",
                    "Title",
                    "Live Inlinks",
                    "Live Outlinks",
                    "AI Inlink Opps",
                    "Approved Inlinks",
                    "AI Outlink Opps",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )
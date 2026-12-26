import os
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

load_dotenv()


def _get_config(key: str) -> str:
    """Read webhook URL from Streamlit Secrets (cloud) or .env (local)."""
    try:
        import streamlit as st
        val = st.secrets.get(key, "")
        if val:
            return str(val).strip()
    except Exception:
        pass
    return os.getenv(key, "").strip()


def send_to_google_sheets(opp: dict, anchor: str) -> tuple[bool, str]:
    """Append an approved link row to Google Sheets via Apps Script webhook."""
    webhook_url = _get_config("GOOGLE_SHEETS_WEBHOOK_URL")
    if not webhook_url:
        return False, "Google Sheets webhook not configured"

    payload = {
        "approved_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "domain": opp.get("domain", ""),
        "source_url": opp.get("source_url", ""),
        "destination_url": opp.get("destination_url", ""),
        "suggested_anchor": anchor,
        "paragraph_index": opp.get("paragraph_index", 0),
        "suggested_sentence": opp.get("suggested_sentence", ""),
        "relevance_score": opp.get("relevance_score", 0),
        "priority": opp.get("priority", "Medium"),
        "reason": opp.get("reason", ""),
        "status": "Pending Implementation",
    }

    try:
        resp = requests.post(webhook_url, json=payload, timeout=10)
        resp.raise_for_status()
        return True, "Synced to Google Sheets"
    except Exception as exc:
        return False, f"Sheets error: {exc}"


def send_to_slack(opp: dict, anchor: str) -> tuple[bool, str]:
    """Send a formatted approval card to a Slack channel via Incoming Webhook."""
    webhook_url = _get_config("SLACK_WEBHOOK_URL")
    if not webhook_url:
        return False, "Slack webhook not configured"

    src = opp.get("source_url", "")
    dst = opp.get("destination_url", "")
    priority = opp.get("priority", "Medium")
    score = opp.get("relevance_score", 0)
    para_idx = opp.get("paragraph_index", 0)
    sentence = (opp.get("suggested_sentence") or "")[:350]
    reason = opp.get("reason", "")

    payload = {
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": "🔗 New Internal Link Approved",
                },
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Priority:* `{priority}`"},
                    {"type": "mrkdwn", "text": f"*Relevance Score:* `{score}`"},
                ],
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"*Source Page:* <{src}|{src}>\n"
                        f"*Target Page:* <{dst}|{dst}>\n"
                        f"*Anchor Text:* `{anchor}` (Paragraph #{para_idx})"
                    ),
                },
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Context:*\n> {sentence}",
                },
            },
            {
                "type": "context",
                "elements": [
                    {"type": "mrkdwn", "text": f"*Why:* {reason}"},
                ],
            },
        ]
    }

    try:
        resp = requests.post(webhook_url, json=payload, timeout=10)
        resp.raise_for_status()
        return True, "Sent to Slack"
    except Exception as exc:
        return False, f"Slack error: {exc}"


def notify_approved_link(opp: dict, anchor: str) -> list[str]:
    """Trigger all configured handoff channels without blocking approval."""
    messages = []
    for sender in (send_to_google_sheets, send_to_slack):
        ok, msg = sender(opp, anchor)
        if ok or "not configured" not in msg:
            messages.append(msg)
    return messages
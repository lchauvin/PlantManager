"""Push notification delivery via Slack Incoming Webhooks."""

import logging
import requests

from .config import Settings

logger = logging.getLogger(__name__)

# Slack message color per severity
_COLOR = {
    "urgent": "#FF0000",   # red
    "warning": "#FFA500",  # orange
    "info": "#36A64F",     # green
    "ok": "#36A64F",
}

_EMOJI = {
    "urgent": ":rotating_light:",
    "warning": ":warning:",
    "info": ":seedling:",
    "ok": ":white_check_mark:",
}


def send_alert(title: str, message: str, severity: str, settings: Settings) -> bool:
    """POST a Slack message via Incoming Webhook.

    Uses Slack's attachment format for colored, structured messages.
    Returns True on success, False on failure.
    """
    if not settings.slack_webhook_url:
        logger.error("SLACK_WEBHOOK_URL is not configured")
        return False

    emoji = _EMOJI.get(severity, ":seedling:")
    color = _COLOR.get(severity, "#36A64F")

    payload = {
        "attachments": [
            {
                "color": color,
                "title": f"{emoji} {title}",
                "text": message,
                "footer": "Plant Monitor",
            }
        ]
    }

    try:
        resp = requests.post(settings.slack_webhook_url, json=payload, timeout=10)
        resp.raise_for_status()
        logger.info("Slack notification sent [%s]: %s", severity, title)
        return True
    except requests.RequestException as exc:
        logger.error("Failed to send Slack notification: %s", exc)
        return False


def notify_on_analysis(
    location: str,
    plant_name: str,
    severity: str,
    flags: list[str],
    diagnosis_text: str,
    settings: Settings,
) -> bool:
    """Format and send a Slack alert for a flagged plant reading."""
    if severity == "ok":
        return False

    display = plant_name.replace("_", " ").title()
    flag_str = ", ".join(f.replace("_", " ") for f in flags)
    title = f"{display} needs attention" if severity == "urgent" else f"{display} - {flag_str}"
    message = f"*{location}/{plant_name}*\n{diagnosis_text}"

    return send_alert(title, message, severity, settings)


def send_daily_digest(digest_text: str, settings: Settings) -> bool:
    """Send the morning digest to Slack."""
    return send_alert("Plant Daily Digest", digest_text, "info", settings)

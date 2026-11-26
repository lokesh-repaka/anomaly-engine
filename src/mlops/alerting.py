from __future__ import annotations

import httpx

from src.config import get_settings
from src.core.logging import get_logger

logger = get_logger(__name__)


async def send_slack_alert(title: str, message: str, severity: str = "warning") -> bool:
    """Dispatches formatted alert payload to configured Slack/webhook endpoint."""
    settings = get_settings()
    if not settings.SLACK_WEBHOOK_URL:
        logger.debug("slack_alert_skipped_no_webhook", title=title)
        return False

    color_map = {
        "critical": "#E02424",  # Red
        "warning": "#F59E0B",   # Amber
        "info": "#10B981",      # Emerald
    }
    color = color_map.get(severity.lower(), "#3B82F6")

    payload = {
        "attachments": [
            {
                "color": color,
                "title": f"🛡️ ANOMOLY MLOps: {title}",
                "text": message,
                "footer": f"ANOMOLY Platform ({settings.APP_ENV})",
                "ts": int(httpx.__version__ and 1),
            }
        ]
    }

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(settings.SLACK_WEBHOOK_URL, json=payload)
            if resp.status_code < 300:
                logger.info("slack_alert_sent", title=title, severity=severity)
                return True
            logger.warning("slack_alert_failed_status", status=resp.status_code, body=resp.text)
            return False
    except Exception as e:
        logger.warning("slack_alert_exception", error=str(e), title=title)
        return False

import logging
import os

import httpx
from fastapi import HTTPException

from email_guard import _assert_safe_email

logger = logging.getLogger(__name__)
EMAIL_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
EMAIL_FROM_NAME = "Concurso Aparecida de Goiânia 2026"
EMAIL_REPLY_TO = None
BILLING_CODES = ("insufficient_credits", "integration_disabled", "daily_limit_reached")


_db = None


def set_db(db):
    global _db
    _db = db


async def _load_cfg() -> dict:
    if _db is None:
        return {}
    return await _db.settings.find_one({"_id": "main"}) or {}


async def _send_own_resend(cfg: dict, *, to, subject, html, idempotency_key) -> str:
    name = (cfg.get("email_from_name") or EMAIL_FROM_NAME).replace("<", "").replace(">", "")
    headers = {"Authorization": f"Bearer {cfg['resend_api_key']}"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    payload = {"from": f"{name} <{cfg['email_from']}>", "to": to, "subject": subject, "html": html}
    if cfg.get("email_reply_to"):
        payload["reply_to"] = cfg["email_reply_to"]
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post("https://api.resend.com/emails", headers=headers, json=payload)
    if resp.status_code in (200, 202):
        return resp.json().get("id", "")
    try:
        msg = resp.json().get("message", "")
    except ValueError:
        msg = ""
    logger.warning("Resend (conta própria) falhou: %s %s", resp.status_code, msg[:200])
    if resp.status_code == 429:
        raise HTTPException(429, "Too many emails, try again in a few minutes")
    raise HTTPException(502, f"Resend: {msg or resp.status_code}")


async def send_email(*, to: list[str], subject: str, html: str, idempotency_key: str | None = None) -> str:
    """Send one email; `html` comes from a server-side template (G4). Returns the provider id."""
    _assert_safe_email(subject, html)
    cfg = await _load_cfg()
    if cfg.get("email_provider") == "resend" and cfg.get("resend_api_key") and cfg.get("email_from"):
        return await _send_own_resend(cfg, to=to, subject=subject, html=html, idempotency_key=idempotency_key)
    if cfg.get("email_reply_to"):
        reply_to = cfg["email_reply_to"]
    else:
        reply_to = EMAIL_REPLY_TO
    key = os.environ.get("EMERGENT_EMAIL_KEY")
    if not key:
        raise HTTPException(503, "Email is not configured yet")
    payload = {"to": to, "subject": subject, "html": html, "from_name": EMAIL_FROM_NAME}
    if reply_to:
        payload["contact_email"] = reply_to
    if idempotency_key:
        payload["idempotency_key"] = idempotency_key
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{EMAIL_BASE.rstrip('/')}/api/v1/email/send",
                                 headers={"X-Email-Key": key}, json=payload)
    if resp.status_code == 202:
        return resp.json().get("id", "")
    try:
        err = resp.json()
    except ValueError:
        err = {}
    if err.get("code") in BILLING_CODES:
        logger.warning("Email paused: %s: %s", err.get("code"), err.get("message", ""))
        raise HTTPException(503, "Email is temporarily unavailable")
    if resp.status_code == 422:
        logger.warning("Email rejected: %s", err.get("error") or resp.text[:200])
        raise HTTPException(422, "This email could not be sent")
    if resp.status_code == 429:
        raise HTTPException(429, "Too many emails, try again in a few minutes")
    logger.error("Email send failed: %s %s", resp.status_code, resp.text[:200])
    raise HTTPException(502, "Failed to send email")

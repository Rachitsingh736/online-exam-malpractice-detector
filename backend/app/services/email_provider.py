"""Email providers. Azure 'Succeeded' is accepted for delivery, not inbox delivery."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from app.core.config import settings

logger = logging.getLogger(__name__)
_SECRET_RE = re.compile(r"(accesskey=)[^;'\"]+|((?:AccountKey|SharedAccessKey)=)[^;'\"]+", re.I)


@dataclass
class OutboundEmail:
    to: str
    subject: str
    plain_text: str
    html: str


@dataclass
class SendResult:
    status: str
    operation_id: str | None
    detail: str


class EmailProvider:
    name = "development"

    def send(self, message: OutboundEmail) -> SendResult:
        raise NotImplementedError


def _safe_detail(text: str) -> str:
    def _redact(match: re.Match) -> str:
        return (match.group(1) or match.group(2) or "") + "***"

    cleaned = _SECRET_RE.sub(_redact, text or "")
    if "token=" in cleaned.lower():
        return "The email provider rejected the message."
    return cleaned[:300]


class AzureEmailProvider(EmailProvider):
    name = "azure"

    def send(self, message: OutboundEmail) -> SendResult:
        if not settings.azure_communication_connection_string or not settings.azure_email_sender:
            return SendResult("FAILED", None, "Email provider is not configured.")
        from azure.communication.email import EmailClient
        from azure.core.exceptions import HttpResponseError

        client = EmailClient.from_connection_string(settings.azure_communication_connection_string)
        payload = {
            "senderAddress": settings.azure_email_sender,
            "recipients": {"to": [{"address": message.to}]},
            "content": {
                "subject": message.subject,
                "plainText": message.plain_text,
                "html": message.html,
            },
        }
        attempts = 0
        while attempts < 2:
            attempts += 1
            try:
                poller = client.begin_send(payload)
                result = poller.result(timeout=settings.email_poll_timeout_seconds)
            except HttpResponseError as exc:
                status_code = getattr(exc, "status_code", None)
                if status_code == 429 and attempts < 2:
                    continue
                logger.info("email provider rejected a message status=%s", status_code)
                return SendResult("FAILED", None, _safe_detail(str(exc)) or "The email provider rejected the message.")
            except Exception as exc:
                if "timeout" in type(exc).__name__.lower():
                    logger.info("email poll timed out; status left as processing")
                    return SendResult("PROCESSING", None, "Azure accepted the request. Delivery status is still processing.")
                logger.info("email provider failed without a readable status")
                return SendResult("FAILED", None, "The email provider could not accept the message.")
            status = str((result or {}).get("status") or "")
            operation_id = str((result or {}).get("id") or "") or None
            if status == "Succeeded":
                return SendResult(
                    "ACCEPTED_FOR_DELIVERY",
                    operation_id,
                    "Azure accepted the message for delivery. This does not confirm it reached the inbox.",
                )
            if status in {"Failed", "Canceled"}:
                error = (result or {}).get("error") or {}
                detail = error.get("message") if isinstance(error, dict) else str(error)
                return SendResult("FAILED", operation_id, _safe_detail(detail or "Azure did not accept the message."))
            return SendResult("PROCESSING", operation_id, "Azure has not finished accepting the message.")
        return SendResult("FAILED", None, "The email provider rate limit was reached.")


class DevelopmentEmailProvider(EmailProvider):
    name = "development"

    def send(self, message: OutboundEmail) -> SendResult:
        return SendResult(
            "ACCEPTED_FOR_DELIVERY",
            None,
            "Local preview only. No email was sent.",
        )


class TestEmailProvider(EmailProvider):
    name = "test"
    sent: list[OutboundEmail] = []

    def send(self, message: OutboundEmail) -> SendResult:
        self.sent.append(message)
        return SendResult("ACCEPTED_FOR_DELIVERY", "test-operation", "Test provider accepted the message. No email was sent.")


_test_provider = TestEmailProvider()


def get_provider() -> EmailProvider:
    name = (settings.email_provider or "development").lower()
    if name == "azure":
        return AzureEmailProvider()
    if name == "test":
        return _test_provider
    return DevelopmentEmailProvider()

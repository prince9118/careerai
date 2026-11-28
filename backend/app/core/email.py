import asyncio
import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

log = logging.getLogger(__name__)


@dataclass
class Email:
    to: str
    subject: str
    text: str


class EmailSender(Protocol):
    async def send(self, email: Email) -> None: ...


class SMTPEmailSender:
    def __init__(self, host: str, port: int, sender: str) -> None:
        self.host, self.port, self.sender = host, port, sender

    def _send_sync(self, email: Email) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, email.to, email.subject
        msg.set_content(email.text)
        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            smtp.send_message(msg)

    async def send(self, email: Email) -> None:
        try:
            await asyncio.to_thread(self._send_sync, email)
        except OSError:
            # Email failure must not fail the user's request; the action can be retried.
            log.exception("email send failed", extra={"to": email.to, "subject": email.subject})


class ConsoleEmailSender:
    async def send(self, email: Email) -> None:
        log.info("EMAIL to=%s subject=%s\n%s", email.to, email.subject, email.text)


class MemoryEmailSender:
    def __init__(self) -> None:
        self.outbox: list[Email] = []

    async def send(self, email: Email) -> None:
        self.outbox.append(email)

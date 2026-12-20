"""Bilingual Email and WhatsApp notification builder and dispatcher for ATHAR AI story watching."""

from __future__ import annotations

import asyncio
import html as html_lib
import smtplib
import uuid
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Awaitable, Callable
from urllib.parse import urlencode

import httpx

from app.config import Settings, get_settings
from app.schemas import VerifiedChange, WatchNotificationRecord, WatchRecord
from app.security import redact_secrets

EmailSenderFn = Callable[[str, str, str, str], Awaitable[None]]
WhatsAppSenderFn = Callable[[str, str], Awaitable[None]]


def build_comparison_link(watch: WatchRecord, changes: list[VerifiedChange], base_url: str) -> str:
    """Build direct deep-link URL to ATHAR AI side-by-side comparison screen."""
    base = (base_url or "http://127.0.0.1:3000").rstrip("/")
    first = changes[0] if changes else None
    params: list[tuple[str, str]] = []
    if watch.investigation_id:
        params.append(("id", watch.investigation_id))
    params.append(("screen", "comparison"))
    if first is not None:
        params.append(("a", first.source_snapshot_a))
        params.append(("b", first.source_snapshot_b))
        params.append(("chg", first.change_id))
    return f"{base}/?{urlencode(params)}"


def build_unwatch_link(watch: WatchRecord, base_url: str) -> str:
    """Build cryptographic one-click unwatch URL."""
    base = (base_url or "http://127.0.0.1:3000").rstrip("/")
    return f"{base}/api/watches/unwatch/{watch.unwatch_token}"


def _format_notification_content(
    watch: WatchRecord,
    changes: list[VerifiedChange],
    *,
    comparison_url: str,
    unwatch_url: str,
) -> tuple[str, str, str, str]:
    """Return (email_subject, email_text, email_html, whatsapp_text) for verified changes."""
    is_ar = watch.ui_language == "ar"
    title = watch.title or watch.canonical_url or watch.url
    lead = changes[0]

    why_en = (
        f"Why you are seeing this: You asked ATHAR AI to watch {watch.url} "
        f"(subscribed {watch.created_at[:19].replace('T', ' ')} UTC) and notify you via "
        f"this channel whenever verified {'or cosmetic ' if watch.include_cosmetic else 'substantive '}edits occur."
    )
    why_ar = (
        f"سبب وصول هذا التنبيه: لقد طلبت من منصة أثر مراقبة الرابط {watch.url} "
        f"(بتاريخ {watch.created_at[:19].replace('T', ' ')} UTC) وإرسال تنبيه عند رصد "
        f"{'أي تعديلات موثّقة بما فيها الشكلية' if watch.include_cosmetic else 'تعديلات جوهرية موثّقة'}."
    )

    if is_ar:
        subject = f"[أثر] رصد تغيّر موثّق ({len(changes)}): {title[:90]}"
        blocks_txt = []
        blocks_html = []
        for idx, chg in enumerate(changes[:4], start=1):
            before_val = chg.before_text or "[إضافة جديدة — لم يكن موجوداً]"
            after_val = chg.after_text or "[تم الحذف — لم يعد موجوداً]"
            blocks_txt.append(
                f"#{idx} [{chg.change_type} | {chg.verification_status}]\n"
                f"قبل التعديل (BEFORE): {before_val}\n"
                f"بعد التعديل (AFTER): {after_val}\n"
                f"الإيضاح: {chg.explanation_ar}"
            )
            blocks_html.append(
                f"<div style='border:1px solid #DFD4C3;border-radius:12px;padding:12px 14px;margin:10px 0;background:#FFFDF9;'>"
                f"<p style='margin:0 0 6px;font-size:12px;color:#0F5132;font-weight:700;'>#{idx} · {html_lib.escape(chg.change_type)} ({html_lib.escape(chg.verification_status)})</p>"
                f"<p style='margin:6px 0;padding:8px;background:#FBEAE5;border-right:3px solid #B5533C;'><strong>قبل:</strong> {html_lib.escape(before_val)}</p>"
                f"<p style='margin:6px 0;padding:8px;background:#E8F3ED;border-right:3px solid #0F5132;'><strong>بعد:</strong> {html_lib.escape(after_val)}</p>"
                f"<p style='margin:6px 0 0;font-size:13px;color:#475569;'>{html_lib.escape(chg.explanation_ar)}</p>"
                f"</div>"
            )
        plain_text = (
            f"منصة أثر (ATHAR AI) — رصد تغيّر موثّق\n"
            f"الخبر: {title}\n"
            f"الرابط: {watch.url}\n\n"
            + "\n\n".join(blocks_txt)
            + f"\n\nرابط المقارنة المباشرة:\n{comparison_url}"
            + f"\n\n{why_ar}"
            + f"\n\nلإلغاء المراقبة بنقرة واحدة:\n{unwatch_url}\n"
        )
        html_body = (
            "<div dir='rtl' style='font-family:Segoe UI,Tahoma,Arial,sans-serif;max-width:640px;margin:0 auto;padding:24px;background:#F4EBDD;color:#14213D;'>"
            "<div style='border-top:4px solid #0F5132;background:#FCF9F4;border-radius:16px;padding:20px;border:1px solid #DFD4C3;'>"
            f"<h2 style='margin:0 0 6px;color:#14213D;'>رصد تغيّر موثّق في الخبر</h2>"
            f"<p style='margin:0 0 12px;color:#5B5248;font-size:13px;'>{html_lib.escape(title)}</p>"
            + "".join(blocks_html)
            + f"<p style='margin:16px 0;'><a href='{html_lib.escape(comparison_url)}' style='display:inline-block;background:#0F5132;color:#FFFDF9;text-decoration:none;padding:10px 18px;border-radius:10px;font-weight:700;'>فتح المقارنة الكاملة</a></p>"
            + f"<hr style='border:none;border-top:1px solid #DFD4C3;margin:16px 0;'/>"
            + f"<p style='font-size:12px;color:#5B5248;line-height:1.6;'>{html_lib.escape(why_ar)}</p>"
            + f"<p style='font-size:12px;margin:8px 0 0;'><a href='{html_lib.escape(unwatch_url)}' style='color:#B5533C;'>إلغاء مراقبة هذه القصة بنقرة واحدة</a></p>"
            + "</div></div>"
        )
        whatsapp_text = (
            f"*أثر (ATHAR AI) — تغيّر موثّق*\n"
            f"{title}\n\n"
            f"*قبل:* {lead.before_text or '[إضافة جديدة]'}\n"
            f"*بعد:* {lead.after_text or '[تم الحذف]'}\n\n"
            f"المقارنة: {comparison_url}\n\n"
            f"{why_ar}\n"
            f"إلغاء المراقبة بنقرة واحدة: {unwatch_url}"
        )
        return subject, plain_text, html_body, whatsapp_text

    subject = f"[ATHAR AI] Verified edit detected ({len(changes)}): {title[:90]}"
    blocks_txt = []
    blocks_html = []
    for idx, chg in enumerate(changes[:4], start=1):
        before_val = chg.before_text or "[Added passage — not present earlier]"
        after_val = chg.after_text or "[Removed passage — absent later]"
        blocks_txt.append(
            f"#{idx} [{chg.change_type} | {chg.verification_status}]\n"
            f"BEFORE: {before_val}\n"
            f"AFTER: {after_val}\n"
            f"Summary: {chg.explanation_en}"
        )
        blocks_html.append(
            f"<div style='border:1px solid #DFD4C3;border-radius:12px;padding:12px 14px;margin:10px 0;background:#FFFDF9;'>"
            f"<p style='margin:0 0 6px;font-size:12px;color:#0F5132;font-weight:700;'>#{idx} · {html_lib.escape(chg.change_type)} ({html_lib.escape(chg.verification_status)})</p>"
            f"<p style='margin:6px 0;padding:8px;background:#FBEAE5;border-left:3px solid #B5533C;'><strong>BEFORE:</strong> {html_lib.escape(before_val)}</p>"
            f"<p style='margin:6px 0;padding:8px;background:#E8F3ED;border-left:3px solid #0F5132;'><strong>AFTER:</strong> {html_lib.escape(after_val)}</p>"
            f"<p style='margin:6px 0 0;font-size:13px;color:#475569;'>{html_lib.escape(chg.explanation_en)}</p>"
            f"</div>"
        )

    plain_text = (
        f"ATHAR AI — Verified Story Change Alert\n"
        f"Story: {title}\n"
        f"URL: {watch.url}\n\n"
        + "\n\n".join(blocks_txt)
        + f"\n\nOpen Side-by-Side Comparison:\n{comparison_url}"
        + f"\n\n{why_en}"
        + f"\n\nOne-click Unwatch:\n{unwatch_url}\n"
    )
    html_body = (
        "<div dir='ltr' style='font-family:Segoe UI,Arial,sans-serif;max-width:640px;margin:0 auto;padding:24px;background:#F4EBDD;color:#14213D;'>"
        "<div style='border-top:4px solid #0F5132;background:#FCF9F4;border-radius:16px;padding:20px;border:1px solid #DFD4C3;'>"
        f"<h2 style='margin:0 0 6px;color:#14213D;'>Verified Change Detected</h2>"
        f"<p style='margin:0 0 12px;color:#5B5248;font-size:13px;'>{html_lib.escape(title)}</p>"
        + "".join(blocks_html)
        + f"<p style='margin:16px 0;'><a href='{html_lib.escape(comparison_url)}' style='display:inline-block;background:#0F5132;color:#FFFDF9;text-decoration:none;padding:10px 18px;border-radius:10px;font-weight:700;'>Open Comparison</a></p>"
        + f"<hr style='border:none;border-top:1px solid #DFD4C3;margin:16px 0;'/>"
        + f"<p style='font-size:12px;color:#5B5248;line-height:1.6;'>{html_lib.escape(why_en)}</p>"
        + f"<p style='font-size:12px;margin:8px 0 0;'><a href='{html_lib.escape(unwatch_url)}' style='color:#B5533C;'>One-click unwatch this story</a></p>"
        + "</div></div>"
    )
    whatsapp_text = (
        f"*ATHAR AI — Verified Edit*\n"
        f"{title}\n\n"
        f"*BEFORE:* {lead.before_text or '[Added passage]'}\n"
        f"*AFTER:* {lead.after_text or '[Removed passage]'}\n\n"
        f"Comparison: {comparison_url}\n\n"
        f"{why_en}\n"
        f"One-click unwatch: {unwatch_url}"
    )
    return subject, plain_text, html_body, whatsapp_text


def _mask_recipient(channel: str, recipient: str) -> str:
    val = (recipient or "").strip()
    if channel == "email" and "@" in val:
        local, _, dom = val.partition("@")
        masked_local = f"{local[:2]}***" if len(local) > 2 else "***"
        return f"{masked_local}@{dom}"
    if len(val) > 4:
        return f"***{val[-4:]}"
    return "***"


class NotificationDispatcher:
    """Sends opted-in Email and WhatsApp change notifications with exact provenance and unwatch links."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        email_sender: EmailSenderFn | None = None,
        whatsapp_sender: WhatsAppSenderFn | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._custom_email_sender = email_sender
        self._custom_whatsapp_sender = whatsapp_sender

    async def _send_smtp(self, to_email: str, subject: str, plain_text: str, html_body: str) -> None:
        cfg = self.settings
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = cfg.smtp_from or cfg.smtp_username
        msg["To"] = to_email
        msg.attach(MIMEText(plain_text, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        def _deliver() -> None:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15) as server:
                if cfg.smtp_use_tls:
                    server.starttls()
                if cfg.smtp_username and cfg.smtp_password:
                    server.login(cfg.smtp_username, cfg.smtp_password)
                server.send_message(msg)

        await asyncio.to_thread(_deliver)

    async def _send_whatsapp(self, to_number: str, text_body: str) -> None:
        cfg = self.settings
        prov = cfg.whatsapp_provider.strip().lower()
        async with httpx.AsyncClient(timeout=15.0) as client:
            if prov == "twilio":
                url = f"https://api.twilio.com/2010-04-01/Accounts/{cfg.twilio_account_sid}/Messages.json"
                to_wa = to_number if to_number.startswith("whatsapp:") else f"whatsapp:{to_number}"
                from_wa = (
                    cfg.twilio_whatsapp_from
                    if cfg.twilio_whatsapp_from.startswith("whatsapp:")
                    else f"whatsapp:{cfg.twilio_whatsapp_from}"
                )
                resp = await client.post(
                    url,
                    auth=(cfg.twilio_account_sid, cfg.twilio_auth_token),
                    data={"To": to_wa, "From": from_wa, "Body": text_body},
                )
                resp.raise_for_status()
            elif prov == "meta_cloud":
                url = f"https://graph.facebook.com/v21.0/{cfg.whatsapp_phone_number_id}/messages"
                clean_to = to_number.lstrip("+")
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {cfg.whatsapp_access_token}"},
                    json={
                        "messaging_product": "whatsapp",
                        "to": clean_to,
                        "type": "text",
                        "text": {"preview_url": False, "body": text_body[:4096]},
                    },
                )
                resp.raise_for_status()

    async def dispatch_change_alerts(
        self,
        watch: WatchRecord,
        verified_changes: list[VerifiedChange],
    ) -> list[WatchNotificationRecord]:
        """Dispatch Email & WhatsApp alerts for opted-in channels; never fabricates delivery status."""
        if not verified_changes:
            return []

        base_url = self.settings.public_base_url
        comparison_url = build_comparison_link(watch, verified_changes, base_url)
        unwatch_url = build_unwatch_link(watch, base_url)
        subject, plain_text, html_body, whatsapp_text = _format_notification_content(
            watch,
            verified_changes,
            comparison_url=comparison_url,
            unwatch_url=unwatch_url,
        )
        now_iso = datetime.now(timezone.utc).isoformat()
        change_ids = [c.change_id for c in verified_changes]
        secrets_to_scrub = [
            self.settings.smtp_password,
            self.settings.twilio_auth_token,
            self.settings.whatsapp_access_token,
        ]
        records: list[WatchNotificationRecord] = []

        if watch.notify_email and watch.email_address:
            notif_id = f"notif_email_{uuid.uuid4().hex[:10]}"
            status: str = "recorded_provider_unconfigured"
            err = ""
            if self._custom_email_sender is not None:
                try:
                    await self._custom_email_sender(watch.email_address, subject, plain_text, html_body)
                    status = "sent"
                except Exception as exc:
                    status = "failed"
                    err = redact_secrets(f"{type(exc).__name__}: {exc}", secrets_to_scrub)
            elif self.settings.email_configured:
                try:
                    await self._send_smtp(watch.email_address, subject, plain_text, html_body)
                    status = "sent"
                except Exception as exc:
                    status = "failed"
                    err = redact_secrets(f"{type(exc).__name__}: {exc}", secrets_to_scrub)

            records.append(
                WatchNotificationRecord(
                    notification_id=notif_id,
                    watch_id=watch.watch_id,
                    channel="email",
                    recipient=_mask_recipient("email", watch.email_address),
                    delivery_status=status,  # type: ignore[arg-type]
                    subject=subject,
                    message_text=plain_text,
                    comparison_url=comparison_url,
                    unwatch_url=unwatch_url,
                    change_ids=change_ids,
                    created_at=now_iso,
                    error_detail=err,
                )
            )

        if watch.notify_whatsapp and watch.whatsapp_number:
            notif_id = f"notif_wa_{uuid.uuid4().hex[:10]}"
            status = "recorded_provider_unconfigured"
            err = ""
            if self._custom_whatsapp_sender is not None:
                try:
                    await self._custom_whatsapp_sender(watch.whatsapp_number, whatsapp_text)
                    status = "sent"
                except Exception as exc:
                    status = "failed"
                    err = redact_secrets(f"{type(exc).__name__}: {exc}", secrets_to_scrub)
            elif self.settings.whatsapp_configured:
                try:
                    await self._send_whatsapp(watch.whatsapp_number, whatsapp_text)
                    status = "sent"
                except Exception as exc:
                    status = "failed"
                    err = redact_secrets(f"{type(exc).__name__}: {exc}", secrets_to_scrub)

            records.append(
                WatchNotificationRecord(
                    notification_id=notif_id,
                    watch_id=watch.watch_id,
                    channel="whatsapp",
                    recipient=_mask_recipient("whatsapp", watch.whatsapp_number),
                    delivery_status=status,  # type: ignore[arg-type]
                    subject="",
                    message_text=whatsapp_text,
                    comparison_url=comparison_url,
                    unwatch_url=unwatch_url,
                    change_ids=change_ids,
                    created_at=now_iso,
                    error_detail=err,
                )
            )

        return records

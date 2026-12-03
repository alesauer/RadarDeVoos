"""Avisos de ofertas por e-mail (Resend) e WhatsApp (Evolution).

Fluxo: ``create_run_notifications`` monta UMA mensagem por radar e execução, com até
3 ofertas, e cria um registro por canal habilitado (chave ``run:<id>:<canal>``,
única no banco, então o mesmo aviso nunca é criado duas vezes). ``deliver`` envia
um registro; novas tentativas reaproveitam o mesmo registro e, no e-mail, a mesma
chave de idempotência da Resend (RN018). Um canal falhar não impede o outro (RN019).
"""
from __future__ import annotations

import html
import logging
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Mapping

from ..extensions import db
from ..integrations.channel import ChannelError, ChannelNotConfiguredError
from ..integrations.evolution import build_evolution_client
from ..integrations.ignav import IgnavError, IgnavService
from ..integrations.resend import build_resend_client
from ..models import (
    Notification,
    NotificationChannel,
    NotificationStatus,
    Opportunity,
    Radar,
    RadarRun,
    TripType,
    User,
)
from .monitoring import CATEGORY_LABELS

log = logging.getLogger(__name__)

WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


# Formatação --------------------------------------------------------------------


def brl(value: Decimal | float) -> str:
    text = f"{Decimal(str(value)):,.2f}"
    return "R$ " + text.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_date(value: date | None) -> str:
    if not value:
        return ""
    return f"{value.strftime('%d/%m/%Y')} ({WEEKDAYS[value.weekday()]})"


def _hhmm(iso_local: str | None) -> str:
    if not iso_local or "T" not in iso_local:
        return ""
    return iso_local.split("T", 1)[1][:5]


def leg_summary(leg: dict) -> str:
    segments = leg.get("segments") or []
    if not segments:
        return ""
    first, last = segments[0], segments[-1]
    flights = ", ".join(
        f"{s.get('carrier_code') or ''}{s.get('flight_number') or ''}".strip() for s in segments
        if s.get("flight_number")
    )
    stops = leg.get("stops") or 0
    stops_txt = "direto" if stops == 0 else f"{stops} escala" + ("s" if stops > 1 else "")
    carrier = leg.get("carrier") or first.get("operating_carrier") or ""
    times = f"{_hhmm(first['departure'].get('time_local'))} → {_hhmm(last['arrival'].get('time_local'))}"
    parts = [p for p in (carrier, flights, times, stops_txt) if p]
    return " · ".join(parts)


def _route(radar: Radar) -> str:
    arrow = "⇄" if radar.trip_type == TripType.ROUND_TRIP else "→"
    return f"{radar.origin} {arrow} {radar.destination}"


def _offer_lines(opp: Opportunity, link: str | None) -> list[str]:
    legs = (opp.itinerary or {}).get("legs") or []
    lines = []
    head = brl(opp.price)
    if opp.category:
        head += f" · {CATEGORY_LABELS.get(opp.category, opp.category)}"
    if opp.discount_percent is not None and opp.reference_price is not None and opp.discount_percent > 0:
        head += f" ({opp.discount_percent:.0f}% abaixo da média de {brl(opp.reference_price)})"
    lines.append(head)
    lines.append(f"Ida: {fmt_date(opp.departure_date)}" + (f" · {leg_summary(legs[0])}" if legs else ""))
    if opp.return_date:
        lines.append(f"Volta: {fmt_date(opp.return_date)}" + (f" · {leg_summary(legs[1])}" if len(legs) > 1 else ""))
    lines.append(f"Comprar: {link}" if link else "Link indisponível: procure o voo acima no site da companhia.")
    return lines


def compose(radar: Radar, offers: list[tuple[Opportunity, str | None]], app_url: str) -> tuple[str, str, str]:
    """Devolve (assunto, texto, html)."""
    best = offers[0][0]
    count = len(offers)
    subject = f"✈️ {_route(radar)} por {brl(best.price)}"
    if best.category:
        subject += f" ({CATEGORY_LABELS.get(best.category, best.category)})"
    pax = radar.adults + radar.children + radar.infants_on_lap
    intro = (
        f"Seu radar {radar.name + ' ' if radar.name else ''}encontrou "
        f"{'uma oferta' if count == 1 else f'{count} ofertas'} para {_route(radar)}"
        f" (preço total para {pax} passageiro{'s' if pax > 1 else ''})."
    )
    text_parts = [intro, ""]
    html_parts = [f"<p>{html.escape(intro)}</p>"]
    for i, (opp, link) in enumerate(offers, start=1):
        lines = _offer_lines(opp, link)
        text_parts.append(f"{i}. " + "\n   ".join(lines))
        text_parts.append("")
        items = "".join(f"<div>{html.escape(line)}</div>" for line in lines[1:-1])
        buy = (
            f'<a href="{html.escape(link)}">Ver oferta e comprar</a>' if link
            else f"<em>{html.escape(lines[-1])}</em>"
        )
        html_parts.append(
            f'<div style="margin:16px 0;padding:12px;border:1px solid #ddd;border-radius:8px">'
            f"<strong>{html.escape(lines[0])}</strong>{items}<div style=\"margin-top:8px\">{buy}</div></div>"
        )
    footer = (
        "Preços e disponibilidade podem mudar a qualquer momento e são confirmados no site de compra. "
        f"Gerencie seus radares em {app_url}"
    )
    text_parts.append(footer)
    html_parts.append(f'<p style="color:#666;font-size:12px">{html.escape(footer)}</p>')
    return subject, "\n".join(text_parts), "".join(html_parts)


def compose_whatsapp(subject: str, text: str) -> str:
    return f"*{subject}*\n\n{text}"


# Links de compra --------------------------------------------------------------


def track_link(url: str | None, radar: Radar, run: RadarRun, opp: Opportunity, cfg: Mapping[str, Any]) -> str | None:
    """Troca o link de compra por /api/v1/r/<token>, que conta o clique e redireciona."""
    app_url = (cfg.get("APP_URL") or "").rstrip("/")
    if not url or not app_url or not url.startswith(("http://", "https://")):
        return url
    import secrets

    from ..models import TrackedLink

    link = TrackedLink(
        token=secrets.token_urlsafe(12), url=url, user_id=radar.user_id, radar_id=radar.id,
        run_id=run.id, opportunity_id=opp.id,
    )
    db.session.add(link)
    db.session.flush()
    return f"{app_url}/api/v1/r/{link.token}"


def booking_link(service: IgnavService, ignav_id: str | None) -> str | None:
    """Seção 13, item 8: link pedido só na hora do aviso; sem link, o aviso sai mesmo assim."""
    if not ignav_id:
        return None
    try:
        result = service.get_booking_links(ignav_id)
    except IgnavError as exc:
        log.info("booking link indisponível kind=%s", exc.kind)
        return None
    links = [link for opt in result.options for link in opt.links]
    if not links:
        return None
    exact = [link for link in links if link.specificity == "exact_flight"]
    return (exact or links)[0].url


# Criação dos avisos -------------------------------------------------------------


def enabled_channels(user: User) -> list[str]:
    channels = []
    if user.notify_email and user.email:
        channels.append(NotificationChannel.EMAIL)
    if user.notify_whatsapp and user.whatsapp_phone:
        channels.append(NotificationChannel.WHATSAPP)
    return channels


def channel_configured(channel: str, cfg: Mapping[str, Any]) -> bool:
    if channel == NotificationChannel.EMAIL:
        return build_resend_client(cfg).is_configured
    return build_evolution_client(cfg).is_configured


def create_run_notifications(radar: Radar, run: RadarRun, offers: list[Opportunity], service: IgnavService,
                             cfg: Mapping[str, Any], *, billing: Any = None) -> list[int]:
    """Cria os avisos da execução e devolve os ids a enviar."""
    if not offers:
        return []
    user = db.session.get(User, radar.user_id)
    channels = enabled_channels(user) if user else []
    if not channels:
        log.info("radar=%s sem canal de aviso habilitado; %d ofertas não avisadas", radar.id, len(offers))
        return []

    with_links = [(opp, booking_link(service, opp.ignav_id)) for opp in offers]
    with_links = [(opp, track_link(link, radar, run, opp, cfg)) for opp, link in with_links]
    subject, text, body_html = compose(radar, with_links, cfg.get("APP_URL") or "")

    now = datetime.now(timezone.utc)
    pending: list[Notification] = []
    for channel in channels:
        key = f"run:{run.id}:{channel}"
        if db.session.query(Notification.id).filter_by(dedupe_key=key).first():
            continue
        notif = Notification(
            user_id=radar.user_id, radar_id=radar.id, run_id=run.id, channel=channel, dedupe_key=key,
            recipient=user.email if channel == NotificationChannel.EMAIL else user.whatsapp_phone,
            subject=subject,
            body_text=text if channel == NotificationChannel.EMAIL else compose_whatsapp(subject, text),
            body_html=body_html if channel == NotificationChannel.EMAIL else None,
            opportunity_ids=[o.id for o in offers],
            created_at=now,
        )
        if not channel_configured(channel, cfg):
            notif.status = NotificationStatus.SKIPPED
            notif.error = "Canal não configurado no servidor."
        db.session.add(notif)
        pending.append(notif)

    for opp in offers:
        opp.last_notified_at = now
        opp.last_notified_price = opp.price
        opp.last_notified_category = opp.category
    run.offers_notified = len(offers)
    if billing is not None:
        run.queries = billing.billed_queries
    db.session.commit()
    return [n.id for n in pending if n.status == NotificationStatus.PENDING]


# Envio --------------------------------------------------------------------------


class RetryLater(Exception):
    """Falha temporária: a tarefa deve tentar de novo."""


def deliver(notification_id: int, cfg: Mapping[str, Any], *, max_attempts: int = 4) -> str:
    """Envia um aviso. Devolve o status final ou levanta RetryLater."""
    notif = db.session.get(Notification, notification_id, with_for_update=True)
    if notif is None:
        return "missing"
    if notif.status != NotificationStatus.PENDING:
        db.session.rollback()
        return notif.status

    notif.attempts += 1
    try:
        if notif.channel == NotificationChannel.EMAIL:
            provider_id = build_resend_client(cfg).send(
                to=notif.recipient, subject=notif.subject or "Radar de Passagens", text=notif.body_text,
                html=notif.body_html, idempotency_key=f"radar-notification-{notif.id}",
            )
        else:
            provider_id = build_evolution_client(cfg).send_text(notif.recipient, notif.body_text)
    except ChannelNotConfiguredError as exc:
        notif.status, notif.error = NotificationStatus.SKIPPED, exc.message
    except ChannelError as exc:
        notif.error = exc.message[:1000]
        if exc.retryable and notif.attempts < max_attempts:
            db.session.commit()
            raise RetryLater(exc.message) from exc
        notif.status = NotificationStatus.FAILED
        log.warning("notification=%s channel=%s failed: %s", notif.id, notif.channel, exc.message)
        _record_failure(notif)
    else:
        notif.status, notif.provider_id, notif.error = NotificationStatus.SENT, provider_id or None, None
        notif.sent_at = datetime.now(timezone.utc)
    db.session.commit()
    return notif.status


def _record_failure(notif: Notification) -> None:
    from ..models import EventLevel, EventSource
    from .events import record_event

    is_alert = (notif.dedupe_key or "").startswith("alert:")
    name = "E-mail" if notif.channel == NotificationChannel.EMAIL else "WhatsApp"
    record_event(
        EventLevel.WARNING if is_alert else EventLevel.ERROR,
        EventSource.ALERT if is_alert else EventSource.NOTIFICATION,
        f"{name} não entregue após {notif.attempts} tentativa(s): {(notif.error or '')[:300]}",
        detail={"notification_id": notif.id, "channel": notif.channel, "user_id": notif.user_id},
        radar_id=notif.radar_id,
    )


def send_test(user: User, channel: str, cfg: Mapping[str, Any]) -> None:
    """Mensagem de teste direta (não grava histórico). Levanta ChannelError em falha."""
    text = (
        "Teste do Radar de Passagens: se você recebeu esta mensagem, os avisos de ofertas "
        f"vão chegar por aqui. {cfg.get('APP_URL') or ''}"
    ).strip()
    if channel == NotificationChannel.EMAIL:
        build_resend_client(cfg).send(to=user.email, subject="Teste de aviso do Radar de Passagens", text=text)
    else:
        if not user.whatsapp_phone:
            raise ChannelError("Cadastre seu número de WhatsApp primeiro.", retryable=False)
        build_evolution_client(cfg).send_text(user.whatsapp_phone, text)


# Resumo de cada consulta (WhatsApp) ---------------------------------------------------


def compose_run_summary(radar: Radar, prices: list[dict], app_url: str) -> str:
    pax = radar.adults + radar.children + radar.infants_on_lap
    best = min(prices, key=lambda p: p["price"])
    lines = [f"*🔎 {_route(radar)}{' · ' + radar.name if radar.name else ''}*",
             f"Menor preço agora: *{brl(best['price'])}* (total para {pax} passageiro{'s' if pax > 1 else ''})", ""]
    for p in sorted(prices, key=lambda p: (p["departure"], p["return"] or p["departure"])):
        when = fmt_date(p["departure"]) + (f" a {fmt_date(p['return'])}" if p["return"] else "")
        stops = "direto" if not p.get("stops") else f"{p['stops']} escala" + ("s" if p["stops"] > 1 else "")
        extra = " · ".join(x for x in (p.get("carrier"), stops) if x)
        lines.append(f"• {when}: {brl(p['price'])}" + (f" ({extra})" if extra else ""))
    criteria = []
    if radar.max_price is not None:
        criteria.append(f"até {brl(radar.max_price)}")
    if radar.discount_percent is not None:
        criteria.append(f"{radar.discount_percent}% abaixo da média")
    ref = next((p["reference"] for p in prices if p.get("reference")), None)
    lines.append("")
    if ref:
        lines.append(f"Média de referência: {brl(ref)}")
    if criteria:
        within = radar.max_price is not None and best["price"] <= radar.max_price
        lines.append(f"Seu critério: {' ou '.join(criteria)}" + (" ✅ dentro" if within else ""))
    if app_url:
        lines.append(app_url)
    return "\n".join(lines)


def create_run_summary(radar: Radar, run: RadarRun, prices: list[dict], cfg: Mapping[str, Any],
                       *, skip_if_offer_sent: bool = True) -> int | None:
    """Cria o resumo da execução no WhatsApp, se o usuário pediu. Devolve o id a enviar."""
    if not prices:
        return None
    user = db.session.get(User, radar.user_id)
    if not user or not user.notify_whatsapp_every_run or not user.whatsapp_phone:
        return None
    if skip_if_offer_sent and db.session.query(Notification.id).filter_by(
        dedupe_key=f"run:{run.id}:{NotificationChannel.WHATSAPP}"
    ).first():
        return None  # a mensagem de oferta desta execução já leva os preços
    key = f"run:{run.id}:whatsapp_summary"
    if db.session.query(Notification.id).filter_by(dedupe_key=key).first():
        return None
    notif = Notification(
        user_id=user.id, radar_id=radar.id, run_id=run.id, channel=NotificationChannel.WHATSAPP, dedupe_key=key,
        recipient=user.whatsapp_phone, subject=f"Consulta {_route(radar)}",
        body_text=compose_run_summary(radar, prices, cfg.get("APP_URL") or ""),
    )
    if not channel_configured(NotificationChannel.WHATSAPP, cfg):
        notif.status, notif.error = NotificationStatus.SKIPPED, "Canal não configurado no servidor."
    db.session.add(notif)
    db.session.commit()
    return notif.id if notif.status == NotificationStatus.PENDING else None

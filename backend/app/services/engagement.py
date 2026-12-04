"""Régua de engajamento: mensagens automáticas configuradas na área admin.

Cada regra tem um gatilho (ex.: "não criou radar"), um prazo, a periodicidade, o canal e
um template com variáveis como ``{primeiro_nome}`` e ``{link}``. A tarefa
``run_engagement`` roda a cada 15 minutos, escolhe quem se encaixa e cria os avisos na
tabela ``notifications`` (os mesmos da fila de ofertas, com novas tentativas e registro).

Sem duplicar: cada envio tem uma chave única ``eng:<regra>:<usuário>:<ciclo>:<n>:<canal>``.
O ciclo é o marco da regra (cadastro, último acesso...): quando a pessoa volta ao app, o
marco muda e a contagem recomeça. Além disso, ninguém recebe mais de uma mensagem da
régua dentro de ``ENGAGEMENT_MIN_GAP_HOURS`` horas.

O aviso de fim do teste grátis (``billing.notify_expired_trials``) também é uma regra
daqui (``trial_expired``): o texto, o canal e o liga/desliga vêm desta tela.
"""
from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select

from ..extensions import db
from ..models import (
    EngagementChannel,
    EngagementRule,
    EngagementTrigger,
    MessageTemplate,
    Notification,
    NotificationChannel,
    NotificationStatus,
    Radar,
    RadarStatus,
    User,
)

log = logging.getLogger(__name__)

TRIGGERS: dict[str, dict[str, str]] = {
    EngagementTrigger.NO_RADAR: {
        "label": "Não criou nenhum radar",
        "help": "Conta criada há pelo menos o prazo abaixo e nenhum radar cadastrado.",
        "delay_label": "Horas depois do cadastro",
    },
    EngagementTrigger.INACTIVE: {
        "label": "Sem abrir o app",
        "help": "A pessoa não abre o app há pelo menos o prazo abaixo. Quando ela volta, a contagem recomeça.",
        "delay_label": "Horas sem acesso",
    },
    EngagementTrigger.NO_ACTIVE_RADAR: {
        "label": "Radares todos pausados",
        "help": "Tem radares, mas nenhum ativo desde a última mudança neles (só quem ainda tem acesso ao app).",
        "delay_label": "Horas com tudo pausado",
    },
    EngagementTrigger.TRIAL_ENDING: {
        "label": "Teste grátis acabando",
        "help": "Faltam no máximo as horas abaixo para o fim do teste e a pessoa ainda não assinou. Só com o Stripe ligado.",
        "delay_label": "Horas antes do fim do teste",
    },
    EngagementTrigger.TRIAL_EXPIRED: {
        "label": "Teste grátis acabou",
        "help": "Aviso com o link de pagamento, uma vez por pessoa, assim que o teste acaba. Só com o Stripe ligado.",
        "delay_label": "",
    },
}

CHANNELS = {
    EngagementChannel.WHATSAPP_OR_EMAIL: "WhatsApp (ou e-mail, se não tiver número)",
    EngagementChannel.WHATSAPP: "Só WhatsApp",
    EngagementChannel.EMAIL: "Só e-mail",
    EngagementChannel.BOTH: "WhatsApp e e-mail",
}

VARIABLES: list[tuple[str, str]] = [
    ("primeiro_nome", "Primeiro nome (ou “viajante”)"),
    ("nome", "Nome completo"),
    ("email", "E-mail"),
    ("link", "Link do app"),
    ("link_novo_radar", "Link para criar um radar"),
    ("link_assinar", "Link da assinatura (pagamento)"),
    ("link_perfil", "Link do perfil (WhatsApp e avisos)"),
    ("radares", "Quantidade de radares"),
    ("radares_ativos", "Quantidade de radares ativos"),
    ("dias_desde_cadastro", "Dias desde o cadastro"),
    ("dias_sem_acesso", "Dias sem abrir o app"),
    ("dias_teste", "Dias do teste grátis"),
    ("dias_restantes_teste", "Dias que faltam no teste"),
]

_VAR_RE = re.compile(r"\{([a-z_]+)\}")

# Padrões (criados na primeira vez que a tela ou a tarefa rodam) ---------------------

DEFAULT_TEMPLATES = {
    "no_radar": (
        "Ainda sem radar (24h)",
        "Não perca dinheiro na sua próxima viagem ✈️",
        "Oi, {primeiro_nome}! Você se cadastrou no Radar de Passagens, mas ainda não criou nenhum radar.\n\n"
        "Os preços das passagens sobem e descem todos os dias. Quem não acompanha acaba pagando mais caro "
        "ou perdendo a viagem.\n\n"
        "Criar um radar leva menos de 1 minuto: escolha origem, destino e datas, e a gente avisa quando o preço cair.\n\n"
        "Crie o seu agora: {link_novo_radar}",
    ),
    "inactive": (
        "Sentimos sua falta",
        "Os preços mudaram desde a sua última visita",
        "Oi, {primeiro_nome}! Faz {dias_sem_acesso} dias que você não passa pelo Radar de Passagens.\n\n"
        "Os preços das suas rotas mudaram desde então. Dê uma olhada e ajuste seus radares para não deixar "
        "uma boa oferta passar.\n\n{link}",
    ),
    "no_active_radar": (
        "Radares pausados",
        "Seus radares estão pausados",
        "Oi, {primeiro_nome}! Todos os seus radares estão pausados, então você não fica sabendo quando o "
        "preço cair.\n\nReative em um toque e volte a receber as ofertas: {link}",
    ),
    "trial_ending": (
        "Teste grátis acabando",
        "Seu teste grátis está acabando",
        "Oi, {primeiro_nome}! Falta(m) {dias_restantes_teste} dia(s) para acabar o seu teste grátis do "
        "Radar de Passagens.\n\nPara seus radares continuarem de olho nos preços sem parar, assine o plano Pro:\n"
        "{link_assinar}",
    ),
    "trial_expired": (
        "Fim do teste grátis",
        "Seu teste grátis do Radar de Passagens acabou",
        "Olá, {primeiro_nome}! Seus {dias_teste} dias de teste grátis do Radar de Passagens acabaram "
        "e os seus radares estão parados.\n\n"
        "Para continuar recebendo as ofertas, assine o plano Pro por este link:\n{link_assinar}\n\n"
        "Assim que o pagamento for confirmado, os radares voltam a consultar na hora.",
    ),
}

#: (template, nome, gatilho, ligada, prazo, repetir, máx. envios, janela máx., canal, horário)
DEFAULT_RULES = [
    ("no_radar", "Lembrete: criar o primeiro radar", EngagementTrigger.NO_RADAR, False, 24, None, 1, 72,
     EngagementChannel.WHATSAPP_OR_EMAIL, (9, 21)),
    ("inactive", "Reengajar quem sumiu", EngagementTrigger.INACTIVE, False, 7 * 24, 14 * 24, 2, None,
     EngagementChannel.WHATSAPP_OR_EMAIL, (9, 21)),
    ("no_active_radar", "Radares todos pausados", EngagementTrigger.NO_ACTIVE_RADAR, False, 72, None, 1, 14 * 24,
     EngagementChannel.WHATSAPP_OR_EMAIL, (9, 21)),
    ("trial_ending", "Teste grátis acabando", EngagementTrigger.TRIAL_ENDING, False, 48, None, 1, None,
     EngagementChannel.WHATSAPP_OR_EMAIL, (9, 21)),
    # Mantém o comportamento que já existia: ligado, e-mail + WhatsApp, a qualquer hora.
    ("trial_expired", "Fim do teste grátis (link de pagamento)", EngagementTrigger.TRIAL_EXPIRED, True, 0, None, 1,
     None, EngagementChannel.BOTH, (0, 24)),
]


def ensure_defaults() -> None:
    """Cria os templates e as regras padrão quando ainda não há nenhuma regra."""
    if db.session.scalar(select(func.count(EngagementRule.id))):
        return
    templates = {}
    for key, (name, subject, body) in DEFAULT_TEMPLATES.items():
        templates[key] = MessageTemplate(name=name, subject=subject, body=body, updated_by="padrão")
        db.session.add(templates[key])
    db.session.flush()
    now = datetime.now(timezone.utc)
    for tpl, name, trigger, enabled, delay, repeat, max_sends, max_age, channel, (start, end) in DEFAULT_RULES:
        db.session.add(EngagementRule(
            name=name, trigger=trigger, enabled=enabled, delay_hours=delay, repeat_every_hours=repeat,
            max_sends=max_sends, max_age_hours=max_age, channel=channel, send_hour_start=start, send_hour_end=end,
            template_id=templates[tpl].id, updated_by="padrão", enabled_at=now if enabled else None,
        ))
    db.session.commit()


# Variáveis e texto --------------------------------------------------------------------


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def user_context(user: User, cfg: Mapping[str, Any], now: datetime | None = None) -> dict[str, str]:
    from .billing import trial_days, trial_end

    now = now or datetime.now(timezone.utc)
    app_url = (cfg.get("APP_URL") or "").rstrip("/")
    radars = db.session.execute(
        select(Radar.status, func.count(Radar.id)).where(Radar.user_id == user.id).group_by(Radar.status)
    ).all()
    total = sum(n for _, n in radars)
    active = sum(n for status, n in radars if status == RadarStatus.ACTIVE)
    created = _aware(user.created_at) or now
    seen = _aware(user.last_seen_at or user.last_login_at) or created
    end = trial_end(user, cfg)
    left = max(-(-(end - now).total_seconds() // 86400), 0) if end else 0
    name = (user.name or "").strip()
    return {
        "primeiro_nome": name.split(" ")[0] if name else "viajante",
        "nome": name or "viajante",
        "email": user.email or "",
        "link": app_url,
        "link_novo_radar": f"{app_url}/radares/novo",
        "link_assinar": f"{app_url}/assinar",
        "link_perfil": f"{app_url}/perfil",
        "radares": str(total),
        "radares_ativos": str(active),
        "dias_desde_cadastro": str(max((now - created).days, 0)),
        "dias_sem_acesso": str(max((now - seen).days, 0)),
        "dias_teste": str(trial_days(cfg)),
        "dias_restantes_teste": str(int(left)),
    }


def render(text: str, ctx: Mapping[str, str]) -> str:
    """Troca ``{variavel}`` pelo valor. Variável desconhecida fica como está."""
    return _VAR_RE.sub(lambda m: ctx.get(m.group(1), m.group(0)), text or "")


def unknown_variables(*texts: str) -> list[str]:
    known = {k for k, _ in VARIABLES}
    return sorted({m for t in texts for m in _VAR_RE.findall(t or "") if m not in known})


def _email_html(text: str) -> str:
    escaped = html.escape(text)
    linked = re.sub(r"(https?://[^\s<]+)", r'<a href="\1">\1</a>', escaped)
    paragraphs = "".join(f"<p>{p.replace(chr(10), '<br>')}</p>" for p in linked.split("\n\n"))
    return f'<div style="font-family:sans-serif;font-size:15px;line-height:1.5">{paragraphs}</div>'


def compose(rule: EngagementRule, user: User, cfg: Mapping[str, Any], now: datetime | None = None) -> tuple[str, str]:
    """Devolve (assunto, texto) já com as variáveis trocadas."""
    tpl = rule.template
    if tpl is None:
        raise ValueError("Regra sem template.")
    ctx = user_context(user, cfg, now)
    return render(tpl.subject, ctx).strip(), render(tpl.body, ctx).strip()


def targets_for(channel_mode: str, user: User) -> list[tuple[str, str]]:
    """Lista de (canal, destinatário) para o modo de canal da regra."""
    phone = user.whatsapp_phone
    email = user.email
    if channel_mode == EngagementChannel.WHATSAPP:
        return [(NotificationChannel.WHATSAPP, phone)] if phone else []
    if channel_mode == EngagementChannel.EMAIL:
        return [(NotificationChannel.EMAIL, email)] if email else []
    if channel_mode == EngagementChannel.BOTH:
        out = [(NotificationChannel.EMAIL, email)] if email else []
        if phone:
            out.append((NotificationChannel.WHATSAPP, phone))
        return out
    if phone:
        return [(NotificationChannel.WHATSAPP, phone)]
    return [(NotificationChannel.EMAIL, email)] if email else []


def build_notification(rule: EngagementRule | None, user: User, channel: str, recipient: str, subject: str,
                       text: str, key: str, cfg: Mapping[str, Any], now: datetime) -> Notification:
    from .notifications import channel_configured

    notif = Notification(
        user_id=user.id, channel=channel, dedupe_key=key[:120], recipient=recipient, subject=subject[:300],
        body_text=text if channel == NotificationChannel.EMAIL else f"*{subject}*\n\n{text}",
        body_html=_email_html(text) if channel == NotificationChannel.EMAIL else None,
        created_at=now, engagement_rule_id=rule.id if rule else None,
    )
    if not channel_configured(channel, cfg):
        notif.status = NotificationStatus.SKIPPED
        notif.error = "Canal não configurado no servidor."
    return notif


# Quem se encaixa ----------------------------------------------------------------------


@dataclass
class Candidate:
    user: User
    #: Marco do ciclo (cadastro, último acesso...). Muda quando a situação da pessoa muda.
    baseline: datetime
    #: A partir de quando a regra vale para a pessoa.
    eligible_at: datetime


def in_send_window(rule: EngagementRule, cfg: Mapping[str, Any], now: datetime) -> bool:
    start, end = rule.send_hour_start, rule.send_hour_end
    if start <= 0 and end >= 24:
        return True
    hour = now.astimezone(ZoneInfo(cfg.get("APP_TIMEZONE") or "America/Sao_Paulo")).hour
    return start <= hour < end


def _base_users():
    return select(User).where(User.is_blocked.is_(False), User.is_admin.is_(False))


def candidates(rule: EngagementRule, cfg: Mapping[str, Any], now: datetime) -> list[Candidate]:
    from .billing import billing_enabled, has_access, has_pro, trial_end

    delay = timedelta(hours=rule.delay_hours or 0)
    out: list[Candidate] = []
    trigger = rule.trigger

    if trigger == EngagementTrigger.NO_RADAR:
        has_radar = select(Radar.id).where(Radar.user_id == User.id).exists()
        for user in db.session.scalars(_base_users().where(User.created_at <= now - delay, ~has_radar)):
            created = _aware(user.created_at)
            out.append(Candidate(user, created, created + delay))

    elif trigger == EngagementTrigger.INACTIVE:
        for user in db.session.scalars(_base_users()):
            seen = _aware(user.last_seen_at or user.last_login_at or user.created_at)
            if seen and seen <= now - delay:
                out.append(Candidate(user, seen, seen + delay))

    elif trigger == EngagementTrigger.NO_ACTIVE_RADAR:
        rows = db.session.execute(
            select(Radar.user_id, func.max(Radar.updated_at),
                   func.sum(case((Radar.status == RadarStatus.ACTIVE, 1), else_=0)))
            .group_by(Radar.user_id)
        ).all()
        idle = {uid: _aware(last) for uid, last, active in rows if not active and last}
        if idle:
            for user in db.session.scalars(_base_users().where(User.id.in_(idle))):
                last = idle[user.id]
                if last <= now - delay and has_access(user, cfg, now):
                    out.append(Candidate(user, last, last + delay))

    elif trigger == EngagementTrigger.TRIAL_ENDING:
        if billing_enabled(cfg):
            for user in db.session.scalars(_base_users()):
                end = trial_end(user, cfg)
                if end and now < end <= now + delay and not has_pro(user):
                    out.append(Candidate(user, end, end - delay))

    return out


def _cycle_key(rule: EngagementRule, user: User, baseline: datetime) -> str:
    return f"eng:{rule.id}:{user.id}:{int(baseline.timestamp())}:"


def _sends_in_cycle(prefix: str) -> tuple[int, datetime | None]:
    rows = db.session.execute(
        select(Notification.dedupe_key, Notification.created_at).where(Notification.dedupe_key.like(prefix + "%"))
    ).all()
    numbers = {key[len(prefix):].split(":", 1)[0] for key, _ in rows}
    last = max((_aware(created) for _, created in rows), default=None)
    return len(numbers), last


def _recently_messaged(min_gap_hours: float, now: datetime) -> set[int]:
    if min_gap_hours <= 0:
        return set()
    return set(db.session.scalars(
        select(Notification.user_id).where(
            Notification.engagement_rule_id.is_not(None),
            Notification.created_at >= now - timedelta(hours=min_gap_hours),
        ).distinct()
    ))


@dataclass
class Planned:
    user: User
    key_prefix: str
    number: int
    targets: list[tuple[str, str]]
    reason: str | None = None  # por que não vai agora (só na prévia)


def plan(rule: EngagementRule, cfg: Mapping[str, Any], now: datetime) -> list[Planned]:
    """Quem recebe esta regra agora (sem olhar o horário de envio)."""
    if rule.trigger == EngagementTrigger.TRIAL_EXPIRED:
        return _plan_trial_expired(rule, cfg, now)
    recent = _recently_messaged(float(cfg.get("ENGAGEMENT_MIN_GAP_HOURS") or 0), now)
    out = []
    for cand in candidates(rule, cfg, now):
        prefix = _cycle_key(rule, cand.user, cand.baseline)
        count, last = _sends_in_cycle(prefix)
        if count >= max(rule.max_sends or 1, 1):
            continue
        if count == 0:
            if rule.max_age_hours and now - cand.eligible_at > timedelta(hours=rule.max_age_hours):
                continue
        else:
            if not rule.repeat_every_hours or (last and now - last < timedelta(hours=rule.repeat_every_hours)):
                continue
        targets = targets_for(rule.channel, cand.user)
        if not targets:
            continue
        reason = "Recebeu outra mensagem da régua há pouco." if cand.user.id in recent else None
        out.append(Planned(cand.user, prefix, count + 1, targets, reason))
    return out


def _plan_trial_expired(rule: EngagementRule, cfg: Mapping[str, Any], now: datetime) -> list[Planned]:
    from .billing import billing_enabled, expired_user_ids_query

    if not billing_enabled(cfg):
        return []
    users = db.session.scalars(
        select(User).where(User.id.in_(expired_user_ids_query(cfg, now)),
                           User.trial_expired_notified_at.is_(None), User.is_blocked.is_(False))
    ).all()
    return [Planned(u, f"trial-expired:{u.id}:", 1, targets_for(rule.channel, u)) for u in users]


# Execução ------------------------------------------------------------------------------


def run_rule(rule: EngagementRule, cfg: Mapping[str, Any], now: datetime | None = None, *,
             ignore_window: bool = False) -> list[int]:
    """Cria os avisos da regra e devolve os ids a enviar."""
    now = now or datetime.now(timezone.utc)
    if rule.trigger == EngagementTrigger.TRIAL_EXPIRED:
        from .billing import notify_expired_trials

        return notify_expired_trials(cfg, now, ignore_window=ignore_window)
    if not rule.enabled or rule.template is None:
        return []
    if not ignore_window and not in_send_window(rule, cfg, now):
        return []
    ids: list[int] = []
    sent_now: set[int] = set()
    for item in plan(rule, cfg, now):
        if item.reason or item.user.id in sent_now:
            continue
        subject, text = compose(rule, item.user, cfg, now)
        created = []
        for channel, recipient in item.targets:
            key = f"{item.key_prefix}{item.number}:{channel}"
            if db.session.query(Notification.id).filter_by(dedupe_key=key).first():
                continue
            notif = build_notification(rule, item.user, channel, recipient, subject, text, key, cfg, now)
            db.session.add(notif)
            created.append(notif)
        db.session.flush()
        ids += [n.id for n in created if n.status == NotificationStatus.PENDING]
        sent_now.add(item.user.id)
    rule.last_run_at = now
    db.session.commit()
    if ids:
        log.info("régua %s (%s): %d mensagem(ns)", rule.id, rule.trigger, len(ids))
    return ids


def run_engagement(cfg: Mapping[str, Any], now: datetime | None = None) -> list[int]:
    """Roda todas as regras ligadas (exceto a de fim do teste, que tem tarefa própria)."""
    ensure_defaults()
    now = now or datetime.now(timezone.utc)
    rules = db.session.scalars(
        select(EngagementRule).where(EngagementRule.enabled.is_(True),
                                     EngagementRule.trigger != EngagementTrigger.TRIAL_EXPIRED)
        .order_by(EngagementRule.id)
    ).all()
    ids: list[int] = []
    for rule in rules:
        ids += run_rule(rule, cfg, now)
    return ids


def system_rule(trigger: str = EngagementTrigger.TRIAL_EXPIRED) -> EngagementRule | None:
    ensure_defaults()
    return db.session.scalar(select(EngagementRule).where(EngagementRule.trigger == trigger)
                             .order_by(EngagementRule.id).limit(1))


# Tela do admin -------------------------------------------------------------------------


def rule_stats(now: datetime) -> dict[int, dict]:
    since = now - timedelta(days=30)
    out: dict[int, dict] = {}
    rows = db.session.execute(
        select(Notification.engagement_rule_id, Notification.status, func.count(Notification.id),
               func.max(Notification.created_at))
        .where(Notification.engagement_rule_id.is_not(None), Notification.created_at >= since)
        .group_by(Notification.engagement_rule_id, Notification.status)
    ).all()
    for rule_id, status, count, last in rows:
        item = out.setdefault(rule_id, {"sent_30d": 0, "failed_30d": 0, "skipped_30d": 0, "pending": 0, "last_at": None})
        if status == NotificationStatus.SENT:
            item["sent_30d"] += count
        elif status == NotificationStatus.FAILED:
            item["failed_30d"] += count
        elif status == NotificationStatus.SKIPPED:
            item["skipped_30d"] += count
        else:
            item["pending"] += count
        last = _aware(last)
        if last and (item["last_at"] is None or last.isoformat() > item["last_at"]):
            item["last_at"] = last.isoformat()
    return out


def list_sends(rule_id: int | None = None, limit: int = 100) -> list[dict]:
    stmt = (
        select(Notification, User.email, User.name, EngagementRule.name)
        .join(User, User.id == Notification.user_id)
        .outerjoin(EngagementRule, EngagementRule.id == Notification.engagement_rule_id)
        .where(Notification.engagement_rule_id.is_not(None))
        .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)
    )
    if rule_id:
        stmt = stmt.where(Notification.engagement_rule_id == rule_id)
    return [
        {**n.to_dict(), "user_id": n.user_id, "user_email": email, "user_name": name, "rule_id": n.engagement_rule_id,
         "rule_name": rule_name, "recipient": n.recipient}
        for n, email, name, rule_name in db.session.execute(stmt)
    ]


def preview(rule: EngagementRule, admin: User, cfg: Mapping[str, Any], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    planned = plan(rule, cfg, now)
    ready = [p for p in planned if not p.reason]
    sample_user = planned[0].user if planned else admin
    subject = text = ""
    if rule.template is not None:
        subject, text = compose(rule, sample_user, cfg, now)
    return {
        "count": len(ready),
        "waiting": len(planned) - len(ready),
        "in_window": in_send_window(rule, cfg, now),
        "users": [
            {"id": p.user.id, "name": p.user.name, "email": p.user.email,
             "channels": [c for c, _ in p.targets], "send_number": p.number, "reason": p.reason}
            for p in planned[:20]
        ],
        "sample": {"user": sample_user.name or sample_user.email, "subject": subject, "text": text},
    }


def send_test(rule: EngagementRule, admin: User, cfg: Mapping[str, Any]) -> list[int]:
    """Cria a mensagem da regra para o próprio administrador (não conta para a régua)."""
    now = datetime.now(timezone.utc)
    subject, text = compose(rule, admin, cfg, now)
    targets = targets_for(rule.channel, admin) or targets_for(EngagementChannel.EMAIL, admin)
    ids = []
    for channel, recipient in targets:
        notif = build_notification(None, admin, channel, recipient, "[Teste] " + subject, text,
                                   f"eng-test:{rule.id}:{admin.id}:{now.timestamp():.0f}:{channel}", cfg, now)
        db.session.add(notif)
        db.session.flush()
        ids.append(notif.id)
    db.session.commit()
    return ids


class EngagementError(ValueError):
    def __init__(self, message: str, fields: dict[str, str] | None = None):
        super().__init__(message)
        self.message = message
        self.fields = fields or {}


def _int(data: Mapping, key: str, lo: int, hi: int, errors: dict, *, optional: bool = False) -> int | None:
    raw = data.get(key)
    if optional and (raw is None or raw == ""):
        return None
    try:
        if isinstance(raw, bool):
            raise ValueError
        value = int(raw)
    except (TypeError, ValueError):
        errors[key] = "Use um número inteiro."
        return None
    if not lo <= value <= hi:
        errors[key] = f"Use um valor de {lo} a {hi}."
        return None
    return value


RULE_FIELDS = ("name", "trigger", "enabled", "delay_hours", "repeat_every_hours", "max_sends", "max_age_hours",
               "channel", "send_hour_start", "send_hour_end", "template_id")


def apply_rule(rule: EngagementRule, data: Mapping, admin_email: str) -> dict:
    """Valida e aplica os campos enviados. Devolve as mudanças (para a auditoria)."""
    errors: dict[str, str] = {}
    values: dict[str, Any] = {}
    if "name" in data:
        name = str(data.get("name") or "").strip()[:120]
        if not name:
            errors["name"] = "Dê um nome à regra."
        values["name"] = name
    if "trigger" in data:
        trigger = data.get("trigger")
        if trigger not in TRIGGERS:
            errors["trigger"] = "Gatilho inválido."
        elif trigger == EngagementTrigger.TRIAL_EXPIRED and rule.trigger != trigger:
            errors["trigger"] = "Já existe a regra de fim do teste grátis; edite aquela."
        elif rule.is_system and trigger != rule.trigger:
            errors["trigger"] = "O gatilho desta regra não pode mudar."
        values["trigger"] = trigger
    if "enabled" in data:
        values["enabled"] = bool(data["enabled"])
    if "delay_hours" in data:
        values["delay_hours"] = _int(data, "delay_hours", 0, 24 * 365, errors)
    if "repeat_every_hours" in data:
        values["repeat_every_hours"] = _int(data, "repeat_every_hours", 1, 24 * 365, errors, optional=True)
    if "max_sends" in data:
        values["max_sends"] = _int(data, "max_sends", 1, 50, errors)
    if "max_age_hours" in data:
        values["max_age_hours"] = _int(data, "max_age_hours", 1, 24 * 3650, errors, optional=True)
    if "channel" in data:
        if data["channel"] not in CHANNELS:
            errors["channel"] = "Canal inválido."
        values["channel"] = data["channel"]
    if "send_hour_start" in data:
        values["send_hour_start"] = _int(data, "send_hour_start", 0, 23, errors)
    if "send_hour_end" in data:
        values["send_hour_end"] = _int(data, "send_hour_end", 1, 24, errors)
    if "template_id" in data:
        tpl_id = data.get("template_id")
        if tpl_id in (None, ""):
            errors["template_id"] = "Escolha um template."
        elif not db.session.get(MessageTemplate, int(tpl_id) if str(tpl_id).isdigit() else -1):
            errors["template_id"] = "Template não encontrado."
        else:
            values["template_id"] = int(tpl_id)
    start = values.get("send_hour_start", rule.send_hour_start)
    end = values.get("send_hour_end", rule.send_hour_end)
    if "send_hour_start" not in errors and "send_hour_end" not in errors and start is not None and end is not None \
            and start >= end:
        errors["send_hour_end"] = "O fim precisa ser depois do início."
    if values.get("trigger", rule.trigger) not in (EngagementTrigger.TRIAL_EXPIRED,) and \
            (values.get("delay_hours", rule.delay_hours) or 0) < 1 and "delay_hours" in values:
        errors["delay_hours"] = "Use pelo menos 1 hora."
    if not values.get("template_id", rule.template_id) and "template_id" not in errors:
        errors["template_id"] = "Escolha um template."
    if errors:
        raise EngagementError("Revise os campos destacados.", errors)

    changes = {}
    for key, value in values.items():
        before = getattr(rule, key)
        if before != value:
            changes[key] = {"from": before, "to": value}
            setattr(rule, key, value)
    if changes.get("enabled", {}).get("to") is True:
        rule.enabled_at = datetime.now(timezone.utc)
    if changes:
        rule.updated_by = admin_email
    return changes


def apply_template(tpl: MessageTemplate, data: Mapping, admin_email: str) -> dict:
    errors: dict[str, str] = {}
    values = {}
    for key, limit, label in (("name", 120, "Dê um nome ao template."), ("subject", 300, "Escreva o assunto."),
                              ("body", 4000, "Escreva a mensagem.")):
        if key in data:
            value = str(data.get(key) or "").strip()
            if not value:
                errors[key] = label
            elif len(value) > limit:
                errors[key] = f"Use no máximo {limit} caracteres."
            values[key] = value
    bad = unknown_variables(values.get("subject", ""), values.get("body", ""))
    if bad:
        errors["body"] = "Variável desconhecida: " + ", ".join("{" + b + "}" for b in bad)
    if errors:
        raise EngagementError("Revise os campos destacados.", errors)
    changes = {}
    for key, value in values.items():
        if getattr(tpl, key) != value:
            changes[key] = True
            setattr(tpl, key, value)
    if changes:
        tpl.updated_by = admin_email
    return changes


def admin_payload(admin: User, cfg: Mapping[str, Any]) -> dict:
    ensure_defaults()
    now = datetime.now(timezone.utc)
    stats = rule_stats(now)
    rules = db.session.scalars(select(EngagementRule).order_by(EngagementRule.id)).all()
    templates = db.session.scalars(select(MessageTemplate).order_by(MessageTemplate.name)).all()
    ctx = user_context(admin, cfg, now)
    from .billing import billing_enabled

    return {
        "rules": [{**r.to_dict(), "stats": stats.get(r.id, {})} for r in rules],
        "templates": [{**t.to_dict(), "in_use": sum(1 for r in rules if r.template_id == t.id)} for t in templates],
        "triggers": TRIGGERS,
        "channels": CHANNELS,
        "variables": [{"key": k, "label": label, "example": ctx.get(k, "")} for k, label in VARIABLES],
        "min_gap_hours": cfg.get("ENGAGEMENT_MIN_GAP_HOURS"),
        "billing_enabled": billing_enabled(cfg),
        "timezone": cfg.get("APP_TIMEZONE") or "America/Sao_Paulo",
    }

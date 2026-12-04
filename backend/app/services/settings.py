"""Configurações globais editáveis na área admin.

Cada chave sobrepõe a variável de ambiente de mesmo nome. Sem valor salvo, vale o
do ambiente (Dokploy). Os valores ficam no banco e cada processo (API, worker,
Beat) relê a cada ``CACHE_SECONDS``.
"""
from __future__ import annotations

import logging
import time
from typing import Any, MutableMapping

from sqlalchemy import select

from ..extensions import db

log = logging.getLogger(__name__)

CACHE_SECONDS = 30

#: chave -> definição exibida na tela (tipo, limites, rótulo e ajuda).
SETTINGS: dict[str, dict[str, Any]] = {
    "SIGNUPS_OPEN": {
        "group": "Acesso", "type": "bool", "label": "Aceitar novos cadastros",
        "help": "Desligado, só quem já tem conta (e os administradores) consegue entrar.",
    },
    "RADAR_MAX_ACTIVE_PER_USER": {
        "group": "Radares", "type": "int", "min": 0, "max": 100, "label": "Radares ativos por usuário",
        "help": "Limite geral. Dá para mudar o de uma pessoa específica na ficha dela.",
    },
    "STRIPE_PRO_MAX_ACTIVE_RADARS": {
        "group": "Radares", "type": "int", "min": 0, "max": 100, "label": "Radares ativos no plano Pro",
        "help": "Vale para quem tem assinatura ativa. O limite na ficha de uma pessoa ainda vale mais.",
    },
    "STRIPE_TRIAL_DAYS": {
        "group": "Radares", "type": "int", "min": 0, "max": 60, "label": "Dias de teste grátis",
        "help": "Contados do primeiro acesso, sem pedir cartão. Depois disso o app pede a assinatura. Vale para cadastros novos.",
    },
    "RADAR_FREQUENCIES_HOURS": {
        "group": "Radares", "type": "int_list", "min": 1, "max": 168, "label": "Frequências oferecidas (horas)",
        "help": "Separadas por vírgula, ex.: 6, 12, 24. Radares já criados mantêm a frequência deles.",
    },
    "RADAR_DEFAULT_FREQUENCY_HOURS": {
        "group": "Radares", "type": "int", "min": 1, "max": 168, "label": "Frequência padrão (horas)",
        "help": "Precisa estar entre as frequências oferecidas.",
    },
    "RADAR_MAX_DATE_COMBINATIONS": {
        "group": "Radares", "type": "int", "min": 1, "max": 60, "label": "Combinações de datas por radar",
        "help": "Cada combinação é uma consulta cobrada pela Ignav a cada execução.",
    },
    "RADAR_MANUAL_RUN_COOLDOWN_MINUTES": {
        "group": "Radares", "type": "int", "min": 0, "max": 1440, "label": "Intervalo do \"consultar agora\" (min)",
        "help": "Tempo mínimo entre duas consultas manuais do mesmo radar.",
    },
    "IGNAV_MONTHLY_BUDGET_USD": {
        "group": "Custos da Ignav", "type": "float", "min": 0, "max": 100000, "label": "Teto mensal (US$)",
        "help": "Ao atingir, as consultas param até o mês seguinte. 0 = sem teto.",
    },
    "IGNAV_BUDGET_ALERT_PERCENT": {
        "group": "Custos da Ignav", "type": "float", "min": 1, "max": 100, "label": "Avisar ao atingir (% do teto)",
        "help": "Os administradores com o alerta ligado recebem um aviso.",
    },
    "IGNAV_COST_PER_1000_USD": {
        "group": "Custos da Ignav", "type": "float", "min": 0, "max": 1000, "label": "Preço por 1.000 consultas (US$)",
        "help": "Usado para calcular o gasto e o custo por usuário.",
    },
    "PRO_PRICE_MONTHLY_BRL": {
        "group": "Financeiro", "type": "float", "min": 0, "max": 10000, "label": "Preço mensal do Pro (R$)",
        "help": "Só para as contas da área financeira (MRR de quem ainda não tem fatura paga). O preço cobrado é o do Stripe.",
    },
    "USD_BRL_RATE": {
        "group": "Financeiro", "type": "float", "min": 0.01, "max": 100, "label": "Cotação do dólar (R$)",
        "help": "Converte o custo da Ignav (US$) para comparar com a receita em reais.",
    },
    "NOTIFY_MAX_OFFERS": {
        "group": "Avisos", "type": "int", "min": 1, "max": 10, "label": "Ofertas por aviso",
        "help": "Máximo de ofertas listadas em cada e-mail ou WhatsApp.",
    },
    "NOTIFY_MIN_PRICE_DROP_PERCENT": {
        "group": "Avisos", "type": "float", "min": 0, "max": 100, "label": "Queda mínima para avisar de novo (%)",
        "help": "Uma oferta já avisada só gera novo aviso se o preço cair pelo menos isso.",
    },
    "ENGAGEMENT_MIN_GAP_HOURS": {
        "group": "Avisos", "type": "int", "min": 0, "max": 720, "label": "Intervalo mínimo entre mensagens da régua (h)",
        "help": "Ninguém recebe duas mensagens de engajamento (área Notificações) dentro desse intervalo. 0 = sem limite.",
    },
}

_DEFAULTS_KEY = "_SETTINGS_ENV_DEFAULTS"
_APPLIED_KEY = "_SETTINGS_APPLIED"
_LOADED_AT_KEY = "_SETTINGS_LOADED_AT"


class SettingError(ValueError):
    pass


def _parse(key: str, raw: Any) -> Any:
    spec = SETTINGS[key]
    kind = spec["type"]
    try:
        if kind == "bool":
            if isinstance(raw, str):
                return raw.strip().lower() in ("1", "true", "sim", "yes", "on")
            return bool(raw)
        if kind == "int_list":
            items = raw if isinstance(raw, list) else str(raw).replace(";", ",").split(",")
            values = sorted({int(str(v).strip()) for v in items if str(v).strip()})
            if not values:
                raise SettingError("Informe pelo menos um valor.")
            for v in values:
                if not spec["min"] <= v <= spec["max"]:
                    raise SettingError(f"Cada valor deve ficar entre {spec['min']} e {spec['max']}.")
            return values
        if isinstance(raw, bool):
            raise SettingError("Valor inválido.")
        value = int(raw) if kind == "int" else float(str(raw).replace(",", "."))
        if kind == "int" and float(raw) != value:
            raise SettingError("Use um número inteiro.")
    except SettingError:
        raise
    except (TypeError, ValueError):
        raise SettingError("Valor inválido.") from None
    if not spec["min"] <= value <= spec["max"]:
        raise SettingError(f"Use um valor entre {spec['min']} e {spec['max']}.")
    return value


def apply_settings(config: MutableMapping[str, Any], *, force: bool = False) -> None:
    """Aplica no ``config`` os valores salvos no banco (com cache curto).

    Só mexe nas chaves que têm valor salvo; ao apagar um valor, volta o do ambiente.
    """
    now = time.monotonic()
    if not force and now - config.get(_LOADED_AT_KEY, -CACHE_SECONDS) < CACHE_SECONDS:
        return
    from ..models import AppSetting

    try:
        rows = {row.key: row.value for row in db.session.scalars(select(AppSetting))}
    except Exception:  # noqa: BLE001  (tabela ainda não criada, banco fora do ar)
        db.session.rollback()
        log.warning("configurações globais indisponíveis; usando as do ambiente", exc_info=True)
        config[_LOADED_AT_KEY] = now
        return
    defaults = config.setdefault(_DEFAULTS_KEY, {})
    applied: set = config.setdefault(_APPLIED_KEY, set())
    for key in SETTINGS:
        if key in rows:
            if key not in applied:
                defaults[key] = config.get(key)
                applied.add(key)
            try:
                config[key] = _parse(key, rows[key])
            except SettingError:
                log.warning("configuração %s inválida no banco; ignorada", key)
        elif key in applied:
            config[key] = defaults.get(key)
            applied.discard(key)
    config[_LOADED_AT_KEY] = now


def settings_report(config: MutableMapping[str, Any]) -> list[dict]:
    from ..models import AppSetting

    rows = {row.key: row for row in db.session.scalars(select(AppSetting))}
    defaults = config.get(_DEFAULTS_KEY, {})
    out = []
    for key, spec in SETTINGS.items():
        row = rows.get(key)
        env_value = defaults.get(key, config.get(key)) if key in config.get(_APPLIED_KEY, set()) else config.get(key)
        out.append({
            "key": key, **spec,
            "value": config.get(key),
            "env_value": env_value,
            "overridden": row is not None,
            "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
            "updated_by": row.updated_by if row else None,
        })
    return out


def save_settings(config: MutableMapping[str, Any], data: dict, admin_email: str) -> tuple[dict, dict]:
    """Valida e grava. ``None`` volta ao valor do ambiente. Devolve (mudanças, erros)."""
    from ..models import AppSetting

    errors: dict[str, str] = {}
    parsed: dict[str, Any] = {}
    for key, raw in data.items():
        if key not in SETTINGS:
            errors[key] = "Configuração desconhecida."
            continue
        if raw is None or raw == "":
            parsed[key] = None
            continue
        try:
            parsed[key] = _parse(key, raw)
        except SettingError as exc:
            errors[key] = str(exc)
    if errors:
        return {}, errors

    # Frequência padrão precisa estar na lista de frequências (com os valores finais).
    def final(key):
        if key in parsed:
            if parsed[key] is not None:
                return parsed[key]
            defaults = config.get(_DEFAULTS_KEY, {})
            return defaults.get(key, config.get(key)) if key in config.get(_APPLIED_KEY, set()) else config.get(key)
        return config.get(key)

    if "RADAR_FREQUENCIES_HOURS" in parsed or "RADAR_DEFAULT_FREQUENCY_HOURS" in parsed:
        if final("RADAR_DEFAULT_FREQUENCY_HOURS") not in (final("RADAR_FREQUENCIES_HOURS") or []):
            errors["RADAR_DEFAULT_FREQUENCY_HOURS"] = "A frequência padrão precisa estar entre as oferecidas."
            return {}, errors

    changes: dict[str, dict] = {}
    for key, value in parsed.items():
        row = db.session.get(AppSetting, key)
        before = config.get(key)
        if value is None:
            if row is not None:
                db.session.delete(row)
                changes[key] = {"from": before, "to": "padrão do ambiente"}
            continue
        if row is None:
            db.session.add(AppSetting(key=key, value=value, updated_by=admin_email))
        else:
            row.value = value
            row.updated_by = admin_email
        if before != value:
            changes[key] = {"from": before, "to": value}
    db.session.commit()
    apply_settings(config, force=True)
    return changes, {}

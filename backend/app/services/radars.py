"""Regras de negócio dos radares: validação, limites do MVP e mudança de situação."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from flask import current_app
from sqlalchemy import func, select

from ..extensions import db
from ..models import Radar, RadarStatus, TripType, User

CABIN_CLASSES = ("economy", "premium_economy", "business", "first")
MAX_PASSENGERS = 9
MAX_HORIZON_DAYS = 365
_IATA_RE = re.compile(r"^[A-Z]{3}$")

EDITABLE_FIELDS = (
    "name", "origin", "destination", "trip_type",
    "departure_start", "departure_end", "return_start", "return_end",
    "adults", "children", "infants_on_lap", "cabin_class", "max_stops", "checked_bag",
    "max_price", "discount_percent", "frequency_hours",
)


class RadarValidationError(Exception):
    def __init__(self, errors: dict[str, str]):
        super().__init__("Dados do radar inválidos.")
        self.errors = errors


class RadarLimitError(Exception):
    def __init__(self, limit: int):
        super().__init__(
            f"Você já tem {limit} radares ativos, o máximo do plano atual. Pause um deles para ativar outro."
        )
        self.limit = limit


# Configuração ----------------------------------------------------------------


def max_active_for(user: User | None) -> int:
    if user is not None and user.max_active_radars is not None:
        return user.max_active_radars
    return current_app.config["RADAR_MAX_ACTIVE_PER_USER"]


def radar_limits(user: User | None = None) -> dict[str, Any]:
    cfg = current_app.config
    return {
        "max_active": max_active_for(user),
        "frequencies_hours": cfg["RADAR_FREQUENCIES_HOURS"],
        "default_frequency_hours": cfg["RADAR_DEFAULT_FREQUENCY_HOURS"],
        "max_date_combinations": cfg["RADAR_MAX_DATE_COMBINATIONS"],
        "max_passengers": MAX_PASSENGERS,
        "cabin_classes": list(CABIN_CLASSES),
        "today": local_today().isoformat(),
    }


def local_today() -> date:
    return datetime.now(ZoneInfo(current_app.config["APP_TIMEZONE"])).date()


# Combinações de datas --------------------------------------------------------


def count_date_combinations(
    trip_type: str, dep_start: date, dep_end: date, ret_start: date | None, ret_end: date | None
) -> int:
    dep_days = (dep_end - dep_start).days + 1
    if trip_type == TripType.ONE_WAY:
        return max(dep_days, 0)
    total = 0
    day = dep_start
    while day <= dep_end:
        first_return = max(ret_start, day)
        if first_return <= ret_end:
            total += (ret_end - first_return).days + 1
        day += timedelta(days=1)
    return total


# Validação -------------------------------------------------------------------


def validate_radar(data: Mapping[str, Any]) -> dict[str, Any]:
    """Valida o radar completo e devolve os campos normalizados (RF018, RN003)."""
    errors: dict[str, str] = {}
    out: dict[str, Any] = {}
    cfg = current_app.config

    name = (data.get("name") or "").strip()
    if len(name) > 120:
        errors["name"] = "Use no máximo 120 caracteres."
    out["name"] = name or None

    for field, label in (("origin", "origem"), ("destination", "destino")):
        code = str(data.get(field) or "").strip().upper()
        if not _IATA_RE.match(code):
            errors[field] = f"Informe o aeroporto de {label} (código de 3 letras, ex.: GRU)."
        out[field] = code
    if "origin" not in errors and "destination" not in errors and out["origin"] == out["destination"]:
        errors["destination"] = "Origem e destino devem ser diferentes."

    trip_type = data.get("trip_type") or TripType.ROUND_TRIP
    if trip_type not in TripType.ALL:
        errors["trip_type"] = "Escolha somente ida ou ida e volta."
    out["trip_type"] = trip_type

    today = local_today()
    horizon = today + timedelta(days=MAX_HORIZON_DAYS)
    dep_start = _date(data.get("departure_start"), "departure_start", errors)
    dep_end = (
        _date(data.get("departure_end") or data.get("departure_start"), "departure_end", errors) if dep_start else None
    )
    if dep_start and dep_start < today:
        errors["departure_start"] = "A data de ida não pode estar no passado."
    if dep_start and dep_end and dep_end < dep_start:
        errors["departure_end"] = "O fim da janela de ida deve ser igual ou depois do início."
    if dep_end and dep_end > horizon:
        errors["departure_end"] = "Escolha datas em até 12 meses."
    out["departure_start"], out["departure_end"] = dep_start, dep_end

    ret_start = ret_end = None
    if trip_type == TripType.ROUND_TRIP:
        ret_start = _date(data.get("return_start"), "return_start", errors)
        ret_end = (
            _date(data.get("return_end") or data.get("return_start"), "return_end", errors) if ret_start else None
        )
        if ret_start and ret_end and ret_end < ret_start:
            errors["return_end"] = "O fim da janela de volta deve ser igual ou depois do início."
        if ret_end and dep_start and ret_end < dep_start:
            errors["return_end"] = "A volta deve ser depois da ida."
        if ret_end and ret_end > horizon + timedelta(days=60):
            errors["return_end"] = "Escolha datas de volta mais próximas."
    out["return_start"], out["return_end"] = ret_start, ret_end

    date_fields = ("departure_start", "departure_end", "return_start", "return_end")
    if dep_start and dep_end and not any(f in errors for f in date_fields):
        if trip_type == TripType.ONE_WAY or (ret_start and ret_end):
            combos = count_date_combinations(trip_type, dep_start, dep_end, ret_start, ret_end)
            limit = cfg["RADAR_MAX_DATE_COMBINATIONS"]
            if combos == 0:
                errors["return_start"] = "Nenhuma combinação válida: a volta precisa ser depois da ida."
            elif combos > limit:
                errors["dates"] = (
                    f"Essas janelas geram {combos} combinações de datas; o máximo é {limit}. "
                    "Diminua a janela de ida ou de volta."
                )

    adults = _int(data.get("adults", 1), "adults", 1, MAX_PASSENGERS, errors, "Adultos: de 1 a 9.")
    children = _int(data.get("children", 0), "children", 0, MAX_PASSENGERS, errors, "Crianças: de 0 a 8.")
    on_lap = _int(data.get("infants_on_lap", 0), "infants_on_lap", 0, MAX_PASSENGERS, errors, "Bebês: de 0 a 8.")
    if None not in (adults, children, on_lap):
        if adults + children + on_lap > MAX_PASSENGERS:
            errors["adults"] = f"No máximo {MAX_PASSENGERS} passageiros por radar."
        if on_lap > adults:
            errors["infants_on_lap"] = "Cada bebê de colo precisa de um adulto."
    out.update(adults=adults, children=children, infants_on_lap=on_lap)

    cabin = (data.get("cabin_class") or "economy").lower()
    if cabin not in CABIN_CLASSES:
        errors["cabin_class"] = "Classe inválida."
    out["cabin_class"] = cabin

    max_stops = data.get("max_stops")
    if max_stops in ("", None):
        out["max_stops"] = None
    else:
        out["max_stops"] = _int(max_stops, "max_stops", 0, 2, errors, "Escalas: 0, 1 ou 2.")
    out["checked_bag"] = bool(data.get("checked_bag", False))

    max_price = _decimal(data.get("max_price"), "max_price", errors)
    discount = data.get("discount_percent")
    discount = None if discount in ("", None) else _int(
        discount, "discount_percent", 1, 90, errors, "O desconto deve ficar entre 1% e 90%."
    )
    if max_price is None and discount is None and "max_price" not in errors and "discount_percent" not in errors:
        errors["price"] = "Defina um preço máximo, um percentual abaixo da média ou os dois."
    out["max_price"], out["discount_percent"] = max_price, discount

    frequency = data.get("frequency_hours") or cfg["RADAR_DEFAULT_FREQUENCY_HOURS"]
    try:
        frequency = int(frequency)
    except (TypeError, ValueError):
        frequency = None
    if frequency not in cfg["RADAR_FREQUENCIES_HOURS"]:
        options = ", ".join(f"{h}h" for h in cfg["RADAR_FREQUENCIES_HOURS"])
        errors["frequency_hours"] = f"Frequência deve ser uma destas: {options}."
    out["frequency_hours"] = frequency

    if errors:
        raise RadarValidationError(errors)
    return out


def _date(value: Any, field: str, errors: dict[str, str]) -> date | None:
    if not value:
        errors.setdefault(field, "Informe a data.")
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        errors.setdefault(field, "Data inválida.")
        return None


def _int(value: Any, field: str, low: int, high: int, errors: dict[str, str], message: str) -> int | None:
    try:
        if isinstance(value, bool):
            raise ValueError
        number = int(value)
    except (TypeError, ValueError):
        errors.setdefault(field, message)
        return None
    if not low <= number <= high:
        errors.setdefault(field, message)
        return None
    return number


def _decimal(value: Any, field: str, errors: dict[str, str]) -> Decimal | None:
    if value in ("", None):
        return None
    try:
        if isinstance(value, bool):
            raise InvalidOperation
        number = Decimal(str(value)).quantize(Decimal("0.01"))
    except InvalidOperation:
        errors[field] = "Preço inválido."
        return None
    if number <= 0 or number > Decimal("10000000"):
        errors[field] = "O preço máximo deve ser maior que zero."
        return None
    return number


# Persistência ----------------------------------------------------------------


def _active_count(user_id: int, exclude_id: int | None = None) -> int:
    stmt = select(func.count(Radar.id)).where(Radar.user_id == user_id, Radar.status == RadarStatus.ACTIVE)
    if exclude_id is not None:
        stmt = stmt.where(Radar.id != exclude_id)
    return db.session.scalar(stmt) or 0


def _ensure_can_activate(user_id: int, exclude_id: int | None = None) -> None:
    limit = max_active_for(db.session.get(User, user_id))
    # Trava a linha do usuário para que duas requisições simultâneas não furem o limite.
    db.session.execute(select(User.id).where(User.id == user_id).with_for_update())
    if _active_count(user_id, exclude_id) >= limit:
        raise RadarLimitError(limit)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_radar(user_id: int, data: Mapping[str, Any]) -> Radar:
    fields = validate_radar(data)
    activate = data.get("status", RadarStatus.ACTIVE) != RadarStatus.PAUSED
    if activate:
        _ensure_can_activate(user_id)
    radar = Radar(user_id=user_id, **fields)
    radar.status = RadarStatus.ACTIVE if activate else RadarStatus.PAUSED
    # A primeira execução fica para o agendador assim que o radar é ativado.
    radar.next_run_at = _now() if activate else None
    db.session.add(radar)
    db.session.commit()
    return radar


def update_radar(radar: Radar, data: Mapping[str, Any]) -> Radar:
    current = radar.to_dict()
    merged = {key: current[key] for key in EDITABLE_FIELDS}
    merged.update({k: v for k, v in data.items() if k in EDITABLE_FIELDS})
    fields = validate_radar(merged)
    for key, value in fields.items():
        setattr(radar, key, value)
    if radar.status == RadarStatus.ACTIVE:
        # Critérios mudaram: consulta de novo na próxima rodada do agendador.
        radar.next_run_at = _now()
    db.session.commit()
    return radar


def set_radar_status(radar: Radar, status: str) -> Radar:
    if status not in RadarStatus.ALL:
        raise RadarValidationError({"status": "Situação inválida."})
    if status == radar.status:
        return radar
    if status == RadarStatus.ACTIVE:
        # RF018: revalida antes de ativar (as datas podem ter passado).
        validate_radar(radar.to_dict())
        _ensure_can_activate(radar.user_id, exclude_id=radar.id)
        radar.next_run_at = _now()
    else:
        radar.next_run_at = None
    radar.status = status
    db.session.commit()
    return radar


def delete_radar(radar: Radar) -> None:
    db.session.delete(radar)
    db.session.commit()

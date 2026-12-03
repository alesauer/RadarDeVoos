"""Último acesso e dias de uso de cada usuário."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from ..extensions import db

log = logging.getLogger(__name__)

#: Grava no banco no máximo uma vez a cada N segundos por usuário e processo.
TOUCH_INTERVAL_SECONDS = 300
_last_touch: dict[int, float] = {}


def touch_user(user_id: int, tz: str = "America/Sao_Paulo", now: datetime | None = None, *, force: bool = False) -> bool:
    from ..models import User, UserActivityDay

    mono = time.monotonic()
    if not force and mono - _last_touch.get(user_id, -TOUCH_INTERVAL_SECONDS) < TOUCH_INTERVAL_SECONDS:
        return False
    _last_touch[user_id] = mono
    now = now or datetime.now(timezone.utc)
    day = now.astimezone(ZoneInfo(tz)).date()
    try:
        db.session.execute(update(User).where(User.id == user_id).values(last_seen_at=now))
        exists = db.session.scalar(
            select(UserActivityDay.id).where(UserActivityDay.user_id == user_id, UserActivityDay.day == day)
        )
        if not exists:
            db.session.add(UserActivityDay(user_id=user_id, day=day))
        db.session.commit()
    except Exception:  # noqa: BLE001  (corrida no mesmo dia ou banco indisponível: não atrapalha a requisição)
        db.session.rollback()
        log.debug("não foi possível registrar o acesso do usuário %s", user_id, exc_info=True)
    return True


def reset_cache() -> None:
    _last_touch.clear()

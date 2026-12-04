from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, current_app, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import func, select

from ..extensions import db
from ..models import Opportunity, Radar, RadarRun, RadarStatus
from ..services.radars import (
    RadarLimitError,
    RadarValidationError,
    create_radar,
    delete_radar,
    radar_limits,
    set_radar_status,
    update_radar,
)
from ..services.history import normalize_days, radar_history
from ..services.monitoring import radar_reference
from .utils import current_user_or_404, error

radars_bp = Blueprint("radars", __name__)


@radars_bp.before_request
def _require_access():
    """Teste grátis vencido e sem assinatura: os radares ficam fechados até assinar."""
    from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

    from ..models import User
    from ..services.billing import has_access

    if request.method == "OPTIONS":
        return None
    try:
        verify_jwt_in_request()
        user = db.session.get(User, int(get_jwt_identity()))
    except Exception:  # noqa: BLE001  (o próprio jwt_required da rota responde 401)
        return None
    if user is not None and not user.is_blocked and not has_access(user, current_app.config):
        return error("Seu período de teste acabou. Assine para continuar usando os radares.", 402,
                     code="payment_required")
    return None


def _own_radar(radar_id: int) -> Radar:
    """Só o dono enxerga o radar (RNF005); para os outros ele simplesmente não existe."""
    user = current_user_or_404()
    radar = db.session.get(Radar, radar_id)
    if radar is None or radar.user_id != user.id:
        abort(404)
    return radar


def _validation(exc: RadarValidationError):
    return error("Revise os campos destacados.", 422, code="validation_error", fields=exc.errors)


def _limit(exc: RadarLimitError):
    return error(str(exc), 409, code="active_limit", limit=exc.limit)


@radars_bp.get("")
@jwt_required()
def list_radars():
    user = current_user_or_404()
    radars = db.session.scalars(
        select(Radar).where(Radar.user_id == user.id).order_by(Radar.created_at.desc(), Radar.id.desc())
    ).all()
    active = sum(1 for r in radars if r.status == RadarStatus.ACTIVE)
    ids = [r.id for r in radars]
    last_runs, opp_counts = {}, {}
    if ids:
        latest = (
            select(RadarRun.radar_id, func.max(RadarRun.id).label("run_id"))
            .where(RadarRun.radar_id.in_(ids))
            .group_by(RadarRun.radar_id)
            .subquery()
        )
        for run in db.session.scalars(select(RadarRun).join(latest, RadarRun.id == latest.c.run_id)):
            last_runs[run.radar_id] = run.to_dict()
        opp_counts = dict(
            db.session.execute(
                select(Opportunity.radar_id, func.count(Opportunity.id))
                .where(Opportunity.radar_id.in_(ids))
                .group_by(Opportunity.radar_id)
            ).all()
        )
    items = []
    for r in radars:
        item = r.to_dict()
        item["last_run"] = last_runs.get(r.id)
        item["opportunities"] = opp_counts.get(r.id, 0)
        items.append(item)
    return jsonify(
        radars=items,
        summary={
            "total": len(radars), "active": active, "paused": len(radars) - active,
            "opportunities": sum(opp_counts.values()),
        },
        search_enabled=bool(current_app.config.get("IGNAV_API_KEY")),
        limits=radar_limits(user),
    )


@radars_bp.get("/limits")
@jwt_required()
def limits():
    user = current_user_or_404()
    data = radar_limits(user)
    # Quantos radares ativos a pessoa já tem: o formulário avisa antes de estourar o limite.
    data["active"] = db.session.scalar(
        select(func.count(Radar.id)).where(Radar.user_id == user.id, Radar.status == RadarStatus.ACTIVE)
    ) or 0
    return jsonify(data)


@radars_bp.get("/reference")
@jwt_required()
def reference_preview():
    """Preço de referência de uma rota ainda não salva (usado no formulário de criação)."""
    current_user_or_404()
    args = request.args
    origin = (args.get("origin") or "").strip().upper()
    destination = (args.get("destination") or "").strip().upper()
    if len(origin) != 3 or len(destination) != 3 or origin == destination:
        return jsonify(reference=None)
    try:
        departure = datetime.strptime(args.get("departure") or "", "%Y-%m-%d").date()
        trip_type = args.get("trip_type") or "round_trip"
        radar = Radar(
            origin=origin,
            destination=destination,
            trip_type=trip_type,
            departure_start=departure,
            departure_end=departure,
            return_start=departure if trip_type == "round_trip" else None,
            return_end=departure + timedelta(days=60) if trip_type == "round_trip" else None,
            cabin_class=(args.get("cabin_class") or "economy").lower(),
            adults=int(args.get("adults") or 1),
            children=int(args.get("children") or 0),
            infants_on_lap=int(args.get("infants_on_lap") or 0),
            checked_bag=args.get("checked_bag") in ("1", "true"),
        )
    except (TypeError, ValueError):
        return jsonify(reference=None)
    ref = radar_reference(radar, current_app.config)
    return jsonify(reference=ref.to_dict() if ref else None)


@radars_bp.post("")
@jwt_required()
def create():
    user = current_user_or_404()
    try:
        radar = create_radar(user.id, request.get_json(silent=True) or {})
    except RadarValidationError as exc:
        return _validation(exc)
    except RadarLimitError as exc:
        return _limit(exc)
    return jsonify(radar=radar.to_dict()), 201


@radars_bp.get("/<int:radar_id>")
@jwt_required()
def detail(radar_id: int):
    return jsonify(radar=_own_radar(radar_id).to_dict())


@radars_bp.patch("/<int:radar_id>")
@jwt_required()
def update(radar_id: int):
    radar = _own_radar(radar_id)
    try:
        radar = update_radar(radar, request.get_json(silent=True) or {})
    except RadarValidationError as exc:
        db.session.rollback()
        return _validation(exc)
    return jsonify(radar=radar.to_dict())


@radars_bp.post("/<int:radar_id>/pause")
@jwt_required()
def pause(radar_id: int):
    return jsonify(radar=set_radar_status(_own_radar(radar_id), RadarStatus.PAUSED).to_dict())


@radars_bp.post("/<int:radar_id>/activate")
@jwt_required()
def activate(radar_id: int):
    radar = _own_radar(radar_id)
    try:
        radar = set_radar_status(radar, RadarStatus.ACTIVE)
    except RadarValidationError as exc:
        db.session.rollback()
        return error(
            "Este radar tem dados que não valem mais (por exemplo, datas no passado). Edite antes de ativar.",
            422, code="validation_error", fields=exc.errors,
        )
    except RadarLimitError as exc:
        db.session.rollback()
        return _limit(exc)
    return jsonify(radar=radar.to_dict())


@radars_bp.delete("/<int:radar_id>")
@jwt_required()
def remove(radar_id: int):
    delete_radar(_own_radar(radar_id))
    return "", 204


@radars_bp.get("/<int:radar_id>/activity")
@jwt_required()
def activity(radar_id: int):
    """Ofertas encontradas (RF045), últimas execuções (RF032) e a média usada (RF036)."""
    radar = _own_radar(radar_id)
    runs = db.session.scalars(
        select(RadarRun).where(RadarRun.radar_id == radar.id).order_by(RadarRun.id.desc()).limit(10)
    ).all()
    opportunities = db.session.scalars(
        select(Opportunity)
        .where(Opportunity.radar_id == radar.id)
        .order_by(Opportunity.last_seen_at.desc(), Opportunity.price)
        .limit(20)
    ).all()
    reference = radar_reference(radar, current_app.config)
    return jsonify(
        radar=radar.to_dict(),
        runs=[r.to_dict() for r in runs],
        opportunities=[o.to_dict() for o in opportunities],
        reference=reference.to_dict() if reference else None,
    )


@radars_bp.get("/<int:radar_id>/history")
@jwt_required()
def history(radar_id: int):
    """Histórico de preços do radar (gráfico de tendência e média)."""
    radar = _own_radar(radar_id)
    days = normalize_days(request.args.get("days"))
    return jsonify(radar_history(radar, current_app.config, days))


@radars_bp.post("/<int:radar_id>/run")
@jwt_required()
def run_now(radar_id: int):
    """Antecipa a próxima consulta: o agendador pega o radar em até 1 minuto."""
    radar = _own_radar(radar_id)
    cfg = current_app.config
    if radar.status != RadarStatus.ACTIVE:
        return error("Ative o radar para buscar ofertas.", 409, code="radar_paused")
    if not cfg.get("IGNAV_API_KEY"):
        return error("A busca de voos ainda não está configurada no servidor.", 503, code="search_disabled")
    now = datetime.now(timezone.utc)
    cooldown = timedelta(minutes=cfg["RADAR_MANUAL_RUN_COOLDOWN_MINUTES"])
    last = radar.last_run_at
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    if last and now - last < cooldown:
        wait = int((cooldown - (now - last)).total_seconds() // 60) + 1
        return error(f"Este radar acabou de consultar. Tente de novo em {wait} min.", 429, code="cooldown")
    radar.next_run_at = now
    db.session.commit()
    return jsonify(radar=radar.to_dict(), message="Busca agendada: os resultados aparecem em instantes.")

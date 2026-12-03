from flask import Blueprint, abort, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import select

from ..extensions import db
from ..models import Radar, RadarStatus
from ..services.radars import (
    RadarLimitError,
    RadarValidationError,
    create_radar,
    delete_radar,
    radar_limits,
    set_radar_status,
    update_radar,
)
from .utils import current_user_or_404, error

radars_bp = Blueprint("radars", __name__)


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
    return jsonify(
        radars=[r.to_dict() for r in radars],
        summary={"total": len(radars), "active": active, "paused": len(radars) - active},
        limits=radar_limits(),
    )


@radars_bp.get("/limits")
@jwt_required()
def limits():
    return jsonify(radar_limits())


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

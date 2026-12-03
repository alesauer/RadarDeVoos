import logging

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from ..integrations.ignav import IgnavError, IgnavNotConfiguredError, IgnavValidationError, get_ignav_service
from .utils import error

airports_bp = Blueprint("airports", __name__)
log = logging.getLogger(__name__)


@airports_bp.get("")
@jwt_required()
def search():
    """Autocomplete de aeroportos. Sem a Ignav configurada, o frontend aceita o código IATA digitado."""
    service = get_ignav_service()
    if not service.is_configured:
        return error("Busca de aeroportos indisponível.", 503, code="ignav_disabled")
    try:
        airports = service.search_airports(request.args.get("q", ""), limit=8)
    except IgnavValidationError as exc:
        return error(str(exc), 400, code="validation_error")
    except IgnavNotConfiguredError:
        return error("Busca de aeroportos indisponível.", 503, code="ignav_disabled")
    except IgnavError:
        log.exception("airports: falha na busca")
        return error("Busca de aeroportos indisponível no momento.", 502, code="ignav_error")
    return jsonify(airports=[a.to_dict() for a in airports])

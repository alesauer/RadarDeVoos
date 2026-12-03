"""Modelos SQLAlchemy. Importe aqui cada modelo novo para o Alembic detectá-lo."""
from .radar import Radar, RadarStatus, TripType
from .user import User

__all__ = ["User", "Radar", "RadarStatus", "TripType"]

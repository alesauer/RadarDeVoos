"""Modelos SQLAlchemy. Importe aqui cada modelo novo para o Alembic detectá-lo."""
from .admin import AdminAuditLog, AppSetting, TrackedLink, UserActivityDay
from .finance import Payment, PaymentStatus
from .engagement import EngagementChannel, EngagementRule, EngagementTrigger, MessageTemplate
from .monitoring import (
    Notification,
    NotificationChannel,
    NotificationStatus,
    Opportunity,
    PriceDailySummary,
    PriceObservation,
    RadarRun,
    RunStatus,
)
from .radar import Radar, RadarStatus, TripType
from .system import EventLevel, EventSource, SystemEvent
from .user import User

__all__ = [
    "User", "Radar", "RadarStatus", "TripType",
    "RadarRun", "RunStatus", "PriceObservation", "PriceDailySummary", "Opportunity",
    "Notification", "NotificationChannel", "NotificationStatus",
    "SystemEvent", "EventLevel", "EventSource",
    "UserActivityDay", "AppSetting", "AdminAuditLog", "TrackedLink",
    "Payment", "PaymentStatus",
    "EngagementRule", "EngagementTrigger", "EngagementChannel", "MessageTemplate",
]

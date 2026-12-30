from dataclasses import dataclass, field
from uuid import UUID


@dataclass(frozen=True, slots=True)
class IncidentNotification:
    recipient: str = field(repr=False)
    incident_id: UUID
    subject: str
    message: str

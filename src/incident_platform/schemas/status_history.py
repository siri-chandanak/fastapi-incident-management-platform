from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from incident_platform.core.enums import IncidentStatus


class StatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    changed_by: UUID
    old_status: IncidentStatus | None
    new_status: IncidentStatus
    reason: str | None
    created_at: datetime

from sqlalchemy import UniqueConstraint, Uuid, inspect
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateTable

from incident_platform.db.base import Base
from incident_platform.models import (
    Attachment,
    Incident,
    PasswordResetToken,
    StatusHistory,
    User,
)


def test_metadata_contains_all_tables():

    configure_mappers()

    assert set(Base.metadata.tables) == {
        "users",
        "incidents",
        "comments",
        "attachments",
        "status_history",
        "password_reset_tokens",
    }


def test_all_models_use_uuid_primary_keys():

    for table in Base.metadata.tables.values():
        column = table.c.id

        assert column.primary_key
        assert isinstance(column.type, Uuid)


def test_user_email_is_unique():

    table = User.__table__

    assert any(
        isinstance(constraint, UniqueConstraint) and list(constraint.columns.keys()) == ["email"]
        for constraint in table.constraints
    )


def test_incident_foreign_keys():

    table = Incident.__table__

    reporter_fk = next(iter(table.c.reporter_id.foreign_keys))

    assignee_fk = next(iter(table.c.assignee_id.foreign_keys))

    assert reporter_fk.target_fullname == "users.id"
    assert assignee_fk.target_fullname == "users.id"

    assert not table.c.reporter_id.nullable
    assert table.c.assignee_id.nullable


def test_user_incident_relationships():

    mapper = inspect(User)

    assert mapper.relationships["reported_incidents"].mapper.class_ is Incident

    assert mapper.relationships["assigned_incidents"].mapper.class_ is Incident

    incident_mapper = inspect(Incident)

    assert incident_mapper.relationships["reporter"].back_populates == "reported_incidents"

    assert incident_mapper.relationships["assignee"].back_populates == "assigned_incidents"


def test_incident_enum_constraints():

    ddl = str(CreateTable(Incident.__table__).compile(dialect=postgresql.dialect()))

    assert "ck_incidents_severity" in ddl
    assert "ck_incidents_status" in ddl

    assert "'P1'" in ddl
    assert "'OPEN'" in ddl


def test_attachment_and_token_constraints():

    attachment_constraints = {constraint.name for constraint in Attachment.__table__.constraints}

    token_constraints = {constraint.name for constraint in PasswordResetToken.__table__.constraints}

    history_constraints = {constraint.name for constraint in StatusHistory.__table__.constraints}

    assert "ck_attachments_valid_size" in attachment_constraints

    assert "ck_password_reset_tokens_valid_expiration" in token_constraints

    assert "ck_status_history_valid_change" in history_constraints


def test_incident_indexes():

    indexes = {index.name for index in Incident.__table__.indexes}

    assert {
        "ix_incidents_created_at_id",
        "ix_incidents_status_created_at_id",
        "ix_incidents_severity_created_at_id",
        "ix_incidents_assignee_created_at_id",
        "ix_incidents_reporter_created_at_id",
    }.issubset(indexes)


def test_delete_policy():

    assert Incident.__table__.c.deleted_at.nullable

    for table in Base.metadata.tables.values():
        for foreign_key in table.foreign_keys:
            assert foreign_key.ondelete == "RESTRICT"


def test_all_tables_compile_for_postgresql():

    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))

        assert "CREATE TABLE" in ddl
        assert "PRIMARY KEY" in ddl

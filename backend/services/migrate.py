"""Add directory columns on a database that already exists.

create_all does not alter a table that is already there. The import and the
API both call this so an older SQLite file gains the new columns once.
"""

from sqlalchemy.engine import Engine


_COLUMNS = {
    "name_en": "ALTER TABLE service_providers ADD COLUMN name_en VARCHAR(200) DEFAULT ''",
    "name_am": "ALTER TABLE service_providers ADD COLUMN name_am VARCHAR(200) DEFAULT ''",
    "address_text": "ALTER TABLE service_providers ADD COLUMN address_text VARCHAR(240) DEFAULT ''",
    "contact_role": "ALTER TABLE service_providers ADD COLUMN contact_role VARCHAR(40) DEFAULT ''",
    "osm_type": "ALTER TABLE service_providers ADD COLUMN osm_type VARCHAR(16)",
    "osm_id": "ALTER TABLE service_providers ADD COLUMN osm_id BIGINT",
    "osm_keys": "ALTER TABLE service_providers ADD COLUMN osm_keys JSON",
}


def ensure_role_columns(engine: Engine) -> None:
    """Add account links on databases created before the role tables existed."""
    if engine.dialect.name != "sqlite":
        return
    statements = {
        "connect_supporters": [
            ("account_id", "ALTER TABLE connect_supporters ADD COLUMN account_id INTEGER"),
        ],
        "connect_requests": [
            ("user_id", "ALTER TABLE connect_requests ADD COLUMN user_id INTEGER"),
        ],
        "volunteer_applications": [
            ("category", "ALTER TABLE volunteer_applications ADD COLUMN category VARCHAR(32) NOT NULL DEFAULT 'general_support'"),
            ("contact_kind", "ALTER TABLE volunteer_applications ADD COLUMN contact_kind VARCHAR(16) NOT NULL DEFAULT ''"),
            ("contact_value", "ALTER TABLE volunteer_applications ADD COLUMN contact_value VARCHAR(120) NOT NULL DEFAULT ''"),
            ("reference_name", "ALTER TABLE volunteer_applications ADD COLUMN reference_name VARCHAR(160) NOT NULL DEFAULT ''"),
            ("reference_contact_kind", "ALTER TABLE volunteer_applications ADD COLUMN reference_contact_kind VARCHAR(16) NOT NULL DEFAULT ''"),
            ("reference_contact_value", "ALTER TABLE volunteer_applications ADD COLUMN reference_contact_value VARCHAR(120) NOT NULL DEFAULT ''"),
            ("reference_permission", "ALTER TABLE volunteer_applications ADD COLUMN reference_permission BOOLEAN NOT NULL DEFAULT 0"),
            ("conduct_agreed", "ALTER TABLE volunteer_applications ADD COLUMN conduct_agreed BOOLEAN NOT NULL DEFAULT 0"),
            ("conduct_version", "ALTER TABLE volunteer_applications ADD COLUMN conduct_version VARCHAR(40) NOT NULL DEFAULT ''"),
            ("conduct_agreed_at", "ALTER TABLE volunteer_applications ADD COLUMN conduct_agreed_at DATETIME"),
        ],
        "connect_reports": [
            ("conversation_id", "ALTER TABLE connect_reports ADD COLUMN conversation_id VARCHAR(40)"),
            ("volunteer_id", "ALTER TABLE connect_reports ADD COLUMN volunteer_id INTEGER"),
            ("details", "ALTER TABLE connect_reports ADD COLUMN details VARCHAR(280) NOT NULL DEFAULT ''"),
        ],
        "connect_conversations": [
            ("owner_key", "ALTER TABLE connect_conversations ADD COLUMN owner_key VARCHAR(40) NOT NULL DEFAULT ''"),
        ],
        "contact_requests": [
            ("owner_key", "ALTER TABLE contact_requests ADD COLUMN owner_key VARCHAR(40) NOT NULL DEFAULT ''"),
        ],
        "audit_logs": [
            ("actor_role", "ALTER TABLE audit_logs ADD COLUMN actor_role VARCHAR(24) NOT NULL DEFAULT ''"),
            ("actor_id", "ALTER TABLE audit_logs ADD COLUMN actor_id VARCHAR(40) NOT NULL DEFAULT ''"),
        ],
    }
    with engine.begin() as connection:
        for table, columns in statements.items():
            found = connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if found is None:
                continue
            present = {row[1] for row in connection.exec_driver_sql(f"PRAGMA table_info({table})")}
            for column, statement in columns:
                if column not in present:
                    connection.exec_driver_sql(statement)


def ensure_provider_columns(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as connection:
        found = connection.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='service_providers'"
        ).fetchone()
        if found is None:
            return
        present = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(service_providers)")}
        for column, statement in _COLUMNS.items():
            if column not in present:
                connection.exec_driver_sql(statement)
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_service_osm ON service_providers (osm_type, osm_id)"
        )

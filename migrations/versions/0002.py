"""Keep visibility in personal data so upstream changes cannot unarchive a family."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    c = op.get_bind()
    c.exec_driver_sql("ALTER TABLE personal ADD COLUMN archived INTEGER NOT NULL DEFAULT 0")
    c.exec_driver_sql("ALTER TABLE collections ADD COLUMN position INTEGER NOT NULL DEFAULT 0")
    c.exec_driver_sql("UPDATE collections SET position=0")

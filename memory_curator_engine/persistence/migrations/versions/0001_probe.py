"""Synthetic probe only. No business data or media blobs."""

from alembic import op

revision = "0001_probe"
down_revision = None


def upgrade():
    op.execute("""
    CREATE TABLE mc_probe.operations (
        operation_id uuid PRIMARY KEY,
        input_digest text NOT NULL CHECK(input_digest ~ '^[0-9a-f]{64}$'),
        result_digest text NOT NULL CHECK(result_digest ~ '^[0-9a-f]{64}$'),
        source_id uuid NOT NULL,
        source_size bigint NOT NULL CHECK(source_size >= 0),
        source_digest text NOT NULL CHECK(source_digest ~ '^[0-9a-f]{64}$'),
        render_id uuid NOT NULL CHECK(render_id <> source_id),
        render_size bigint NOT NULL CHECK(render_size >= 0),
        render_digest text NOT NULL CHECK(render_digest ~ '^[0-9a-f]{64}$'),
        caption varchar(160) NOT NULL,
        embedding public.vector(3) NOT NULL,
        document tsvector GENERATED ALWAYS AS
            (to_tsvector('pg_catalog.simple'::regconfig, caption::text)) STORED
    )
    """)
    op.execute("GRANT USAGE ON SCHEMA mc_probe TO mc_app_runtime")
    op.execute("GRANT SELECT, INSERT ON mc_probe.operations TO mc_app_runtime")


def downgrade():
    raise RuntimeError("automatic_downgrade_disabled")

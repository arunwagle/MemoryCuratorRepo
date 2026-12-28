"""Online only. The coordinator owns the transaction and migration lock."""

from alembic import context

context.configure(
    connection=context.config.attributes["connection"],
    version_table_schema="mc_probe",
    transactional_ddl=True,
)
with context.begin_transaction():
    context.run_migrations()

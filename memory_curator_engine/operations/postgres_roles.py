"""Fixed provisioning inventory. Never execute SQL supplied by a project or agent."""

from .postgres_identity import Hold

ADMIN = "mc_bootstrap"
STORES = {
    "memorycurator": "mc_app",
    "temporal": "mc_temporal",
    "temporal_visibility": "mc_visibility",
}
EXTENSIONS = {
    "memorycurator": ("vector", "0.6.2"),
    "temporal_visibility": ("btree_gin", "1.3"),
}
LOGINS = (
    ADMIN,
    *(
        prefix + suffix
        for prefix in STORES.values()
        for suffix in ("_migrator", "_runtime")
    ),
)


def role_inventory(db):
    return {
        r[0]: r[1:]
        for r in db.execute("""
        SELECT rolname,rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,
               rolreplication,rolbypassrls,rolinherit FROM pg_roles
        WHERE rolname !~ '^pg_' AND rolname <> 'mc_bootstrap'
        """)
    }


def roles(db, secret, setup):
    inventory = role_inventory(db)
    expected = {}
    for prefix in STORES.values():
        for suffix in ("_owner", "_migrator", "_runtime"):
            login = suffix != "_owner"
            name = prefix + suffix
            expected[name] = (login, False, False, False, False, False, False)
            if setup and name not in inventory:
                if login:
                    verifier = db.pgconn.encrypt_password(
                        secret(name), name.encode(), b"scram-sha-256"
                    ).decode()
                    from psycopg import sql

                    db.execute(
                        sql.SQL(
                            "CREATE ROLE {} LOGIN NOINHERIT CONNECTION LIMIT {} PASSWORD {}"
                        ).format(
                            sql.Identifier(name),
                            2 if suffix == "_migrator" else 8,
                            verifier,
                        )
                    )
                else:
                    db.execute(f"CREATE ROLE {name} NOLOGIN NOINHERIT")
        if setup:
            db.execute(
                f"GRANT {prefix}_owner TO {prefix}_migrator WITH INHERIT FALSE, SET TRUE"
            )
    if role_inventory(db) != expected:
        raise Hold("role_mismatch")
    grants = set(
        db.execute("""SELECT member::regrole::text,roleid::regrole::text,admin_option,inherit_option,set_option
        FROM pg_auth_members WHERE member IN (SELECT oid FROM pg_roles WHERE rolname LIKE 'mc_%')""")
    )
    if grants != {
        (p + "_migrator", p + "_owner", False, False, True) for p in STORES.values()
    }:
        raise Hold("membership_mismatch")


def provision(connect, secret, setup):
    with connect("postgres", ADMIN) as db:
        roles(db, secret, setup)
        existing = dict(
            db.execute(
                "SELECT datname,datdba::regrole::text FROM pg_database WHERE NOT datistemplate"
            )
        )
        if set(existing) - {"postgres", *STORES}:
            raise Hold("unexpected_database")
        if setup:
            db.execute("REVOKE ALL ON DATABASE postgres FROM PUBLIC")
        for name, prefix in STORES.items():
            owner = prefix + "_owner"
            if name not in existing and setup:
                db.execute(f"CREATE DATABASE {name} OWNER {owner} TEMPLATE template0")
            elif existing.get(name) != owner:
                raise Hold("database_owner_mismatch")
            if setup:
                db.execute(f"REVOKE ALL ON DATABASE {name} FROM PUBLIC")
                db.execute(
                    f"GRANT CONNECT ON DATABASE {name} TO {prefix}_runtime,{prefix}_migrator"
                )
        for name, prefix in STORES.items():
            for login in LOGINS[1:]:
                access = db.execute(
                    "SELECT has_database_privilege(%s,%s,'CONNECT')", (login, name)
                ).fetchone()[0]
                if access != login.startswith(prefix + "_"):
                    raise Hold("database_grant_mismatch")
    for name, prefix in STORES.items():
        owner, runtime = prefix + "_owner", prefix + "_runtime"
        with connect(name, ADMIN) as db:
            if setup:
                db.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
                db.execute(f"GRANT USAGE ON SCHEMA public TO {runtime}")
                db.execute(
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA public GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO {runtime}"
                )
                db.execute(
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA public GRANT USAGE,SELECT ON SEQUENCES TO {runtime}"
                )
                db.execute(
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE {owner} REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC"
                )
            if name in EXTENSIONS:
                ext, version = EXTENSIONS[name]
                if setup:
                    db.execute(
                        f"CREATE EXTENSION IF NOT EXISTS {ext} WITH SCHEMA public VERSION '{version}'"
                    )
                if db.execute(
                    "SELECT extversion,extnamespace::regnamespace::text FROM pg_extension WHERE extname=%s",
                    (ext,),
                ).fetchone() != (version, "public"):
                    raise Hold("extension_mismatch")
        with connect(name, prefix + "_migrator") as db:
            db.execute(f"SET ROLE {owner}")
        with connect(name, runtime) as db:
            if (
                db.execute("""SELECT current_user,has_schema_privilege('public','CREATE'),
               has_database_privilege(current_database(),'CREATE,TEMPORARY')""").fetchone()
                != (runtime, False, False)
            ):
                raise Hold("runtime_privilege_mismatch")

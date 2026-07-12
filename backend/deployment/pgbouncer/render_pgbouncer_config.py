"""Render pgbouncer.ini + userlist.txt from DATABASE_URL at container boot.

Invoked by the entrypoint only when PGBOUNCER_ENABLED=true. The app then
connects to 127.0.0.1:6432; PgBouncer connects to the real Postgres.
"""

import os
import sys
from pathlib import Path
from urllib.parse import unquote
from urllib.parse import urlparse

TEMPLATE = Path(__file__).with_name("pgbouncer.ini.template")
OUT_INI = Path("/tmp/pgbouncer.ini")
OUT_AUTH = Path("/tmp/pgbouncer_userlist.txt")


def main() -> int:
    # Set umask so new files are created with no group/other permissions
    # (mode 0o600 for files, 0o700 for dirs) before any write happens.
    # The explicit OUT_AUTH.chmod(0o600) below is kept as belt-and-suspenders,
    # but without this the secret file would briefly exist at the process umask
    # (often 0o022, world-readable) between write_text() and chmod().
    os.umask(0o077)

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("render_pgbouncer_config: DATABASE_URL unset", file=sys.stderr)
        return 1

    parsed = urlparse(database_url)
    user = unquote(parsed.username or "")
    password = unquote(parsed.password or "")
    host = parsed.hostname or ""
    port = str(parsed.port or 5432)
    db = (parsed.path or "/").lstrip("/")

    missing = [
        name for name, val in (("host", host), ("user", user), ("db", db)) if not val
    ]
    if missing:
        print(
            f"render_pgbouncer_config: malformed DATABASE_URL — missing fields: {', '.join(missing)}",
            file=sys.stderr,
        )
        return 1

    default_pool_size = os.environ.get("PGBOUNCER_DEFAULT_POOL_SIZE", "2")
    server_check_delay = os.environ.get("PGBOUNCER_SERVER_CHECK_DELAY", "10")
    query_wait_timeout = os.environ.get("PGBOUNCER_QUERY_WAIT_TIMEOUT", "10")

    ini = TEMPLATE.read_text()
    ini = (
        ini.replace("__PG_HOST__", host)
        .replace("__PG_PORT__", port)
        .replace("__PG_DB__", db)
        .replace("__AUTH_FILE__", str(OUT_AUTH))
        .replace("__ADMIN_USER__", user)
        .replace("__DEFAULT_POOL_SIZE__", default_pool_size)
        .replace("__SERVER_CHECK_DELAY__", server_check_delay)
        .replace("__QUERY_WAIT_TIMEOUT__", query_wait_timeout)
    )
    OUT_INI.write_text(ini)

    # PgBouncer userlist format is `"username" "password"`. We store the
    # plaintext password (not an md5 hash) so pgbouncer can authenticate to the
    # upstream Postgres server with whatever method it demands (md5 OR
    # scram-sha-256); an md5 hash cannot satisfy a scram challenge. A `"` inside
    # a quoted field is escaped by doubling it (`""`), so do that for both the
    # user and password before interpolation to keep the file well-formed.
    auth_user = user.replace('"', '""')
    auth_password = password.replace('"', '""')
    OUT_AUTH.write_text(f'"{auth_user}" "{auth_password}"\n')
    OUT_AUTH.chmod(0o600)

    print(f"render_pgbouncer_config: wrote {OUT_INI} (pool_size={default_pool_size})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""One-off: seed the Bedrock default provider into every existing tenant.

Run after deploying the Bedrock-only build:
    uv run python backend/scripts/seed_bedrock_all_tenants.py

Idempotent — safe to re-run. Each tenant is wrapped in an independent
try/except so a failure in one tenant does not abort the rest.
"""

import os
import sys

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(parent_dir)

from onyx.db.bedrock_seed import ensure_bedrock_default_provider  # noqa: E402
from onyx.db.engine.sql_engine import get_session_with_tenant  # noqa: E402
from onyx.db.engine.tenant_utils import get_all_tenant_ids  # noqa: E402
from onyx.utils.logger import setup_logger  # noqa: E402

logger = setup_logger()


def main() -> None:
    tenant_ids = get_all_tenant_ids()
    logger.info("Seeding Bedrock provider into %d tenant(s)", len(tenant_ids))
    ok = 0
    failed = 0
    for tenant_id in tenant_ids:
        try:
            with get_session_with_tenant(tenant_id=tenant_id) as db_session:
                ensure_bedrock_default_provider(db_session)
            logger.info("OK tenant=%s", tenant_id)
            ok += 1
        except Exception:
            logger.exception("FAILED tenant=%s", tenant_id)
            failed += 1
    logger.info("Done. ok=%d failed=%d", ok, failed)


if __name__ == "__main__":
    main()

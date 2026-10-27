"""Select direct Anthropic API access for every existing tenant.

Run with ANTHROPIC_API_KEY and SKILLLAYER_LLM_STRATEGY=anthropic set:
    uv run python backend/scripts/seed_anthropic_all_tenants.py
"""

import os
import sys

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(parent_dir)

from onyx.db.anthropic_seed import ensure_anthropic_default_provider  # noqa: E402
from onyx.db.engine.sql_engine import get_session_with_tenant  # noqa: E402
from onyx.db.engine.tenant_utils import get_all_tenant_ids  # noqa: E402
from onyx.utils.logger import setup_logger  # noqa: E402

logger = setup_logger()


def main() -> None:
    tenant_ids = get_all_tenant_ids()
    failed = 0
    for tenant_id in tenant_ids:
        try:
            with get_session_with_tenant(tenant_id=tenant_id) as db_session:
                ensure_anthropic_default_provider(db_session)
            logger.info("OK tenant=%s", tenant_id)
        except Exception:
            logger.exception("FAILED tenant=%s", tenant_id)
            failed += 1
    logger.info("Done. ok=%d failed=%d", len(tenant_ids) - failed, failed)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

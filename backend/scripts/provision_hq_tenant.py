"""One-off: provision a SkiLLLayer tenant and seed its operator/admin accounts.

Used during the multi-tenancy cutover to create the HQ tenant (and can also
provision any customer tenant). Requires ``MULTI_TENANT=true`` and access to
Postgres + Vespa + the model server.

Run as a one-off dyno against the target app, e.g.::

    heroku run -a skilllayer-onyx-api \\
        python backend/scripts/provision_hq_tenant.py founder@skilllayer.tech ops@skilllayer.tech

The first email becomes the tenant's first user (assigned ADMIN on signup);
any additional emails are mapped into the same tenant. Record the printed
tenant_id.
"""

import asyncio
import sys
import uuid

from ee.onyx.server.tenants.provisioning import provision_tenant
from ee.onyx.server.tenants.user_mapping import add_users_to_tenant
from shared_configs.configs import TENANT_ID_PREFIX


async def main(operator_emails: list[str]) -> None:
    if not operator_emails:
        raise SystemExit("usage: provision_hq_tenant.py <email> [<email> ...]")

    tenant_id = TENANT_ID_PREFIX + str(uuid.uuid4())
    first_operator, *other_operators = operator_emails

    await provision_tenant(tenant_id, first_operator)
    if other_operators:
        add_users_to_tenant(other_operators, tenant_id)

    print(f"Provisioned tenant {tenant_id} for operators: {operator_emails}")
    print("Record this tenant_id; operators sign in at WEB_DOMAIN to use it.")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))

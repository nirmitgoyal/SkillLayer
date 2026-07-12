"""SkiLLLayer: idempotent seeding of the single Amazon Bedrock LLM provider.

All LLM traffic in this build runs on Bedrock. This creates (or updates) one
Bedrock provider per tenant, registers the pinned Haiku/Sonnet inference-profile
models, and makes Haiku the default chat model. Bedrock credentials are read
by LiteLLM from the AWS_BEARER_TOKEN_BEDROCK / AWS_REGION_NAME environment
variables, so no API key is stored on the provider row.
"""

from sqlalchemy.orm import Session

from onyx.db.llm import fetch_existing_llm_provider
from onyx.db.llm import update_default_provider
from onyx.db.llm import upsert_llm_provider
from onyx.llm.constants import LlmProviderNames
from onyx.llm.model_pins import BEDROCK_CHAT_MODEL
from onyx.llm.model_pins import BEDROCK_GENERATION_MODEL
from onyx.llm.model_pins import SKILLLAYER_BEDROCK_PROVIDER_LABEL
from onyx.server.manage.llm.models import LLMProviderUpsertRequest
from onyx.server.manage.llm.models import ModelConfigurationUpsertRequest
from onyx.utils.logger import setup_logger

logger = setup_logger()


def ensure_bedrock_default_provider(db_session: Session) -> None:
    """Create/update the Bedrock provider and pin Haiku as the chat default.

    Idempotent: safe to call on every provision and re-run on existing tenants.
    If a provider with the SkiLLLayer Bedrock label already exists, its id is
    set on the request so ``upsert_llm_provider`` performs an in-place update
    rather than creating a duplicate row.
    """
    existing = fetch_existing_llm_provider(
        SKILLLAYER_BEDROCK_PROVIDER_LABEL, db_session
    )

    request = LLMProviderUpsertRequest(
        id=existing.id if existing is not None else None,
        name=SKILLLAYER_BEDROCK_PROVIDER_LABEL,
        provider=LlmProviderNames.BEDROCK,
        api_key=None,  # creds come from env (AWS_BEARER_TOKEN_BEDROCK)
        api_base=None,
        api_version=None,
        custom_config=None,
        is_public=True,
        is_auto_mode=False,
        model_configurations=[
            ModelConfigurationUpsertRequest(
                name=BEDROCK_CHAT_MODEL,
                is_visible=True,
            ),
            ModelConfigurationUpsertRequest(
                name=BEDROCK_GENERATION_MODEL,
                is_visible=True,
            ),
        ],
    )

    provider = upsert_llm_provider(request, db_session)
    update_default_provider(provider.id, BEDROCK_CHAT_MODEL, db_session)

    logger.info(
        "Seeded Bedrock provider id=%s default_model=%s",
        provider.id,
        BEDROCK_CHAT_MODEL,
    )

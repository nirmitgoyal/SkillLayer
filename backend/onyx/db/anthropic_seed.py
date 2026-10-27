"""Seed direct Anthropic API access as the tenant's default text provider."""

from sqlalchemy.orm import Session

from onyx.configs.app_configs import ANTHROPIC_API_KEY
from onyx.db.llm import fetch_existing_llm_provider
from onyx.db.llm import update_default_provider
from onyx.db.llm import upsert_llm_provider
from onyx.llm.constants import LlmProviderNames
from onyx.llm.model_pins import ANTHROPIC_MODEL
from onyx.server.manage.llm.models import LLMProviderUpsertRequest
from onyx.server.manage.llm.models import ModelConfigurationUpsertRequest

ANTHROPIC_PROVIDER_LABEL = "Anthropic"


def ensure_anthropic_default_provider(db_session: Session) -> None:
    if not ANTHROPIC_API_KEY or not ANTHROPIC_API_KEY.strip():
        raise ValueError("Direct Anthropic API access requires ANTHROPIC_API_KEY")

    existing = fetch_existing_llm_provider(ANTHROPIC_PROVIDER_LABEL, db_session)
    request = LLMProviderUpsertRequest(
        id=existing.id if existing is not None else None,
        name=ANTHROPIC_PROVIDER_LABEL,
        provider=LlmProviderNames.ANTHROPIC,
        api_key=None,
        api_base=None,
        api_version=None,
        deployment_name=None,
        custom_config=None,
        is_public=True,
        is_auto_mode=False,
        model_configurations=[
            ModelConfigurationUpsertRequest(
                name=ANTHROPIC_MODEL,
                is_visible=True,
                max_input_tokens=1_000_000,
                supports_image_input=True,
                supports_reasoning=True,
            )
        ],
    )
    provider = upsert_llm_provider(request, db_session)
    update_default_provider(provider.id, ANTHROPIC_MODEL, db_session)

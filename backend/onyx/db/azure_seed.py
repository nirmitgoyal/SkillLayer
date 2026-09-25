"""Seed the Azure OpenAI text deployment as a tenant's default LLM."""

from sqlalchemy.orm import Session

from onyx.configs.app_configs import AZURE_OPENAI_API_BASE
from onyx.configs.app_configs import AZURE_OPENAI_API_KEY
from onyx.configs.app_configs import AZURE_OPENAI_API_VERSION
from onyx.configs.app_configs import AZURE_OPENAI_DEPLOYMENT_NAME
from onyx.configs.app_configs import AZURE_OPENAI_MODEL_NAME
from onyx.db.llm import fetch_existing_llm_provider
from onyx.db.llm import update_default_provider
from onyx.db.llm import upsert_llm_provider
from onyx.llm.constants import LlmProviderNames
from onyx.server.manage.llm.models import LLMProviderUpsertRequest
from onyx.server.manage.llm.models import ModelConfigurationUpsertRequest

AZURE_PROVIDER_LABEL = "Azure OpenAI"


def ensure_azure_default_provider(db_session: Session) -> None:
    """Create or update the Azure provider and make its deployment the default."""
    model_name = AZURE_OPENAI_MODEL_NAME
    if not all(
        (
            AZURE_OPENAI_API_BASE,
            AZURE_OPENAI_API_KEY,
            AZURE_OPENAI_API_VERSION,
            AZURE_OPENAI_DEPLOYMENT_NAME,
            model_name,
        )
    ):
        raise ValueError(
            "Azure OpenAI requires AZURE_OPENAI_API_BASE, AZURE_OPENAI_API_KEY, "
            "AZURE_OPENAI_API_VERSION, AZURE_OPENAI_DEPLOYMENT_NAME, and "
            "AZURE_OPENAI_MODEL_NAME"
        )
    assert model_name is not None

    existing = fetch_existing_llm_provider(AZURE_PROVIDER_LABEL, db_session)
    request = LLMProviderUpsertRequest(
        id=existing.id if existing is not None else None,
        name=AZURE_PROVIDER_LABEL,
        provider=LlmProviderNames.AZURE,
        api_key=AZURE_OPENAI_API_KEY,
        api_base=AZURE_OPENAI_API_BASE.rstrip("/").removesuffix("/openai/v1/responses"),
        api_version=AZURE_OPENAI_API_VERSION,
        deployment_name=AZURE_OPENAI_DEPLOYMENT_NAME,
        is_public=True,
        model_configurations=[
            ModelConfigurationUpsertRequest(
                name=model_name,
                is_visible=True,
                max_input_tokens=922_000 if model_name == "gpt-6-sol" else None,
                supports_image_input=model_name == "gpt-6-sol",
                supports_reasoning=model_name == "gpt-6-sol",
            )
        ],
    )
    provider = upsert_llm_provider(request, db_session)
    update_default_provider(provider.id, model_name, db_session)

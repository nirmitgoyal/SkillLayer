"""SkiLLLayer: hardcoded Amazon Bedrock model pins.

Model selection is removed from the product; these constants are the single
source of truth for which model each LLM flow uses. IDs are cross-region
inference profiles (us. prefix), verified against the AWS account. Region
is us-east-1.

- Detection / mining and chat default: Claude Haiku 4.5
- Skill / trust-packet synthesis: Claude Sonnet 4.6
"""

# Detection / mining (trust-packet candidate discovery) and the general chat
# default both run on Claude Haiku 4.5.
BEDROCK_DETECTION_MODEL = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
BEDROCK_CHAT_MODEL = BEDROCK_DETECTION_MODEL

# Skill / trust-packet synthesis runs on Claude Sonnet 4.6.
BEDROCK_GENERATION_MODEL = "us.anthropic.claude-sonnet-4-6"

# Display name of the single seeded Bedrock provider.
SKILLLAYER_BEDROCK_PROVIDER_LABEL = "Bedrock"

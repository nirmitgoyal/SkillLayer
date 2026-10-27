"""SkiLLLayer's direct Anthropic and Amazon Bedrock model pins.

These constants select models when the Bedrock strategy is active. IDs are cross-region
inference profiles (us. prefix). Region is us-east-1.

- Detection / mining, chat, and skill / trust-packet synthesis: Claude Sonnet 5
"""

ANTHROPIC_MODEL = "claude-sonnet-5"

# All text generation flows use the same Claude Sonnet 5 inference profile.
BEDROCK_DETECTION_MODEL = "us.anthropic.claude-sonnet-5"
BEDROCK_CHAT_MODEL = BEDROCK_DETECTION_MODEL

BEDROCK_GENERATION_MODEL = BEDROCK_CHAT_MODEL

# Display name of the single seeded Bedrock provider.
SKILLLAYER_BEDROCK_PROVIDER_LABEL = "Bedrock"

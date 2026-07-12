from onyx.llm import model_pins


def test_pins_are_bedrock_inference_profiles() -> None:
    assert model_pins.BEDROCK_DETECTION_MODEL.startswith(
        "us.anthropic.claude-haiku-4-5"
    )
    # chat default == detection (both Haiku per product decision)
    assert model_pins.BEDROCK_CHAT_MODEL == model_pins.BEDROCK_DETECTION_MODEL
    assert model_pins.BEDROCK_GENERATION_MODEL.startswith(
        "us.anthropic.claude-sonnet-4-6"
    )
    assert model_pins.SKILLLAYER_BEDROCK_PROVIDER_LABEL == "Bedrock"

from onyx.llm import model_pins


def test_pins_are_bedrock_inference_profiles() -> None:
    assert model_pins.BEDROCK_DETECTION_MODEL == "us.anthropic.claude-sonnet-5"
    assert model_pins.BEDROCK_CHAT_MODEL == model_pins.BEDROCK_DETECTION_MODEL
    assert model_pins.BEDROCK_GENERATION_MODEL == model_pins.BEDROCK_CHAT_MODEL
    assert model_pins.SKILLLAYER_BEDROCK_PROVIDER_LABEL == "Bedrock"

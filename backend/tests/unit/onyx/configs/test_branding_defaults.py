from onyx.configs.constants import DISABLED_GEN_AI_MSG
from onyx.configs.constants import ONYX_DEFAULT_APPLICATION_NAME


def test_default_application_name_is_skilllayer():
    assert ONYX_DEFAULT_APPLICATION_NAME == "skiLLLayer"


def test_disabled_gen_ai_msg_has_no_onyx_brand():
    assert "Onyx" not in DISABLED_GEN_AI_MSG

import importlib


def test_aws_region_defaults_to_us_east_1(monkeypatch):
    monkeypatch.delenv("AWS_REGION_NAME", raising=False)
    import onyx.configs.app_configs as cfg

    importlib.reload(cfg)
    assert cfg.AWS_REGION_NAME == "us-east-1"


def test_bedrock_default_enabled_defaults_true(monkeypatch):
    monkeypatch.delenv("BEDROCK_DEFAULT_ENABLED", raising=False)
    import onyx.configs.app_configs as cfg

    importlib.reload(cfg)
    assert cfg.BEDROCK_DEFAULT_ENABLED is True

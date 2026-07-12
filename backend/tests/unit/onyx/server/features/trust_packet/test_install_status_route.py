from unittest.mock import MagicMock

from onyx.server.features.trust_packet import install_api


class _DummySession:
    def __enter__(self):
        return MagicMock()

    def __exit__(self, *a):
        return False


def test_status_not_connected_when_no_install(monkeypatch):
    monkeypatch.setattr(install_api, "get_github_install", lambda _db: None)
    monkeypatch.setattr(
        install_api, "get_session_with_current_tenant", lambda: _DummySession()
    )
    resp = install_api._github_connect_status()
    assert resp.connected is False
    assert resp.account_login is None
    assert resp.target_repo is None
    assert resp.publish_state is None


def test_status_connected_reports_org_repo(monkeypatch):
    install_row = MagicMock(
        account_login="acme", target_owner="acme", target_repo="skills"
    )
    monkeypatch.setattr(install_api, "get_github_install", lambda _db: install_row)
    monkeypatch.setattr(
        install_api, "get_session_with_current_tenant", lambda: _DummySession()
    )
    resp = install_api._github_connect_status()
    assert resp.connected is True
    assert resp.account_login == "acme"
    assert resp.target_repo == "acme/skills"
    assert resp.publish_state is None

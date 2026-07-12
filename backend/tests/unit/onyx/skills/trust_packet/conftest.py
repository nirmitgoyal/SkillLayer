"""Shared fixtures for trust_packet unit tests.

After plan 19-04 (T4/D-04) the authoring/reviewed-import code resolves
the expected GitHub target server-side from the active tenant's
``github_install`` row via ``get_session_with_current_tenant()`` +
``get_github_install``. Unit tests don't have a live Postgres engine,
so this conftest autouse-stubs both lookups in the modules that perform
them, returning a row whose target equals the vendor V2 target so legacy
assertions on ``AUTHORING_GITHUB_TARGET`` keep passing.
"""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Generator

import pytest

from onyx.skills.trust_packet.github_publisher import V2_AUTHORING_GITHUB_TARGET


@pytest.fixture(autouse=True)
def _stub_github_install_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    install_stub = SimpleNamespace(
        target_owner=V2_AUTHORING_GITHUB_TARGET.owner,
        target_repo=V2_AUTHORING_GITHUB_TARGET.repo,
    )

    @contextmanager
    def _fake_session() -> Generator[None, None, None]:
        yield None

    for module_path in (
        "onyx.skills.trust_packet.authoring_lifecycle",
        "onyx.skills.trust_packet.reviewed_import",
    ):
        monkeypatch.setattr(
            f"{module_path}.get_session_with_current_tenant",
            _fake_session,
            raising=False,
        )
        monkeypatch.setattr(
            f"{module_path}.get_github_install",
            lambda _session: install_stub,
            raising=False,
        )

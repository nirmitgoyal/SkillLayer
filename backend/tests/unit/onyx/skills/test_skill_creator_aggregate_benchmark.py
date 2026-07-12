"""Unit tests for the bundled skill-creator benchmark aggregator."""

from importlib.util import module_from_spec
from importlib.util import spec_from_file_location
from pathlib import Path


def _load_aggregate_benchmark_module():
    repo_root = Path(__file__).parents[5]
    module_path = (
        repo_root
        / "backend/onyx/server/features/build/sandbox/kubernetes/docker/skills/"
        "skill-creator/scripts/aggregate_benchmark.py"
    )
    spec = spec_from_file_location("skill_creator_aggregate_benchmark", module_path)
    assert spec is not None
    assert spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_delta_uses_explicit_skill_roles_independent_of_discovery_order() -> None:
    aggregate_benchmark = _load_aggregate_benchmark_module()

    summary = aggregate_benchmark.aggregate_results(
        {
            "old_skill": [
                {"pass_rate": 0.4, "time_seconds": 10.0, "tokens": 100},
            ],
            "with_skill": [
                {"pass_rate": 0.7, "time_seconds": 7.0, "tokens": 80},
            ],
        }
    )

    configs = [config for config in summary if config != "delta"]
    assert configs[:2] == ["with_skill", "old_skill"]
    assert summary["delta"] == {
        "pass_rate": "+0.30",
        "time_seconds": "-3.0",
        "tokens": "-20",
    }

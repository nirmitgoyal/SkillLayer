from pathlib import Path


def test_skills_integration_tests_are_not_globally_skipped() -> None:
    conftest_path = (
        Path(__file__).resolve().parents[3]
        / "integration"
        / "tests"
        / "skills"
        / "conftest.py"
    )
    text = conftest_path.read_text(encoding="utf-8")

    assert "pytest_collection_modifyitems" not in text
    assert "Skills tests under refactor" not in text

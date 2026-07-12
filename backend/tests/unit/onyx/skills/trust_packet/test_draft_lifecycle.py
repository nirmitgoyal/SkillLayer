from __future__ import annotations

import ast
import inspect

from onyx.skills.trust_packet import artifacts


def _artifacts_tree() -> ast.Module:
    return ast.parse(inspect.getsource(artifacts))


def _target_names(target: ast.AST) -> set[str]:
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, ast.Attribute):
        return {target.attr}
    if isinstance(target, ast.Starred):
        return _target_names(target.value)
    if isinstance(target, ast.Tuple | ast.List):
        return {name for element in target.elts for name in _target_names(element)}
    return set()


def test_draft_artifact_writer_does_not_import_skill_install_or_sandbox_paths() -> None:
    tree = _artifacts_tree()

    forbidden_import_modules = {
        "onyx.db.skill",
        "onyx.server.features.build.sandbox",
        "onyx.background.celery.tasks.user_file_processing",
    }
    imported_modules: set[str] = set()
    referenced_names: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
            referenced_names.update(
                alias.asname for alias in node.names if alias.asname
            )
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported_modules.add(node.module)
            imported_modules.update(
                f"{node.module}.{alias.name}" for alias in node.names
            )
            referenced_names.update(alias.name for alias in node.names)
            referenced_names.update(
                alias.asname for alias in node.names if alias.asname
            )
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            referenced_names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                referenced_names.update(_target_names(target))
        elif isinstance(node, ast.AnnAssign):
            referenced_names.update(_target_names(node.target))
        elif isinstance(node, ast.AugAssign):
            referenced_names.update(_target_names(node.target))
        elif isinstance(node, ast.Name):
            referenced_names.add(node.id)
        elif isinstance(node, ast.Attribute):
            referenced_names.add(node.attr)

    for imported_module in imported_modules:
        for forbidden_module in forbidden_import_modules:
            assert imported_module != forbidden_module
            assert not imported_module.startswith(f"{forbidden_module}.")
    assert {"create_skill", "push_to_sandbox"}.isdisjoint(referenced_names)


def test_elevenlabs_profile_is_documentation_only() -> None:
    profile = artifacts._render_elevenlabs_profile()

    assert "Swish owns runtime testing for V1" in profile
    assert "## Install Instructions" in profile
    assert "## Test Instructions" in profile
    assert "Swish ElevenLabs agent configuration" in profile
    assert "reports the result outside skiLLLayer V1" in profile
    assert "does not change Skill Folder semantics" in profile
    forbidden_runtime_semantics = (
        "ElevenLabs API",
        "agent_id",
        "voice_id",
        "knowledge_base_id",
        "elevenlabs_client",
    )
    for fragment in forbidden_runtime_semantics:
        assert fragment not in profile

"""Architectural module boundary tests for UrbanNexaAI (M0-17)."""

from __future__ import annotations

import ast
from pathlib import Path

from app.modules import (
    ALLOWED_MODULE_DEPENDENCIES,
    LEGACY_BOUNDARY_EXCEPTIONS,
    MODULE_OWNERS,
    classify_app_file,
)

APP_ROOT = Path(__file__).resolve().parents[1] / "app"


def test_all_modules_have_owners_and_rules():
    assert set(MODULE_OWNERS.keys()) == set(ALLOWED_MODULE_DEPENDENCIES.keys())


def test_backend_module_boundaries_respected():
    violations: list[str] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        rel = py_file.relative_to(APP_ROOT.parent).as_posix()
        src_mod = classify_app_file(rel)
        if rel in {"app/main.py", "app/modules.py", "app/api/router.py"}:
            continue

        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            targets: list[str] = []
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("app."):
                targets.append(node.module)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("app."):
                        targets.append(alias.name)

            for mod in targets:
                tgt_rel = mod.replace(".", "/") + ".py"
                tgt_mod = classify_app_file(tgt_rel)
                if tgt_mod == src_mod:
                    continue
                if tgt_mod in ALLOWED_MODULE_DEPENDENCIES[src_mod]:
                    continue
                if (rel, src_mod, tgt_mod) in LEGACY_BOUNDARY_EXCEPTIONS:
                    continue
                violations.append(f"{rel} ({src_mod}) imports {mod} ({tgt_mod})")

    assert not violations, "Unauthorized cross-module dependencies:\n" + "\n".join(violations)

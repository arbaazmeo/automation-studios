"""The two engines stay separate: Intelligence may not reach into the Video Production Engine."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "studio"

# What studio/intelligence may import from the rest of the app (shared, not production):
ALLOWED = {"config", "youtube", "contracts", "intelligence"}
# The pure maths (core) may import nothing from studio at all.
PURE: set[str] = set()


def studio_imports(path: Path) -> set[str]:
    """Top-level studio submodules a file imports, e.g. {'config', 'script_writer'}."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            parts = node.module.split(".")
            if parts[0] == "studio":
                if len(parts) > 1:
                    found.add(parts[1])
                else:  # from studio import x
                    found.update(a.name for a in node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] == "studio":
                    found.add(parts[1] if len(parts) > 1 else "*")  # a bare `import studio`
        elif isinstance(node, ast.ImportFrom) and node.level:
            raise AssertionError(f"{path}: use absolute imports")
    return found


def test_intelligence_only_imports_shared_modules():
    files = list((ROOT / "intelligence").rglob("*.py"))
    assert files
    for path in files:
        extra = studio_imports(path) - ALLOWED
        assert not extra, f"{path.relative_to(ROOT)} reaches into {sorted(extra)}"


def test_the_pure_maths_imports_nothing_from_the_app():
    for path in (ROOT / "intelligence" / "core").rglob("*.py"):
        extra = studio_imports(path) - PURE
        assert not extra, f"{path.relative_to(ROOT)} imports {sorted(extra)}"


def test_contracts_import_nothing_from_the_app():
    for path in (ROOT / "contracts").rglob("*.py"):
        extra = studio_imports(path) - {"contracts"}
        assert not extra, f"{path.relative_to(ROOT)} imports {sorted(extra)}"


def test_the_video_engine_does_not_import_intelligence():
    """Production code never needs the research engine (only the API layer wires them)."""
    production = [p for p in ROOT.glob("*.py") if p.name not in {"__init__.py", "__main__.py"}]
    for path in production:
        assert "intelligence" not in studio_imports(path), path.name


def test_intelligence_uses_only_the_public_youtube_door():
    for path in (ROOT / "intelligence").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "youtube._" not in text, f"{path.name} uses a private youtube helper"
        for banned in ("importlib", "__import__"):
            assert banned not in text, f"{path.name} imports dynamically"


def test_the_handoff_knows_the_contract_and_production_but_not_intelligence():
    imports = studio_imports(ROOT / "api" / "handoff_api.py")
    assert "intelligence" not in imports and "contracts" in imports


def test_the_production_engine_only_uses_the_contract_for_research():
    """Autopilot may read a TopicBrief (shared contract); that is the only door."""
    assert "contracts" in studio_imports(ROOT / "autopilot.py")
    assert "intelligence" not in studio_imports(ROOT / "autopilot.py")
    assert not (studio_imports(ROOT / "script_writer.py") & {"contracts", "intelligence"})

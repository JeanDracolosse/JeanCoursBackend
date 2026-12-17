import ast
from pathlib import Path

WEB_PACKAGE = Path(__file__).resolve().parents[1] / "jean_cours"
GARMIN_MODULES = ("garmin_sync", "garminconnect", "garth", "garmin_fit_sdk")
# The one gate from the web API to the sync: dashboard requests sync Garmin through it.
GARMIN_GATE = WEB_PACKAGE / "api" / "auto_sync.py"


def _imported_modules(path: Path) -> set[str]:
    modules = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def whenScanningTheWebPackage_thenOnlyTheSyncGateImportsGarminCode():
    # Given
    modules_by_file = {path: _imported_modules(path) for path in WEB_PACKAGE.rglob("*.py") if path != GARMIN_GATE}

    # When
    offenders = {str(path.relative_to(WEB_PACKAGE)): sorted(module for module in modules if module.startswith(GARMIN_MODULES))
                 for path, modules in modules_by_file.items()}

    # Then
    assert {path: modules for path, modules in offenders.items() if modules} == {}


def whenScanningTheSyncGate_thenItOnlyImportsTheSyncEntryPoint():
    # Given
    modules = _imported_modules(GARMIN_GATE)

    # When
    garmin_imports = sorted(module for module in modules if module.startswith(GARMIN_MODULES))

    # Then
    assert garmin_imports == ["garmin_sync.sync"]

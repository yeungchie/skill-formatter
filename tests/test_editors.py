import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_vim74_static_compatibility() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "tests" / "editors" / "check_vim74.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_vim_help_requires_current_minimum_version() -> None:
    source = (ROOT / "editors" / "vim" / "autoload" / "skfmt.vim").read_text(encoding="utf-8")
    help_text = (ROOT / "editors" / "vim" / "doc" / "skfmt.txt").read_text(encoding="utf-8")
    match = re.search(r"let s:min_version = '([^']+)'", source)
    assert match is not None
    assert f">= {match.group(1)}" in help_text


def test_vscode_manifest_only_contributes_formatter() -> None:
    manifest = json.loads(
        (ROOT / "editors" / "vscode" / "package.json").read_text(encoding="utf-8")
    )
    contributes = manifest["contributes"]
    assert manifest["name"] == "skfmt"
    assert manifest["publisher"] == "YEUNGCHIE"
    assert manifest["activationEvents"] == ["onStartupFinished"]
    assert "languages" not in contributes
    assert "configurationDefaults" not in contributes
    properties = contributes["configuration"]["properties"]
    assert properties["skfmt.executablePath"]["default"] == ""
    assert properties["skfmt.languages"]["default"] == ["skill"]
    assert properties["skfmt.extensions"]["default"] == [".il", ".ils", ".skill"]
    for name, property in properties.items():
        description = property.get("markdownDescription") or property.get("description") or ""
        assert any("\u4e00" <= char <= "\u9fff" for char in description), name
    assert not (ROOT / "editors" / "vscode" / "language-configuration.json").exists()


def test_vim_headless_smoke() -> None:
    vim = shutil.which("vim")
    if vim is None:
        return
    result = subprocess.run(
        [vim, "-Nu", "NONE", "-es", "-S", "tests/editors/vim_test.vim"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr

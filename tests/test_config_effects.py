import argparse
from pathlib import Path

import pytest

from skfmt import format_source
from skfmt.cli import _apply_cli_options
from skfmt.config import ConfigError, load_config


def _config(tmp_path: Path, text: str):
    path = tmp_path / "skfmt.toml"
    path.write_text(text, encoding="utf-8")
    return load_config(path)


def test_format_width(tmp_path: Path) -> None:
    source = 'list("aaaaaaaaaaaaaaaaaaaa" "bbbbbbbbbbbbbbbbbbbb")\n'
    result = format_source(source, _config(tmp_path, "[format]\nwidth = 30\n"))
    assert result.text == 'list(\n    "aaaaaaaaaaaaaaaaaaaa"\n    "bbbbbbbbbbbbbbbbbbbb"\n)\n'


def test_file_patterns_survive_option_rebuilds(tmp_path: Path) -> None:
    options = _config(tmp_path, '[format]\nfile_patterns = ["*.skill"]\n')
    assert options.file_patterns == ("*.skill",)
    assert options.normalized().file_patterns == ("*.skill",)
    args = argparse.Namespace(
        cats=None,
        strict=False,
        best_effort=False,
        line_width=None,
        base_indent=None,
    )
    assert _apply_cli_options(args, options).file_patterns == ("*.skill",)


def test_format_indent(tmp_path: Path) -> None:
    result = format_source(
        "procedure(a()\n1\n)\n",
        _config(tmp_path, "[format]\nindent = 2\n"),
    )
    assert result.text == "procedure(a()\n  1\n)\n"


def test_format_base_indent(tmp_path: Path) -> None:
    result = format_source("foo( 1 2 )\n", _config(tmp_path, "[format]\nbase_indent = 4\n"))
    assert result.text == "    foo(1 2)\n"


def test_categories_eol(tmp_path: Path) -> None:
    result = format_source(
        "foo( 1 2 )\r\nbar(3 4)",
        _config(tmp_path, "[categories]\neol = false\n"),
    )
    assert result.text == "foo(1 2)\r\nbar(3 4)"


def test_categories_blank_lines(tmp_path: Path) -> None:
    source = "procedure(a()\n1\n)\n\n\n\nprocedure(b()\n2\n)\n"
    result = format_source(
        source,
        _config(tmp_path, "[categories]\nblank-lines = false\n"),
    )
    assert result.text == "procedure(a()\n    1\n)\n\n\n\nprocedure(b()\n    2\n)\n"


def test_categories_indent(tmp_path: Path) -> None:
    result = format_source(
        "procedure(a()\n1\n)\n",
        _config(tmp_path, "[categories]\nindent = false\n"),
    )
    assert result.text == "procedure(a()\n1\n)\n"
    assert any("indent" in warning for warning in result.warnings)


def test_categories_spacing(tmp_path: Path) -> None:
    result = format_source(
        "foo( 1  2 )\n",
        _config(tmp_path, "[categories]\nspacing = false\n"),
    )
    assert result.text == "foo( 1  2 )\n"
    assert any("spacing" in warning for warning in result.warnings)


def test_categories_wrapping(tmp_path: Path) -> None:
    result = format_source(
        "foo(1\n2)\n",
        _config(tmp_path, "[categories]\nwrapping = false\n"),
    )
    assert result.text == "foo(1\n    2)\n"


def test_categories_comments(tmp_path: Path) -> None:
    result = format_source(
        "procedure(a()\n; c\n1\n)\n",
        _config(tmp_path, "[categories]\ncomments = false\n"),
    )
    assert result.text == "procedure(a()\n; c\n    1\n)\n"
    assert any("comments" in warning for warning in result.warnings)


def test_categories_accept_boolean_numeric_and_string_values(tmp_path: Path) -> None:
    options = _config(
        tmp_path,
        '[categories]\neol = 1\nspacing = "FALSE"\ncomments = "true"\n',
    )
    assert options.enabled("eol")
    assert not options.enabled("spacing")
    assert options.enabled("comments")


def test_categories_numeric_strings_match_numeric_booleans(tmp_path: Path) -> None:
    options = _config(
        tmp_path,
        '[categories]\neol = "1"\nspacing = "0"\ncomments = 1\n',
    )
    assert options.enabled("eol")
    assert not options.enabled("spacing")
    assert options.enabled("comments")


def test_categories_reject_invalid_values(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="categories.eol"):
        _config(tmp_path, "[categories]\neol = 2\n")
    with pytest.raises(ConfigError, match="categories.eol"):
        _config(tmp_path, '[categories]\neol = "other"\n')


def test_rules_case(tmp_path: Path) -> None:
    source = 'case(x\n("a" 1)\n("bb" 2)\n)\n'
    result = format_source(source, _config(tmp_path, '[rules]\ncase = "block"\n'))
    assert result.text == 'case(x\n    ("a" 1)\n    ("bb" 2)\n)\n'


def test_rules_in_scheme(tmp_path: Path) -> None:
    source = "inScheme(\ndefmethod(x (self(A))  ; -> t\n1\n)\n)\n"
    result = format_source(source, _config(tmp_path, '[rules]\ninScheme = "indent"\n'))
    assert result.text == ("inScheme(\n    defmethod(x (self(A))  ; -> t\n        1\n    )\n)\n")

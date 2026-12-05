"""TOML configuration loading, inspection and updates."""

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .identity import CONFIG_NAME, TOOL_NAME
from .options import (
    CATEGORIES,
    CATEGORY_SPECS,
    DEFAULT_FILE_PATTERNS,
    DEFAULT_HANGING,
    Options,
    validate_category_value,
)


class ConfigError(Exception):
    pass


ValueKind = Literal["int", "bool", "str", "list-str", "category"]


@dataclass(frozen=True, slots=True)
class KeySpec:
    section: str
    name: str
    kind: ValueKind
    default: Any
    minimum: int | None = None
    choices: tuple[str, ...] | None = None


def _build_keys() -> dict[str, KeySpec]:
    keys = {
        "format.width": KeySpec("format", "width", "int", 120, minimum=20),
        "format.indent": KeySpec("format", "indent", "int", 4, minimum=1),
        "format.base_indent": KeySpec("format", "base_indent", "int", None, minimum=0),
        "format.file_patterns": KeySpec(
            "format",
            "file_patterns",
            "list-str",
            DEFAULT_FILE_PATTERNS,
        ),
        "safety.unknown": KeySpec(
            "safety",
            "unknown",
            "str",
            "opaque",
            choices=("opaque", "error", "conservative"),
        ),
        "rules.inScheme": KeySpec("rules", "inScheme", "str", "flat", choices=("flat", "indent")),
        "rules.case": KeySpec("rules", "case", "str", "align", choices=("align", "block")),
        "rules.hanging": KeySpec(
            "rules",
            "hanging",
            "list-str",
            DEFAULT_HANGING,
        ),
    }
    for name in CATEGORIES:
        keys[f"categories.{name}"] = KeySpec(
            "categories", name, "category", CATEGORY_SPECS[name].default
        )
    return keys


CONFIG_KEYS = _build_keys()


def config_key_spec(key: str) -> KeySpec:
    try:
        return CONFIG_KEYS[key]
    except KeyError as exc:
        raise ConfigError(f"unknown configuration key: {key}") from exc


def config_option_value(options: Options, key: str) -> Any:
    spec = config_key_spec(key)
    if spec.section == "categories":
        return options.value(spec.name)
    if key == "format.width":
        return options.width
    if key == "format.indent":
        return options.indent
    if key == "format.base_indent":
        return options.base_indent
    if key == "format.file_patterns":
        return list(options.file_patterns)
    if key == "safety.unknown":
        return options.unknown
    if key == "rules.inScheme":
        return options.in_scheme
    if key == "rules.case":
        return options.case_mode
    if key == "rules.hanging":
        return list(options.hanging)
    raise ConfigError(f"unhandled configuration key: {key}")


def format_config_value(value: Any, spec: KeySpec) -> str:
    if value is None:
        return "unset"
    if spec.kind in {"bool", "category"}:
        if isinstance(value, str):
            return json.dumps(value, ensure_ascii=False)
        return "true" if value else "false"
    if spec.kind == "int":
        return str(value)
    if spec.kind == "str":
        return json.dumps(value, ensure_ascii=False)
    items = ", ".join(json.dumps(item, ensure_ascii=False) for item in value)
    return f"[{items}]"


def parse_config_value(key: str, raw: str) -> Any | None:
    spec = config_key_spec(key)
    text = raw.strip()
    if text == "unset":
        return None
    if spec.kind == "bool":
        lowered = text.lower()
        if lowered in {"true", "1"}:
            return True
        if lowered in {"false", "0"}:
            return False
        raise ConfigError(f"{key} must be true or false")
    if spec.kind == "category":
        raw_value: object = text
        if text[:1] in {'"', "'"}:
            try:
                raw_value = tomllib.loads(f"value = {text}")["value"]
            except tomllib.TOMLDecodeError as exc:
                raise ConfigError(f"{key} must be a boolean or string") from exc
        try:
            return validate_category_value(spec.name, raw_value)
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"{key}: {exc}") from exc
    if spec.kind == "int":
        try:
            value = int(text, 10)
        except ValueError as exc:
            raise ConfigError(f"{key} must be an integer") from exc
        if spec.minimum is not None and value < spec.minimum:
            raise ConfigError(f"{key} must be >= {spec.minimum}")
        return value
    if spec.kind == "str":
        if text[:1] in {'"', "'"}:
            try:
                value = tomllib.loads(f"value = {text}")["value"]
            except tomllib.TOMLDecodeError as exc:
                raise ConfigError(f"{key} must be a string") from exc
            if not isinstance(value, str):
                raise ConfigError(f"{key} must be a string")
        else:
            value = text
        if spec.choices is not None and value not in spec.choices:
            choices = ", ".join(spec.choices)
            raise ConfigError(f"{key} must be one of: {choices}")
        return value
    if text.startswith("["):
        try:
            value = tomllib.loads(f"value = {text}")["value"]
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"{key} must be a list of strings") from exc
    else:
        value = [part.strip() for part in text.split(",") if part.strip()]
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ConfigError(f"{key} must be a list of strings")
    return value


_SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$")


def _key_re(name: str) -> re.Pattern[str]:
    return re.compile(rf"^\s*#?\s*{re.escape(name)}\s*=")


def _active_key_re(name: str) -> re.Pattern[str]:
    return re.compile(rf"^\s*{re.escape(name)}\s*=")


def _section_bounds(lines: list[str], section: str) -> tuple[int | None, int]:
    header = None
    for index, line in enumerate(lines):
        match = _SECTION_RE.match(line)
        if match and match.group(1).strip() == section:
            header = index
            break
    if header is None:
        return None, len(lines)
    for index in range(header + 1, len(lines)):
        if _SECTION_RE.match(lines[index]):
            return header, index
    return header, len(lines)


def _write_key(text: str, spec: KeySpec, value: str) -> str:
    lines = text.splitlines()
    header, end = _section_bounds(lines, spec.section)
    assignment = f"{spec.name} = {value}"
    if header is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend([f"[{spec.section}]", assignment])
        return "\n".join(lines) + "\n"
    pattern = _key_re(spec.name)
    for index in range(header + 1, end):
        if pattern.match(lines[index]):
            lines[index] = assignment
            break
    else:
        insert = end
        while insert > header + 1 and not lines[insert - 1].strip():
            insert -= 1
        lines.insert(insert, assignment)
    return "\n".join(lines) + "\n"


def _remove_key(text: str, spec: KeySpec) -> str:
    lines = text.splitlines()
    header, end = _section_bounds(lines, spec.section)
    if header is None:
        return text
    pattern = _active_key_re(spec.name)
    for index in range(header + 1, end):
        if pattern.match(lines[index]):
            del lines[index]
            break
    else:
        return text
    return "\n".join(lines) + "\n"


def set_config_text(text: str, key: str, raw: str) -> str:
    spec = config_key_spec(key)
    value = parse_config_value(key, raw)
    if value is None:
        updated = _remove_key(text, spec)
    else:
        updated = _write_key(text, spec, format_config_value(value, spec))
    try:
        data = tomllib.loads(updated)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"cannot update {key}: {exc}") from exc
    _options_from_data(data, None)
    return updated


_TEMPLATE_EN = """\
# @TOOL@ configuration
# Generated by: @TOOL@ config template
#
# @TOOL@ searches for this file as "@CONFIG@" from the working directory
# (or the --stdin-path directory) upward, or reads the path given with
# --config. Command-line options override values from this file.

[format]
# Maximum width of every output line, including indentation. Minimum 20.
width = 120

# Spaces per nesting level.
indent = 4

# Indentation of the outermost form. Uncomment to pin it; when absent, files
# start at column 0 and stdin without --lines reuses the input indentation.
# base_indent = 0

# Relative glob patterns matched recursively when a directory is passed as input.
file_patterns = @FILE_PATTERNS@

[categories]
# Enable or disable individual formatting categories.
# Each category accepts true/false/1/0; categories that define string modes
# also accept the documented mode name.
# "wrapping" requires indent, spacing and comments; disabling any of them
# turns wrapping off and keeps the original line breaks.
eol = true
# Collapse repeated blank lines. Adjacent single-line top-level statements
# that were already touching stay together. Assignment statements form a
# separate class from other top-level statements, with two blank lines
# between the two classes.
blank-lines = true
indent = true
spacing = true
# Keep delimiters tight: true writes foo(a b), {x y} and x[i];
# false writes foo( a b ), { x y } and x[ i ].
tight-brackets = true
# Add parentheses around higher-precedence subexpressions.
precedence-parens = true
# Align consecutive top-level assignments that have no blank line between them.
align-assignments = true
wrapping = true
comments = true
# Add the trailing ; END marker to whole-file formatting.
end-marker = true

[safety]
# What to do with a top-level form that uses reader syntax the parser does
# not understand:
#   "opaque"       keep that form byte-for-byte, silently (default; use -v for diagnostics)
#   "error"        stop with exit status 2 (same as --strict)
#   "conservative" use whitespace-only layout for the whole input
#                  (selections keep affected forms unchanged)
unknown = "opaque"

[rules]
# "flat" puts inScheme body at the same column as inScheme; "indent" indents
# it like a normal body.
inScheme = "flat"

# "align" aligns keys of single-value case clauses; "block" puts every case
# clause on its own indented line.
case = "align"

# Call/special forms whose first argument stays on the head line. Definition
# signatures always stay on the head line.
hanging = @HANGING@
"""

_TEMPLATE_ZH = """\
# @TOOL@ 配置
# 由 @TOOL@ config template 生成
#
# @TOOL@ 会从当前工作目录（或 --stdin-path 所在目录）向上查找名为
# "@CONFIG@" 的文件，或用 --config 指定路径。命令行选项优先于本文件中的值。

[format]
# 每一行输出的宽度上限（包含缩进），最小 20。
width = 120

# 每一层嵌套的缩进空格数。
indent = 4

# 最外层 form 的起始缩进。取消注释可固定该值；缺省时文件从第 0 列开始，
# stdin 且未使用 --lines 时沿用输入中的整体缩进。
# base_indent = 0

# 目录输入时递归匹配的文件名 glob 模式（相对路径）。
file_patterns = @FILE_PATTERNS@

[categories]
# 分别开启或关闭各格式化分类。
# 每个分类接受 true/false/1/0；定义了字符串模式的分类还接受文档列出的模式名。
# "wrapping" 需要 indent、spacing 与 comments；关闭其中任一分类会关闭 wrapping，
# 保留原有换行位置。
eol = true
# 连续空行压成一个。原本紧贴的相邻单行顶层语句保持紧邻；赋值语句与
# 非赋值语句属于不同类别，两类之间保留两个空行。
blank-lines = true
indent = true
spacing = true
# 括号内侧是否紧凑：true 写 foo(a b)、{x y} 与 x[i]；false 写 foo( a b )、{ x y } 与 x[ i ]。
tight-brackets = true
# 按优先级给高优先级子表达式补小括号。
precedence-parens = true
# 连续且无空行的顶层赋值语句对齐 = 与行尾注释。
align-assignments = true
wrapping = true
comments = true
# 整文件格式化时在末尾补 ; END 标记。
end-marker = true

[safety]
# 顶层 form 使用解析器无法识别的读取器语法时如何处理：
#   "opaque"       整个 form 按原字节保留，默认静默（-v 显示诊断）
#   "error"        以状态码 2 停止（等同于 --strict）
#   "conservative" 对整份输入使用保守的空白布局；选区中受影响片段保持原样
unknown = "opaque"

[rules]
# "flat" 让 inScheme 的体与它同列；"indent" 像普通 body 一样缩进。
inScheme = "flat"

# "align" 对齐单值 case 分支的键；"block" 让每个 case 分支独立成缩进行。
case = "align"

# 首参数保留在头行上的调用/特殊 form；定义签名固定留在头行。
hanging = @HANGING@
"""


def render_template(lang: str) -> str:
    """Return a complete, loadable configuration template."""
    text = _TEMPLATE_ZH if lang.lower().startswith("zh") else _TEMPLATE_EN
    hanging = format_config_value(DEFAULT_HANGING, CONFIG_KEYS["rules.hanging"])
    file_patterns = format_config_value(DEFAULT_FILE_PATTERNS, CONFIG_KEYS["format.file_patterns"])
    return (
        text.replace("@TOOL@", TOOL_NAME)
        .replace("@CONFIG@", CONFIG_NAME)
        .replace("@HANGING@", hanging)
        .replace("@FILE_PATTERNS@", file_patterns)
    )


def _expect_keys(table: dict[str, Any], allowed: set[str], section: str) -> None:
    unknown = set(table) - allowed
    if unknown:
        names = ", ".join(sorted(unknown))
        raise ConfigError(f"unknown key(s) in [{section}]: {names}")


def find_config(start: Path) -> Path | None:
    current = start if start.is_dir() else start.parent
    while True:
        candidate = current / CONFIG_NAME
        if candidate.is_file():
            return candidate
        if current.parent == current:
            return None
        current = current.parent


def load_config(path: Path | None = None, start: Path | None = None) -> Options:
    config_path = path
    if config_path is None and start is not None:
        config_path = find_config(start)
    if config_path is None:
        return Options()
    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"cannot read {config_path}: {exc}") from exc
    return _options_from_data(data, config_path)


def _options_from_data(data: dict[str, Any], config_path: Path | None) -> Options:
    _expect_keys(data, {"format", "categories", "safety", "rules"}, TOOL_NAME)
    fmt = data.get("format", {})
    cats = data.get("categories", {})
    safety = data.get("safety", {})
    rules = data.get("rules", {})
    _expect_keys(fmt, {"width", "indent", "base_indent", "file_patterns"}, "format")
    _expect_keys(cats, set(CATEGORIES), "categories")
    _expect_keys(safety, {"unknown"}, "safety")
    _expect_keys(rules, {"inScheme", "case", "hanging"}, "rules")

    width = fmt.get("width", 120)
    indent = fmt.get("indent", 4)
    base_indent = fmt.get("base_indent")
    file_patterns = fmt.get("file_patterns", list(DEFAULT_FILE_PATTERNS))
    if not isinstance(width, int) or width < 20:
        raise ConfigError("format.width must be an integer >= 20")
    if not isinstance(indent, int) or indent < 1:
        raise ConfigError("format.indent must be a positive integer")
    if base_indent is not None and (not isinstance(base_indent, int) or base_indent < 0):
        raise ConfigError("format.base_indent must be a non-negative integer")
    if (
        not isinstance(file_patterns, list)
        or not file_patterns
        or any(not isinstance(item, str) or not item.strip() for item in file_patterns)
    ):
        raise ConfigError("format.file_patterns must be a non-empty list of glob patterns")
    for pattern in file_patterns:
        if Path(pattern).is_absolute() or ".." in Path(pattern).parts:
            raise ConfigError("format.file_patterns entries must be relative glob patterns")
    file_patterns = [pattern.strip() for pattern in file_patterns]

    enabled = {name: CATEGORY_SPECS[name].default for name in CATEGORIES}
    for key, value in cats.items():
        try:
            normalized = validate_category_value(key, value)
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"categories.{key}: {exc}") from exc
        if normalized is False:
            enabled.pop(key, None)
        else:
            enabled[key] = normalized

    unknown = safety.get("unknown", "opaque")
    if unknown not in {"opaque", "error", "conservative"}:
        raise ConfigError('safety.unknown must be "opaque", "error" or "conservative"')
    in_scheme = rules.get("inScheme", "flat")
    case_mode = rules.get("case", "align")
    hanging = rules.get("hanging", list(DEFAULT_HANGING))
    if in_scheme not in {"flat", "indent"}:
        raise ConfigError('rules.inScheme must be "flat" or "indent"')
    if case_mode not in {"align", "block"}:
        raise ConfigError('rules.case must be "align" or "block"')
    if not isinstance(hanging, list) or any(not isinstance(x, str) for x in hanging):
        raise ConfigError("rules.hanging must be a list of strings")

    return Options(
        width=width,
        indent=indent,
        base_indent=base_indent,
        categories=enabled,
        unknown=unknown,
        in_scheme=in_scheme,
        case_mode=case_mode,
        hanging=tuple(hanging),
        file_patterns=tuple(file_patterns),
        config_path=str(config_path) if config_path is not None else None,
    )

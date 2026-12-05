"""Formatting options and category definitions."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import Literal, cast

CATEGORIES: tuple[str, ...] = (
    "eol",
    "blank-lines",
    "indent",
    "spacing",
    "tight-brackets",
    "precedence-parens",
    "align-assignments",
    "wrapping",
    "comments",
    "end-marker",
)

DEFAULT_HANGING: tuple[str, ...] = (
    "let",
    "letseq",
    "letrec",
    "prog",
    "case",
    "ycErrorCase",
    "if",
    "when",
    "unless",
    "while",
    "foreach",
    "for",
    "quote",
)

DEFAULT_FILE_PATTERNS: tuple[str, ...] = ("*.il", "*.ils")

UnknownPolicy = Literal["opaque", "error", "conservative"]
CategoryValue = bool | str

BOOL_TRUE = {"true", "1"}
BOOL_FALSE = {"false", "0"}


@dataclass(frozen=True, slots=True)
class CategorySpec:
    name: str
    default: CategoryValue = True
    values: tuple[str, ...] = ()


CATEGORY_SPECS: dict[str, CategorySpec] = {name: CategorySpec(name) for name in CATEGORIES}


def normalize_category_value(value: object) -> CategoryValue:
    """Normalize true/false/1/0 spellings and keep other strings as modes."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        if value == 0:
            return False
        if value == 1:
            return True
        raise ValueError("must be a boolean or 0/1")
    if isinstance(value, str):
        text = value.strip()
        lowered = text.lower()
        if lowered in BOOL_TRUE:
            return True
        if lowered in BOOL_FALSE:
            return False
        return text
    raise TypeError("must be a boolean, 0/1, or string")


def validate_category_value(name: str, value: object) -> CategoryValue:
    try:
        spec = CATEGORY_SPECS[name]
    except KeyError as exc:
        raise ValueError(f"unknown category: {name}") from exc
    normalized = normalize_category_value(value)
    if isinstance(normalized, str):
        if not spec.values:
            raise ValueError(f"{name} only accepts true/false/1/0")
        lowered = normalized.lower()
        if lowered not in spec.values:
            choices = ", ".join(spec.values)
            raise ValueError(f"{name} must be one of: true, false, {choices}")
        return lowered
    return normalized


@dataclass(slots=True)
class Options:
    width: int = 120
    indent: int = 4
    base_indent: int | None = None
    categories: Mapping[str, CategoryValue] | Collection[str] = field(
        default_factory=lambda: {name: True for name in CATEGORIES}
    )
    unknown: UnknownPolicy = "opaque"
    in_scheme: Literal["flat", "indent"] = "flat"
    case_mode: Literal["align", "block"] = "align"
    hanging: tuple[str, ...] = DEFAULT_HANGING
    file_patterns: tuple[str, ...] = DEFAULT_FILE_PATTERNS
    config_path: str | None = None
    warnings: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        raw = self.categories
        items = raw.items() if isinstance(raw, Mapping) else ((name, True) for name in raw)
        categories: dict[str, CategoryValue] = {}
        for name, value in items:
            normalized = validate_category_value(name, value)
            if normalized is not False:
                categories[name] = normalized
        self.categories = categories

    def enabled(self, name: str) -> bool:
        return name in self._category_map()

    def value(self, name: str) -> CategoryValue:
        return self._category_map().get(name, False)

    def category_values(self) -> Mapping[str, CategoryValue]:
        return self._category_map()

    def _category_map(self) -> Mapping[str, CategoryValue]:
        return cast(Mapping[str, CategoryValue], self.categories)

    def normalized(self) -> "Options":
        """Return a copy with dependency rules applied."""
        cats = dict(self._category_map())
        warnings = list(self.warnings)
        if "comments" in cats and "indent" not in cats:
            cats.pop("comments")
            warnings.append("comments disabled because indent is disabled")
        if "wrapping" in cats:
            missing = [name for name in ("indent", "spacing", "comments") if name not in cats]
            if missing:
                cats.pop("wrapping")
                warnings.append("wrapping disabled because " + ", ".join(missing) + " disabled")
        if "precedence-parens" in cats and "wrapping" not in cats:
            cats.pop("precedence-parens")
            warnings.append("precedence-parens disabled because wrapping disabled")
        return Options(
            width=self.width,
            indent=self.indent,
            base_indent=self.base_indent,
            categories=cats,
            unknown=self.unknown,
            in_scheme=self.in_scheme,
            case_mode=self.case_mode,
            hanging=self.hanging,
            file_patterns=self.file_patterns,
            config_path=self.config_path,
            warnings=warnings,
        )

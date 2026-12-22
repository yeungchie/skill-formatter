"""Layout engine and public formatting entry points."""

from dataclasses import dataclass, replace

from .ast import Node
from .lexer import LexError, LexResult, lex
from .options import Options
from .parser import BINARY, ParseIssue, Parser


class FormatError(Exception):
    pass


@dataclass(slots=True)
class FormatResult:
    text: str
    changed: bool
    warnings: list[str]
    opaque_spans: list[tuple[int, int]]


def _is_number(text: str) -> bool:
    if not text:
        return False
    body = text[1:] if text[0] in "+-" else text
    if not body:
        return False
    try:
        float(body)
    except ValueError:
        return False
    return True


FOREACH_MODIFIERS = frozenset({"map", "mapc", "mapcar", "mapcan", "maplist", "mapcon"})
FOREACH_LIKE_FORMS = frozenset({"foreach", "setof", "exists"})
WITH_LIKE_FORMS = frozenset({"ycWith"})
HEAD_GROUP_FORMS = FOREACH_LIKE_FORMS | WITH_LIKE_FORMS
BODY_FORCE_BREAK_FORMS = HEAD_GROUP_FORMS | {"for"}
CONTROL_FORMS = (
    frozenset({"progn", "unless", "when", "while", "for", "unwindProtect", "setq"})
    | HEAD_GROUP_FORMS
)


def _is_try_keyword(node: Node) -> bool:
    return (node.kind == "atom" and node.value in {"?except", "?finally"}) or (
        node.kind == "call" and node.value in {"?except", "?finally"}
    )


def _normalize_inline_comment(value: str) -> str:
    if not value.startswith(";"):
        return value
    body = value[1:].strip()
    return ";" if not body else f"; {body}"


class LineBuilder:
    def __init__(self, indent: int = 0) -> None:
        self.lines: list[str] = []
        self.current = " " * indent

    def write(self, text: str) -> None:
        self.current += text

    def newline(self, indent: int = 0) -> None:
        if self.current.strip():
            self.lines.append(self.current.rstrip())
        self.current = " " * indent

    def blankline(self, indent: int = 0) -> None:
        self.newline(indent)
        self.lines.append("")
        self.current = " " * indent

    def raw_line(self, text: str) -> None:
        self.lines.append(text)

    def finish(self) -> list[str]:
        if self.current.strip() or not self.lines:
            self.lines.append(self.current.rstrip())
        return self.lines


class Renderer:
    def __init__(
        self, options: Options, top_level_spacing: bool = True, top_level: bool = True
    ) -> None:
        self.options = options
        self.top_level_spacing = top_level_spacing
        self.top_level = top_level
        self.out = LineBuilder(options.base_indent or 0)
        self.reserve = 0
        self.node_info: dict[int, tuple[int, int, int]] = {}
        self.single_line_cache: dict[tuple[int, int], bool] = {}

    # -- public --------------------------------------------------------
    def render_root(self, root: Node) -> list[str]:
        self.render(root, self.options.base_indent or 0, top=self.top_level)
        return self.out.finish()

    def render_node(self, node: Node, indent: int) -> list[str]:
        self.render(node, indent)
        return self.out.finish()

    def render(self, node: Node, indent: int, top: bool = False) -> None:
        start_line = len(self.out.lines)
        if node.kind == "seq":
            self._render_block(node.children, indent, top_level=top)
        elif node.kind in {"atom", "string"}:
            self.out.write(node.value)
        elif node.kind == "comment":
            self._render_comment(node, indent)
        elif node.kind == "commented":
            self._render_commented(node, indent)
        elif node.kind == "opaque":
            self._render_opaque(node, indent)
        elif node.kind == "plist":
            self._render_plist(node, indent)
        elif node.kind == "group":
            self.out.write("(")
            self.render(node.children[0], indent)
            self.out.write(")")
        elif node.kind == "call":
            self._render_call(node, indent, top)
        elif node.kind == "index":
            self._render_index(node, indent)
        elif node.kind == "prefix":
            self.out.write(node.value)
            self.render(node.children[0], indent)
        elif node.kind in {"unary", "postfix"}:
            flat = self.flat(node)
            if flat is not None and self._fits(flat):
                self.out.write(flat)
            elif node.kind == "postfix":
                self.reserve += len(node.value)
                try:
                    self.render(node.children[0], indent)
                finally:
                    self.reserve -= len(node.value)
                self.out.write(node.value)
            else:
                self.out.write(node.value)
                if self._unary_needs_parens(node.value, node.children[0]):
                    self.out.write("(")
                    self.render(node.children[0], indent)
                    self.out.write(")")
                else:
                    self.render(node.children[0], indent)
        elif node.kind in {"binary", "assign"}:
            self._render_binary(node, indent)
        else:
            self.out.write(node.value)
        end_line = len(self.out.lines)
        if self.out.current.strip():
            end_line = len(self.out.lines)
        self.node_info[id(node)] = (start_line, end_line, indent)

    # -- primitives ----------------------------------------------------
    def _fits(self, text: str) -> bool:
        if "\n" in text:
            return False
        return len(self.out.current) + len(text) + self.reserve <= self.options.width

    def _flat_if_fits(self, node: Node) -> str | None:
        flat = self.flat(node)
        if flat is None or not self._fits(flat):
            return None
        return flat

    def _unary_needs_parens(self, op: str, node: Node) -> bool:
        if op in {"!", "~", "+", "-"}:
            if node.kind == "call":
                return False
            if node.kind == "binary" and node.value in {"->", "~>"}:
                return False
        return node.kind in {"binary", "assign", "call", "plist"}

    def _render_comment(self, node: Node, indent: int) -> None:
        if node.inline and self.out.current.strip():
            self.out.write("  " + _normalize_inline_comment(node.value))
            self.out.newline(indent)
            return
        if self.out.current.strip():
            self.out.newline(indent)
        self.out.write(node.value)
        self.out.newline(indent)

    def _render_commented(self, node: Node, indent: int) -> None:
        self.render(node.children[0], indent)
        for comment in node.children[1:]:
            if comment.kind != "comment":
                continue
            if comment.inline and self.out.current.strip():
                self.out.write("  " + _normalize_inline_comment(comment.value))
            else:
                if self.out.current.strip():
                    self.out.newline(indent)
                self.out.write(comment.value)
            self.out.newline(indent)

    def _render_opaque(self, node: Node, indent: int) -> None:
        parts = node.value.splitlines() or [""]
        self.out.write(parts[0])
        for part in parts[1:]:
            self.out.newline(0)
            self.out.write(part)

    def _render_block(self, children: list[Node], indent: int, top_level: bool = False) -> None:
        first = True
        previous_non_comment: Node | None = None
        index = 0
        while index < len(children):
            child = children[index]
            if child.kind == "comment" and child.inline:
                self.out.write("  " + _normalize_inline_comment(child.value))
                first = False
                index += 1
                continue
            if not first or self.out.current.strip():
                self.out.newline(indent)
            blanks = 0
            if not first:
                if top_level and self.top_level_spacing:
                    blanks = self._top_level_separator(
                        children, index, previous_non_comment, indent
                    )
                elif self.options.enabled("blank-lines") and self._starts_comment_group(
                    children, index
                ):
                    blanks = 2 if top_level and self.top_level_spacing else 1
                elif child.blank_before:
                    if not self.options.enabled("blank-lines"):
                        blanks = child.blank_before
                    elif (
                        top_level
                        and self.top_level_spacing
                        and child.kind == "comment"
                        and not child.inline
                        and not self._starts_comment_group(children, index)
                    ):
                        blanks = 2
                    else:
                        blanks = 1
            if blanks:
                self.out.lines.extend([""] * blanks)
            if (
                top_level
                and self.options.enabled("align-assignments")
                and self._is_assignment(child)
            ):
                rows, end = self._assignment_rows(children, index)
                if len(rows) > 1:
                    if not self._render_aligned_assignments(rows, indent):
                        self._render_assignment_rows(rows, indent)
                    previous_non_comment = rows[-1][0]
                    first = False
                    index = end
                    continue
            self.render(child, indent, top=top_level)
            if child.kind != "comment":
                previous_non_comment = child
            first = False
            index += 1
        if children and self.out.current.strip():
            self.out.newline(indent)

    def _top_level_separator(
        self, children: list[Node], index: int, previous: Node | None, indent: int
    ) -> int:
        child = children[index]
        if not self.options.enabled("blank-lines"):
            return child.blank_before
        prev = children[index - 1] if index else None
        if prev is not None and prev.kind == "comment" and not prev.inline:
            return 2 if child.blank_before else 0
        if child.kind == "comment" and not child.inline:
            return 2
        if previous is not None and (
            self._is_assignment_statement(previous) != self._is_assignment_statement(child)
        ):
            return 2
        target = child
        if previous is not None and self._is_assignment(previous) and self._is_assignment(target):
            return 2 if child.blank_before else 0
        if child.meta.get("same_line"):
            if (
                previous is not None
                and self._renders_single_line(previous, indent)
                and self._renders_single_line(child, indent)
            ):
                return 0
            return 2
        if (
            child.blank_before == 0
            and previous is not None
            and previous.kind != "comment"
            and child.kind != "comment"
            and self._renders_single_line(previous, indent)
            and self._renders_single_line(child, indent)
        ):
            return 0
        return 2

    def _renders_single_line(self, node: Node, indent: int) -> bool:
        key = (id(node), indent)
        cached = self.single_line_cache.get(key)
        if cached is not None:
            return cached
        scratch = Renderer(self.options, top_level_spacing=False, top_level=False)
        scratch.out = LineBuilder(indent)
        scratch.render(node, indent, top=True)
        lines = scratch.out.finish()
        rendered = (
            len(lines) == 1
            and "\n" not in lines[0]
            and "\r" not in lines[0]
            and len(lines[0]) <= self.options.width
        )
        self.single_line_cache[key] = rendered
        return rendered

    def _starts_comment_group(self, children: list[Node], index: int) -> bool:
        child = children[index]
        if child.kind != "comment" or child.inline or index == 0:
            return False
        prev = children[index - 1]
        return not (prev.kind == "comment" and not prev.inline)

    def _is_assignment(self, node: Node) -> bool:
        return node.kind == "assign" and node.value == "="

    def _is_assignment_statement(self, node: Node) -> bool:
        return node.kind == "assign"

    def _assignment_rows(
        self, children: list[Node], start: int
    ) -> tuple[list[tuple[Node, Node | None]], int]:
        rows: list[tuple[Node, Node | None]] = []
        index = start
        while index < len(children):
            node = children[index]
            if not self._is_assignment(node):
                break
            if rows and node.blank_before:
                break
            comment: Node | None = None
            index += 1
            if (
                index < len(children)
                and children[index].kind == "comment"
                and children[index].inline
            ):
                comment = children[index]
                index += 1
            rows.append((node, comment))
        return rows, index

    def _render_aligned_assignments(
        self, rows: list[tuple[Node, Node | None]], indent: int
    ) -> bool:
        parts: list[tuple[str, str, Node | None]] = []
        for node, comment in rows:
            left = self.flat(node.children[0])
            right = self.flat(node.children[1])
            if left is None or right is None:
                return False
            parts.append((left, right, comment))
        left_width = max(len(left) for left, _, _ in parts)
        bodies = [f"{left.ljust(left_width)} = {right}" for left, right, _ in parts]
        comment_col = max(len(body) for body in bodies) + 2
        lines: list[str] = []
        for body, (_, _, comment) in zip(bodies, parts, strict=True):
            padding = "" if comment is None else " " * (comment_col - len(body))
            line = (
                body
                + padding
                + ("" if comment is None else _normalize_inline_comment(comment.value))
            )
            if indent + len(line) > self.options.width:
                return False
            lines.append(line)
        for i, line in enumerate(lines):
            if i:
                self.out.newline(indent)
            self.out.write(line)
        return True

    def _render_assignment_rows(self, rows: list[tuple[Node, Node | None]], indent: int) -> None:
        for i, (node, comment) in enumerate(rows):
            if i:
                self.out.newline(indent)
            self.render(node, indent)
            if comment is not None:
                self.out.write("  " + _normalize_inline_comment(comment.value))

    def _is_definition(self, node: Node) -> bool:
        return node.kind == "call" and node.value in {
            "procedure",
            "defmacro",
            "defmethod",
            "defclass",
        }

    def _render_plist(self, node: Node, indent: int) -> None:
        meta = node.meta.get("context")
        if meta == "bindings":
            self._render_bindings(node, indent)
            return
        if meta == "clause":
            self._render_clause(node, indent)
            return
        flat = self.flat(node)
        if flat is not None and self._fits(flat):
            self.out.write(flat)
            return
        delim = node.value
        if delim == "[":
            self.out.write(self._flat_force(node) or "[]")
            return
        if delim == "{":
            self.out.write("{")
            if node.children:
                self.out.newline(indent + self.options.indent)
                self._render_block(node.children, indent + self.options.indent)
            self.out.newline(indent)
            self.out.write("}")
            return
        self.out.write("(")
        child_indent = indent + self.options.indent
        if node.children:
            self.out.newline(child_indent)
            self._render_block(node.children, child_indent)
        self.out.newline(indent)
        self.out.write(")")

    def _render_clause(self, node: Node, indent: int) -> None:
        flat = self.flat(node)
        items = node.children
        body = items[1:]
        simple_body = len(body) == 1 and body[0].kind != "assign"
        if body and body[0].kind == "plist" and body[0].value == "{" and len(body[0].children) > 1:
            simple_body = False
        if flat is not None and simple_body and self._fits(flat):
            self.out.write(flat)
            return
        self.out.write("(")
        if not items:
            self.out.write(")")
            return
        self.out.write(self._inner_pad())
        self.render(items[0], indent)
        if len(items) > 1:
            self.out.newline(indent + self.options.indent)
            self._render_block(items[1:], indent + self.options.indent)
        self.out.newline(indent)
        self.out.write(")")

    def _render_bindings(self, node: Node, indent: int) -> None:
        groups = self._binding_line_groups(node.children)
        child_indent = indent + self.options.indent
        if groups is not None and all(
            self._fits_at(child_indent, " ".join(group)) for group in groups
        ):
            self.out.write("(")
            for group in groups:
                self.out.newline(child_indent)
                self.out.write(" ".join(group))
            self.out.newline(indent)
            self.out.write(")")
            return

        flat = self.flat(node)
        if flat is not None and self._fits(flat):
            self.out.write(flat)
            return

        if node.children and all(
            child.kind != "comment" and not child.blank_before and self.flat(child) is not None
            for child in node.children
        ):
            self._render_binding_packed(node.children, child_indent, indent)
            return

        self.out.write("(")
        if node.children:
            self.out.newline(child_indent)
            self._render_block(node.children, child_indent)
        self.out.newline(indent)
        self.out.write(")")

    def _render_binding_packed(self, children: list[Node], child_indent: int, indent: int) -> None:
        self.out.write("(")
        self.out.newline(child_indent)
        line = ""
        for child in children:
            flat = self.flat(child)
            if flat is None:
                continue
            if not line:
                if self._fits_at(child_indent, flat):
                    line = flat
                else:
                    self.render(child, child_indent)
                    self.out.newline(child_indent)
                continue
            candidate = line + " " + flat
            if self._fits_at(child_indent, candidate):
                line = candidate
                continue
            self.out.write(line)
            self.out.newline(child_indent)
            if self._fits_at(child_indent, flat):
                line = flat
            else:
                self.render(child, child_indent)
                self.out.newline(child_indent)
                line = ""
        if line:
            self.out.write(line)
        self.out.newline(indent)
        self.out.write(")")

    def _binding_line_groups(self, children: list[Node]) -> list[list[str]] | None:
        if len(children) < 2:
            return None
        groups: list[list[str]] = []
        current: list[str] = []
        current_line: int | None = None
        for child in children:
            if child.kind == "comment" or child.blank_before:
                return None
            if self._node_end_line(child) != child.line:
                return None
            flat = self.flat(child)
            if flat is None:
                return None
            if current_line is None or child.line == current_line:
                current.append(flat)
                current_line = child.line
                continue
            groups.append(current)
            current = [flat]
            current_line = child.line
        if current:
            groups.append(current)
        return groups if len(groups) > 1 else None

    def _node_end_line(self, node: Node) -> int:
        return max((child.line for child in node.walk()), default=node.line)

    def _render_binary(self, node: Node, indent: int) -> None:
        if node.value in {"->", "~>"}:
            self._render_arrow_chain(node, indent)
            return
        flat = self.flat(node)
        if flat is not None and self._fits(flat):
            self.out.write(flat)
            return
        left, right = node.children
        if node.kind == "assign":
            self.render(left, indent)
            self.out.write(" " + node.value + " ")
            flat = self.flat(right)
            rhs = right
            if right.kind == "group" and len(right.children) == 1:
                inner = right.children[0]
                if inner.kind == "binary" and inner.value not in {"->", "~>"}:
                    rhs = inner
            if (
                rhs.kind == "binary"
                and rhs.value not in {"->", "~>"}
                and (flat is None or not self._fits(flat))
            ):
                self.out.write("(")
                child_indent = indent + self.options.indent
                self.out.newline(child_indent)
                self._render_binary_block(rhs, child_indent)
                self.out.newline(indent)
                self.out.write(")")
            else:
                self.render(right, indent)
        else:
            info = BINARY.get(node.value)
            prec = info[0] if info is not None else 0
            cont_indent = self._continuation_indent(indent)
            head, segments = self._split_binary_chain(node)
            self._render_operand(head, indent, prec, node.value, False)
            for op, operand in segments:
                self.out.newline(cont_indent)
                self.out.write(op + " ")
                self._render_operand(operand, cont_indent, prec, op, True)

    def _continuation_indent(self, indent: int) -> int:
        """Hang one level from a line that already has content, else stay at line start."""
        line = self.out.current
        if not line.strip():
            return len(line)
        return len(line) - len(line.lstrip()) + self.options.indent

    def _split_binary_chain(self, node: Node) -> tuple[Node, list[tuple[str, Node]]]:
        info = BINARY.get(node.value)
        if info is None:
            return node, []
        prec = info[0]
        segments: list[tuple[str, Node]] = []
        current = node
        while current.kind == "binary" and current.value not in {"->", "~>"}:
            current_info = BINARY.get(current.value)
            if current_info is None or current_info[0] != prec:
                break
            segments.append((current.value, current.children[1]))
            current = current.children[0]
        segments.reverse()
        return current, segments

    def _render_binary_block(self, node: Node, indent: int) -> None:
        info = BINARY.get(node.value)
        prec = info[0] if info is not None else 0
        head, segments = self._split_binary_chain(node)
        self._render_operand(head, indent, prec, node.value, False)
        for op, operand in segments:
            self.out.newline(indent)
            self.out.write(op + " ")
            self._render_operand(operand, indent, prec, op, True)

    def _render_operand(
        self,
        node: Node,
        indent: int,
        parent_prec: int,
        parent_value: str,
        is_right: bool,
    ) -> None:
        if not self._needs_precedence_parens(node, parent_prec, parent_value, is_right):
            self.render(node, indent)
            return
        flat = self.flat(node)
        if flat is not None:
            left, right = self._pad_pair(flat)
            wrapped = f"({left}{flat}{right})"
            if self._fits(wrapped):
                self.out.write(wrapped)
                return
        self.out.write("(")
        child_indent = indent + self.options.indent
        self.out.newline(child_indent)
        self._render_binary_block(node, child_indent)
        self.out.newline(indent)
        self.out.write(")")

    def _needs_precedence_parens(
        self,
        node: Node,
        parent_prec: int,
        parent_value: str,
        is_right: bool,
    ) -> bool:
        if not self.options.enabled("precedence-parens") or node.kind != "binary":
            return False
        if node.value in {"->", "~>", "."}:
            return False
        info = BINARY.get(node.value)
        if info is None:
            return False
        prec, _ = info
        if prec > parent_prec:
            return True
        parent = BINARY.get(parent_value)
        return bool(
            is_right and parent is not None and prec == parent_prec and parent[1] == "right"
        )

    def _split_arrow_chain(self, node: Node) -> tuple[Node, list[tuple[str, Node]]]:
        segments: list[tuple[str, Node]] = []
        current = node
        while current.kind == "binary" and current.value in {"->", "~>"}:
            segments.append((current.value, current.children[1]))
            current = current.children[0]
        segments.reverse()
        return current, segments

    def _arrow_lead(self, op: str, node: Node) -> str:
        if node.kind != "call":
            flat = self.flat(node)
            return op + flat if flat is not None else op
        if not node.children:
            return op + node.value + "()"
        return op + node.value + "("

    def _render_arrow_chain(self, node: Node, indent: int) -> None:
        flat = self.flat(node)
        if flat is not None and self._fits(flat):
            self.out.write(flat)
            return
        base, segments = self._split_arrow_chain(node)
        self.reserve += 1
        try:
            if base.kind == "binary" and base.value not in {"->", "~>"}:
                self.out.write("(")
                self.render(base, indent)
                self.out.write(")")
            else:
                self.render(base, indent)
        finally:
            self.reserve -= 1
        chain_indent = indent + self.options.indent
        for op, rhs in segments:
            rhs_flat = self.flat(rhs)
            full = None if rhs_flat is None else op + rhs_flat
            if full is not None and self._fits(full):
                self.out.write(full)
                continue
            lead = self._arrow_lead(op, rhs)
            if self.out.current.strip() and not self._fits(lead):
                self.out.write("\\")
                self.out.newline(chain_indent)
            line_indent = len(self.out.current) - len(self.out.current.lstrip(" "))
            self.out.write(op)
            self.render(rhs, line_indent)

    def _render_index(self, node: Node, indent: int) -> None:
        base, index = node.children
        index_flat = self.flat(index)
        pad = self._inner_pad() if index_flat else ""
        reserve = len(index_flat) + 2 + 2 * len(pad) if index_flat is not None else 1
        self.reserve += reserve
        try:
            self.render(base, indent)
        finally:
            self.reserve -= reserve
        self.out.write("[" + pad)
        if index_flat is not None and self._fits(index_flat + pad + "]"):
            self.out.write(index_flat + pad)
        else:
            self.render(index, indent)
        self.out.write("]")

    # -- calls ---------------------------------------------------------
    def _render_call(self, node: Node, indent: int, top: bool = False) -> None:
        head = node.value
        if not node.children:
            self.out.write(head + "()")
        elif head in {"procedure", "defmacro", "defmethod"}:
            self._render_definition(node, indent)
        elif head == "defclass":
            self._render_defclass(node, indent)
        elif head in {"let", "letseq", "letrec", "prog"}:
            self._render_let(node, indent)
        elif head in {"cond", "case", "ycErrorCase"}:
            self._render_cond(node, indent)
        elif head == "ycTry" and any(_is_try_keyword(c) for c in node.children):
            self._render_yc_try(node, indent)
        elif head == "if":
            self._render_if(node, indent)
        elif head in {"inScheme", "inSkill"}:
            self._render_in_scheme(node, indent, top)
        elif head == "lambda":
            self._render_lambda(node, indent)
        elif head in CONTROL_FORMS:
            self._render_control(node, indent)
        else:
            self._render_generic_call(node, indent)

    def _render_definition(self, node: Node, indent: int) -> None:
        args = node.children
        if not args:
            self.out.write(node.value + "()")
            return
        if node.value == "procedure":
            callspec = args[0]
            rest = args[1:]
            docstring: Node | None = None
            if rest and rest[0].kind == "string":
                docstring = rest[0]
                rest = rest[1:]
        else:
            callspec = args[0]
            formals = args[1] if len(args) > 1 else None
            rest = args[2:]
        inline: list[Node] = []
        while rest and rest[0].kind == "comment" and rest[0].inline:
            inline.append(rest.pop(0))
        body = rest
        if node.value == "procedure":
            self._render_procedure_definition(node.value, callspec, docstring, inline, body, indent)
        elif formals is not None:
            self._render_named_definition(node.value, callspec, formals, inline, body, indent)
        else:
            self._render_definition_legacy(node.value, [callspec], inline, body, indent)

    def _render_procedure_definition(
        self,
        head: str,
        callspec: Node,
        docstring: Node | None,
        inline: list[Node],
        body: list[Node],
        indent: int,
    ) -> None:
        pad = self._inner_pad()
        prefix = head + "(" + pad
        if callspec.kind != "call" or not callspec.value:
            sig = [callspec] + ([docstring] if docstring is not None else [])
            self._render_definition_legacy(head, sig, inline, body, indent)
            return

        callspec_flat = self.flat(callspec)
        doc_flat = self.flat(docstring) if docstring is not None else None
        formals = callspec.children

        if callspec_flat is not None and (docstring is None or doc_flat is not None):
            sig_flat = callspec_flat
            if doc_flat is not None:
                sig_flat += " " + doc_flat
            if self._definition_signature_fits(prefix + sig_flat, body, inline, pad):
                self.out.write(prefix + sig_flat)
                self._write_inline_comments(inline)
                self._finish_definition(body, inline, indent, pad)
                return

        if (
            callspec_flat is not None
            and docstring is not None
            and self._fits(prefix + callspec_flat)
        ):
            self.out.write(prefix + callspec_flat)
            self.out.newline(indent + self.options.indent)
            self.render(docstring, indent + self.options.indent)
            self._write_inline_comments(inline)
            if body:
                self._finish_definition(body, inline, indent, pad)
            else:
                self.out.newline(indent)
                self.out.write(")")
            return

        if not formals:
            self.out.write(prefix + (callspec_flat or callspec.value + "()"))
            self._finish_definition_signature(docstring, inline, body, indent, pad)
            return

        head_text = prefix + callspec.value + "("
        self._render_formals_multiline(head_text, formals, inline, indent, body, pad, docstring)

    def _render_named_definition(
        self,
        head: str,
        name: Node,
        formals: Node,
        inline: list[Node],
        body: list[Node],
        indent: int,
    ) -> None:
        pad = self._inner_pad()
        prefix = head + "(" + pad
        name_flat = self.flat(name)
        formals_flat = self.flat(formals)
        if name_flat is None:
            self._render_definition_legacy(head, [name, formals], inline, body, indent)
            return

        if formals_flat is not None:
            sig_flat = name_flat + " " + formals_flat
            if self._definition_signature_fits(prefix + sig_flat, body, inline, pad):
                self.out.write(prefix + sig_flat)
                self._write_inline_comments(inline)
                self._finish_definition(body, inline, indent, pad)
                return

        if formals.kind != "plist" or not formals.children:
            sig_flat = name_flat + " " + (formals_flat or "()")
            self.out.write(prefix + sig_flat)
            self._write_inline_comments(inline)
            self._finish_definition(body, inline, indent, pad)
            return

        head_text = prefix + name_flat + " " + formals.value
        self._render_formals_multiline(head_text, formals.children, inline, indent, body, pad)

    def _render_formals_multiline(
        self,
        head_text: str,
        formals: list[Node],
        inline: list[Node],
        indent: int,
        body: list[Node],
        pad: str,
        docstring: Node | None = None,
    ) -> None:
        self.out.write(head_text)
        params, argstring = self._split_argstring(formals)
        items = self._formal_items(params)
        item_flats = [self._flat_formal_item(item) for item in items]
        arg_flat = self.flat(argstring) if argstring is not None else None
        body_indent = indent + self.options.indent

        if not items and argstring is None:
            self.out.write(")")
            self._finish_definition_signature(docstring, inline, body, indent, pad)
            return

        if all(flat is not None for flat in item_flats) and (
            argstring is None or arg_flat is not None
        ):
            packed = " ".join(
                [flat for flat in item_flats if flat is not None]
                + ([arg_flat] if arg_flat is not None else [])
            )
            if self._fits_at(body_indent, packed):
                self.out.newline(body_indent)
                self.out.write(packed)
                self.out.newline(indent)
                self.out.write(")")
                self._finish_definition_signature(docstring, inline, body, indent, pad)
                return

            if arg_flat is not None and item_flats:
                packed_params = " ".join(flat for flat in item_flats if flat is not None)
                if self._fits_at(body_indent, packed_params):
                    self.out.newline(body_indent)
                    self.out.write(packed_params)
                    self.out.newline(body_indent)
                    self.out.write(arg_flat)
                    self.out.newline(indent)
                    self.out.write(")")
                    self._finish_definition_signature(docstring, inline, body, indent, pad)
                    return

        self.out.newline(body_indent)
        wrote = False
        for item, flat in zip(items, item_flats, strict=True):
            if (
                len(item) == 1
                and item[0].kind == "comment"
                and item[0].inline
                and wrote
                and self.out.current.strip()
            ):
                self.out.write("  " + _normalize_inline_comment(item[0].value))
                continue
            if wrote:
                self.out.newline(body_indent)
            if flat is not None and self._fits_at(body_indent, flat):
                self.out.write(flat)
            else:
                self._render_formal_nodes(item, body_indent)
            wrote = True

        if argstring is not None:
            if wrote:
                self.out.newline(body_indent)
            if arg_flat is not None and self._fits_at(body_indent, arg_flat):
                self.out.write(arg_flat)
            else:
                self.render(argstring, body_indent)

        self.out.newline(indent)
        self.out.write(")")
        self._finish_definition_signature(docstring, inline, body, indent, pad)

    def _finish_definition_signature(
        self,
        docstring: Node | None,
        inline: list[Node],
        body: list[Node],
        indent: int,
        pad: str,
    ) -> None:
        if docstring is not None:
            self.out.newline(indent + self.options.indent)
            self.render(docstring, indent + self.options.indent)
            self._write_inline_comments(inline)
            if not body:
                self.out.newline(indent)
                self.out.write(")")
                return
            self._finish_definition(body, inline, indent, pad)
            return
        self._write_inline_comments(inline)
        self._finish_definition(body, inline, indent, pad)

    def _render_formal_nodes(self, item: list[Node], indent: int) -> None:
        for index, node in enumerate(item):
            if index:
                self.out.write(" ")
            if node.kind == "comment":
                self._render_comment(node, indent)
            else:
                self.render(node, indent)

    def _split_argstring(self, formals: list[Node]) -> tuple[list[Node], Node | None]:
        for index in range(len(formals) - 1, -1, -1):
            if formals[index].kind == "comment":
                continue
            if formals[index].kind == "string":
                return formals[:index] + formals[index + 1 :], formals[index]
            break
        return formals, None

    def _formal_items(self, formals: list[Node]) -> list[list[Node]]:
        items: list[list[Node]] = []
        index = 0
        while index < len(formals):
            node = formals[index]
            if node.kind == "comment":
                items.append([node])
                index += 1
                continue
            if node.kind == "atom" and node.value.startswith("\\@"):
                if (
                    node.value == "\\@rest"
                    and index + 1 < len(formals)
                    and formals[index + 1].kind != "comment"
                ):
                    items.append([node, formals[index + 1]])
                    index += 2
                else:
                    items.append([node])
                    index += 1
                continue
            items.append([node])
            index += 1
        return items

    def _flat_formal_item(self, item: list[Node]) -> str | None:
        parts: list[str] = []
        for node in item:
            if node.kind == "comment":
                return None
            flat = self.flat(node)
            if flat is None:
                return None
            parts.append(flat)
        return " ".join(parts)

    def _fits_at(self, indent: int, text: str) -> bool:
        if "\n" in text:
            return False
        return indent + len(text) + self.reserve <= self.options.width

    def _definition_signature_fits(
        self, text: str, body: list[Node], inline: list[Node], pad: str
    ) -> bool:
        if body:
            return self._fits(text)
        if inline:
            suffix = "".join("  " + _normalize_inline_comment(comment.value) for comment in inline)
            return self._fits(text + suffix + ")")
        return self._fits(text + pad + ")")

    def _write_inline_comments(self, inline: list[Node]) -> None:
        for comment in inline:
            self.out.write("  " + _normalize_inline_comment(comment.value))

    def _finish_definition(
        self, body: list[Node], inline: list[Node], indent: int, pad: str
    ) -> None:
        if not body:
            self.out.write(")" if inline else pad + ")")
            return
        self.out.newline(indent + self.options.indent)
        self._render_block(body, indent + self.options.indent)
        self.out.newline(indent)
        self.out.write(")")

    def _render_definition_legacy(
        self,
        head: str,
        sig: list[Node],
        inline: list[Node],
        body: list[Node],
        indent: int,
    ) -> None:
        sig_flat = " ".join(self.flat(node) or "" for node in sig if node.kind != "comment")
        pad = self._inner_pad() if sig_flat else ""
        self.out.write(head + "(" + pad + sig_flat)
        self._write_inline_comments(inline)
        self._finish_definition(body, inline, indent, pad)

    def _render_defclass(self, node: Node, indent: int) -> None:
        args = node.children
        name = self.flat(args[0]) if args else ""
        supers = self.flat(args[1]) if len(args) > 1 else "()"
        slots = args[2] if len(args) > 2 else None
        pad = self._inner_pad()
        head = f"defclass({pad}{name} {supers}"
        if slots is None or not slots.children:
            self.out.write(head + " ()" + pad + ")")
            return
        self.out.write(head + " (")
        self.out.newline(indent + self.options.indent)
        first = True
        for slot in slots.children:
            if isinstance(slot, Node) and slot.kind == "comment":
                if slot.inline:
                    self.out.write("  " + _normalize_inline_comment(slot.value))
                    continue
            if not first:
                self.out.newline(indent + self.options.indent)
            self._render_slot(slot, indent + self.options.indent)
            first = False
        self.out.newline(indent)
        self.out.write("))")

    def _render_slot(self, node: Node, indent: int) -> None:
        if node.kind == "call" and node.children:
            self.out.write(node.value + "(")
            self.out.newline(indent + self.options.indent)
            args = node.children
            index = 0
            first = True
            while index < len(args):
                arg = args[index]
                if not first:
                    self.out.newline(indent + self.options.indent)
                if arg.kind == "atom" and arg.value.startswith("\\@") and index + 1 < len(args):
                    nxt = self.flat(args[index + 1])
                    if nxt is not None:
                        self.out.write(arg.value + " " + nxt)
                        index += 2
                        first = False
                        continue
                self.render(arg, indent + self.options.indent)
                index += 1
                first = False
            self.out.newline(indent)
            self.out.write(")")
        else:
            self.render(node, indent)

    def _render_let(self, node: Node, indent: int) -> None:
        flat = self.flat(node)
        if flat is not None and self._fits(flat):
            self.out.write(flat)
            return
        args = node.children
        self.out.write(node.value + "(")
        if node.value in self.options.hanging:
            self.out.write(self._inner_pad())
            self._render_bindings(args[0], indent + self.options.indent)
        else:
            self.out.newline(indent + self.options.indent)
            self._render_bindings(args[0], indent + self.options.indent)
        body = args[1:]
        if body:
            self.out.newline(indent + self.options.indent)
            self._render_block(body, indent + self.options.indent)
        self.out.newline(indent)
        self.out.write(")")

    def _render_cond(self, node: Node, indent: int) -> None:
        flat = self.flat(node)
        if flat is not None and self._fits(flat):
            self.out.write(flat)
            return
        args = node.children
        self.out.write(node.value + "(")
        clauses: list[Node]
        if node.value in {"case", "ycErrorCase"} and args:
            first = self._flat_if_fits(args[0])
            if first is None or node.value not in self.options.hanging:
                self.out.newline(indent + self.options.indent)
                self.render(args[0], indent + self.options.indent)
            else:
                self.out.write(self._inner_pad() + first)
            clauses = args[1:]
        else:
            clauses = args
        if clauses:
            self.out.newline(indent + self.options.indent)
            if node.value == "case":
                self._render_case_clauses(clauses, indent + self.options.indent)
            else:
                for index, clause in enumerate(clauses):
                    if index:
                        self.out.newline(indent + self.options.indent)
                    self.render(clause, indent + self.options.indent)
        self.out.newline(indent)
        self.out.write(")")

    def _render_case_clauses(self, clauses: list[Node], indent: int) -> None:
        if self.options.case_mode == "align":
            heads: list[str] = []
            bodies: list[str] = []
            can_align = True
            for clause in clauses:
                if clause.kind != "plist" or len(clause.children) != 2:
                    can_align = False
                    break
                h = self.flat(clause.children[0])
                b = self.flat(clause.children[1])
                if h is None or b is None:
                    can_align = False
                    break
                heads.append(h)
                bodies.append(b)
            if can_align:
                width = max((len(h) for h in heads), default=0)
                for i, (head, body) in enumerate(zip(heads, bodies, strict=True)):
                    if i:
                        self.out.newline(indent)
                    left, right = self._pad_pair(head + body)
                    self.out.write(
                        "(" + left + head + " " * (width - len(head) + 1) + body + right + ")"
                    )
                return
        for i, clause in enumerate(clauses):
            if i:
                self.out.newline(indent)
            self.render(clause, indent)

    def _render_yc_try(self, node: Node, indent: int) -> None:
        body_indent = indent + self.options.indent
        segments: list[tuple[Node | None, list[Node]]] = [(None, [])]
        for child in node.children:
            if _is_try_keyword(child):
                segments.append((child, []))
            else:
                segments[-1][1].append(child)
        self.out.write("ycTry(")
        for keyword, forms in segments:
            self.out.newline(body_indent)
            if keyword is None:
                self._render_block(forms, body_indent)
            else:
                self._render_try_segment(keyword, forms, body_indent)
        self.out.newline(indent)
        self.out.write(")")

    def _render_try_segment(self, keyword: Node, forms: list[Node], indent: int) -> None:
        head = self.flat(keyword)
        if head is not None:
            self.out.write(head)
        else:
            self.render(keyword, indent)
        statements = [form for form in forms if form.kind != "comment"]
        if len(forms) == 1 and len(statements) == 1:
            handler = statements[0]
            if (
                handler.kind == "plist"
                and handler.value == "{"
                and len([c for c in handler.children if c.kind != "comment"]) > 1
            ):
                self._render_try_brace(handler.children, indent)
            else:
                self.out.write(" ")
                self.render(handler, indent)
            return
        if statements:
            self._render_try_brace(forms, indent)
            return
        for comment in forms:
            self.out.newline(indent + self.options.indent)
            self.render(comment, indent + self.options.indent)

    def _render_try_brace(self, children: list[Node], indent: int) -> None:
        self.out.write(" {")
        self.out.newline(indent + self.options.indent)
        self._render_block(children, indent + self.options.indent)
        self.out.newline(indent)
        self.out.write("}")

    def _render_if(self, node: Node, indent: int) -> None:
        args = node.children
        markers = [
            i for i, arg in enumerate(args) if arg.kind == "atom" and arg.value in {"then", "else"}
        ]
        if not markers:
            flat = self.flat(node)
            if flat is not None and self._fits(flat):
                self.out.write(flat)
                return
            self.out.write("if(")
            if args:
                cond = self._flat_if_fits(args[0])
                if cond is not None and "if" in self.options.hanging:
                    self.out.write(self._inner_pad() + cond)
                elif "if" in self.options.hanging and self._can_hang_binary(args[0]):
                    self.out.write(self._inner_pad())
                    self.render(args[0], indent)
                else:
                    self.out.newline(indent + self.options.indent)
                    self.render(args[0], indent + self.options.indent)
            rest = args[1:]
            if rest:
                self.out.newline(indent + self.options.indent)
                self._render_block(rest, indent + self.options.indent)
            self.out.newline(indent)
            self.out.write(")")
            return
        self.out.write("if(")
        cond = self._flat_if_fits(args[0])
        if cond is not None and "if" in self.options.hanging:
            self.out.write(self._inner_pad() + cond)
        elif "if" in self.options.hanging and self._can_hang_binary(args[0]):
            self.out.write(self._inner_pad())
            self.render(args[0], indent)
        else:
            self.out.newline(indent + self.options.indent)
            self.render(args[0], indent + self.options.indent)
            self.out.newline(indent)
        index = 1
        while index < len(args):
            arg = args[index]
            if arg.kind == "atom" and arg.value in {"then", "else"}:
                self.out.newline(indent)
                self.out.write(arg.value)
                index += 1
                branch: list[Node] = []
                while index < len(args) and not (
                    args[index].kind == "atom" and args[index].value in {"then", "else"}
                ):
                    branch.append(args[index])
                    index += 1
                if branch:
                    self.out.newline(indent + self.options.indent)
                    self._render_block(branch, indent + self.options.indent)
                continue
            index += 1
        self.out.newline(indent)
        self.out.write(")")

    def _render_in_scheme(self, node: Node, indent: int, top: bool = False) -> None:
        if not top:
            flat = self.flat(node)
            if flat is not None and self._fits(flat):
                self.out.write(flat)
                return
        self.out.write(node.value + "(")
        body_indent = indent if self.options.in_scheme == "flat" else indent + self.options.indent
        if node.children:
            self.out.newline(body_indent)
            self._render_block(node.children, body_indent)
        self.out.newline(indent)
        self.out.write(")")

    def _render_lambda(self, node: Node, indent: int) -> None:
        args = node.children
        if not args:
            self.out.write("lambda()")
            return
        sig = self.flat(args[0])
        rest = args[1:]
        inline: list[Node] = []
        while rest and rest[0].kind == "comment" and rest[0].inline:
            inline.append(rest.pop(0))
        pad = self._inner_pad() if sig else ""
        self.out.write("lambda(" + pad + (sig or ""))
        for comment in inline:
            self.out.write("  " + _normalize_inline_comment(comment.value))
        if rest:
            self.out.newline(indent + self.options.indent)
            self._render_block(rest, indent + self.options.indent)
            self.out.newline(indent)
            self.out.write(")")
        else:
            self.out.write(")" if inline else pad + ")")

    def _render_control(self, node: Node, indent: int) -> None:
        flat = self.flat(node)
        if flat is not None and self._fits(flat):
            self.out.write(flat)
            return
        args = node.children
        self.out.write(node.value + "(")
        if not args:
            self.out.write(")")
            return
        if node.value in self.options.hanging:
            handled = False
            if node.value in FOREACH_LIKE_FORMS:
                handled = self._render_foreach_head(args, indent)
            elif node.value in WITH_LIKE_FORMS:
                handled = self._render_head_group(args, indent, 1, 1)
            elif node.value == "for":
                handled = self._render_head_group(args, indent, 1, 2)
            if handled:
                self.out.newline(indent)
                self.out.write(")")
                return
        first = self._flat_if_fits(args[0])
        if first is not None and node.value in self.options.hanging:
            self.out.write(self._inner_pad() + first)
        elif node.value in self.options.hanging and self._can_hang_binary(args[0]):
            self.out.write(self._inner_pad())
            self.render(args[0], indent)
        else:
            self.out.newline(indent + self.options.indent)
            self._render_block(args, indent + self.options.indent)
            self.out.newline(indent)
            self.out.write(")")
            return
        rest = args[1:]
        self._write_inline_prefix_comments(rest)
        if rest:
            self.out.newline(indent + self.options.indent)
            self._render_block(rest, indent + self.options.indent)
        self.out.newline(indent)
        self.out.write(")")

    def _write_inline_prefix_comments(self, items: list[Node]) -> None:
        while items and items[0].kind == "comment" and items[0].inline:
            self.out.write("  " + _normalize_inline_comment(items.pop(0).value))

    def _can_hang_binary(self, node: Node) -> bool:
        if node.kind != "binary" or node.value in {"->", "~>"}:
            return False
        head = node
        while True:
            if head.kind == "commented" and head.children:
                head = head.children[0]
                continue
            if head.kind == "binary" and head.value not in {"->", "~>"}:
                head = head.children[0]
                continue
            break
        flat = self.flat(head)
        return flat is not None and self._fits(self._inner_pad() + flat)

    def _render_foreach_head(self, args: list[Node], indent: int) -> bool:
        index = 0
        if args and args[0].kind == "atom" and args[0].value in FOREACH_MODIFIERS and len(args) > 2:
            index = 1
        if index >= len(args):
            return False
        var = args[index]
        count = (
            len([child for child in var.children if child.kind != "comment"])
            if var.kind == "plist"
            else 1
        )
        return self._render_head_group(args, indent, index + 1, count)

    def _render_head_group(
        self, args: list[Node], indent: int, prefix_count: int, payload_count: int
    ) -> bool:
        """Keep a form's leading semantic group on the head line when it fits."""
        payload = args[prefix_count : prefix_count + payload_count]
        if len(payload) < payload_count:
            return False
        body_indent = indent + self.options.indent
        prefix = args[:prefix_count]
        body = args[prefix_count + payload_count :]
        head_flats = [self.flat(item) for item in [*prefix, *payload]]
        if all(flat is not None for flat in head_flats):
            joined = " ".join(flat for flat in head_flats if flat is not None)
            if self._fits(joined):
                self.out.write(self._inner_pad() + joined)
                if body:
                    self.out.newline(body_indent)
                    self._render_block(body, body_indent)
                return True
        prefix_flats = [self.flat(item) for item in prefix]
        if any(flat is None for flat in prefix_flats):
            return False
        prefix_text = " ".join(flat for flat in prefix_flats if flat is not None)
        if not self._fits(prefix_text):
            return False
        self.out.write(self._inner_pad() + prefix_text)
        for item in payload:
            self.out.newline(body_indent)
            self.render(item, body_indent)
        if body:
            self.out.newline(body_indent)
            self._render_block(body, body_indent)
        return True

    def _render_generic_call(self, node: Node, indent: int) -> None:
        flat = self.flat(node)
        if flat is not None and self._fits(flat):
            self.out.write(flat)
            return
        self.out.write(node.value + "(")
        if node.children:
            args = node.children
            first = self._flat_if_fits(args[0]) if node.value in self.options.hanging else None
            if first is not None:
                self.out.write(self._inner_pad() + first)
                args = args[1:]
            if args:
                body_indent = indent + self.options.indent
                self.out.newline(body_indent)
                self._render_args(args, body_indent, pack=node.value != "list")
        self.out.newline(indent)
        self.out.write(")")

    def _render_args(self, args: list[Node], indent: int, pack: bool = True) -> None:
        flats = [self.flat(arg) for arg in args]
        if pack and all(flat is not None for flat in flats):
            packed = " ".join(flat for flat in flats if flat is not None)
            if indent + len(packed) + self.reserve <= self.options.width:
                self.out.write(packed)
                self.out.newline(indent)
                return
        pairs = self._option_pairs(args, flats)
        align = self._option_align(pairs, flats, indent)
        first = True
        index = 0
        while index < len(args):
            arg = args[index]
            flat = flats[index]
            if arg.kind == "comment":
                if arg.inline and not first:
                    self.out.write("  " + _normalize_inline_comment(arg.value))
                else:
                    if not first:
                        self.out.newline(indent)
                    self.out.write(arg.value)
                self.out.newline(indent)
                first = True
                index += 1
                continue
            if index in pairs and flat is not None:
                value = args[pairs[index]]
                value_flat = flats[pairs[index]]
                if value_flat is None:
                    if not first:
                        self.out.newline(indent)
                    self.out.write(flat + " ")
                    self.render(value, indent)
                    first = False
                    index += 2
                    continue
                pad = " " * (align - len(flat) + 1) if align else " "
                pair = flat + pad + value_flat
                if indent + len(pair) + self.reserve <= self.options.width:
                    if not first:
                        self.out.newline(indent)
                    self.out.write(pair)
                    first = False
                    index += 2
                    continue
            if not first:
                self.out.newline(indent)
            if flat is not None and indent + len(flat) + self.reserve <= self.options.width:
                self.out.write(flat)
            else:
                self.render(arg, indent)
            first = False
            index += 1
        if not first:
            self.out.newline(indent)

    def _option_pairs(self, args: list[Node], flats: list[str | None]) -> dict[int, int]:
        pairs: dict[int, int] = {}
        for index, arg in enumerate(args[:-1]):
            if (
                arg.kind == "atom"
                and arg.value.startswith("?")
                and len(arg.value) > 1
                and flats[index] is not None
                and args[index + 1].kind != "comment"
            ):
                pairs[index] = index + 1
        return pairs

    def _option_align(self, pairs: dict[int, int], flats: list[str | None], indent: int) -> int:
        if not pairs:
            return 0
        keys = [flats[key] for key in pairs]
        if any(key is None for key in keys):
            return 0
        if any(flats[value] is None for value in pairs.values()):
            return 0
        width = max(len(key) for key in keys if key is not None)
        for key, value in pairs.items():
            key_flat = flats[key]
            value_flat = flats[value]
            assert key_flat is not None and value_flat is not None
            pair = key_flat + " " * (width - len(key_flat) + 1) + value_flat
            if indent + len(pair) + self.reserve > self.options.width:
                return 0
        return width

    # -- flat rendering ------------------------------------------------
    def flat(self, node: Node) -> str | None:
        if any(child.kind == "comment" for child in node.children):
            return None
        if node.kind in {"atom", "string"}:
            return node.value if "\n" not in node.value else None
        if node.kind == "comment" or node.kind == "opaque":
            return None
        if node.kind == "seq":
            if len([c for c in node.children if c.kind != "comment"]) != 1:
                return None
            return self.flat(next(c for c in node.children if c.kind != "comment"))
        if node.kind == "plist":
            return self._flat_plist(node)
        if node.kind == "group":
            inner = self.flat(node.children[0])
            if inner is None:
                return None
            left, right = self._pad_pair(inner)
            return f"({left}{inner}{right})"
        if node.kind == "call":
            return self._flat_call(node)
        if node.kind == "index":
            base = self.flat(node.children[0])
            index = self.flat(node.children[1])
            if base is None or index is None:
                return None
            left, right = self._pad_pair(index)
            return f"{base}[{left}{index}{right}]"
        if node.kind == "prefix":
            operand = self.flat(node.children[0])
            return None if operand is None else node.value + operand
        if node.kind in {"unary", "postfix"}:
            operand = self.flat(node.children[0])
            if operand is None:
                return None
            if node.kind == "unary":
                if self._unary_needs_parens(node.value, node.children[0]):
                    left, right = self._pad_pair(operand)
                    operand = f"({left}{operand}{right})"
                return node.value + operand
            return operand + node.value
        if node.kind == "assign":
            left = self.flat(node.children[0])
            right = self.flat(node.children[1])
            if left is None or right is None:
                return None
            return f"{left} {node.value} {right}"
        if node.kind == "binary":
            info = BINARY.get(node.value)
            if info is None:
                left = self.flat(node.children[0])
                right = self.flat(node.children[1])
            else:
                prec = info[0]
                left = self._flat_operand(node.children[0], prec, node.value, False)
                right = self._flat_operand(node.children[1], prec, node.value, True)
            if left is None or right is None:
                return None
            if node.value in {"->", "~>"}:
                if node.children[0].kind == "binary" and node.children[0].value not in {
                    "->",
                    "~>",
                }:
                    pad_left, pad_right = self._pad_pair(left)
                    left = f"({pad_left}{left}{pad_right})"
                return f"{left}{node.value}{right}"
            return f"{left} {node.value} {right}"
        return None

    def _flat_operand(
        self,
        node: Node,
        parent_prec: int,
        parent_value: str,
        is_right: bool,
    ) -> str | None:
        text = self.flat(node)
        if text is None:
            return None
        if self._needs_precedence_parens(node, parent_prec, parent_value, is_right):
            left, right = self._pad_pair(text)
            return f"({left}{text}{right})"
        return text

    def _flat_force(self, node: Node) -> str | None:
        if node.kind == "plist" and node.value == "[":
            items = [self.flat(c) for c in node.children if c.kind != "comment"]
            if any(i is None for i in items):
                return None
            body = " ".join(i for i in items if i is not None)
            left, right = self._pad_pair(body)
            return f"[{left}{body}{right}]"
        return self.flat(node)

    def _flat_plist(self, node: Node) -> str | None:
        if node.value == "[":
            items = [self.flat(c) for c in node.children if c.kind != "comment"]
            if any(i is None for i in items):
                return None
            body = " ".join(i for i in items if i is not None)
            left, right = self._pad_pair(body)
            return f"[{left}{body}{right}]"
        items = [self.flat(c) for c in node.children if c.kind != "comment"]
        if any(i is None for i in items):
            return None
        body = " ".join(i for i in items if i is not None)
        left, right = self._pad_pair(body)
        if node.value == "{":
            return f"{{{left}{body}{right}}}"
        return f"({left}{body}{right})"

    def _flat_call(self, node: Node) -> str | None:
        if node.value in {"inScheme", "inSkill"}:
            body = [c for c in node.children if c.kind != "comment"]
            if len(body) != 1:
                return None
            inner = self.flat(body[0])
            if inner is None:
                return None
            left, right = self._pad_pair(inner)
            return f"{node.value}({left}{inner}{right})"
        if node.value == "ycTry" and any(_is_try_keyword(c) for c in node.children):
            return None
        if node.value in {"procedure", "defmacro", "defmethod", "defclass"}:
            empty_defclass = node.value == "defclass" and (
                len(node.children) < 3 or not node.children[2].children
            )
            if empty_defclass:
                pass
            else:
                return None
        if node.value == "if" and any(
            c.kind == "atom" and c.value in {"then", "else"} for c in node.children
        ):
            return None
        if node.value in {"let", "letseq", "letrec", "prog"}:
            return None
        if node.value in {"cond", "case", "ycErrorCase"}:
            if any(c.kind != "comment" for c in node.children):
                return None
        if node.value in {"when", "unless", "while"}:
            if len([c for c in node.children if c.kind != "comment"]) > 1:
                return None
        if node.value == "if":
            if len([c for c in node.children if c.kind != "comment"]) > 3:
                return None
        if node.value in BODY_FORCE_BREAK_FORMS:
            if len([c for c in node.children if c.kind != "comment"]) > 2:
                return None
        args = [self.flat(c) for c in node.children if c.kind != "comment"]
        if any(a is None for a in args):
            return None
        body = " ".join(a for a in args if a is not None)
        left, right = self._pad_pair(body)
        return f"{node.value}({left}{body}{right})"

    def _pad_pair(self, body: str) -> tuple[str, str]:
        if not body or self.options.enabled("tight-brackets"):
            return "", ""
        return " ", " "

    def _inner_pad(self) -> str:
        return "" if self.options.enabled("tight-brackets") else " "


def _parse(text: str) -> tuple[LexResult, Node, list[str], list[tuple[int, int]]]:
    lexed = lex(text)
    parsed = Parser(lexed.tokens, text).parse_file()
    return lexed, parsed.root, parsed.warnings, parsed.opaque_spans


def _canonical_node(node: Node, keep_groups: bool = True, flatten_braces: bool = False) -> str:
    if node.kind in {"atom", "string"}:
        return node.value
    if node.kind == "comment":
        return ""
    if node.kind == "commented":
        return _canonical_node(node.children[0], keep_groups) if node.children else ""
    if node.kind == "opaque":
        return f"<opaque:{node.value}>"
    if node.kind == "plist":
        if flatten_braces and node.value == "{":
            return " ".join(
                _canonical_node(child, keep_groups, flatten_braces)
                for child in node.children
                if child.kind != "comment"
            )
        items = " ".join(
            _canonical_node(child, keep_groups)
            for child in node.children
            if child.kind != "comment"
        )
        return f"({items})" if items else "()"
    if node.kind == "group":
        inner = _canonical_node(node.children[0], keep_groups)
        return f"(group {inner})" if keep_groups else inner
    in_handler = False
    parts: list[str] = []
    flatten = node.value == "ycTry"
    for child in node.children:
        if child.kind == "comment":
            continue
        if flatten and _is_try_keyword(child):
            in_handler = True
        parts.append(_canonical_node(child, keep_groups, flatten_braces=flatten and in_handler))
    args = " ".join(parts)
    if node.kind == "call":
        return f"({node.value} {args})" if args else f"({node.value})"
    if node.kind == "seq":
        return f"({args})"
    if node.kind == "postfix" and (
        node.value in {"++", "--"} or (node.value.startswith("<") and node.value.endswith(">"))
    ):
        return f"{_canonical_node(node.children[0], keep_groups)}{node.value}"
    if node.kind in {"binary", "assign", "unary", "postfix"}:
        return f"({node.value} {args})"
    if node.kind == "prefix":
        return f"({node.value} {args})"
    if node.kind == "index":
        return f"(index {args})"
    return f"<{node.kind}:{node.value}>"


def _canonical_without_opaque(root: Node, keep_groups: bool = True) -> str:
    parts: list[str] = []
    for child in root.children:
        if child.kind == "comment" or child.kind == "opaque":
            continue
        parts.append(_canonical_node(child, keep_groups))
    return "\n".join(parts)


def _comments(root: Node) -> list[str]:
    return [_normalize_inline_comment(c) for c in root.comments() if c]


def _apply_eol(lines: list[str], lexed: LexResult, options: Options) -> str:
    if options.enabled("eol"):
        text = "\n".join(line.rstrip() for line in lines)
        if text and not text.endswith("\n"):
            text += "\n"
        return text
    eol = lexed.eol
    text = eol.join(lines)
    if lexed.final_newline and text and not text.endswith(("\n", "\r")):
        text += eol
    return text


END_MARKER = "; END"


def _has_end_marker(text: str) -> bool:
    for line in reversed(text.splitlines()):
        if line.strip():
            return line.strip() == END_MARKER
    return False


def _ensure_end_marker(text: str, eol: str) -> str:
    if _has_end_marker(text):
        return text
    body = text.rstrip("\r\n")
    if not body.strip():
        return text
    return body + eol * 3 + END_MARKER + eol


CLOSE_KINDS = {"rparen", "rbracket", "rbrace"}
OPEN_KINDS = {"lparen", "lbracket", "lbrace"}


def _format_conservative(text: str, lexed: LexResult, options: Options) -> str:
    """Whitespace-only mode: keep original line breaks and token order."""
    lines: list[str] = []
    current = ""
    depth = 0
    previous: str | None = None
    indent_enabled = options.enabled("indent")
    spacing_enabled = options.enabled("spacing")
    comments_enabled = options.enabled("comments")
    tight_brackets = options.enabled("tight-brackets")

    def flush() -> None:
        nonlocal current
        lines.append(current.rstrip())
        current = ""

    for token in lexed.tokens:
        if token.kind == "eof":
            break
        if token.newlines:
            flush()
            blank = max(0, token.newlines - 1)
            if options.enabled("blank-lines"):
                blank = min(blank, 1)
            lines.extend([""] * blank)
            close = token.kind in CLOSE_KINDS
            target_depth = max(0, depth - (1 if close else 0))
            if indent_enabled and token.kind != "comment":
                current = " " * (target_depth * options.indent)
            elif indent_enabled and comments_enabled:
                current = " " * (target_depth * options.indent)
            else:
                original = token.gap.rsplit("\n", 1)[-1]
                current = original.replace("\t", " " * options.indent)
        else:
            gap = token.gap
            if spacing_enabled:
                if token.kind == "comment":
                    if current.strip():
                        current += "  "
                elif tight_brackets:
                    if token.kind in CLOSE_KINDS:
                        pass
                    elif previous in {"lparen", "lbracket", "lbrace"}:
                        pass
                    elif not gap:
                        pass
                    elif previous == "prefix":
                        pass
                    elif token.kind == "prefix":
                        if current.strip():
                            current += " "
                    else:
                        current += " "
                elif token.kind in CLOSE_KINDS:
                    if gap and previous not in {"lparen", "lbracket", "lbrace"}:
                        current += " "
                elif not gap:
                    pass
                elif previous in {"lparen", "lbracket", "lbrace"}:
                    current += " "
                elif previous == "prefix":
                    pass
                elif token.kind == "prefix":
                    if current.strip():
                        current += " "
                else:
                    current += " "
            else:
                current += gap.replace("\t", " " * options.indent)

        if token.kind in {"string"} and "\n" in token.text:
            parts = token.text.split("\n")
            current += parts[0]
            for part in parts[1:]:
                flush()
                current = part
        else:
            current += token.text
        if token.kind in OPEN_KINDS:
            depth += 1
        elif token.kind in CLOSE_KINDS:
            depth = max(0, depth - 1)
        previous = token.kind
    flush()
    return _apply_eol(lines, lexed, options)


def format_source(
    text: str,
    options: Options | None = None,
    *,
    top_level_spacing: bool = True,
    top_level: bool = True,
    end_marker: bool = False,
) -> FormatResult:
    opts = (options or Options()).normalized()
    try:
        lexed, root, parse_warnings, opaque = _parse(text)
    except (LexError, ParseIssue) as exc:
        if opts.unknown == "error":
            raise FormatError(str(exc)) from exc
        return FormatResult(text, False, list(opts.warnings) + [str(exc)], [])
    if opts.unknown == "error" and parse_warnings:
        raise FormatError(parse_warnings[0])
    warnings = list(opts.warnings) + parse_warnings

    def result(value: str) -> FormatResult:
        if end_marker and opts.enabled("end-marker") and not opaque:
            eol = "\n" if opts.enabled("eol") else lexed.eol
            value = _ensure_end_marker(value, eol)
        return FormatResult(value, value != text, warnings, opaque)

    if opts.unknown == "conservative" and parse_warnings:
        output = _format_conservative(text, lexed, opts)
        try:
            _, out_root, _, _ = _parse(output)
        except (LexError, ParseIssue) as exc:
            raise FormatError(f"internal verification failed: {exc}") from exc
        if _canonical_without_opaque(root, False) != _canonical_without_opaque(out_root, False):
            raise FormatError("internal verification failed: structure changed")
        return result(output)

    if not opts.enabled("wrapping"):
        output = _format_conservative(text, lexed, opts)
        try:
            _, out_root, _, _ = _parse(output)
        except (LexError, ParseIssue) as exc:
            raise FormatError(f"internal verification failed: {exc}") from exc
        if _canonical_without_opaque(root, False) != _canonical_without_opaque(out_root, False):
            raise FormatError("internal verification failed: structure changed")
        return result(output)

    renderer = Renderer(opts, top_level_spacing=top_level_spacing, top_level=top_level)
    lines = renderer.render_root(root)
    output = _apply_eol(lines, lexed, opts)

    try:
        _, out_root, _, _ = _parse(output)
    except (LexError, ParseIssue) as exc:
        raise FormatError(f"internal verification failed: {exc}") from exc
    if _canonical_without_opaque(root, False) != _canonical_without_opaque(out_root, False):
        raise FormatError("internal verification failed: structure changed")
    if _comments(root) != _comments(out_root):
        raise FormatError("internal verification failed: comments changed")

    return result(output)


def _line_offsets(text: str) -> list[int]:
    offsets = [0]
    for index, ch in enumerate(text):
        if ch == "\n":
            offsets.append(index + 1)
    return offsets


def _fragment_indent(fragment: str) -> int:
    for line in fragment.splitlines():
        if line.strip():
            return len(line) - len(line.lstrip(" "))
    return 0


def _format_fragment(fragment: str, options: Options, *, top_level: bool) -> FormatResult:
    base = options.base_indent
    if base is None:
        base = _fragment_indent(fragment)
    return format_source(
        fragment,
        replace(options, base_indent=base, warnings=[]),
        top_level_spacing=False,
        top_level=top_level,
        end_marker=False,
    )


def _merge_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _core_span(text: str, start: int, end: int) -> tuple[int, int] | None:
    """Trim boundary blank lines so repeated range formatting is stable."""
    lines = text[start:end].splitlines(keepends=True)
    lead = 0
    while lead < len(lines) and not lines[lead].strip():
        lead += 1
    trail = len(lines)
    while trail > lead and not lines[trail - 1].strip():
        trail -= 1
    if lead == trail:
        return None
    core_start = start + sum(len(line) for line in lines[:lead])
    core_end = start + sum(len(line) for line in lines[:trail])
    return core_start, core_end


def _is_top_level_span(root: Node, start: int, end: int) -> bool:
    """True when the span contains whole top-level forms and does not cut into one."""
    for child in root.children:
        if child.kind == "comment":
            continue
        if child.end <= start or child.start >= end:
            continue
        if not (start <= child.start and child.end <= end):
            return False
    return True


def _verification_problem(root: Node, output: str) -> str | None:
    try:
        _, check_root, _, _ = _parse(output)
    except (LexError, ParseIssue) as exc:
        return f"internal verification failed: {exc}"
    if _canonical_without_opaque(root, False) != _canonical_without_opaque(check_root, False):
        return "internal verification failed: structure changed"
    if _comments(root) != _comments(check_root):
        return "internal verification failed: comments changed"
    return None


def format_range(
    text: str, ranges: list[tuple[int | None, int | None]], options: Options | None = None
) -> FormatResult:
    opts = (options or Options()).normalized()
    if not opts.enabled("wrapping"):
        raise FormatError("range formatting requires wrapping")
    try:
        _, root, parse_warnings, opaque = _parse(text)
    except (LexError, ParseIssue) as exc:
        if opts.unknown == "error":
            raise FormatError(str(exc)) from exc
        return FormatResult(text, False, list(opts.warnings) + [str(exc)], [])
    if opts.unknown == "error" and parse_warnings:
        raise FormatError(parse_warnings[0])
    warnings = list(opts.warnings) + parse_warnings
    offsets = _line_offsets(text)
    total_lines = max(1, len(offsets))

    spans: list[tuple[int, int]] = []
    for start_line, end_line in ranges:
        start_line = 1 if start_line is None else start_line
        end_line = total_lines if end_line is None else end_line
        if start_line < 1 or end_line < start_line:
            raise FormatError("invalid line range")
        start = offsets[min(start_line - 1, len(offsets) - 1)]
        end = offsets[end_line] if end_line < len(offsets) else len(text)
        spans.append((start, end))

    replacements: list[tuple[int, int, str]] = []
    for start, end in _merge_spans(spans):
        core = _core_span(text, start, end)
        if core is None:
            continue
        core_start, core_end = core
        fragment = text[core_start:core_end]
        top_level = _is_top_level_span(root, core_start, core_end)
        fragment_opts = opts
        if opts.unknown == "conservative" and any(
            opaque_start < core_end and opaque_end > core_start
            for opaque_start, opaque_end in opaque
        ):
            fragment_opts = replace(opts, unknown="opaque")
            line = text.count("\n", 0, core_start) + 1
            warnings.append(
                f"line {line}: conservative unknown policy uses opaque for this selection"
            )
        try:
            result = _format_fragment(fragment, fragment_opts, top_level=top_level)
        except FormatError as exc:
            line = text.count("\n", 0, core_start) + 1
            warnings.append(f"line {line}: {exc}; selection left unchanged")
            continue
        for warning in result.warnings:
            if warning not in warnings:
                warnings.append(warning)
        if result.text == fragment:
            continue
        replacements.append((core_start, core_end, result.text))

    output = text
    for start, end, replacement in reversed(replacements):
        candidate = output[:start] + replacement + output[end:]
        problem = _verification_problem(root, candidate)
        if problem is not None:
            line = text.count("\n", 0, start) + 1
            warnings.append(f"line {line}: {problem}; selection left unchanged")
            continue
        output = candidate

    problem = _verification_problem(root, output)
    if problem is not None:
        raise FormatError(problem)
    return FormatResult(output, output != text, warnings, opaque)

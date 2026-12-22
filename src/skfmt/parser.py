"""Conservative SKILL parser.

The parser understands C-style calls, parenthesized lists, quoted forms and
the documented infix operators.  It intentionally refuses to guess: whenever a
construct is ambiguous or unsupported it raises ``Unsupported`` and the caller
keeps the whole top-level form byte-for-byte.
"""

import re
from dataclasses import dataclass, field

from .ast import Node, sequence
from .lexer import PREFIXES, Token


class ParseIssue(Exception):
    pass


class Unsupported(ParseIssue):
    pass


class OperatorHead(Unsupported):
    pass


class Context:
    CODE = "code"
    SYNTAX = "syntax"
    DATA = "data"
    TEMPLATE = "template"
    UNKNOWN = "unknown"


BITFIELD_BODY = r"[^<>\s]+(?::[^<>\s]+)?"
BITFIELD_ATOM = re.compile(rf"^[^<>]+<{BITFIELD_BODY}>$")
BITFIELD_SUFFIX = re.compile(rf"^<{BITFIELD_BODY}>$")


def _bitfield_atom(text: str) -> re.Match[str] | None:
    return BITFIELD_ATOM.match(text)


def _bitfield_suffix(text: str) -> re.Match[str] | None:
    return BITFIELD_SUFFIX.match(text)


BINARY: dict[str, tuple[int, str]] = {
    "~>": (90, "left"),
    "->": (90, "left"),
    ".": (90, "left"),
    "**": (80, "right"),
    "*": (70, "left"),
    "/": (70, "left"),
    "%": (70, "left"),
    "+": (60, "left"),
    "-": (60, "left"),
    "<<": (55, "left"),
    ">>": (55, "left"),
    "<": (50, "left"),
    ">": (50, "left"),
    "<=": (50, "left"),
    ">=": (50, "left"),
    "==": (45, "left"),
    "!=": (45, "left"),
    "&": (40, "left"),
    "~&": (40, "left"),
    "^": (38, "left"),
    "~^": (38, "left"),
    "|": (36, "left"),
    "~|": (36, "left"),
    "&&": (30, "left"),
    "||": (25, "left"),
    ":": (20, "left"),
    "=": (10, "right"),
    "+=": (10, "right"),
    "-=": (10, "right"),
    "*=": (10, "right"),
    "/=": (10, "right"),
    "**=": (10, "right"),
    "|=": (10, "right"),
    "&=": (10, "right"),
    ":=": (10, "right"),
}
ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "**=", "|=", "&=", ":="}
ASSIGN_ATOM = re.compile(r"(?<![=!<>~])(\*\*=|:=|\+=|-=|\*=|/=|\|=|&=|=)(?![=>])")
ASSIGN_PREFIX = ("**=", ":=", "+=", "-=", "*=", "/=", "|=", "&=", "=")
UNARY = {"!", "~", "-", "++", "--"}
ATTACHED_INFIX = (
    "**",
    "<<",
    ">>",
    "<=",
    ">=",
    "==",
    "!=",
    "&&",
    "||",
    "~&",
    "~^",
    "~|",
    "+",
    "-",
    "*",
    "/",
    "%",
    "<",
    ">",
    "&",
    "^",
    "|",
)
INFIX_OPERAND_START = set("&|*/^<>=")

SPECIAL_FORMS = {
    "procedure",
    "defmacro",
    "defmethod",
    "defclass",
    "lambda",
    "inScheme",
    "let",
    "letseq",
    "letrec",
    "prog",
    "progn",
    "if",
    "when",
    "unless",
    "while",
    "foreach",
    "for",
    "setof",
    "exists",
    "ycWith",
    "cond",
    "case",
    "errset",
    "unwindProtect",
    "setq",
}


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


@dataclass(slots=True)
class ParseResult:
    root: Node
    warnings: list[str] = field(default_factory=list)
    opaque_spans: list[tuple[int, int]] = field(default_factory=list)


class Parser:
    def __init__(self, tokens: list[Token], source: str) -> None:
        self.tokens = list(tokens)
        self.source = source
        self.i = 0
        self.warnings: list[str] = []
        self.opaque_spans: list[tuple[int, int]] = []

    # -- token helpers -------------------------------------------------
    def peek(self, offset: int = 0) -> Token:
        index = self.i + offset
        return self.tokens[index]

    def at(self, kind: str) -> bool:
        return self.peek().kind == kind

    def take(self) -> Token:
        token = self.peek()
        self.i += 1
        return token

    def at_end(self) -> bool:
        return self.at("eof")

    # -- top level -----------------------------------------------------
    def parse_file(self) -> ParseResult:
        items: list[Node] = []
        same_line_next = False
        while not self.at_end():
            token = self.peek()
            if token.kind == "comment":
                items.append(self.comment_node())
                same_line_next = False
                continue
            start = self.i
            try:
                node = self.parse_expr(Context.CODE)
                if same_line_next:
                    node.meta["same_line"] = True
                same_line_next = False
                nxt = self.peek()
                if (
                    not self.at_end()
                    and nxt.kind != "comment"
                    and nxt.line == self.tokens[self.i - 1].line
                    and self._invalid_trailing(nxt)
                ):
                    items.append(node)
                    self._preserve_line(items, "unexpected trailing token")
                    continue
                if not self.at_end() and nxt.kind != "comment":
                    prev = self.tokens[self.i - 1]
                    same_line_next = nxt.line == prev.line
                items.append(node)
            except ParseIssue as exc:
                self.i = start
                end = self.scan_form_end(start)
                first = self.tokens[start]
                last = self.tokens[max(start, end - 1)]
                if last.kind == "eof":
                    last = self.tokens[max(start, end - 2)]
                if last.line == first.line:
                    self._preserve_line(items, str(exc))
                    same_line_next = False
                    continue
                node = self.opaque_node(start, end, str(exc))
                if same_line_next:
                    node.meta["same_line"] = True
                items.append(node)
                self.i = end
                same_line_next = False
                if end < len(self.tokens):
                    nxt = self.tokens[end]
                    prev = self.tokens[end - 1] if end else nxt
                    if nxt.kind not in {"eof", "comment"} and nxt.line == prev.line:
                        same_line_next = True
        return ParseResult(sequence(items), self.warnings, self.opaque_spans)

    def _invalid_trailing(self, token: Token) -> bool:
        if token.kind in {"rparen", "rbracket", "rbrace"}:
            return True
        if token.kind != "atom":
            return False
        if _bitfield_suffix(token.text) is not None or token.text.startswith(("->", "~>")):
            return True
        if token.text in BINARY and token.text not in {"++", "--"}:
            return token.text not in {"->", "~>"}
        return (
            ("<" in token.text or ">" in token.text)
            and _bitfield_atom(token.text) is None
            and _bitfield_suffix(token.text) is None
            and (token.text[0] in "<>:=&|*/+-%~.!" or token.text[-1] in "<>:=&|*/+-%~.!")
        )

    def _preserve_line(self, items: list[Node], reason: str) -> None:
        token = self.peek()
        line_end = self.source.find("\n", token.start)
        if line_end < 0:
            line_end = len(self.source)
        line_start = self.source.rfind("\n", 0, token.start) + 1
        value_start = token.start
        blank_before = token.blank_before
        while items and items[-1].end > line_start:
            previous = items.pop()
            line_start = previous.start
            value_start = min(value_start, previous.start)
            blank_before = previous.blank_before
        if value_start >= line_end:
            return
        line = self.source.count("\n", 0, value_start) + 1
        self.warnings.append(f"line {line}: {reason}; left top-level form unchanged")
        self.opaque_spans.append((value_start, line_end))
        items.append(
            Node(
                "opaque",
                value=self.source[value_start:line_end],
                start=value_start,
                end=line_end,
                line=line,
                blank_before=blank_before,
            )
        )
        while not self.at_end() and self.peek().start < line_end:
            self.take()

    def scan_form_end(self, start: int) -> int:
        start_token = self.tokens[start]
        if start_token.kind == "unsupported":
            index = start + 1
            while index < len(self.tokens) and self.tokens[index].line == start_token.line:
                if self.tokens[index].kind == "eof":
                    break
                index += 1
            return index
        depth = 0
        need_operand = 0
        index = start
        while index < len(self.tokens):
            token = self.tokens[index]
            if token.kind == "eof":
                return index
            if token.kind == "comment":
                if depth == 0 and need_operand == 0 and index > start:
                    return index
                index += 1
                continue
            if token.kind == "prefix":
                need_operand += 1
                index += 1
                continue
            if token.kind in {"lparen", "lbracket", "lbrace"}:
                depth += 1
                index += 1
                continue
            if token.kind in {"rparen", "rbracket", "rbrace"}:
                depth = max(0, depth - 1)
                index += 1
                if depth == 0 and need_operand == 0:
                    return index
                continue
            if need_operand:
                need_operand -= 1
            index += 1
            if depth == 0 and need_operand == 0:
                nxt = self.tokens[index] if index < len(self.tokens) else None
                if (
                    nxt is not None
                    and nxt.kind in {"lparen", "lbracket"}
                    and nxt.line == token.line
                ):
                    index += 1
                    depth += 1
                    continue
                return index
        return len(self.tokens) - 1

    def opaque_node(self, start: int, end: int, reason: str) -> Node:
        first = self.tokens[start]
        last = self.tokens[max(start, end - 1)]
        if last.kind == "eof":
            last = self.tokens[max(start, end - 2)]
        self.warnings.append(f"line {first.line}: {reason}; left top-level form unchanged")
        self.opaque_spans.append((first.start, last.end))
        return Node(
            "opaque",
            value=self.source[first.start : last.end],
            start=first.start,
            end=last.end,
            line=first.line,
            blank_before=first.blank_before,
        )

    # -- expressions ---------------------------------------------------
    def parse_expr(
        self,
        context: str,
        min_prec: int = 0,
        allow_convert: bool = True,
        arg_context: bool = False,
    ) -> Node:
        blank_before = self.peek().blank_before
        left = self.parse_primary(context, allow_convert, min_prec, arg_context)

        while True:
            token = self.peek()
            comments: list[Node] = []
            if token.kind == "comment":
                comment_index = self.i
                while self.peek().kind == "comment":
                    comments.append(self.comment_node())
                token = self.peek()
                if not self._continues_expression(token, min_prec, arg_context):
                    self.i = comment_index
                    break
            if token.kind == "lbracket" and token.gap == "":
                self.take()
                index = self.parse_expr(Context.CODE, 0, True, False)
                close = self.take()
                if close.kind != "rbracket":
                    raise ParseIssue("expected ']'")
                left = Node(
                    "index",
                    children=[left, index],
                    start=left.start,
                    end=close.end,
                    line=left.line,
                )
                continue
            if (
                token.kind == "atom"
                and token.newlines == 0
                and _bitfield_suffix(token.text) is not None
            ):
                self.take()
                left = Node(
                    "postfix",
                    value=token.text,
                    children=[left],
                    start=left.start,
                    end=token.end,
                    line=left.line,
                )
                continue
            if token.kind != "atom":
                break
            if token.text[:2] in {"->", "~>"} and len(token.text) > 2:
                self.take()
                rhs = self._atom_with_suffix(token.text[2:], token)
                left = self._commented(left, comments)
                left = Node(
                    "binary",
                    value=self._arrow_value(token.text[:2], rhs),
                    children=[left, rhs],
                    start=left.start,
                    end=rhs.end,
                    line=left.line,
                )
                continue
            leading_assign = None
            for op in ASSIGN_PREFIX:
                if not token.text.startswith(op) or len(token.text) == len(op):
                    continue
                if op == "=" and token.text.startswith(("==", "=>")):
                    continue
                leading_assign = (op, token.text[len(op) :])
                break
            if leading_assign is not None:
                op, rest = leading_assign
                self.take()
                left = self._commented(left, comments)
                self.tokens.insert(
                    self.i,
                    Token(
                        kind="atom",
                        text=rest,
                        start=token.start + len(op),
                        end=token.end,
                        line=token.line,
                        col=token.col + len(op),
                    ),
                )
                right = self.parse_expr(context, 10, allow_convert, arg_context)
                left = Node(
                    "assign",
                    value=op,
                    children=[left, right],
                    start=left.start,
                    end=right.end,
                    line=left.line,
                )
                continue
            leading = self._leading_infix(token)
            if leading is not None:
                if arg_context and token.gap:
                    split = self._attached_unary(token)
                    if split is not None and split[0] in {"+", "-"}:
                        break
                op, rest = leading
                info = BINARY.get(op)
                if info is not None and info[0] >= min_prec:
                    left = self._commented(left, comments)
                    self._replace_current_token([(op, 0), (rest, len(op))])
                    continue
            if token.text in {"++", "--"} and token is not self.tokens[self.i - 1]:
                self.take()
                left = self._commented(left, comments)
                left = Node(
                    "postfix",
                    value=token.text,
                    children=[left],
                    start=left.start,
                    end=token.end,
                    line=left.line,
                )
                continue
            info = BINARY.get(token.text)
            if info is None:
                break
            prec, assoc = info
            if prec < min_prec:
                break
            self.take()
            next_min = prec if assoc == "right" else prec + 1
            right = self.parse_expr(context, next_min, allow_convert, arg_context)
            left = self._commented(left, comments)
            kind = "assign" if token.text in ASSIGN_OPS else "binary"
            value = token.text
            if kind == "binary" and value in {"->", "~>"}:
                value = self._arrow_value(value, right)
            left = Node(
                kind,
                value=value,
                children=[left, right],
                start=left.start,
                end=right.end,
                line=left.line,
            )
        left.blank_before = blank_before
        return left

    def _commented(self, node: Node, comments: list[Node]) -> Node:
        if not comments:
            return node
        return Node(
            "commented",
            children=[node, *comments],
            start=node.start,
            end=comments[-1].end,
            line=node.line,
            blank_before=node.blank_before,
        )

    def _continues_expression(self, token: Token, min_prec: int, arg_context: bool) -> bool:
        if token.kind != "atom":
            return False
        if token.text[:2] in {"->", "~>"} and len(token.text) > 2:
            return True
        for op in ASSIGN_PREFIX:
            if not token.text.startswith(op) or len(token.text) == len(op):
                continue
            if op == "=" and token.text.startswith(("==", "=>")):
                continue
            return True
        leading = self._leading_infix(token)
        if leading is not None:
            if arg_context and token.gap:
                split = self._attached_unary(token)
                if split is not None and split[0] in {"+", "-"}:
                    return False
            info = BINARY.get(leading[0])
            return info is not None and info[0] >= min_prec
        if token.text in {"++", "--"}:
            return True
        info = BINARY.get(token.text)
        return info is not None and info[0] >= min_prec

    def parse_primary(
        self,
        context: str,
        allow_convert: bool,
        min_prec: int = 0,
        arg_context: bool = False,
    ) -> Node:
        token = self.peek()
        if token.kind == "comment":
            raise ParseIssue("comment in expression")
        if token.kind == "atom":
            if context in {Context.CODE, Context.UNKNOWN}:
                parts = self._assignment_parts(token)
                if parts is not None:
                    self._replace_current_token(parts)
                    return self.parse_expr(context, min_prec, allow_convert, arg_context)
                trailing = self._trailing_infix_parts(token)
                if trailing is not None:
                    self._replace_current_token(trailing)
                    return self.parse_expr(context, min_prec, allow_convert, arg_context)
                infix = self._infix_parts(token)
                if infix is not None:
                    self._replace_current_token(infix)
                    return self.parse_expr(context, min_prec, allow_convert, arg_context)
                split = self._attached_unary(token)
                if split is not None:
                    op, rest = split
                    self.take()
                    self.tokens.insert(
                        self.i,
                        Token(
                            kind="atom",
                            text=rest,
                            start=token.start + len(op),
                            end=token.end,
                            line=token.line,
                            col=token.col + len(op),
                        ),
                    )
                    operand = self.parse_expr(context, 85, allow_convert, arg_context)
                    return Node(
                        "unary",
                        value=op,
                        children=[operand],
                        start=token.start,
                        end=operand.end,
                        line=token.line,
                        blank_before=token.blank_before,
                    )
            if ("->" in token.text or "~>" in token.text) and token.text not in {"->", "~>"}:
                self.take()
                chain = self._atom_chain(token)
                if chain is not None:
                    return chain
                for op in ("~>", "->"):
                    if not token.text.endswith(op) or len(token.text) == len(op):
                        continue
                    nxt = self.peek()
                    if nxt.gap != "" or not self._can_start(nxt):
                        continue
                    raise Unsupported(
                        f"property access '{token.text}' with a non-symbol right operand"
                    )
                return Node(
                    "atom",
                    value=token.text,
                    start=token.start,
                    end=token.end,
                    line=token.line,
                    blank_before=token.blank_before,
                )
            if token.text in UNARY and token.text not in {"++", "--"}:
                if self._can_start(self.peek(1)):
                    self.take()
                    operand = self.parse_expr(context, 85, allow_convert, arg_context)
                    return Node(
                        "unary",
                        value=token.text,
                        children=[operand],
                        start=token.start,
                        end=operand.end,
                        line=token.line,
                    )
            if token.text in {"++", "--"} and self._can_start(self.peek(1)):
                self.take()
                operand = self.parse_expr(context, 85, allow_convert, arg_context)
                return Node(
                    "unary",
                    value=token.text,
                    children=[operand],
                    start=token.start,
                    end=operand.end,
                    line=token.line,
                )
            self.take()
            nxt = self.peek()
            if nxt.kind == "lparen" and nxt.gap == "":
                if token.text in BINARY or token.text in {"++", "--", "!"}:
                    raise OperatorHead(f"operator-headed call '{token.text}('")
                self.take()
                args = self.parse_args_for_head(token.text, "c")
                close = self.take()
                if close.kind != "rparen":
                    raise ParseIssue("expected ')'")
                return Node(
                    "call",
                    value=token.text,
                    children=args,
                    start=token.start,
                    end=close.end,
                    line=token.line,
                    blank_before=token.blank_before,
                    style="c",
                )
            if nxt.kind == "lbracket" and nxt.gap == "":
                self.take()
                index = self.parse_expr(Context.CODE, 0, allow_convert, False)
                close = self.take()
                if close.kind != "rbracket":
                    raise ParseIssue("expected ']'")
                atom = Node(
                    "atom",
                    value=token.text,
                    start=token.start,
                    end=token.end,
                    line=token.line,
                )
                return Node(
                    "index",
                    children=[atom, index],
                    start=token.start,
                    end=close.end,
                    line=token.line,
                )
            return Node(
                "atom",
                value=token.text,
                start=token.start,
                end=token.end,
                line=token.line,
                blank_before=token.blank_before,
            )

        if token.kind == "string":
            self.take()
            return Node(
                "string",
                value=token.text,
                start=token.start,
                end=token.end,
                line=token.line,
                blank_before=token.blank_before,
            )

        if token.kind == "prefix":
            self.take()
            if token.text in {"'", "`"}:
                sub_context = Context.DATA if token.text == "'" else Context.TEMPLATE
                operand = self.parse_primary(sub_context, False)
            else:
                operand = self.parse_expr(Context.CODE, 0, True, False)
            return Node(
                "prefix",
                value=token.text,
                children=[operand],
                start=token.start,
                end=operand.end,
                line=token.line,
                blank_before=token.blank_before,
            )

        if token.kind == "lparen":
            return self.parse_paren(context, allow_convert)
        if token.kind == "lbracket":
            return self.parse_bracket(context)
        if token.kind == "lbrace":
            return self.parse_brace(context, allow_convert)
        if token.kind == "unsupported":
            raise Unsupported(token.unsupported or "unsupported token")
        raise ParseIssue(f"unexpected token {token.text!r}")

    def _can_start(self, token: Token) -> bool:
        return token.kind in {"atom", "string", "prefix", "lparen", "lbracket", "lbrace"}

    def _attached_unary(self, token: Token) -> tuple[str, str] | None:
        text = token.text
        if text in BINARY or text in UNARY or text.startswith(("->", "~>")):
            return None
        for op in ("++", "--", "!", "~", "+", "-"):
            if not text.startswith(op) or len(text) == len(op):
                continue
            rest = text[len(op) :]
            if op == "!" and rest.startswith("="):
                return None
            if op == "~" and rest[0] in "&^|>":
                return None
            return op, rest
        return None

    def _arrow_value(self, op: str, rhs: Node) -> str:
        return "->" if op == "~>" and rhs.kind == "call" else op

    def _assignment_parts(self, token: Token) -> list[tuple[str, int]] | None:
        match = ASSIGN_ATOM.search(token.text)
        if match is None or match.start() == 0:
            return None
        left = token.text[: match.start()]
        op = match.group()
        right = token.text[match.end() :]
        parts = [(left, 0), (op, match.start())]
        if right:
            parts.append((right, match.end()))
        return parts

    def _infix_parts(self, token: Token) -> list[tuple[str, int]] | None:
        text = token.text
        if len(text) < 3 or "++" in text or "--" in text:
            return None
        parts: list[tuple[str, int]] = []
        start = 0
        index = 0
        while index < len(text):
            if text.startswith(("->", "~>"), index):
                index += 2
                continue
            if text[index] == "<":
                close = text.find(">", index + 1)
                if close > index + 1 and text[index + 1 : close].isdigit():
                    index = close + 1
                    continue
            op = next(
                (candidate for candidate in ATTACHED_INFIX if text.startswith(candidate, index)),
                None,
            )
            if op is None:
                index += 1
                continue
            if op in {"+", "-"} and (
                (index > 0 and text[index - 1] == ":")
                or (index > 1 and text[index - 1] in "eEpP" and text[index - 2].isdigit())
            ):
                index += 1
                continue
            if op in {"&", "|"} and (
                (index > 0 and text[index - 1] in "&|")
                or (index + 1 < len(text) and text[index + 1] in "&|")
            ):
                index += 1
                continue
            if index == start or index + len(op) >= len(text):
                index += 1
                continue
            parts.append((text[start:index], start))
            parts.append((op, index))
            index += len(op)
            start = index
        if not parts or start == len(text):
            return None
        parts.append((text[start:], start))
        for position, (operand, _) in enumerate(parts):
            if position % 2:
                continue
            bitfield = operand.endswith(">") and _bitfield_atom(operand) is not None
            if operand[-1] in "&|*/^<>+-=" and not bitfield:
                return None
            if position > 0:
                if operand[0] in INFIX_OPERAND_START:
                    return None
                if len(operand) > 1 and operand[0] == "~" and operand[1] in "&^|":
                    return None
        return parts

    def _leading_infix(self, token: Token) -> tuple[str, str] | None:
        text = token.text
        if len(text) < 2 or text.startswith(("++", "--")) or text in BINARY:
            return None
        for op in ATTACHED_INFIX:
            if not text.startswith(op) or len(text) == len(op):
                continue
            rest = text[len(op) :]
            if rest[0] in INFIX_OPERAND_START:
                return None
            if len(rest) > 1 and rest[0] == "~" and rest[1] in "&^|":
                return None
            return op, rest
        return None

    def _trailing_infix_parts(self, token: Token) -> list[tuple[str, int]] | None:
        text = token.text
        if (
            len(text) < 2
            or "++" in text
            or "--" in text
            or text in BINARY
            or text in UNARY
            or text.endswith(("->", "~>"))
            or _bitfield_atom(text) is not None
            or _bitfield_suffix(text) is not None
        ):
            return None
        for op in ATTACHED_INFIX:
            if not text.endswith(op) or len(text) == len(op):
                continue
            left = text[: -len(op)]
            return [(left, 0), (op, len(left))]
        return None

    def _replace_current_token(self, parts: list[tuple[str, int]]) -> None:
        token = self.peek()
        replacement: list[Token] = []

        def make(kind: str, text: str, offset: int) -> Token:
            first = not replacement
            return Token(
                kind=kind,
                text=text,
                start=token.start + offset,
                end=token.start + offset + len(text),
                line=token.line,
                col=token.col + offset,
                gap=token.gap if first else "",
                blank_before=token.blank_before if first else 0,
            )

        for text, offset in parts:
            while text:
                prefix = next(
                    (candidate for candidate in PREFIXES if text.startswith(candidate)),
                    None,
                )
                if prefix is None:
                    break
                replacement.append(make("prefix", prefix, offset))
                text = text[len(prefix) :]
                offset += len(prefix)
            if text:
                replacement.append(make("atom", text, offset))
        self.tokens[self.i : self.i + 1] = replacement

    def _atom_chain(self, token: Token) -> Node | None:
        parts = re.split(r"(~>|->)", token.text)
        if len(parts) < 3 or any(part == "" for part in parts):
            return None
        left = Node(
            "atom",
            value=parts[0],
            start=token.start,
            end=token.start + len(parts[0]),
            line=token.line,
            blank_before=token.blank_before,
        )
        for index in range(1, len(parts), 2):
            op = parts[index]
            name = parts[index + 1]
            rhs = self._atom_with_suffix(name, token, attach=index + 2 == len(parts))
            left = Node(
                "binary",
                value=self._arrow_value(op, rhs),
                children=[left, rhs],
                start=left.start,
                end=rhs.end,
                line=left.line,
            )
        return left

    def _atom_with_suffix(self, name: str, token: Token, attach: bool = True) -> Node:
        base = Node(
            "atom",
            value=name,
            start=token.start,
            end=token.start + len(name),
            line=token.line,
        )
        if attach and self.peek().kind == "lparen" and self.peek().gap == "":
            self.take()
            args = self.parse_args_for_head(name, "c")
            close = self.take()
            if close.kind != "rparen":
                raise ParseIssue("expected ')'")
            return Node(
                "call",
                value=name,
                children=args,
                start=token.start,
                end=close.end,
                line=token.line,
                style="c",
            )
        if attach and self.peek().kind == "lbracket" and self.peek().gap == "":
            self.take()
            index = self.parse_expr(Context.CODE, 0, True, False)
            close = self.take()
            if close.kind != "rbracket":
                raise ParseIssue("expected ']'")
            return Node(
                "index",
                children=[base, index],
                start=token.start,
                end=close.end,
                line=token.line,
            )
        return base

    # -- lists ---------------------------------------------------------
    def parse_paren(self, context: str, allow_convert: bool) -> Node:
        open_tok = self.take()
        if context in {Context.CODE, Context.UNKNOWN}:
            if self._has_toplevel_binary():
                expr = self.parse_expr(Context.CODE, 0, allow_convert, False)
                close = self.take()
                if close.kind != "rparen":
                    raise ParseIssue("expected ')'")
                return Node(
                    "group",
                    children=[expr],
                    start=open_tok.start,
                    end=close.end,
                    line=open_tok.line,
                    blank_before=open_tok.blank_before,
                )
            if not allow_convert:
                return self.parse_plist_items(open_tok, Context.UNKNOWN)
            head_index = self.i
            while self.peek().kind == "comment":
                self.take()
            head_tok = self.peek()
            if head_tok.kind == "atom":
                if self._attached_unary(head_tok) is not None:
                    self.i = head_index
                    expr = self.parse_expr(Context.CODE, 0, allow_convert, False)
                    close = self.take()
                    if close.kind != "rparen":
                        raise ParseIssue("expected ')'")
                    return Node(
                        "group",
                        children=[expr],
                        start=open_tok.start,
                        end=close.end,
                        line=open_tok.line,
                        blank_before=open_tok.blank_before,
                    )
                if head_tok.text in BINARY or head_tok.text in UNARY:
                    raise OperatorHead(f"operator-headed list '({head_tok.text} ...'")
                if head_tok.text in {"t", "nil"} or _is_number(head_tok.text):
                    self.warnings.append(
                        f"line {head_tok.line}: parenthesized list with non-callable head "
                        f"'{head_tok.text}' kept as data"
                    )
                    self.i = head_index
                    return self.parse_plist_items(open_tok, Context.DATA)
                comments_before_head = self.i != head_index
                self.take()
                comments_after_head = self.peek().kind == "comment"
                if comments_before_head or comments_after_head:
                    self.warnings.append(
                        f"line {head_tok.line}: comment around S-style head prevents conversion"
                    )
                    self.i = head_index
                    return self.parse_plist_items(open_tok, Context.SYNTAX)
                args = self.parse_args_for_head(head_tok.text, "s")
                close = self.take()
                if close.kind != "rparen":
                    raise ParseIssue("expected ')'")
                return Node(
                    "call",
                    value=head_tok.text,
                    children=args,
                    start=open_tok.start,
                    end=close.end,
                    line=open_tok.line,
                    blank_before=open_tok.blank_before,
                    style="s",
                )
            self.i = head_index
            return self.parse_plist_items(open_tok, Context.DATA)
        if context in {Context.DATA, Context.TEMPLATE, Context.SYNTAX}:
            return self.parse_plist_items(open_tok, context)
        return self.parse_plist_items(open_tok, Context.UNKNOWN)

    def _has_toplevel_binary(self) -> bool:
        depth = 0
        index = self.i
        while index < len(self.tokens):
            token = self.tokens[index]
            if token.kind == "eof":
                return False
            if token.kind in {"lparen", "lbracket", "lbrace"}:
                depth += 1
            elif token.kind in {"rparen", "rbracket", "rbrace"}:
                if depth == 0:
                    return False
                depth -= 1
            elif depth == 0 and token.kind == "atom":
                if (
                    token.text in BINARY
                    or token.text[:2] in {"->", "~>"}
                    or self._infix_parts(token) is not None
                    or self._trailing_infix_parts(token) is not None
                    or self._leading_infix(token) is not None
                ):
                    return True
            index += 1
        return False

    def parse_plist_items(self, open_tok: Token, context: str) -> Node:
        items: list[Node] = []
        while not self.at("rparen"):
            if self.at_end():
                raise ParseIssue("unterminated parenthesized list")
            if self.peek().kind == "comment":
                items.append(self.comment_node())
                continue
            items.append(self.parse_data_item(context))
        close = self.take()
        return Node(
            "plist",
            value="(",
            children=items,
            start=open_tok.start,
            end=close.end,
            line=open_tok.line,
            blank_before=open_tok.blank_before,
            meta={"context": context},
        )

    def parse_bracket(self, context: str) -> Node:
        open_tok = self.take()
        items: list[Node] = []
        while not self.at("rbracket"):
            if self.at_end():
                raise ParseIssue("unterminated bracket list")
            if self.peek().kind == "comment":
                items.append(self.comment_node())
            else:
                items.append(self.parse_data_item(Context.DATA))
        close = self.take()
        return Node(
            "plist",
            value="[",
            children=items,
            start=open_tok.start,
            end=close.end,
            line=open_tok.line,
            blank_before=open_tok.blank_before,
            meta={"context": Context.DATA},
        )

    def parse_brace(self, context: str, allow_convert: bool) -> Node:
        open_tok = self.take()
        items: list[Node] = []
        while not self.at("rbrace"):
            if self.at_end():
                raise ParseIssue("unterminated brace list")
            if self.peek().kind == "comment":
                items.append(self.comment_node())
            elif context == Context.CODE and allow_convert:
                items.append(self.parse_expr(Context.CODE, 0, True, False))
            else:
                items.append(self.parse_data_item(context))
        close = self.take()
        return Node(
            "plist",
            value="{",
            children=items,
            start=open_tok.start,
            end=close.end,
            line=open_tok.line,
            blank_before=open_tok.blank_before,
            meta={"context": context},
        )

    def parse_data_item(self, context: str) -> Node:
        token = self.peek()
        if token.kind == "atom":
            self.take()
            nxt = self.peek()
            if nxt.kind == "lparen" and nxt.gap == "":
                if token.text in BINARY or token.text in UNARY:
                    raise OperatorHead(f"operator-headed call '{token.text}('")
                self.take()
                args = self.parse_args_for_head(token.text, "c")
                close = self.take()
                if close.kind != "rparen":
                    raise ParseIssue("expected ')'")
                return Node(
                    "call",
                    value=token.text,
                    children=args,
                    start=token.start,
                    end=close.end,
                    line=token.line,
                    blank_before=token.blank_before,
                    style="c",
                )
            return Node(
                "atom",
                value=token.text,
                start=token.start,
                end=token.end,
                line=token.line,
                blank_before=token.blank_before,
            )
        if token.kind == "string":
            self.take()
            return Node(
                "string",
                value=token.text,
                start=token.start,
                end=token.end,
                line=token.line,
                blank_before=token.blank_before,
            )
        if token.kind == "prefix":
            self.take()
            operand = self.parse_data_item(context)
            return Node(
                "prefix",
                value=token.text,
                children=[operand],
                start=token.start,
                end=operand.end,
                line=token.line,
                blank_before=token.blank_before,
            )
        if token.kind == "lparen":
            open_tok = self.take()
            return self.parse_plist_items(open_tok, context)
        if token.kind == "lbracket":
            return self.parse_bracket(context)
        if token.kind == "lbrace":
            return self.parse_brace(context, False)
        if token.kind == "unsupported":
            raise Unsupported(token.unsupported or "unsupported token")
        raise ParseIssue(f"unexpected token {token.text!r}")

    # -- special argument roles ---------------------------------------
    def parse_args_for_head(self, head: str, style: str) -> list[Node]:
        def take_comments(into: list[Node]) -> None:
            while self.peek().kind == "comment":
                into.append(self.comment_node())

        if head == "cond":
            return self._parse_clauses(first_is_data=False)
        if head in {"case", "ycErrorCase"}:
            args = [self.parse_expr(Context.CODE, 0, True, True)]
            args.extend(self._parse_clauses(first_is_data=True))
            return args
        if head in {"let", "letseq", "letrec", "prog"}:
            args: list[Node] = [self._parse_bindings()]
            take_comments(args)
            args.extend(self._parse_exprs(Context.CODE, True))
            return args
        if head == "procedure":
            args = [self._parse_callspec()]
            take_comments(args)
            if self.peek().kind == "string":
                args.append(self.parse_data_item(Context.DATA))
            take_comments(args)
            args.extend(self._parse_exprs(Context.CODE, True))
            return args
        if head == "defmacro":
            args = [self.parse_data_item(Context.DATA)]
            take_comments(args)
            args.append(self.parse_data_item(Context.DATA))
            take_comments(args)
            args.extend(self._parse_exprs(Context.CODE, True))
            return args
        if head == "defmethod":
            args = [self.parse_data_item(Context.DATA)]
            take_comments(args)
            args.append(self.parse_data_item(Context.DATA))
            take_comments(args)
            args.extend(self._parse_exprs(Context.CODE, True))
            return args
        if head == "defclass":
            args = [
                self.parse_data_item(Context.DATA),
            ]
            take_comments(args)
            args.append(self.parse_data_item(Context.DATA))
            take_comments(args)
            args.append(self.parse_data_item(Context.DATA))
            take_comments(args)
            args.extend(self._parse_data_items())
            return args
        if head == "lambda":
            args = [self.parse_data_item(Context.DATA)]
            take_comments(args)
            args.extend(self._parse_exprs(Context.CODE, True))
            return args
        if head in {"foreach", "setof", "exists", "ycWith"}:
            args = [self.parse_data_item(Context.DATA)]
            take_comments(args)
            args.extend(self._parse_exprs(Context.CODE, True))
            return args
        if head == "for":
            args = [self.parse_data_item(Context.DATA)]
            take_comments(args)
            args.extend(self._parse_exprs(Context.CODE, True))
            return args
        if head in {
            "inScheme",
            "progn",
            "errset",
            "unwindProtect",
            "if",
            "when",
            "unless",
            "while",
            "setq",
            "ycTry",
        }:
            return self._parse_exprs(Context.CODE, True)
        return self._parse_exprs(Context.UNKNOWN, False)

    def _parse_exprs(self, context: str, allow_convert: bool) -> list[Node]:
        items: list[Node] = []
        while not self.at("rparen"):
            if self.at_end():
                raise ParseIssue("unterminated call")
            if self.peek().kind == "comment":
                items.append(self.comment_node())
            else:
                items.append(self.parse_expr(context, 0, allow_convert, True))
        return items

    def _parse_data_items(self) -> list[Node]:
        items: list[Node] = []
        while not self.at("rparen"):
            if self.at_end():
                raise ParseIssue("unterminated call")
            if self.peek().kind == "comment":
                items.append(self.comment_node())
            else:
                items.append(self.parse_data_item(Context.DATA))
        return items

    def _parse_bindings(self) -> Node:
        if not self.at("lparen"):
            return self.parse_data_item(Context.DATA)
        open_tok = self.take()
        items: list[Node] = []
        while not self.at("rparen"):
            if self.at_end():
                raise ParseIssue("unterminated bindings")
            if self.peek().kind == "comment":
                items.append(self.comment_node())
                continue
            if self.at("lparen"):
                binding_open = self.take()
                binding_items = [self.parse_data_item(Context.DATA)]
                while not self.at("rparen"):
                    if self.at_end():
                        raise ParseIssue("unterminated binding")
                    if self.peek().kind == "comment":
                        binding_items.append(self.comment_node())
                    else:
                        binding_items.append(self.parse_expr(Context.CODE, 0, True, True))
                binding_close = self.take()
                items.append(
                    Node(
                        "plist",
                        value="(",
                        children=binding_items,
                        start=binding_open.start,
                        end=binding_close.end,
                        line=binding_open.line,
                    )
                )
            else:
                items.append(self.parse_data_item(Context.DATA))
        close = self.take()
        return Node(
            "plist",
            value="(",
            children=items,
            start=open_tok.start,
            end=close.end,
            line=open_tok.line,
            meta={"context": "bindings"},
        )

    def _parse_callspec(self) -> Node:
        if not self.at("lparen"):
            return self.parse_data_item(Context.DATA)
        open_tok = self.take()
        name = self.parse_data_item(Context.DATA)
        formals: list[Node] = []
        while not self.at("rparen"):
            if self.at_end():
                raise ParseIssue("unterminated function spec")
            if self.peek().kind == "comment":
                formals.append(self.comment_node())
            else:
                formals.append(self.parse_data_item(Context.DATA))
        close = self.take()
        if name.kind == "atom":
            return Node(
                "call",
                value=name.value,
                children=formals,
                start=open_tok.start,
                end=close.end,
                line=open_tok.line,
                style="c",
            )
        return Node(
            "plist",
            value="(",
            children=[name, *formals],
            start=open_tok.start,
            end=close.end,
            line=open_tok.line,
        )

    def _parse_clauses(self, first_is_data: bool) -> list[Node]:
        clauses: list[Node] = []
        while not self.at("rparen"):
            if self.at_end():
                raise ParseIssue("unterminated clause list")
            if self.peek().kind == "comment":
                clauses.append(self.comment_node())
                continue
            if not self.at("lparen"):
                clauses.append(self.parse_expr(Context.CODE, 0, True, True))
                continue
            open_tok = self.take()
            items: list[Node] = []
            if self.at("rparen"):
                close = self.take()
                clauses.append(
                    Node(
                        "plist",
                        value="(",
                        children=items,
                        start=open_tok.start,
                        end=close.end,
                        line=open_tok.line,
                    )
                )
                continue
            if first_is_data:
                items.append(self.parse_data_item(Context.DATA))
            else:
                items.append(self.parse_expr(Context.CODE, 0, True, True))
            while not self.at("rparen"):
                if self.at_end():
                    raise ParseIssue("unterminated clause")
                if self.peek().kind == "comment":
                    items.append(self.comment_node())
                else:
                    items.append(self.parse_expr(Context.CODE, 0, True, True))
            close = self.take()
            clauses.append(
                Node(
                    "plist",
                    value="(",
                    children=items,
                    start=open_tok.start,
                    end=close.end,
                    line=open_tok.line,
                    meta={"context": "clause"},
                )
            )
        return clauses

    def comment_node(self) -> Node:
        token = self.take()
        return Node(
            "comment",
            value=token.text,
            start=token.start,
            end=token.end,
            line=token.line,
            blank_before=token.blank_before,
            inline=token.inline,
        )

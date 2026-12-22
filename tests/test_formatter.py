from pathlib import Path

import pytest

from skfmt import CATEGORIES, Options, format_source
from skfmt.config import load_config


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("foo(a b)", "foo(a b)\n"),
        ("(foo a b)", "foo(a b)\n"),
        ("(cond ((foo a) (bar b)) (t nil))", "cond(\n    (foo(a) bar(b))\n    (t nil)\n)\n"),
        ("(myMacro (a b))", "myMacro((a b))\n"),
        ("(a + b)", "(a + b)\n"),
        ("!(a && b)", "!(a && b)\n"),
        ("a&&b", "a && b\n"),
        ("a||b", "a || b\n"),
        ("a&&b&&c", "a && b && c\n"),
        ("123 && 123&&123", "123 && 123 && 123\n"),
        ("x = 1 + 2+3", "x = 1 + 2 + 3\n"),
        ("a +b", "a + b\n"),
        ("a+ b", "a + b\n"),
        ("foo(a +b)", "foo(a +b)\n"),
        ("foo(2 -3)", "foo(2 -3)\n"),
        ("foo(a - 1)", "foo(a - 1)\n"),
        (
            "if(ang <= 0.0 -ang (2.0 * 3.14 - ang))",
            "if(ang <= 0.0 -ang ((2.0 * 3.14) - ang))\n",
        ),
        (
            'if(_Code(tok 1) == 45 -atof("inf") atof("inf"))',
            'if(_Code(tok 1) == 45 -atof("inf") atof("inf"))\n',
        ),
        ("a== b", "a == b\n"),
        ("a ==b", "a == b\n"),
        ("a+ -b", "a + -b\n"),
        ("a*- b", "a * -b\n"),
        ("-_AreaTol(x)", "-_AreaTol(x)\n"),
        ("-self->_data->a * s", "-self->_data->a * s\n"),
        ("a+b", "a + b\n"),
        ("a-b", "a - b\n"),
        ("a*b", "a * b\n"),
        ("a/b", "a / b\n"),
        ("a%b", "a % b\n"),
        ("a**b", "a ** b\n"),
        ("a==b", "a == b\n"),
        ("a!=b", "a != b\n"),
        ("a<=b", "a <= b\n"),
        ("a>=b", "a >= b\n"),
        ("a<<b", "a << b\n"),
        ("a>>b", "a >> b\n"),
        ("a&b", "a & b\n"),
        ("a^b", "a ^ b\n"),
        ("a|b", "a | b\n"),
        ("a~&b", "a ~& b\n"),
        ("a~^b", "a ~^ b\n"),
        ("a~|b", "a ~| b\n"),
        ("a*-b", "a * -b\n"),
        ("1e-9", "1e-9\n"),
        ("1e+9", "1e+9\n"),
        ("x<3>", "x<3>\n"),
        ("x<3>+1", "x<3> + 1\n"),
        ("x<7:4>", "x<7:4>\n"),
        ("x<i>", "x<i>\n"),
        ("x<7:4> = 0b1010", "x<7:4> = 0b1010\n"),
        ("(x + 4)<4:3>", "(x + 4)<4:3>\n"),
        ("arr[i]<7:4>", "arr[i]<7:4>\n"),
        ("x < 3", "x < 3\n"),
        ("1:2", "1:2\n"),
        ("-1:-2", "-1:-2\n"),
        ("1:-2", "1:-2\n"),
        ("-1:2", "-1:2\n"),
        ("x:y", "x:y\n"),
        ("obj.field", "obj.field\n"),
        ("a->b", "a->b\n"),
        ("a~>b", "a~>b\n"),
        ("x=1", "x = 1\n"),
        ("x =1", "x = 1\n"),
        ("x= 1", "x = 1\n"),
        ("x += 1", "x += 1\n"),
        ("x+=1", "x += 1\n"),
        ("x := 1", "x := 1\n"),
        ("obj->x=1", "obj->x = 1\n"),
        ("a ~> b", "a~>b\n"),
        ("car(g_edge)->x()", "car(g_edge)->x()\n"),
        ("x = remainder(n 3600)/60", "x = remainder(n 3600) / 60\n"),
        ("let((len i)\nlen = 1\n)", "let((len i)\n    len = 1\n)\n"),
        (
            "if(ca == cb\nthen\ni++\nj++\nelse\na = 1\n)",
            "if(ca == cb\nthen\n    i++\n    j++\nelse\n    a = 1\n)\n",
        ),
        (
            'case(x\n("a" 1)\n("bb" 2)\n(t 3)\n)',
            'case(x\n    ("a"  1)\n    ("bb" 2)\n    (t    3)\n)\n',
        ),
        ("errset(\n(foo a)\nnil\n)", "errset(foo(a) nil)\n"),
        ("ycTry(1 2 3)", "ycTry(1 2 3)\n"),
    ],
)
def test_basic_layouts(source: str, expected: str) -> None:
    assert format_source(source).text == expected


def test_hanging_controls_head_line() -> None:
    source = "let((len i)\nlen = 1\n)"
    assert format_source(source).text == "let((len i)\n    len = 1\n)\n"
    assert format_source(source, Options(hanging=())).text == (
        "let(\n    (len i)\n    len = 1\n)\n"
    )
    generic = 'foo("' + "a" * 20 + '" "' + "b" * 20 + '")'
    assert format_source(generic, Options(width=40, hanging=("foo",))).text == (
        'foo("' + "a" * 20 + '"\n    "' + "b" * 20 + '"\n)\n'
    )


def test_option_pairs_stay_together_and_align() -> None:
    assert format_source("foo(1111 2222 3333 ?a 444)", Options(width=20)).text == (
        "foo(\n    1111\n    2222\n    3333\n    ?a 444\n)\n"
    )
    assert format_source("foo(1111 2222 3333 ?a 1 ?bb 2)", Options(width=20)).text == (
        "foo(\n    1111\n    2222\n    3333\n    ?a  1\n    ?bb 2\n)\n"
    )
    assert format_source("foo(1 2 ?a let((b) b = 333 bar(b) b))", Options(width=20)).text == (
        "foo(\n    1\n    2\n    ?a let((b)\n        b = 333\n        bar(b)\n        b\n    )\n)\n"
    )


def test_nested_in_scheme_single_statement_stays_inline() -> None:
    assert format_source("foo(inScheme(short_command))").text == ("foo(inScheme(short_command))\n")
    assert format_source("foo(inSkill(short_command))").text == ("foo(inSkill(short_command))\n")
    assert format_source("inScheme(short_command)").text == "inScheme(\nshort_command\n)\n"
    assert format_source("inSkill(short_command)").text == "inSkill(\nshort_command\n)\n"
    assert format_source("inScheme(\nfoo(1 2 3)\n)\ninScheme(\nbar(4)\n)").text == (
        "inScheme(\nfoo(1 2 3)\n)\n\n\ninScheme(\nbar(4)\n)\n"
    )


def test_yc_try_handler_breaks_after_keyword_when_wide() -> None:
    assert format_source("ycTry(foo(1) ?except bar(aaaa bbbb cccc))", Options(width=20)).text == (
        "ycTry(\n    foo(1)\n    ?except bar(\n        aaaa\n        bbbb\n        cccc\n    )\n)\n"
    )


def test_wide_binary_chain_breaks_each_operator() -> None:
    source = "when(" + " && ".join(["123"] * 8) + "\n    t\n)\n"
    expected = (
        "when(123\n"
        "    && 123\n"
        "    && 123\n"
        "    && 123\n"
        "    && 123\n"
        "    && 123\n"
        "    && 123\n"
        "    && 123\n"
        "    t\n"
        ")\n"
    )
    assert format_source(source, Options(width=40)).text == expected

    mixed = "x = aaa + bbb * ccc + ddd"
    assert format_source(mixed, Options(width=20)).text == (
        "x = (\n    aaa\n    + (bbb * ccc)\n    + ddd\n)\n"
    )

    condition = "if(" + " && ".join(["123"] * 8) + "\nthen\n    t\n)\n"
    assert format_source(condition, Options(width=40)).text == (
        "if(123\n"
        "    && 123\n"
        "    && 123\n"
        "    && 123\n"
        "    && 123\n"
        "    && 123\n"
        "    && 123\n"
        "    && 123\n"
        "then\n"
        "    t\n"
        ")\n"
    )


def test_precedence_parens() -> None:
    cases = {
        "a + b * c": "a + (b * c)\n",
        "a * b + c": "(a * b) + c\n",
        "a + b * c ** d": "a + (b * (c ** d))\n",
        "a ** b * c": "(a ** b) * c\n",
        "a ** b ** c": "a ** (b ** c)\n",
        "a - b - c": "a - b - c\n",
        "a || b && c": "a || (b && c)\n",
        "a && b || c": "(a && b) || c\n",
        "a == b && c == d": "(a == b) && (c == d)\n",
        "a << b + c": "a << (b + c)\n",
        "a & b == c": "a & (b == c)\n",
        "(a + b) * c": "(a + b) * c\n",
        "a . b -> c": "(a . b)->c\n",
    }
    for source, expected in cases.items():
        assert format_source(source).text == expected

    without = frozenset(CATEGORIES) - {"precedence-parens"}
    assert format_source("a + b * c", Options(categories=without)).text == "a + b * c\n"
    spaced = frozenset(CATEGORIES) - {"tight-brackets"}
    assert format_source("a + b * c", Options(categories=spaced)).text == "a + ( b * c )\n"


def test_precedence_parens_requires_wrapping() -> None:
    options = Options(categories=frozenset({"precedence-parens"})).normalized()
    assert "precedence-parens" not in options.categories
    assert any("precedence-parens disabled" in warning for warning in options.warnings)


def test_invalid_property_access_is_left_opaque() -> None:
    for source in ("a->()\n", "let(() a->())\n", "let(() a~>())\n"):
        result = format_source(source)
        assert result.text == source
        assert any("non-symbol right operand" in warning for warning in result.warnings)


def test_config_hanging_changes_layout(tmp_path: Path) -> None:
    config = tmp_path / "skfmt.toml"
    config.write_text("[rules]\nhanging = []\n", encoding="utf-8")
    result = format_source("let((len i)\nlen = 1\n)", load_config(config)).text
    assert result == "let(\n    (len i)\n    len = 1\n)\n"


def test_disabling_spacing_falls_back_to_conservative_layout() -> None:
    categories = frozenset(CATEGORIES) - {"spacing"}
    result = format_source("a=1\n", Options(categories=categories))
    assert result.text == "a=1\n"
    assert any("wrapping disabled" in warning for warning in result.warnings)


def test_defclass_slots() -> None:
    source = "defclass(Point () (x(\\@initarg x \\@initform 0.0) y()))"
    expected = (
        "defclass(Point () (\n"
        "    x(\n"
        "        \\@initarg x\n"
        "        \\@initform 0.0\n"
        "    )\n"
        "    y()\n"
        "))\n"
    )
    assert format_source(source).text == expected


def test_definition_and_lambda_layouts() -> None:
    assert format_source('procedure(foo(a "t")\n; doc\na = 1\n)').text == (
        'procedure(foo(a "t")\n    ; doc\n    a = 1\n)\n'
    )
    defmethod = 'defmethod(printself (self(Point))  ; -> str\n; doc\nlsprintf("x")\n)'
    expected = 'defmethod(printself (self(Point))  ; -> str\n    ; doc\n    lsprintf("x")\n)\n'
    assert format_source(defmethod).text == expected
    assert format_source('self->f = lambda((a b "gg")  ; -> t\na = 1\n)').text == (
        'self->f = lambda((a b "gg")  ; -> t\n    a = 1\n)\n'
    )


def test_definition_signature_wraps_in_three_tiers() -> None:
    source = "procedure(foo(alpha beta gamma delta)\n1\n)\n"
    assert format_source(source, Options(width=40)).text == (
        "procedure(foo(alpha beta gamma delta)\n    1\n)\n"
    )
    assert format_source(source, Options(width=26)).text == (
        "procedure(foo(\n    alpha beta gamma delta\n)\n    1\n)\n"
    )
    assert format_source(source, Options(width=20)).text == (
        "procedure(foo(\n    alpha\n    beta\n    gamma\n    delta\n)\n    1\n)\n"
    )


def test_definition_signature_keeps_markers_and_argstring() -> None:
    source = 'procedure(foo(a b \\@key c (d 1) \\@rest e "ttgg")\n1\n)\n'
    assert format_source(source, Options(width=25)).text == (
        "procedure(foo(\n"
        "    a\n"
        "    b\n"
        "    \\@key\n"
        "    c\n"
        "    (d 1)\n"
        "    \\@rest e\n"
        '    "ttgg"\n'
        ")\n"
        "    1\n"
        ")\n"
    )


def test_definition_signature_wraps_defmacro_and_defmethod() -> None:
    macro = "defmacro(foo (alpha beta gamma delta)\n1\n)\n"
    assert format_source(macro, Options(width=30)).text == (
        "defmacro(foo (\n    alpha beta gamma delta\n)\n    1\n)\n"
    )
    method = "defmethod(foo (alpha beta gamma delta)\n1\n)\n"
    assert format_source(method, Options(width=20)).text == (
        "defmethod(foo (\n    alpha\n    beta\n    gamma\n    delta\n)\n    1\n)\n"
    )


def test_definition_signature_keeps_comments() -> None:
    source = 'procedure(foo(a  ; first\nb c d e f g h "t")  ; -> t\n1\n)\n'
    assert format_source(source, Options(width=30)).text == (
        "procedure(foo(\n"
        "    a  ; first\n"
        "    b\n"
        "    c\n"
        "    d\n"
        "    e\n"
        "    f\n"
        "    g\n"
        "    h\n"
        '    "t"\n'
        ")  ; -> t\n"
        "    1\n"
        ")\n"
    )


def test_definition_signature_moves_docstring_before_body() -> None:
    source = 'procedure(foo(alpha beta gamma delta) "doc"\n1\n)\n'
    assert format_source(source, Options(width=40)).text == (
        'procedure(foo(alpha beta gamma delta)\n    "doc"\n    1\n)\n'
    )
    assert format_source(source, Options(width=30)).text == (
        'procedure(foo(\n    alpha beta gamma delta\n)\n    "doc"\n    1\n)\n'
    )


def test_definition_signature_respects_tight_brackets() -> None:
    spaced = frozenset(CATEGORIES) - {"tight-brackets"}
    source = "procedure(foo(alpha beta gamma delta)\n1\n)\n"
    assert format_source(source, Options(width=30, categories=spaced)).text == (
        "procedure( foo(\n    alpha beta gamma delta\n)\n    1\n)\n"
    )


def test_definition_signature_is_idempotent() -> None:
    source = 'procedure(foo(a b \\@key c (d 1) \\@rest e "ttgg")\n1\n)\n'
    options = Options(width=25)
    once = format_source(source, options).text
    assert format_source(once, options).text == once


def test_in_scheme_body_stays_at_column_zero() -> None:
    source = "inScheme(\ndefmethod(x (self(A))  ; -> t\n1\n)\n)\n"
    expected = "inScheme(\ndefmethod(x (self(A))  ; -> t\n    1\n)\n)\n"
    assert format_source(source).text == expected


def test_idempotent() -> None:
    samples = [
        'procedure(foo(a "t")\n; doc\nlet((x)\nx = 1\n)\n)\n',
        "cond(\n(a (foo b))\n(t nil)\n)\n",
        'case(x\n("a" 1)\n(t 2)\n)\n',
        "errset({ (foo a) (bar b) } nil)\n",
    ]
    for sample in samples:
        once = format_source(sample).text
        assert format_source(once).text == once


def test_options_accept_legacy_sets_and_value_mappings() -> None:
    legacy = Options(categories=frozenset({"eol"}))
    assert legacy.enabled("eol")
    assert not legacy.enabled("wrapping")
    mapping = Options(categories={"eol": False, "wrapping": True})
    assert not mapping.enabled("eol")
    assert mapping.value("wrapping") is True


def test_wrapping_off_keeps_line_breaks() -> None:
    from skfmt import CATEGORIES, Options

    source = 'procedure(foo(a "t")\nlet((x)\nx = 1\n)\n)\n'
    options = Options(categories=frozenset(CATEGORIES) - {"wrapping"})
    result = format_source(source, options).text
    assert result.count("\n") == source.count("\n")
    assert result == 'procedure(foo(a "t")\n    let((x)\n        x = 1\n    )\n)\n'


def test_two_blank_lines_between_definitions() -> None:
    source = "procedure(a()\n1\n)\nprocedure(b()\n2\n)\n"
    expected = "procedure(a()\n    1\n)\n\n\nprocedure(b()\n    2\n)\n"
    assert format_source(source).text == expected


def test_nested_definitions_keep_source_blank_lines() -> None:
    source = "procedure(outer()\nprocedure(inner1()\n1\n)\nprocedure(inner2()\n2\n)\n)\n"
    expected = (
        "procedure(outer()\n"
        "    procedure(inner1()\n"
        "        1\n"
        "    )\n"
        "    procedure(inner2()\n"
        "        2\n"
        "    )\n"
        ")\n"
    )
    assert format_source(source).text == expected


def test_nested_definitions_collapse_multiple_blank_lines_to_one() -> None:
    source = "procedure(outer()\nprocedure(inner1()\n1\n)\n\n\n\nprocedure(inner2()\n2\n)\n)\n"
    expected = (
        "procedure(outer()\n"
        "    procedure(inner1()\n"
        "        1\n"
        "    )\n"
        "\n"
        "    procedure(inner2()\n"
        "        2\n"
        "    )\n"
        ")\n"
    )
    assert format_source(source).text == expected


def test_list_wraps_one_element_per_line() -> None:
    assert format_source("list(1 2 3333)").text == "list(1 2 3333)\n"
    assert format_source("list(1 2 3333)", Options(width=13)).text == (
        "list(\n    1\n    2\n    3333\n)\n"
    )
    long = 'list("' + "a" * 80 + '" "' + "b" * 80 + '")'
    expected = 'list(\n    "' + "a" * 80 + '"\n    "' + "b" * 80 + '"\n)\n'
    assert format_source(long).text == expected


def test_arguments_wrap_in_three_tiers() -> None:
    source = "myfunction(aaaa bbbb cccc)"
    assert format_source(source, Options(width=40)).text == source + "\n"
    assert format_source(source, Options(width=25)).text == ("myfunction(\n    aaaa bbbb cccc\n)\n")
    assert format_source(source, Options(width=17)).text == (
        "myfunction(\n    aaaa\n    bbbb\n    cccc\n)\n"
    )


def test_wrapped_arguments_never_mix_packed_and_split_lines() -> None:
    source = "myfunction(aaaa bbbb ccccccccccccc)"
    result = format_source(source, Options(width=25)).text
    assert result == "myfunction(\n    aaaa\n    bbbb\n    ccccccccccccc\n)\n"


def test_second_tier_keeps_nested_indent() -> None:
    source = "let((x)\nmyfunction(aaaa bbbb cccc)\n)"
    expected = "let((x)\n    myfunction(\n        aaaa bbbb cccc\n    )\n)\n"
    assert format_source(source, Options(width=29)).text == expected


def test_nested_calls_break_outermost_first() -> None:
    source = "foo1(foo2(a b c))"
    assert format_source(source, Options(width=16)).text == "foo1(\n    foo2(a b c)\n)\n"
    deep = "foo1(foo2(foo3(aaaaaaaaaa bbbbbbbbbb)))"
    result = format_source(deep, Options(width=20)).text
    assert result == (
        "foo1(\n"
        "    foo2(\n"
        "        foo3(\n"
        "            aaaaaaaaaa\n"
        "            bbbbbbbbbb\n"
        "        )\n"
        "    )\n"
        ")\n"
    )
    assert "foo1(foo2(" not in result
    assert "foo2(foo3(" not in result


def test_arrow_method_call_with_arguments_stays_one_unit() -> None:
    source = (
        "_AssertError(lambda(() ycGeom::Path(list(0:0 2:0) ?width 2)\n"
        "    ->toLegalPathPoints(?edge 1.5) t)\n"
        '    "x")\n'
    )
    expected = (
        "_AssertError(lambda(() ycGeom::Path(list(0:0 2:0) ?width 2)"
        '->toLegalPathPoints(?edge 1.5) t) "x")\n'
    )
    assert format_source(source).text == expected


def test_grouped_arrow_method_call_keeps_group() -> None:
    source = "(ycGeom::Path(list(0:0 10:0) ?width 2)->toSkill())"
    assert format_source(source).text == source + "\n"
    source = "let(((s (ycGeom::Path(list(0:0 10:0) ?width 2)->toSkill())))\n    s\n)"
    expected = "let(((s (ycGeom::Path(list(0:0 10:0) ?width 2)->toSkill())))\n    s\n)\n"
    assert format_source(source).text == expected


def test_chained_index_stays_attached() -> None:
    assert format_source('v["server"]["host"]').text == 'v["server"]["host"]\n'
    assert format_source("a[0][1]").text == "a[0][1]\n"


def test_place_assignment_stays_one_expression() -> None:
    source = "car(data->items) := cons(g_value car(data->items))"
    assert format_source(source).text == source + "\n"


def test_long_method_chain_breaks_before_arrow_with_backslash() -> None:
    source = "object_with_long_name->method_one()->method_two()->method_three()"
    expected = (
        "object_with_long_name\\\n"
        "    ->method_one()\\\n"
        "    ->method_two()\\\n"
        "    ->method_three()\n"
    )
    result = format_source(source, Options(width=30)).text
    assert result == expected
    assert format_source(result, Options(width=30)).text == result


def test_long_method_chain_keeps_keyword_pairs_together() -> None:
    source = (
        "object_with_long_name->method_one(value1 ?arg2 value2)"
        "->method_two(value1 ?arg2 value2)->method_three(value1 ?arg2 value2)"
    )
    expected = (
        "object_with_long_name\\\n"
        "    ->method_one(\n"
        "        value1\n"
        "        ?arg2 value2\n"
        "    )->method_two(\n"
        "        value1\n"
        "        ?arg2 value2\n"
        "    )->method_three(\n"
        "        value1\n"
        "        ?arg2 value2\n"
        "    )\n"
    )
    result = format_source(source, Options(width=25)).text
    assert result == expected
    assert format_source(result, Options(width=25)).text == result


def test_long_tilde_method_chain_normalizes_to_arrow() -> None:
    source = "object_with_long_name~>method_one()~>method_two()"
    expected = "object_with_long_name\\\n    ->method_one()\\\n    ->method_two()\n"
    assert format_source(source, Options(width=30)).text == expected


def test_tilde_arrow_normalizes_only_method_calls() -> None:
    assert format_source("obj~>a()").text == "obj->a()\n"
    assert format_source("obj~>a").text == "obj~>a\n"
    assert format_source("obj->a").text == "obj->a\n"
    assert format_source("obj->a()").text == "obj->a()\n"
    assert format_source("obj~>a()->b()").text == "obj->a()->b()\n"
    assert format_source("obj~>a->b()").text == "obj~>a->b()\n"


def test_or_assignment_survives_spacing_variants() -> None:
    expected = "x |= 1\n"
    for source in ("x|=1\n", "x|= 1\n", "x |=1\n", "x |= 1\n"):
        assert format_source(source).text == expected
    assert format_source("a|b").text == "a | b\n"
    assert format_source("a||b").text == "a || b\n"


def test_or_assignment_does_not_break_quoted_symbols() -> None:
    for source in ("|=|\n", "|=foo|\n", "|==|\n"):
        result = format_source(source)
        assert result.text == source
        assert result.opaque_spans


def test_spaced_postfix_increment_normalizes_to_attached_form() -> None:
    assert format_source("x ++").text == "x++\n"
    assert format_source("x --").text == "x--\n"


def test_simple_lambda_call_stays_single_line() -> None:
    source = '_AssertError(lambda(() ycJson::Decode("")) "decode: empty input errors")'
    assert format_source(source).text == source + "\n"


def test_attached_unary_operators_are_not_calls() -> None:
    assert format_source("(!state)").text == "(!state)\n"
    assert format_source("(!eq(a b))").text == "(!eq(a b))\n"
    assert format_source("!eq(a b)").text == "!eq(a b)\n"
    assert format_source("!obj->isReady()").text == "!obj->isReady()\n"
    assert format_source("~mask").text == "~mask\n"
    assert format_source("++i").text == "++i\n"
    assert format_source("--i").text == "--i\n"
    assert format_source("'!foo").text == "'!foo\n"


def test_lambda_with_simple_body_stays_single_line() -> None:
    source = '_AssertError(lambda(() tab->row(2) t) "table: row beyond end errors")'
    assert format_source(source).text == source + "\n"


def test_quoted_list_with_comments_uses_block_indent() -> None:
    source = "mapcar('symbolToString '(\n    ; c\n    A  ; x\n    B\n))\n"
    expected = (
        "mapcar(\n    'symbolToString\n    '(\n        ; c\n        A  ; x\n        B\n    )\n)\n"
    )
    assert format_source(source).text == expected


def test_long_binding_list_packs_by_width() -> None:
    source = "let((alpha beta gamma delta epsilon zeta eta theta)\nbody\n)\n"
    expected = (
        "let((\n"
        "        alpha beta gamma delta epsilon\n"
        "        zeta eta theta\n"
        "    )\n"
        "    body\n"
        ")\n"
    )
    assert format_source(source, Options(width=40)).text == expected


def test_prog_binding_list_packs_when_source_is_single_line() -> None:
    source = (
        "prog((cvId cellViewType tech lpps grid box tiles scanBoxes steps i j "
        "findJunction MPT heads tails junctions rulers PRBoundary areaBoundary "
        "snapBoundary)\n"
        "    1\n"
        ")\n"
    )
    expected = (
        "prog((\n"
        "        cvId cellViewType tech lpps grid box tiles scanBoxes steps i j "
        "findJunction MPT heads tails junctions rulers\n"
        "        PRBoundary areaBoundary snapBoundary\n"
        "    )\n"
        "    1\n"
        ")\n"
    )
    assert format_source(source).text == expected


def test_binding_list_preserves_source_line_groups() -> None:
    source = (
        "prog((  cvId cellViewType tech lpps grid box tiles\n"
        "        scanBoxes steps i j findJunction MPT heads tails junctions\n"
        "        rulers\n"
        "        PRBoundary areaBoundary snapBoundary\n"
        "    )\n"
        "    1\n"
        ")\n"
    )
    expected = (
        "prog((\n"
        "        cvId cellViewType tech lpps grid box tiles\n"
        "        scanBoxes steps i j findJunction MPT heads tails junctions\n"
        "        rulers\n"
        "        PRBoundary areaBoundary snapBoundary\n"
        "    )\n"
        "    1\n"
        ")\n"
    )
    assert format_source(source).text == expected
    assert format_source(expected).text == expected


def test_let_binding_list_preserves_source_line_groups() -> None:
    source = "let((alpha beta\n     gamma delta)\n    1\n)\n"
    expected = "let((\n        alpha beta\n        gamma delta\n    )\n    1\n)\n"
    assert format_source(source).text == expected


def test_errset_brace_follows_call_wrapping() -> None:
    source = "errset({ nil ,@l_body } nil)"
    assert format_source(source).text == "errset({nil ,@l_body} nil)\n"
    assert format_source(source, Options(width=22)).text == ("errset(\n    {nil ,@l_body} nil\n)\n")
    assert format_source(source, Options(width=21)).text == (
        "errset(\n    {nil ,@l_body}\n    nil\n)\n"
    )
    assert format_source(source, Options(width=17)).text == (
        "errset(\n    {\n        nil\n        ,@l_body\n    }\n    nil\n)\n"
    )


def test_tight_brackets_is_configurable() -> None:
    spaced = frozenset(CATEGORIES) - {"tight-brackets"}
    assert format_source("foo( a b c )").text == "foo(a b c)\n"
    assert format_source("{ nil ,@l_body }").text == "{nil ,@l_body}\n"
    assert format_source("[ 1 2 3 ]").text == "[1 2 3]\n"
    assert format_source("a[ 0 ]").text == "a[0]\n"
    assert format_source("foo(a b c)", Options(categories=spaced)).text == "foo( a b c )\n"
    assert format_source("{nil ,@l_body}", Options(categories=spaced)).text == (
        "{ nil ,@l_body }\n"
    )
    assert format_source("[1 2 3]", Options(categories=spaced)).text == "[ 1 2 3 ]\n"
    assert format_source("a[0]", Options(categories=spaced)).text == "a[ 0 ]\n"
    assert format_source("errset(foo(a) nil)", Options(categories=spaced)).text == (
        "errset( foo( a ) nil )\n"
    )


def test_spaced_bitfield_suffix_is_attached() -> None:
    assert format_source("x <3>").text == "x<3>\n"
    assert format_source("x   <7:4> = 0b1010").text == "x<7:4> = 0b1010\n"
    assert format_source("(x + 4) <4:3>").text == "(x + 4)<4:3>\n"
    assert format_source("arr[i] <7:4>").text == "arr[i]<7:4>\n"
    assert format_source("x <3>\nx < 3>\n").text == "x<3>\nx < 3>\n"


def test_invalid_bitfield_spacing_is_left_unchanged() -> None:
    for source in ("x < 3>\n", "x< 3 : 0 >\n", "x<3 :0>\n", "x<3: 0>\n", "x< 3:0>\n"):
        result = format_source(source)
        assert result.text == source
        assert result.opaque_spans


def test_broken_syntax_is_left_unchanged() -> None:
    for source in ('"unterminated\n', "foo(\n", "foo)\n"):
        result = format_source(source)
        assert result.text == source


def test_foreach_keeps_head_when_it_fits() -> None:
    source = "foreach(mapcar x list(1 2 3) long_long_command)"
    assert format_source(source, Options(width=40)).text == (
        "foreach(mapcar x list(1 2 3)\n    long_long_command\n)\n"
    )
    assert format_source(source, Options(width=21)).text == (
        "foreach(mapcar x\n    list(1 2 3)\n    long_long_command\n)\n"
    )
    plain = "foreach(x list(1 2 3) do_it)"
    assert format_source(plain, Options(width=24)).text == ("foreach(x list(1 2 3)\n    do_it\n)\n")
    assert format_source(plain, Options(width=20)).text == (
        "foreach(x\n    list(1 2 3)\n    do_it\n)\n"
    )


def test_foreach_multiple_lists_stay_with_variables() -> None:
    source = "foreach((x y) list(1 2) list(3 4) body_long)"
    assert format_source(source, Options(width=40)).text == (
        "foreach((x y) list(1 2) list(3 4)\n    body_long\n)\n"
    )
    assert format_source(source, Options(width=30)).text == (
        "foreach((x y)\n    list(1 2)\n    list(3 4)\n    body_long\n)\n"
    )


def test_setof_and_exists_follow_foreach_head_layout() -> None:
    setof = "setof(mapcar x list(1 2 3) long_long_command)"
    assert format_source(setof, Options(width=40)).text == (
        "setof(mapcar x list(1 2 3)\n    long_long_command\n)\n"
    )
    assert format_source(setof, Options(width=21)).text == (
        "setof(mapcar x\n    list(1 2 3)\n    long_long_command\n)\n"
    )
    exists = "exists((x y) list(1 2) list(3 4) body_long)"
    assert format_source(exists, Options(width=40)).text == (
        "exists((x y) list(1 2) list(3 4)\n    body_long\n)\n"
    )
    assert format_source(exists, Options(width=30)).text == (
        "exists((x y)\n    list(1 2)\n    list(3 4)\n    body_long\n)\n"
    )


def test_yc_with_follows_foreach_head_layout() -> None:
    source = "ycWith(p makeInstance('WithOk) foo(1 2 3) bar(4))"
    options = Options(width=45)
    expected = "ycWith(p makeInstance('WithOk)\n    foo(1 2 3)\n    bar(4)\n)\n"
    assert format_source(source, options).text == expected
    assert format_source(expected, options).text == expected
    assert format_source(source, Options(width=28)).text == (
        "ycWith(p\n    makeInstance('WithOk)\n    foo(1 2 3)\n    bar(4)\n)\n"
    )
    assert format_source("ycWith(p makeInstance('WithOk))").text == (
        "ycWith(p makeInstance('WithOk))\n"
    )
    assert format_source("ycWith(map makeInstance('WithOk) foo(1))", options).text == (
        "ycWith(map makeInstance('WithOk)\n    foo(1)\n)\n"
    )


def test_yc_with_body_converts_s_style_calls() -> None:
    source = "ycWith(p makeInstance('WithOk) (foo a) (bar b))"
    expected = "ycWith(p makeInstance('WithOk)\n    foo(a)\n    bar(b)\n)\n"
    assert format_source(source, Options(width=60)).text == expected
    assert format_source(expected, Options(width=60)).text == expected


def test_binary_chain_continuations_follow_line_start() -> None:
    wide = "aaaaaaaaaaaaaaaa && bbbbbbbbbbbbbbbb && cccccccccccccccc"
    setof = f"setof(mapcar x list(1 2 3) {wide})"
    assert format_source(setof, Options(width=40)).text == (
        "setof(mapcar x list(1 2 3)\n"
        "    aaaaaaaaaaaaaaaa\n"
        "    && bbbbbbbbbbbbbbbb\n"
        "    && cccccccccccccccc\n"
        ")\n"
    )
    exists = f"exists((x y) list(1 2) list(3 4) {wide})"
    assert format_source(exists, Options(width=40)).text == (
        "exists((x y) list(1 2) list(3 4)\n"
        "    aaaaaaaaaaaaaaaa\n"
        "    && bbbbbbbbbbbbbbbb\n"
        "    && cccccccccccccccc\n"
        ")\n"
    )
    call = f"foo({wide})"
    assert format_source(call, Options(width=40)).text == (
        "foo(\n    aaaaaaaaaaaaaaaa\n    && bbbbbbbbbbbbbbbb\n    && cccccccccccccccc\n)\n"
    )
    nested = f"procedure(foo() setof(mapcar x list(1 2 3) {wide}))"
    assert format_source(nested, Options(width=40)).text == (
        "procedure(foo()\n"
        "    setof(mapcar x list(1 2 3)\n"
        "        aaaaaaaaaaaaaaaa\n"
        "        && bbbbbbbbbbbbbbbb\n"
        "        && cccccccccccccccc\n"
        "    )\n"
        ")\n"
    )


def test_comments_between_binary_operands_keep_the_chain() -> None:
    source = (
        "when(forall(x lpp stringp(x))                       ; 格式正确的 lpp\n"
        "  && techGetLP(tech lpp)~>valid                     ; 工艺有效的 lpp\n"
        '  && pteIsVisible(buildString(lpp) "Layers" winId)  ; 当前显示的 lpp\n'
        "    lpps = cons(lpp lpps)\n"
        ")\n"
    )
    expected = (
        "when(forall(x lpp stringp(x))  ; 格式正确的 lpp\n"
        "    && techGetLP(tech lpp)~>valid  ; 工艺有效的 lpp\n"
        '    && pteIsVisible(buildString(lpp) "Layers" winId)  ; 当前显示的 lpp\n'
        "    lpps = cons(lpp lpps)\n"
        ")\n"
    )
    assert format_source(source).text == expected
    assert format_source(expected).text == expected


def test_assignments_align_without_blank_lines() -> None:
    source = "a = 1\nab = 2  ; ab is a variable\nabc = 33  ; abc is a variable\n"
    expected = "a   = 1\nab  = 2   ; ab is a variable\nabc = 33  ; abc is a variable\n"
    assert format_source(source).text == expected


def test_assignment_alignment_groups_break_on_blank_lines_and_other_forms() -> None:
    source = "a = 1\nab = 2\n\nc = 3\nd = 4\nfoo(1)\ne = 5\n"
    expected = "a  = 1\nab = 2\n\n\nc = 3\nd = 4\n\n\nfoo(1)\n\n\ne = 5\n"
    assert format_source(source).text == expected


def test_assignment_and_call_groups_are_separated() -> None:
    source = "a=1\nbb=22\nfoo(1 2 3)\nbar(1 2 3)\n"
    expected = "a  = 1\nbb = 22\n\n\nfoo(1 2 3)\nbar(1 2 3)\n"
    assert format_source(source).text == expected


def test_call_and_assignment_groups_are_separated() -> None:
    source = "foo(1)\nbar(2)\na=1\nbb=2\n"
    expected = "foo(1)\nbar(2)\n\n\na  = 1\nbb = 2\n"
    assert format_source(source).text == expected


def test_compound_assignment_and_call_are_separated() -> None:
    source = "a += 1\nfoo(1)\n"
    assert format_source(source).text == "a += 1\n\n\nfoo(1)\n"


def test_assignment_alignment_only_applies_at_top_level() -> None:
    source = "procedure(a()\na = 1\nab = 2  ; ab is a variable\nabc = 33  ; abc is a variable\n)\n"
    expected = (
        "procedure(a()\n"
        "    a = 1\n"
        "    ab = 2  ; ab is a variable\n"
        "    abc = 33  ; abc is a variable\n"
        ")\n"
    )
    assert format_source(source).text == expected


def test_adjacent_single_line_top_level_statements_stay_adjacent() -> None:
    source = "foo(1)\nbar(2)\nbaz(3)\n"
    assert format_source(source).text == source


def test_single_line_top_level_statements_keep_source_gap() -> None:
    source = "foo(1)\n\nbar(2)\n"
    assert format_source(source).text == "foo(1)\n\n\nbar(2)\n"


def test_multiline_top_level_statement_forces_two_blank_lines() -> None:
    source = "procedure(a()\n1\n)\nbar(2)\n"
    expected = "procedure(a()\n    1\n)\n\n\nbar(2)\n"
    assert format_source(source).text == expected


def test_multiline_string_top_level_statement_forces_two_blank_lines() -> None:
    source = 'x = "line1\nline2"\nbar(2)\n'
    assert format_source(source).text == 'x = "line1\nline2"\n\n\nbar(2)\n'


def test_wrapped_top_level_statement_forces_two_blank_lines() -> None:
    source = "foo(1 2 3)\nbar(4)\n"
    expected = "foo(\n    1 2 3\n)\n\n\nbar(4)\n"
    assert format_source(source, Options(width=9)).text == expected


def test_multiple_statements_on_one_line_are_split() -> None:
    source = "a=1 foo(1 2 3) bar(4)\n"
    assert format_source(source).text == "a = 1\n\n\nfoo(1 2 3)\nbar(4)\n"


def test_same_line_assignment_and_call_groups_are_separated_in_one_pass() -> None:
    source = "a=1\nbb=22 foo(1 2 3)\nbar(1 2 3)\n"
    expected = "a  = 1\nbb = 22\n\n\nfoo(1 2 3)\nbar(1 2 3)\n"
    once = format_source(source).text
    assert once == expected
    assert format_source(once).text == once


def test_same_line_single_line_call_before_multiline_form_gets_gap() -> None:
    source = "foo(1) if(a\nthen\nb\nelse\nc\n)\n"
    expected = "foo(1)\n\n\nif(a\nthen\n    b\nelse\n    c\n)\n"
    once = format_source(source).text
    assert once == expected
    assert format_source(once).text == once


def test_statement_after_multiline_form_on_same_line_gets_two_blank_lines() -> None:
    source = "foo(\n12345\n67890\n) bar(3)\n"
    assert format_source(source, Options(width=10)).text == (
        "foo(\n    12345\n    67890\n)\n\n\nbar(3)\n"
    )


def test_end_marker_is_appended_by_default() -> None:
    assert format_source("foo(1)\n", end_marker=True).text == "foo(1)\n\n\n; END\n"


def test_end_marker_is_idempotent() -> None:
    source = "foo(1)\n\n\n; END\n"
    assert format_source(source, end_marker=True).text == source


def test_end_marker_can_be_disabled() -> None:
    categories = frozenset(CATEGORIES) - {"end-marker"}
    assert (
        format_source("foo(1)\n", Options(categories=categories), end_marker=True).text
        == "foo(1)\n"
    )


def test_end_marker_skips_empty_input() -> None:
    assert format_source("", end_marker=True).text == ""


def test_top_level_assignment_groups_use_two_blank_lines_after_source_gap() -> None:
    source = "a = 1\nb = 2\n\nc = 3\n"
    assert format_source(source).text == "a = 1\nb = 2\n\n\nc = 3\n"


def test_adjacent_assignments_stay_adjacent() -> None:
    source = "a = 1\nb = 2\nc = 3\n"
    assert format_source(source).text == source


def test_top_level_comment_group_keeps_attached_statement() -> None:
    source = "foo(1)\n; doc\nbar(2)\n"
    assert format_source(source).text == "foo(1)\n\n\n; doc\nbar(2)\n"


def test_top_level_leading_comment_is_separated_from_first_statement() -> None:
    source = "; head\nfoo(1)\n"
    assert format_source(source).text == "; head\nfoo(1)\n"


def test_top_level_comment_group_gets_two_blank_lines_before() -> None:
    source = "foo(1)\n; doc\n; more\nbar(2)\n"
    assert format_source(source).text == "foo(1)\n\n\n; doc\n; more\nbar(2)\n"


def test_top_level_comment_groups_keep_two_blank_lines_between() -> None:
    source = "foo(1)\n; doc\n\n; more\nbar(2)\n"
    assert format_source(source).text == "foo(1)\n\n\n; doc\n\n\n; more\nbar(2)\n"


def test_top_level_comment_to_statement_keeps_two_blank_lines_when_source_has_gap() -> None:
    source = "foo(1)\n; doc\n\nbar(2)\n"
    assert format_source(source).text == "foo(1)\n\n\n; doc\n\n\nbar(2)\n"


def test_block_comment_group_gets_one_blank_line_before() -> None:
    source = "procedure(f()\nfoo(1 2 3)\n; doc\n; more\nbar(4 5 6)\n)\n"
    assert format_source(source).text == (
        "procedure(f()\n    foo(1 2 3)\n\n    ; doc\n    ; more\n    bar(4 5 6)\n)\n"
    )


def test_block_comment_groups_keep_one_blank_line_between() -> None:
    source = "procedure(f()\nfoo(1)\n; doc\n\n; more\nbar(2)\n)\n"
    assert format_source(source).text == (
        "procedure(f()\n    foo(1)\n\n    ; doc\n\n    ; more\n    bar(2)\n)\n"
    )


def test_inline_comment_spacing_is_normalized() -> None:
    assert format_source("foo(1)     ;    note   \n").text == "foo(1)  ; note\n"
    assert format_source("foo(1) ;\n").text == "foo(1)  ;\n"


def test_long_standalone_comment_is_not_wrapped() -> None:
    comment = "; +" + "-" * 60 + "+"
    source = comment + "\n"
    assert format_source(source, Options(width=20)).text == source


def test_long_comment_inside_block_is_not_wrapped() -> None:
    comment = "; " + "-" * 80
    source = "procedure(a()\n" + comment + "\n)\n"
    expected = "procedure(a()\n    " + comment + "\n)\n"
    assert format_source(source, Options(width=20)).text == expected


def test_long_trailing_comment_is_not_wrapped() -> None:
    source = "foo(1)  ; " + "-" * 80 + "\n"
    assert format_source(source, Options(width=20)).text == source


def test_long_trailing_comment_does_not_wrap_call() -> None:
    source = "foo(1 2 3)  ; " + "-" * 80 + "\n"
    assert format_source(source, Options(width=20)).text == source


def test_assignment_comments_align_semicolons() -> None:
    source = "a = 1 ; a\nab = 22 ;  b\nabc = 333 ;\n"
    assert format_source(source).text == ("a   = 1    ; a\nab  = 22   ; b\nabc = 333  ;\n")


def test_comment_blank_line_requires_blank_lines_category() -> None:
    categories = frozenset(CATEGORIES) - {"blank-lines"}
    source = "foo(1)\n; doc\nbar(2)\n"
    assert format_source(source, Options(categories=categories)).text == source


def test_top_level_comment_keeps_two_blank_lines_when_source_has_gap() -> None:
    source = "foo(1)\n\n; doc\nbar(2)\n"
    assert format_source(source).text == "foo(1)\n\n\n; doc\nbar(2)\n"
    source = "foo(1)\n\n\n\n; doc\nbar(2)\n"
    assert format_source(source).text == "foo(1)\n\n\n; doc\nbar(2)\n"


def test_nested_statements_keep_single_blank_lines() -> None:
    source = "procedure(a()\nfoo(1)\nbar(2)\n)\n"
    assert format_source(source).text == "procedure(a()\n    foo(1)\n    bar(2)\n)\n"


def test_assignment_alignment_can_be_disabled() -> None:
    cats = frozenset(CATEGORIES) - {"align-assignments"}
    source = "a = 1\nabc = 33\n"
    assert format_source(source, Options(categories=cats)).text == source


def test_assignment_alignment_yields_to_line_width() -> None:
    source = "a = 1  ; x\nabc = 333  ; y\n"
    assert format_source(source, Options(width=13)).text == source


def test_top_level_comment_stays_with_following_definition() -> None:
    source = "procedure(a()\n1\n)\n\n; doc\nprocedure(b()\n2\n)\n"
    expected = "procedure(a()\n    1\n)\n\n\n; doc\nprocedure(b()\n    2\n)\n"
    assert format_source(source).text == expected

from skfmt.formatter import _canonical_without_opaque, _parse


def canon(source: str) -> str:
    _, root, _, _ = _parse(source)
    return _canonical_without_opaque(root)


def test_s_style_call_is_normalised_to_c_structure() -> None:
    assert canon("(foo a b)") == "(foo a b)"
    assert canon("foo(a b)") == "(foo a b)"


def test_cond_clause_stays_a_list_but_inside_calls_convert() -> None:
    assert canon("(cond ((foo a) (bar b)) (t nil))") == ("(cond ((foo a) (bar b)) (t nil))")


def test_yc_error_case_clause_is_parsed_like_case() -> None:
    assert canon("(ycErrorCase e ((A B) (foo a)) (t (bar b)))") == (
        "(ycErrorCase e ((A B) (foo a)) (t (bar b)))"
    )


def test_let_binding_values_are_code() -> None:
    assert canon("(let (x) (foo x))") == "(let (x) (foo x))"


def test_unknown_macro_arguments_are_not_converted() -> None:
    assert canon("(myMacro (a b))") == "(myMacro (a b))"


def test_infix_and_grouped_expressions() -> None:
    assert canon("a + b * c") == "(+ a (* b c))"
    assert canon("(a + b)") == "(group (+ a b))"
    assert canon("!(a && b)") == "(! (group (&& a b)))"
    assert canon("a&&b") == "(&& a b)"
    assert canon("a+b*c") == "(+ a (* b c))"
    assert canon("a&&b&&c") == "(&& (&& a b) c)"
    assert canon("!(a&&b)") == "(! (group (&& a b)))"
    assert canon("a~>b") == "(~> a b)"
    assert canon("a -> b") == "(-> a b)"
    assert canon("g_err->context()") == "(-> g_err (context))"


def test_argument_list_keeps_leading_signed_operands() -> None:
    assert canon("foo(a +b)") == "(foo a (+ b))"
    assert canon("foo(2 -3)") == "(foo 2 (- 3))"
    assert canon("foo(a - b)") == "(foo (- a b))"
    assert canon("if(a <= b -c d)") == "(if (<= a b) (- c) d)"
    assert canon('if(_Code(tok 1) == 45 -atof("inf") atof("inf"))') == (
        '(if (== (_Code tok 1) 45) (- (atof "inf")) (atof "inf"))'
    )


def test_bitfield_forms_are_preserved() -> None:
    assert canon("x<7:4>") == "x<7:4>"
    assert canon("x<7:4> = 0b1010") == "(= x<7:4> 0b1010)"
    assert canon("(x + 4)<4:3>") == "(<4:3> (group (+ x 4)))"


def test_attached_operators_are_not_split_in_quoted_data() -> None:
    assert canon("'a&&b") == "(' a&&b)"
    assert canon("'a || b") == "(|| (' a) b)"


def test_operator_headed_forms_are_opaque() -> None:
    _, _, warnings, opaque = _parse("(+ a b)")
    assert warnings and opaque
    _, _, warnings, opaque = _parse("+(a b)")
    assert warnings and opaque

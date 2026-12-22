from skfmt import format_source

FORMS = {
    "c-call": ("foo(a b)", "foo(a b)\n"),
    "s-call": ("(foo a b)", "foo(a b)\n"),
    "group": ("(a + b)", "(a + b)\n"),
    "putprop": ("a~>b", "a~>b\n"),
    "tight-access": ("car(g_edge)->x()", "car(g_edge)->x()\n"),
    "reader-eval-assignment": ("x=#.command", "x = #.command\n"),
    "reader-eval-call": ("x=#.(foo a)", "x = #.foo(a)\n"),
    "quote-assignment": ("x='foo", "x = 'foo\n"),
    "unquote-assignment": ("x=,foo", "x = ,foo\n"),
    "splice-assignment": ("x=,@foo", "x = ,@foo\n"),
    "cond": (
        "(cond ((foo a) (bar b)) (t nil))",
        "cond(\n    (foo(a) bar(b))\n    (t nil)\n)\n",
    ),
    "case": (
        'case(x\n("a" 1)\n("bb" 2)\n(t 3)\n)',
        'case(x\n    ("a"  1)\n    ("bb" 2)\n    (t    3)\n)\n',
    ),
    "ycErrorCase": (
        "ycErrorCase(err\n"
        "(ycException::IOError\ngetMessage(err)\n)\n"
        '((ycException::ValueError ycException::TypeError) "value-or-type")\n'
        '(t "other")\n'
        ")",
        "ycErrorCase(err\n"
        "    (ycException::IOError getMessage(err))\n"
        '    ((ycException::ValueError ycException::TypeError) "value-or-type")\n'
        '    (t "other")\n'
        ")\n",
    ),
    "inScheme-inline": ("foo(inScheme(short_command))", "foo(inScheme(short_command))\n"),
    "inSkill-inline": ("foo(inSkill(short_command))", "foo(inSkill(short_command))\n"),
    "inScheme-block": ("inScheme(short_command)", "inScheme(\nshort_command\n)\n"),
    "inSkill-block": ("inSkill(short_command)", "inSkill(\nshort_command\n)\n"),
    "ycTry-handler-inline": (
        "ycTry(foo(1 2 3) ?except bar(4 5 6))",
        "ycTry(\n    foo(1 2 3)\n    ?except bar(4 5 6)\n)\n",
    ),
    "ycTry-s-style": (
        "(ycTry (foo 1) ?except (bar 2))",
        "ycTry(\n    foo(1)\n    ?except bar(2)\n)\n",
    ),
    "ycTry-handler-brace": (
        "ycTry(foo(1) ?except {bar(2) baz(3)})",
        "ycTry(\n    foo(1)\n    ?except {\n        bar(2)\n        baz(3)\n    }\n)\n",
    ),
    "ycTry-handler-block": (
        "ycTry(foo(1) ?except let((a) a = 1))",
        "ycTry(\n    foo(1)\n    ?except let((a)\n        a = 1\n    )\n)\n",
    ),
    "ycTry-handler-dispatch": (
        "ycTry(foo(1) ?except(e) ycErrorCase(e (A 1) (t 2)))",
        "ycTry(\n    foo(1)\n    ?except(e) ycErrorCase(e\n"
        "        (A 1)\n        (t 2)\n    )\n)\n",
    ),
    "ycTry-handler-sugar": (
        "ycTry(foo(1) ?except a b ?finally c d)",
        "ycTry(\n    foo(1)\n    ?except {\n        a\n        b\n    }\n"
        "    ?finally {\n        c\n        d\n    }\n)\n",
    ),
    "ycWith": (
        "ycWith(p makeInstance('WithOk) foo(1 2 3) bar(4))",
        "ycWith(p makeInstance('WithOk)\n    foo(1 2 3)\n    bar(4)\n)\n",
    ),
    "space-separated-forms": ("foo (a)", "foo\na()\n"),
    "non-callable-head": ("( 1  2 )", "(1 2)\n"),
    "spaced-bitfield": ("x <3>", "x<3>\n"),
    "let": ("let((len i)\nlen = 1\n)", "let((len i)\n    len = 1\n)\n"),
    "errset": ("errset(\n(foo a)\nnil\n)", "errset(foo(a) nil)\n"),
    "if-then-else": (
        "if(ca == cb\nthen\ni++\nelse\na = 1\n)",
        "if(ca == cb\nthen\n    i++\nelse\n    a = 1\n)\n",
    ),
    "unknown-macro": ("(myMacro (a b))", "myMacro((a b))\n"),
}


def test_documented_forms_match_implementation() -> None:
    for name, (source, expected) in FORMS.items():
        assert format_source(source).text == expected, name

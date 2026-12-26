from pathlib import Path
from textwrap import dedent

from slopo.indexing.parsing.lang.dart import parse
from slopo.indexing.parsing.registry import get_parser, supported_extensions
from slopo.result.report.markdown.shared import lang_tag

from .conftest import unit_at_line

FIXTURES = Path(__file__).parent / "fixtures" / "dart"


def test_dart_is_registered_and_has_markdown_lang_tag():
    assert ".dart" in supported_extensions()
    assert get_parser(Path("example.dart")) is parse
    assert lang_tag("lib/example.dart") == "dart"


def test_extracts_top_level_and_class_members_and_skips_abstract():
    units = parse((FIXTURES / "Example.dart").read_bytes())

    add = unit_at_line(units, 2)
    assert add.end_line == 5
    assert add.kind == "function"
    assert add.context == "int add(int a, int b)"
    assert add.body == dedent(
        """\
        {

          return a + b;
        }"""
    )
    assert add.body_node_count > 0

    # Abstract declaration at line 8 must not be extracted.
    assert not any(u.start_line == 8 for u in units)

    ctor = unit_at_line(units, 14)
    assert ctor.end_line == 16
    assert ctor.kind == "function"
    assert ctor.context == "Calculator(this.factor)"
    assert ctor.body == "{\n  print(factor);\n}"

    getter = unit_at_line(units, 18)
    assert getter.end_line == 18
    assert getter.kind == "function"
    assert getter.context == "int get current =>"
    assert getter.body == "factor"

    setter = unit_at_line(units, 20)
    assert setter.end_line == 22
    assert setter.kind == "function"
    assert setter.context == "set current(int value)"
    assert setter.body == "{\n  print(value);\n}"

    factory = unit_at_line(units, 24)
    assert factory.end_line == 24
    assert factory.kind == "function"
    assert factory.context == "factory Calculator.unit() =>"
    assert factory.body == "Calculator(1)"

    compute = unit_at_line(units, 27)
    assert compute.end_line == 27
    assert compute.kind == "function"
    assert compute.context == "int compute(int x) =>"
    assert compute.body == "x * factor"

    # Method signatures must not be double-extracted.
    assert sum(1 for u in units if u.start_line == 27) == 1


def test_extracts_local_function_closures_and_nested_blocks():
    units = parse((FIXTURES / "Example.dart").read_bytes())

    local_step = unit_at_line(units, 31)
    assert local_step.end_line == 39
    assert local_step.kind == "function"
    assert local_step.context == "int localStep(int n)"

    # Blocks nested inside local function (lambda_expression) must be extracted.
    if_block = unit_at_line(units, 32)
    assert if_block.kind == "block"
    assert if_block.context == "if (n > 0)"
    assert if_block.body == "{\n  return n - 1;\n}"

    else_if_block = unit_at_line(units, 34)
    assert else_if_block.kind == "block"
    assert else_if_block.context == "if (n == 0)"
    assert else_if_block.body == "{\n  return 0;\n}"

    else_block = unit_at_line(units, 36)
    assert else_block.kind == "block"
    assert else_block.context == "else"
    assert else_block.body == "{\n  return -n;\n}"

    arrow = unit_at_line(units, 41)
    assert arrow.kind == "function"
    assert arrow.context == "final arrow = (int v) =>"
    assert arrow.body == "v * 2"

    block_closure = unit_at_line(units, 42)
    assert block_closure.kind == "function"
    assert block_closure.context == "final blockClosure = (int v) async"

    # Loop block nested inside closure (function_expression) must be extracted.
    for_block = unit_at_line(units, 43)
    assert for_block.kind == "block"
    assert for_block.context == "for (var i = 0; i < v; i++)"
    assert for_block.body == "{\n  print(i);\n}"


def test_extracts_loops_try_catch_finally_and_switch_blocks():
    units = parse((FIXTURES / "Example.dart").read_bytes())

    while_block = unit_at_line(units, 49)
    assert while_block.kind == "block"
    assert while_block.context == "while (limit > 0)"

    do_block = unit_at_line(units, 53)
    assert do_block.kind == "block"
    assert do_block.context == "do"

    try_block = unit_at_line(units, 57)
    assert try_block.kind == "block"
    assert try_block.context == "try"

    on_catch = unit_at_line(units, 59)
    assert on_catch.kind == "block"
    assert on_catch.context == "on FormatException catch (e)"

    bare_catch = unit_at_line(units, 62)
    assert bare_catch.kind == "block"
    assert bare_catch.context == "catch (e, s)"

    finally_block = unit_at_line(units, 65)
    assert finally_block.kind == "block"
    assert finally_block.context == "finally"

    case_one = unit_at_line(units, 72)
    assert case_one.kind == "block"
    assert case_one.context == "case 1:"
    assert case_one.body == 'return "one";'

    default_case = unit_at_line(units, 74)
    assert default_case.kind == "block"
    assert default_case.context == "default:"
    assert default_case.body == 'return "other";'


def test_comments_do_not_change_dart_body_hash_or_node_count():
    plain = parse(b"int add(int a, int b) {\n  return a + b;\n}\n")[0]
    commented = parse(
        b"/// Adds values.\nint add(int a, int b) {\n  // Sum.\n  return a + b;\n}\n"
    )[0]

    assert plain.body_node_count == commented.body_node_count
    assert plain.body_hash == commented.body_hash


def test_replaces_invalid_utf8_bytes_and_extracts_dart_function():
    units = parse(b'String greet() {\n  return "a\xffb";\n}\n')

    greet = unit_at_line(units, 1)
    assert greet.context == "String greet()"
    assert greet.body == '{\n  return "a\ufffdb";\n}'


def test_extracts_top_level_getter_and_setter():
    units = parse(b"int get top => 1;\nset top(int v) {\n  print(v);\n}\n")

    assert len(units) == 2
    assert units[0].context == "int get top =>"
    assert units[0].body == "1"
    assert units[1].context == "set top(int v)"
    assert units[1].body == "{\n  print(v);\n}"

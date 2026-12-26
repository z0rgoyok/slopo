import tree_sitter_dart
from tree_sitter import Language, Node, Parser

from slopo.indexing.parsing.base import CodeUnit, hash_body, normalize_indents, to_utf8
from slopo.indexing.parsing.comments import strip_comments

_LANGUAGE = Language(tree_sitter_dart.language())
_PARSER = Parser(_LANGUAGE)

_COMMENT_TYPES = {"comment", "documentation_comment"}
_TOP_LEVEL_SIGNATURES = {"function_signature", "getter_signature", "setter_signature"}
_LOOP_TYPES = {"for_statement", "while_statement", "do_statement"}
_BINDING_PARENTS = {
    "initialized_variable_definition",
    "static_final_declaration",
    "assignment_expression",
}


def parse(source: bytes) -> list[CodeUnit]:
    stripped = strip_comments(to_utf8(source), _PARSER, _should_strip)
    tree = _PARSER.parse(stripped)
    units: list[CodeUnit] = []
    _collect_units(tree.root_node, stripped, units)
    normalize_indents(units)
    return units


def _should_strip(node: Node) -> bool:
    return node.type in _COMMENT_TYPES


def _collect_units(node: Node, source: bytes, units: list[CodeUnit]) -> None:
    unit = _function_unit(node, source)
    if unit is not None:
        units.append(unit)
    for context, start, body_nodes in _block_entries(node, source):
        units.append(_block_unit(context, start, body_nodes, source))
    for child in node.children:
        _collect_units(child, source, units)


def _function_unit(node: Node, source: bytes) -> CodeUnit | None:
    if node.type == "method_signature" or (
        node.type in _TOP_LEVEL_SIGNATURES
        and (node.parent is None or node.parent.type != "method_signature")
    ):
        body_wrapper = node.next_named_sibling
        if body_wrapper is None or body_wrapper.type != "function_body":
            return None
        return _build_function_unit(node, node, body_wrapper, source)

    if node.type == "function_expression":
        body_wrapper = _child_of_type(node, "function_expression_body")
        if body_wrapper is None:
            return None
        anchor = _closure_anchor(node)
        return _build_function_unit(anchor, node, body_wrapper, source)

    return None


def _build_function_unit(
    context_start: Node,
    start_node: Node,
    body_wrapper: Node,
    source: bytes,
) -> CodeUnit | None:
    block = _child_of_type(body_wrapper, "block")
    if block is not None:
        body_nodes = [block]
    else:
        body_nodes = _arrow_expression_nodes(body_wrapper)
        if not body_nodes:
            return None

    first = body_nodes[0]
    last = body_nodes[-1]
    body = source[first.start_byte : last.end_byte].decode()
    context = source[context_start.start_byte : first.start_byte].decode().strip()
    return CodeUnit(
        body=body,
        start_line=start_node.start_point[0] + 1,
        end_line=last.end_point[0] + 1,
        body_node_count=sum(_count_named_nodes(n) for n in body_nodes),
        body_hash=hash_body(body),
        kind="function",
        context=context or None,
    )


def _arrow_expression_nodes(body_wrapper: Node) -> list[Node]:
    arrow_idx = next(
        (i for i, c in enumerate(body_wrapper.children) if c.type == "=>"),
        None,
    )
    if arrow_idx is None:
        return []
    return [c for c in body_wrapper.children[arrow_idx + 1 :] if c.is_named]


def _closure_anchor(node: Node) -> Node:
    parent = node.parent
    if parent is not None and parent.type in _BINDING_PARENTS:
        return parent
    return node


def _block_entries(node: Node, source: bytes) -> list[tuple[str, Node, list[Node]]]:
    if node.type == "if_statement":
        return _if_entries(node, source)
    if node.type in _LOOP_TYPES:
        return _loop_entries(node, source)
    if node.type == "try_statement":
        return _try_entries(node, source)
    if node.type == "switch_statement":
        return _switch_entries(node, source)
    return []


def _if_entries(node: Node, source: bytes) -> list[tuple[str, Node, list[Node]]]:
    entries: list[tuple[str, Node, list[Node]]] = []
    else_token: Node | None = None
    for child in node.children:
        if child.type == "else":
            else_token = child
        elif child.type == "block":
            if else_token is None:
                entries.append((_header(node, child, source), node, [child]))
            else:
                entries.append(("else", else_token, [child]))
    return entries


def _loop_entries(node: Node, source: bytes) -> list[tuple[str, Node, list[Node]]]:
    block = _child_of_type(node, "block")
    if block is None:
        return []
    return [(_header(node, block, source), node, [block])]


def _try_entries(node: Node, source: bytes) -> list[tuple[str, Node, list[Node]]]:
    entries: list[tuple[str, Node, list[Node]]] = []
    clause_start: Node | None = None
    seen_try_block = False
    for child in node.children:
        if not seen_try_block and child.type == "block":
            entries.append(("try", node, [child]))
            seen_try_block = True
        elif child.type in {"on", "catch_clause"}:
            if clause_start is None:
                clause_start = child
        elif seen_try_block and child.type == "block" and clause_start is not None:
            entries.append((_header(clause_start, child, source), clause_start, [child]))
            clause_start = None
        elif child.type == "finally_clause":
            finally_block = _child_of_type(child, "block")
            if finally_block is not None:
                entries.append(("finally", child, [finally_block]))
    return entries


def _switch_entries(node: Node, source: bytes) -> list[tuple[str, Node, list[Node]]]:
    switch_block = _child_of_type(node, "switch_block")
    if switch_block is None:
        return []
    entries: list[tuple[str, Node, list[Node]]] = []
    for case in switch_block.children:
        if case.type not in {"switch_statement_case", "switch_statement_default"}:
            continue
        colon = next((i for i, c in enumerate(case.children) if c.type == ":"), None)
        if colon is None:
            continue
        statements = [c for c in case.children[colon + 1 :] if c.is_named]
        if statements:
            entries.append((_header(case, statements[0], source), case, statements))
    return entries


def _header(start: Node, body: Node, source: bytes) -> str:
    return source[start.start_byte : body.start_byte].decode().strip()


def _block_unit(
    context: str, start: Node, body_nodes: list[Node], source: bytes
) -> CodeUnit:
    body = source[body_nodes[0].start_byte : body_nodes[-1].end_byte].decode()
    return CodeUnit(
        body=body,
        start_line=start.start_point[0] + 1,
        end_line=body_nodes[-1].end_point[0] + 1,
        body_node_count=sum(_count_named_nodes(n) for n in body_nodes),
        body_hash=hash_body(body),
        kind="block",
        context=context,
    )


def _child_of_type(node: Node, type_: str) -> Node | None:
    return next((c for c in node.children if c.type == type_), None)


def _count_named_nodes(node: Node) -> int:
    count = 1 if node.is_named else 0
    for child in node.children:
        count += _count_named_nodes(child)
    return count

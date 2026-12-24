from pathlib import Path

import tree_sitter_javascript as ts_js
import tree_sitter_python as ts_python
import tree_sitter_typescript as ts_ts
from tree_sitter import Language, Node, Parser

from app.services.intelligence.models import (
    FileParseResult,
    ParsedCall,
    ParsedImport,
    ParsedInheritance,
    ParsedSymbol,
)

PARSER_VERSION = "tree-sitter-0.27-py-js-ts-v1"

_PY_LANGUAGE = Language(ts_python.language())
_JS_LANGUAGE = Language(ts_js.language())
_TS_LANGUAGE = Language(ts_ts.language_typescript())
_TSX_LANGUAGE = Language(ts_ts.language_tsx())


def _node_text(source_bytes: bytes, node: Node | None) -> str:
    if node is None:
        return ""
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _module_prefix(file_path: str) -> str:
    p = Path(file_path)
    parts = list(p.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else p.stem


def _first_line(text: str) -> str:
    line = text.splitlines()[0].strip() if text else ""
    return line[:200]


def _extract_python_docstring(source_bytes: bytes, body_node: Node | None) -> str | None:
    if body_node is None or not body_node.named_children:
        return None
    first = body_node.named_children[0]
    if first.type == "expression_statement" and first.named_children:
        inner = first.named_children[0]
        if inner.type == "string":
            raw = _node_text(source_bytes, inner).strip()
            for quote in ('"""', "'''", '"', "'"):
                if raw.startswith(quote) and raw.endswith(quote) and len(raw) >= 2 * len(quote):
                    return raw[len(quote) : -len(quote)].strip()
            return raw
    return None


class BaseLanguageParser:
    """Base interface for extensible Tree-sitter AST parsers."""

    language_name: str = ""

    def parse(self, file_path: str, content: str) -> FileParseResult:
        raise NotImplementedError


class PythonTreeSitterParser(BaseLanguageParser):
    """Tree-sitter parser for Python source files."""

    language_name = "Python"

    def __init__(self) -> None:
        self._parser = Parser(_PY_LANGUAGE)

    def parse(self, file_path: str, content: str) -> FileParseResult:
        source_bytes = content.encode("utf-8", errors="replace")
        tree = self._parser.parse(source_bytes)
        root = tree.root_node
        mod_prefix = _module_prefix(file_path)

        symbols: list[ParsedSymbol] = []
        imports: list[ParsedImport] = []
        calls: list[ParsedCall] = []
        inheritances: list[ParsedInheritance] = []

        def visit_calls(node: Node, caller_qname: str) -> None:
            for child in node.children:
                if child.type == "call":
                    func_node = child.child_by_field_name("function")
                    callee = _node_text(source_bytes, func_node).strip()
                    if callee:
                        calls.append(
                            ParsedCall(
                                caller_qualified_name=caller_qname,
                                callee_name=callee,
                                line_number=child.start_point[0] + 1,
                            )
                        )
                        symbols.append(
                            ParsedSymbol(
                                symbol_name=callee.split(".")[-1],
                                qualified_name=callee,
                                symbol_type="reference",
                                parent_symbol=caller_qname,
                                start_line=child.start_point[0] + 1,
                                end_line=child.end_point[0] + 1,
                            )
                        )
                if child.type not in {"function_definition", "class_definition"}:
                    visit_calls(child, caller_qname)

        def handle_function(
            node: Node, parent_class: str | None, start_override: int | None
        ) -> None:
            name_node = node.child_by_field_name("name")
            fn_name = _node_text(source_bytes, name_node).strip()
            if not fn_name:
                return
            body = node.child_by_field_name("body")
            qname = (
                f"{mod_prefix}.{parent_class}.{fn_name}"
                if parent_class
                else f"{mod_prefix}.{fn_name}"
            )
            start_line = start_override or (node.start_point[0] + 1)
            end_line = node.end_point[0] + 1
            sig_line = _first_line(_node_text(source_bytes, node))
            symbols.append(
                ParsedSymbol(
                    symbol_name=fn_name,
                    qualified_name=qname,
                    symbol_type="method" if parent_class else "function",
                    parent_symbol=parent_class,
                    start_line=start_line,
                    end_line=end_line,
                    signature=sig_line,
                    docstring=_extract_python_docstring(source_bytes, body),
                )
            )
            if body is not None:
                visit_calls(body, qname)

        def handle_class(node: Node, start_override: int | None) -> None:
            name_node = node.child_by_field_name("name")
            cls_name = _node_text(source_bytes, name_node).strip()
            if not cls_name:
                return
            qname = f"{mod_prefix}.{cls_name}"
            body = node.child_by_field_name("body")
            start_line = start_override or (node.start_point[0] + 1)
            end_line = node.end_point[0] + 1
            symbols.append(
                ParsedSymbol(
                    symbol_name=cls_name,
                    qualified_name=qname,
                    symbol_type="class",
                    parent_symbol=None,
                    start_line=start_line,
                    end_line=end_line,
                    signature=_first_line(_node_text(source_bytes, node)),
                    docstring=_extract_python_docstring(source_bytes, body),
                )
            )
            superclasses = node.child_by_field_name("superclasses")
            if superclasses is not None:
                for arg in superclasses.named_children:
                    if arg.type in {"identifier", "attribute"}:
                        base_name = _node_text(source_bytes, arg).strip()
                        if base_name:
                            inheritances.append(
                                ParsedInheritance(
                                    class_qualified_name=qname,
                                    base_name=base_name,
                                    line_number=arg.start_point[0] + 1,
                                )
                            )
            if body is not None:
                for member in body.named_children:
                    if member.type == "function_definition":
                        handle_function(member, cls_name, None)
                    elif member.type == "decorated_definition":
                        inner = member.child_by_field_name("definition")
                        if inner and inner.type == "function_definition":
                            handle_function(inner, cls_name, member.start_point[0] + 1)

        def walk_top(node: Node) -> None:
            for child in node.named_children:
                if child.type == "import_statement":
                    raw = _node_text(source_bytes, child).strip()
                    line_no = child.start_point[0] + 1
                    for name_child in child.named_children:
                        mod_name = _node_text(source_bytes, name_child).strip()
                        if mod_name:
                            base_mod = mod_name.split(" as ")[0].strip()
                            imports.append(
                                ParsedImport(
                                    module_name=base_mod,
                                    imported_names=[base_mod],
                                    line_number=line_no,
                                    raw_statement=raw,
                                )
                            )
                            symbols.append(
                                ParsedSymbol(
                                    symbol_name=base_mod.split(".")[-1],
                                    qualified_name=base_mod,
                                    symbol_type="import",
                                    parent_symbol=None,
                                    start_line=line_no,
                                    end_line=child.end_point[0] + 1,
                                    signature=raw[:200],
                                )
                            )
                elif child.type == "import_from_statement":
                    raw = _node_text(source_bytes, child).strip()
                    line_no = child.start_point[0] + 1
                    mod_node = child.child_by_field_name("module_name")
                    mod_name = _node_text(source_bytes, mod_node).strip()
                    imported: list[str] = []
                    for named in child.named_children:
                        if named == mod_node:
                            continue
                        txt = _node_text(source_bytes, named).strip()
                        if txt:
                            imported.append(txt.split(" as ")[0].strip())
                    target_mod = mod_name or "."
                    imports.append(
                        ParsedImport(
                            module_name=target_mod,
                            imported_names=imported,
                            line_number=line_no,
                            raw_statement=raw,
                        )
                    )
                    for imp_name in imported or [target_mod]:
                        symbols.append(
                            ParsedSymbol(
                                symbol_name=imp_name.split(".")[-1],
                                qualified_name=f"{target_mod}.{imp_name}" if mod_name else imp_name,
                                symbol_type="import",
                                parent_symbol=None,
                                start_line=line_no,
                                end_line=child.end_point[0] + 1,
                                signature=raw[:200],
                            )
                        )
                elif child.type == "function_definition":
                    handle_function(child, None, None)
                elif child.type == "class_definition":
                    handle_class(child, None)
                elif child.type == "decorated_definition":
                    inner = child.child_by_field_name("definition")
                    if inner is not None:
                        if inner.type == "function_definition":
                            handle_function(inner, None, child.start_point[0] + 1)
                        elif inner.type == "class_definition":
                            handle_class(inner, child.start_point[0] + 1)
                elif child.type in {
                    "try_statement",
                    "except_clause",
                    "finally_clause",
                    "if_statement",
                    "elif_clause",
                    "else_clause",
                    "with_statement",
                    "block",
                }:
                    walk_top(child)
                else:
                    visit_calls(child, f"{mod_prefix}.<module>")

        walk_top(root)
        return FileParseResult(
            file_path=file_path,
            language=self.language_name,
            has_syntax_errors=root.has_error,
            symbols=symbols,
            imports=imports,
            calls=calls,
            inheritances=inheritances,
        )


class JSTSBaseParser(BaseLanguageParser):
    """Tree-sitter parser for JavaScript, TypeScript, and TSX files."""

    def __init__(self, language_name: str, ts_language: Language) -> None:
        self.language_name = language_name
        self._parser = Parser(ts_language)

    def parse(self, file_path: str, content: str) -> FileParseResult:
        source_bytes = content.encode("utf-8", errors="replace")
        tree = self._parser.parse(source_bytes)
        root = tree.root_node
        mod_prefix = _module_prefix(file_path)

        symbols: list[ParsedSymbol] = []
        imports: list[ParsedImport] = []
        calls: list[ParsedCall] = []
        inheritances: list[ParsedInheritance] = []

        def visit_calls(node: Node, caller_qname: str) -> None:
            for child in node.children:
                if child.type == "call_expression":
                    fn_node = child.child_by_field_name("function")
                    callee = _node_text(source_bytes, fn_node).strip()
                    if callee:
                        calls.append(
                            ParsedCall(
                                caller_qualified_name=caller_qname,
                                callee_name=callee,
                                line_number=child.start_point[0] + 1,
                            )
                        )
                        symbols.append(
                            ParsedSymbol(
                                symbol_name=callee.split(".")[-1],
                                qualified_name=callee,
                                symbol_type="reference",
                                parent_symbol=caller_qname,
                                start_line=child.start_point[0] + 1,
                                end_line=child.end_point[0] + 1,
                            )
                        )
                if child.type not in {
                    "function_declaration",
                    "class_declaration",
                    "method_definition",
                }:
                    visit_calls(child, caller_qname)

        def handle_class_or_interface(node: Node, is_interface: bool) -> None:
            name_node = node.child_by_field_name("name")
            cls_name = _node_text(source_bytes, name_node).strip()
            if not cls_name:
                return
            qname = f"{mod_prefix}.{cls_name}"
            symbols.append(
                ParsedSymbol(
                    symbol_name=cls_name,
                    qualified_name=qname,
                    symbol_type="interface" if is_interface else "class",
                    parent_symbol=None,
                    start_line=node.start_point[0] + 1,
                    end_line=node.end_point[0] + 1,
                    signature=_first_line(_node_text(source_bytes, node)),
                )
            )
            for child in node.named_children:
                if child.type in {"class_heritage", "extends_clause", "implements_clause"}:
                    raw_heritage = _node_text(source_bytes, child)
                    cleaned_heritage = (
                        raw_heritage.replace("extends", " ")
                        .replace("implements", " ")
                        .replace(",", " ")
                    )
                    for token in cleaned_heritage.split():
                        clean = token.split("<")[0].strip()
                        if clean and clean.isidentifier():
                            inheritances.append(
                                ParsedInheritance(
                                    class_qualified_name=qname,
                                    base_name=clean,
                                    line_number=child.start_point[0] + 1,
                                )
                            )
            body = node.child_by_field_name("body")
            if body is not None:
                for member in body.named_children:
                    if member.type == "method_definition":
                        m_name = _node_text(
                            source_bytes, member.child_by_field_name("name")
                        ).strip()
                        if not m_name:
                            continue
                        mqname = f"{qname}.{m_name}"
                        symbols.append(
                            ParsedSymbol(
                                symbol_name=m_name,
                                qualified_name=mqname,
                                symbol_type="method",
                                parent_symbol=cls_name,
                                start_line=member.start_point[0] + 1,
                                end_line=member.end_point[0] + 1,
                                signature=_first_line(_node_text(source_bytes, member)),
                            )
                        )
                        m_body = member.child_by_field_name("body")
                        if m_body is not None:
                            visit_calls(m_body, mqname)

        def handle_node(node: Node) -> None:
            if node.type == "export_statement":
                for inner in node.named_children:
                    handle_node(inner)
                return

            if node.type == "import_statement":
                raw = _node_text(source_bytes, node).strip()
                source_node = node.child_by_field_name("source")
                mod_name = _node_text(source_bytes, source_node).strip().strip("'\"")
                line_no = node.start_point[0] + 1
                if mod_name:
                    imports.append(
                        ParsedImport(
                            module_name=mod_name,
                            imported_names=[],
                            line_number=line_no,
                            raw_statement=raw,
                        )
                    )
                    symbols.append(
                        ParsedSymbol(
                            symbol_name=mod_name.split("/")[-1],
                            qualified_name=mod_name,
                            symbol_type="import",
                            parent_symbol=None,
                            start_line=line_no,
                            end_line=node.end_point[0] + 1,
                            signature=raw[:200],
                        )
                    )
            elif node.type == "function_declaration":
                fn_name = _node_text(source_bytes, node.child_by_field_name("name")).strip()
                if fn_name:
                    qname = f"{mod_prefix}.{fn_name}"
                    symbols.append(
                        ParsedSymbol(
                            symbol_name=fn_name,
                            qualified_name=qname,
                            symbol_type="function",
                            parent_symbol=None,
                            start_line=node.start_point[0] + 1,
                            end_line=node.end_point[0] + 1,
                            signature=_first_line(_node_text(source_bytes, node)),
                        )
                    )
                    body = node.child_by_field_name("body")
                    if body is not None:
                        visit_calls(body, qname)
            elif node.type in {"lexical_declaration", "variable_declaration"}:
                for decl in node.named_children:
                    if decl.type == "variable_declarator":
                        var_name = _node_text(
                            source_bytes, decl.child_by_field_name("name")
                        ).strip()
                        val = decl.child_by_field_name("value")
                        if var_name and val is not None and val.type in {
                            "arrow_function",
                            "function_expression",
                        }:
                            qname = f"{mod_prefix}.{var_name}"
                            symbols.append(
                                ParsedSymbol(
                                    symbol_name=var_name,
                                    qualified_name=qname,
                                    symbol_type="function",
                                    parent_symbol=None,
                                    start_line=node.start_point[0] + 1,
                                    end_line=node.end_point[0] + 1,
                                    signature=_first_line(_node_text(source_bytes, node)),
                                )
                            )
                            val_body = val.child_by_field_name("body")
                            if val_body is not None:
                                visit_calls(val_body, qname)
            elif node.type == "class_declaration":
                handle_class_or_interface(node, is_interface=False)
            elif node.type == "interface_declaration":
                handle_class_or_interface(node, is_interface=True)
            else:
                visit_calls(node, f"{mod_prefix}.<module>")

        for child in root.named_children:
            handle_node(child)

        return FileParseResult(
            file_path=file_path,
            language=self.language_name,
            has_syntax_errors=root.has_error,
            symbols=symbols,
            imports=imports,
            calls=calls,
            inheritances=inheritances,
        )


class ASTParserRegistry:
    """Registry mapping file paths and languages to Tree-sitter AST parsers."""

    def __init__(self) -> None:
        self._py = PythonTreeSitterParser()
        self._js = JSTSBaseParser("JavaScript", _JS_LANGUAGE)
        self._ts = JSTSBaseParser("TypeScript", _TS_LANGUAGE)
        self._tsx = JSTSBaseParser("TypeScript", _TSX_LANGUAGE)

    def get_parser(self, file_path: str, language: str) -> BaseLanguageParser | None:
        suffix = Path(file_path).suffix.lower()
        if language == "Python" or suffix in {".py", ".pyi"}:
            return self._py
        if suffix == ".tsx":
            return self._tsx
        if language == "TypeScript" or suffix == ".ts":
            return self._ts
        if language == "JavaScript" or suffix in {".js", ".jsx", ".mjs", ".cjs"}:
            return self._js
        return None

    def parse_file(self, file_path: str, language: str, content: str) -> FileParseResult:
        parser = self.get_parser(file_path, language)
        if parser is None:
            return FileParseResult(
                file_path=file_path,
                language=language,
                has_syntax_errors=False,
            )
        return parser.parse(file_path, content)

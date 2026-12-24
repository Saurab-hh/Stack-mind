from dataclasses import dataclass, field


@dataclass(frozen=True)
class ParsedSymbol:
    symbol_name: str
    qualified_name: str
    symbol_type: str  # function | method | class | interface | import | reference
    parent_symbol: str | None
    start_line: int
    end_line: int
    signature: str | None = None
    docstring: str | None = None


@dataclass(frozen=True)
class ParsedImport:
    module_name: str
    imported_names: list[str]
    line_number: int
    raw_statement: str


@dataclass(frozen=True)
class ParsedCall:
    caller_qualified_name: str
    callee_name: str
    line_number: int


@dataclass(frozen=True)
class ParsedInheritance:
    class_qualified_name: str
    base_name: str
    line_number: int


@dataclass(frozen=True)
class ParsedChunk:
    chunk_id: str
    file_path: str
    language: str
    chunk_type: str
    symbol_name: str | None
    qualified_name: str | None
    parent_symbol: str | None
    start_line: int
    end_line: int
    content: str
    content_hash: str
    docstring: str | None = None
    imports: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)


@dataclass
class FileParseResult:
    file_path: str
    language: str
    has_syntax_errors: bool
    symbols: list[ParsedSymbol] = field(default_factory=list)
    imports: list[ParsedImport] = field(default_factory=list)
    calls: list[ParsedCall] = field(default_factory=list)
    inheritances: list[ParsedInheritance] = field(default_factory=list)
    chunks: list[ParsedChunk] = field(default_factory=list)

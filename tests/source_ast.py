"""AST helpers for architecture contracts.

Source-string matching cannot tell code from comments and docstrings. These
helpers inspect the parsed structure instead: imports, names, calls, and
keyword arguments.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def parse_path(path: str | Path) -> ast.Module:
    """Parse a repository-relative or absolute Python file."""
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    return ast.parse(p.read_text(encoding="utf-8"), filename=str(p))


def _func_names(func: ast.AST) -> set[str]:
    if isinstance(func, ast.Name):
        return {func.id}
    if isinstance(func, ast.Attribute):
        return {func.attr, ast.unparse(func)}
    return set()


def call_names(node: ast.AST) -> set[str]:
    """Every called function/attribute name under *node*."""
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            names.update(_func_names(child.func))
    return names


def calls_named(node: ast.AST, name: str) -> list[ast.Call]:
    return [
        child
        for child in ast.walk(node)
        if isinstance(child, ast.Call) and name in _func_names(child.func)
    ]


def count_calls(node: ast.AST, name: str) -> int:
    return len(calls_named(node, name))


def name_ids(node: ast.AST) -> set[str]:
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name)}


def attribute_names(node: ast.AST) -> set[str]:
    return {
        child.attr for child in ast.walk(node) if isinstance(child, ast.Attribute)
    }


def imported_modules(node: ast.AST) -> set[str]:
    out: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Import):
            out.update(alias.name for alias in child.names)
        elif isinstance(child, ast.ImportFrom) and child.module:
            out.add(child.module)
            out.update(f"{child.module}.{alias.name}" for alias in child.names)
    return out


def imported_names(node: ast.AST) -> set[str]:
    out: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Import):
            out.update((alias.asname or alias.name).split(".")[0] for alias in child.names)
        elif isinstance(child, ast.ImportFrom):
            out.update(alias.asname or alias.name for alias in child.names)
    return out


def imported_from(node: ast.AST, module: str) -> set[str]:
    out: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.ImportFrom) and child.module == module:
            out.update(alias.asname or alias.name for alias in child.names)
    return out


def function_node(node: ast.AST, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for child in ast.walk(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name == name:
            return child
    raise AssertionError(f"function not found: {name}")


def call_arg_strings_by_call(node: ast.AST) -> list[set[str]]:
    """String constants passed to each call (including list elements)."""
    out: list[set[str]] = []
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        values: set[str] = set()
        for arg in child.args:
            for sub in ast.walk(arg):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    values.add(sub.value)
        out.append(values)
    return out


def has_call_keyword(node: ast.AST, call_name: str, keyword: str, value: object) -> bool:
    for call in calls_named(node, call_name):
        for kw in call.keywords:
            if (
                kw.arg == keyword
                and isinstance(kw.value, ast.Constant)
                and kw.value.value == value
            ):
                return True
    return False

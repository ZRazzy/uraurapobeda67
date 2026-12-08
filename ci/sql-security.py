"""Validate committed PostgreSQL schema files without executing them."""

import argparse
from pathlib import Path

from pglast import ast, parse_sql
from pglast.enums import AlterTableType
from pglast.parser import ParseError


SAFE_DDL = (ast.CreateStmt, ast.CreateSchemaStmt, ast.CreateSeqStmt, ast.AlterSeqStmt, ast.IndexStmt)
SAFE_ALTER = {
    AlterTableType.AT_AddColumn,
    AlterTableType.AT_ColumnDefault,
    AlterTableType.AT_AddConstraint,
}
DUMP_SETTINGS = {
    "statement_timeout",
    "lock_timeout",
    "idle_in_transaction_session_timeout",
    "transaction_timeout",
    "client_encoding",
    "standard_conforming_strings",
    "check_function_bodies",
    "xmloption",
    "client_min_messages",
    "row_security",
    "default_tablespace",
    "default_table_access_method",
}


def violation(statement):
    if isinstance(statement, SAFE_DDL):
        return None
    if isinstance(statement, ast.VariableSetStmt):
        return None if statement.name in DUMP_SETTINGS else "Unsupported SET variable"
    if isinstance(statement, ast.AlterTableStmt):
        invalid = [cmd.subtype.name for cmd in statement.cmds if cmd.subtype not in SAFE_ALTER]
        return ", ".join(invalid) if invalid else None
    if isinstance(statement, ast.SelectStmt) and statement == parse_sql(
        "SELECT pg_catalog.set_config('search_path', '', false);"
    )[0].stmt:
        return None
    return type(statement).__name__


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    files = parser.parse_args().files
    failed = False
    for path in files:
        source = path.read_text(encoding="utf-8")
        try:
            statements = parse_sql(source)
        except ParseError as error:
            print(f"{path}: invalid PostgreSQL syntax: {error}")
            failed = True
            continue
        if not statements:
            print(f"{path}: empty SQL file")
            failed = True
            continue
        findings = []
        for raw in statements:
            problem = violation(raw.stmt)
            if problem:
                offset = raw.stmt_location or 0
                line = source.encode()[:offset].count(b"\n") + 1
                findings.append(f"{path}:{line}: rejected: {problem}")
        if findings:
            failed = True
            print("\n".join(findings))
        else:
            print(f"{path}: PASS ({len(statements)} statements)")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())

"""Validates SQL statment by ensuring the SQL statement is valid."""
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError


FORBIDDEN_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Alter,
    exp.Create, exp.Command, exp.Pragma, exp.Attach, exp.Detach, exp.Merge,
)

def validate_and_limit_sql(
    sql: str,
    max_rows: int = 500
) -> str:
    if not sql or not sql.strip():
        raise ValueError("SQL query is empty.")

    try:
        statements = sqlglot.parse(sql.strip(), read="sqlite")
    except ParseError as exc:
        raise ValueError(f"Invalid SQL syntax: {exc}")

    statements = [s for s in statements if s is not None]
    if len(statements)!= 1:
        raise ValueError("Only a single SQL statement is allowed.")

    stmt = statements[0]
    if not isinstance(stmt, (exp.Select, exp.Union)):
        raise ValueError("SELECT/WITH/UNION expression is missing")
    for node in stmt.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise ValueError(f"Forbidden SQL Operation: {type(node).__name__}")
    if stmt.args.get("limit") is None:
        stmt = stmt.limit(max_rows)
    
    return stmt.sql(dialect="sqlite")
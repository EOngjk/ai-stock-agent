import pytest
from ai_stock_analyst.sql_validator import validate_and_limit_sql


def test_valid_select_adds_limit():
    result = validate_and_limit_sql("SELECT ticker, market_cap FROM companies")
    assert "LIMIT 500" in result.upper()


def test_existing_limit_is_preserved():
    result = validate_and_limit_sql("SELECT ticker FROM companies LIMIT 5")
    assert "LIMIT 5" in result.upper()
    assert "LIMIT 500" not in result.upper()


def test_valid_cte_passes():
    sql = """
    WITH tech AS (
        SELECT ticker, market_cap FROM companies WHERE sector = 'Technology'
    )
    SELECT * FROM tech ORDER BY market_cap DESC
    """
    result = validate_and_limit_sql(sql)
    assert "WITH" in result.upper()
    assert "LIMIT 500" in result.upper()


def test_allows_keywords_inside_string_literals():
    # Regex validators falsely block this; sqlglot AST allows it!
    sql = "SELECT title FROM company_news WHERE title LIKE '%update%' OR title LIKE '%drop%'"
    result = validate_and_limit_sql(sql)
    assert "company_news" in result


@pytest.mark.parametrize(
    "bad_sql",
    [
        "",
        "   ",
        "DROP TABLE companies",
        "DELETE FROM companies WHERE ticker = 'AAPL'",
        "UPDATE companies SET sector = 'Fake'",
        "INSERT INTO companies (ticker) VALUES ('HACK')",
        "PRAGMA table_info(companies)",
        "SELECT * FROM companies; DROP TABLE companies;",
    ],
)
def test_rejects_unsafe_or_empty_sql(bad_sql):
    with pytest.raises(ValueError):
        validate_and_limit_sql(bad_sql)
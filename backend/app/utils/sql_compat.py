"""SQL expressions that work on both SQLite and PostgreSQL.

Order dates are stored as ISO text. These helpers return text or integer
values in the same shape on both databases so analytics queries stay portable.
"""

from sqlalchemy import Integer, String
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import FunctionElement


class SqlDate(FunctionElement):
    type = String()
    inherit_cache = True


@compiles(SqlDate, "sqlite")
def _sql_date_sqlite(element, compiler, **kw):
    expr = list(element.clauses)[0]
    return f"date({compiler.process(expr, **kw)})"


@compiles(SqlDate)
def _sql_date_default(element, compiler, **kw):
    expr = list(element.clauses)[0]
    return f"CAST(CAST({compiler.process(expr, **kw)} AS TIMESTAMP) AS DATE)::text"


def sql_date(expr):
    return SqlDate(expr)


class SqlWeek(FunctionElement):
    type = String()
    inherit_cache = True


@compiles(SqlWeek, "sqlite")
def _sql_week_sqlite(element, compiler, **kw):
    expr = list(element.clauses)[0]
    return f"strftime('%Y-W%W', {compiler.process(expr, **kw)})"


@compiles(SqlWeek)
def _sql_week_default(element, compiler, **kw):
    expr = list(element.clauses)[0]
    return f"""to_char(CAST({compiler.process(expr, **kw)} AS TIMESTAMP), 'IYYY-"W"IW')"""


def sql_week(expr):
    return SqlWeek(expr)


class SqlWeekStart(FunctionElement):
    type = String()
    inherit_cache = True


@compiles(SqlWeekStart, "sqlite")
def _sql_week_start_sqlite(element, compiler, **kw):
    expr = list(element.clauses)[0]
    formatted = compiler.process(expr, **kw)
    # strftime('%w') is 0 for Sunday .. 6 for Saturday, so subtracting it moves
    # the date back to the Sunday that starts its week.
    return f"date({formatted}, '-' || strftime('%w', {formatted}) || ' days')"


@compiles(SqlWeekStart)
def _sql_week_start_default(element, compiler, **kw):
    expr = list(element.clauses)[0]
    # PostgreSQL date_trunc('week') returns the Monday of the week. Shift one
    # day forward before truncating, then one day back, to get the Sunday.
    return (
        f"to_char(date_trunc('week', CAST({compiler.process(expr, **kw)} AS TIMESTAMP) "
        "+ interval '1 day') - interval '1 day', 'YYYY-MM-DD')"
    )


def sql_week_start(expr):
    return SqlWeekStart(expr)


class SqlWeekday(FunctionElement):
    type = Integer()
    inherit_cache = True


@compiles(SqlWeekday, "sqlite")
def _sql_weekday_sqlite(element, compiler, **kw):
    expr = list(element.clauses)[0]
    return f"CAST(strftime('%w', {compiler.process(expr, **kw)}) AS INTEGER)"


@compiles(SqlWeekday)
def _sql_weekday_default(element, compiler, **kw):
    expr = list(element.clauses)[0]
    return f"CAST(EXTRACT(DOW FROM CAST({compiler.process(expr, **kw)} AS TIMESTAMP)) AS INTEGER)"


def sql_weekday(expr):
    return SqlWeekday(expr)


class SqlHour(FunctionElement):
    type = String()
    inherit_cache = True


@compiles(SqlHour, "sqlite")
def _sql_hour_sqlite(element, compiler, **kw):
    expr = list(element.clauses)[0]
    return f"strftime('%H', {compiler.process(expr, **kw)})"


@compiles(SqlHour)
def _sql_hour_default(element, compiler, **kw):
    expr = list(element.clauses)[0]
    return f"to_char(CAST({compiler.process(expr, **kw)} AS TIMESTAMP), 'HH24')"


def sql_hour(expr):
    return SqlHour(expr)

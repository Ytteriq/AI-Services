"""
app/security/sql_safety.py – Defensive utilities for SQL injection prevention.

Provides:
- Strict allowlist-based column identifier validation for dynamic ORDER BY clauses.
- Direction validation (ASC / DESC).
- Safe ILIKE pattern builder with literal wildcard escaping (%, _, \\).
- Multi-column search expression builder using parameterized ORM expressions.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from sqlalchemy import or_, desc, asc
from sqlalchemy.sql.elements import ColumnElement, UnaryExpression

logger = logging.getLogger(__name__)

# Permitted sorting directions
ALLOWED_SORT_ORDERS = frozenset({"asc", "desc"})


def escape_like_term(term: Any) -> str:
    """
    Escape SQL LIKE/ILIKE special wildcard characters (%, _, \\)
    so user input is matched literally rather than as pattern operators.
    Safely handles non-string inputs by returning empty string.
    """
    if not isinstance(term, str) or not term:
        return ""
    # Escape backslash first, then % and _
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def build_safe_ilike_filter(column: Any, search_term: Any):
    """
    Construct a parameterized, wildcard-escaped ILIKE condition.
    SQLAlchemy automatically parameterizes the bound value.
    Returns None if search_term is not a non-empty string.
    """
    if not isinstance(search_term, str) or not search_term.strip():
        return None
    escaped = escape_like_term(search_term.strip())
    pattern = f"%{escaped}%"
    return column.ilike(pattern, escape="\\")


def build_safe_multi_column_search(columns: List[Any], search_term: Any):
    """
    Build an or_(col1.ilike(...), col2.ilike(...)) expression for multiple columns.
    Returns None if search_term is empty, whitespace, or not a string.
    """
    if not isinstance(search_term, str) or not search_term.strip():
        return None
    conditions = [
        build_safe_ilike_filter(col, search_term)
        for col in columns
        if col is not None
    ]
    valid_conditions = [c for c in conditions if c is not None]
    if not valid_conditions:
        return None
    return or_(*valid_conditions)


def validate_and_build_order_by(
    sort_by: Any,
    order: Any,
    allowed_columns: Dict[str, Any],
    default_column_key: str,
    default_order: str = "desc",
) -> ColumnElement:
    """
    Safely build an ORDER BY expression against a strict column allowlist.

    Guarantees:
    - User input is NEVER interpolated into SQL text.
    - Only pre-mapped SQLAlchemy Column objects from the allowlist are returned.
    - If sort_by is missing, malicious, non-string, or unmapped, safely falls back to default.
    - If order is missing or invalid, safely falls back to default_order.
    """
    # 1. Validate column selection against allowlist
    norm_sort = (sort_by if isinstance(sort_by, str) else "").strip().lower()
    if norm_sort in allowed_columns:
        target_column = allowed_columns[norm_sort]
    else:
        if norm_sort:
            logger.warning(
                "Unrecognized or unsafe sort column '%s'. Falling back to default '%s'",
                norm_sort,
                default_column_key,
            )
        target_column = allowed_columns[default_column_key]

    # 2. Validate sort direction against permitted set
    norm_order = (order if isinstance(order, str) else "").strip().lower()
    if norm_order not in ALLOWED_SORT_ORDERS:
        if norm_order:
            logger.warning(
                "Unrecognized or unsafe sort order '%s'. Falling back to default '%s'",
                norm_order,
                default_order,
            )
        norm_order = default_order.lower()

    # 3. Construct safe ORM unary expression
    if norm_order == "asc":
        return asc(target_column)
    return desc(target_column)

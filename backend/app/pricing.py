"""Single source of truth for token prices and allowed categories."""

from dataclasses import dataclass


BASE_COST = 2
CATEGORY_COST = 4


@dataclass(frozen=True)
class Category:
    id: str
    label: str
    description: str


CATEGORIES = (
    Category("sqli", "SQL Injection", "SQL injection assessment category"),
    Category("xss", "Cross-Site Scripting (XSS)", "Cross-site scripting assessment category"),
)
CATEGORY_IDS = frozenset(category.id for category in CATEGORIES)


def calculate_cost(categories: list[str]) -> int:
    if not categories:
        return 0
    return BASE_COST + len(categories) * CATEGORY_COST


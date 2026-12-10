"""v0.9.26：跨分类逐项目标篮子。"""

from __future__ import annotations

from pathlib import Path

from pc_cleaner.menu import (
    _basket_selected,
    _basket_totals,
    _resolve_target_expression,
    _subset_category,
)
from pc_cleaner.models import (
    CategoryResult,
    Target,
    TargetAction,
    TargetKind,
)


def _category(key: str, sizes: list[int]) -> CategoryResult:
    targets = [
        Target(
            path=Path(f"C:/cache/{key}/{i}"),
            kind=TargetKind.DIR,
            action=TargetAction.CLEAR,
            category=key,
            size=size,
            file_count=1,
            label=f"{key}-{i}",
        )
        for i, size in enumerate(sizes, start=1)
    ]
    return CategoryResult(key=key, label=key.upper(), targets=targets, risk="moderate")


def test_basket_merges_multiple_category_subsets() -> None:
    a = _subset_category(_category("a", [10, 20, 30]), "1,3")
    b = _subset_category(_category("b", [5, 15]), "all")
    assert a is not None and b is not None
    basket = {2: b, 1: a}

    selected = _basket_selected(basket)
    assert [r.key for r in selected] == ["a", "b"]
    assert _basket_totals(basket) == (2, 4, 60)


def test_basket_ignores_empty_category_subset() -> None:
    a = _category("a", [10])
    empty = CategoryResult(key="a", label="A", targets=[], risk="moderate")
    basket = {1: empty, 2: _subset_category(a, "1")}
    assert _basket_totals(basket) == (1, 1, 10)
    assert _basket_selected({1: empty}) == []


def test_basket_loop_accumulates_two_categories(monkeypatch) -> None:
    from pc_cleaner.menu import _target_basket_loop

    a = _category("a", [10, 20])
    b = _category("b", [5, 15])
    answers = iter(["1", "1", "2", "all", "done"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))

    selected = _target_basket_loop([a, b], [0, 1], "size_desc")
    assert [r.key for r in selected] == ["a", "b"]
    assert [len(r.targets) for r in selected] == [1, 2]


def test_expression_selects_across_categories() -> None:
    a = _category("a", [10, 20, 30])
    b = _category("b", [5, 15])
    updates, errors = _resolve_target_expression("1.1,2.all", [a, b], [0, 1])
    assert errors == []
    assert [r.key for r in _basket_selected(updates)] == ["a", "b"]
    assert [len(r.targets) for r in _basket_selected(updates)] == [1, 2]


def test_expression_supports_ranges_and_is_atomic() -> None:
    a = _category("a", [10, 20, 30])
    updates, errors = _resolve_target_expression("1.2-3", [a], [0])
    assert errors == []
    assert len(updates[1].targets) == 2

    updates, errors = _resolve_target_expression("1.1+3", [a], [0])
    assert errors == []
    assert len(updates[1].targets) == 2

    updates, errors = _resolve_target_expression("1.1,1.9", [a], [0])
    assert updates == {}
    assert any("超出范围" in e for e in errors)


def test_loop_accepts_direct_expression(monkeypatch) -> None:
    from pc_cleaner.menu import _target_basket_loop

    a = _category("a", [10, 20])
    b = _category("b", [5, 15])
    answers = iter(["1.1,2.all", "done"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))

    selected = _target_basket_loop([a, b], [0, 1], "size_desc")
    assert [r.key for r in selected] == ["a", "b"]
    assert [len(r.targets) for r in selected] == [1, 2]

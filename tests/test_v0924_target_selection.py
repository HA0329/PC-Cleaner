"""v0.9.24：目标级选择与逐项风险提示。"""

from __future__ import annotations

from pathlib import Path

from pc_cleaner.menu import _subset_category, _target_risk_mark
from pc_cleaner.models import (
    CategoryResult,
    Target,
    TargetAction,
    TargetKind,
)


def _result() -> CategoryResult:
    targets = [
        Target(
            path=Path(f"C:/cache/{name}"),
            kind=TargetKind.DIR,
            action=TargetAction.CLEAR,
            category="demo",
            size=size,
            label=name,
        )
        for name, size in (("a", 10), ("b", 30), ("c", 20))
    ]
    return CategoryResult(
        key="demo",
        label="演示分类",
        targets=targets,
        scanned=True,
        risk="moderate",
        all_excluded=True,
        note="只清缓存，不碰文档。",
    )


def test_subset_keeps_selected_targets_and_metadata() -> None:
    subset = _subset_category(_result(), "2,3", "name_asc")
    assert subset is not None
    assert [t.label for t in subset.targets] == ["b", "c"]
    assert subset.note == "只清缓存，不碰文档。"
    assert subset.all_excluded is True
    assert subset.risk == "moderate"
    assert subset.liberatable == 50


def test_subset_all_and_empty_input() -> None:
    result = _result()
    assert len(_subset_category(result, "all").targets) == 3  # type: ignore[union-attr]
    assert _subset_category(result, "0") is None
    assert _subset_category(result, "") is None


def test_target_risk_mark_is_explicit() -> None:
    assert "谨慎" in _target_risk_mark("moderate")
    assert "高风险" in _target_risk_mark("risky")
    assert _target_risk_mark("safe") == ""

"""生成 / 校验规则可信度审计文档（v0.9.21）。

用法：
    python tools/audit_rules.py          # 写入 docs/rules-audit.md
    python tools/audit_rules.py --check  # 只校验文档是否与 rules.json 同步

文档是生成物，不要手工编辑；修改 rules.json 后重新运行本脚本。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "pc_cleaner" / "rules.json"
DOC = ROOT / "docs" / "rules-audit.md"


def _load() -> dict:
    return json.loads(RULES.read_text(encoding="utf-8"))


def _loc(target: dict) -> str:
    if target.get("path"):
        base = str(target["path"])
    elif target.get("paths"):
        base = " / ".join(str(x) for x in target["paths"])
    else:
        bases = []
        if target.get("base"):
            bases.append(str(target["base"]))
        bases.extend(str(x) for x in target.get("bases", []) or [])
        base = " / ".join(bases)
    if target.get("pattern"):
        base = f"{base} :: {target['pattern']}"
    if target.get("names"):
        base = f"{base} :: names={','.join(target['names'])}"
    return base or "?"


def _cell(value: object, limit: int = 220) -> str:
    text = " ".join(str(value or "").split())
    text = text.replace("|", "\\|")
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


def render() -> str:
    data = _load()
    categories = data.get("categories", [])
    sources = data.get("sources", {})
    targets = sum(len(c.get("targets", [])) for c in categories)
    conf = {"high": 0, "medium": 0, "low": 0}
    risk = {"safe": 0, "moderate": 0, "risky": 0}
    low: list[str] = []
    for cat in categories:
        tr = cat.get("trust", {})
        c = str(tr.get("confidence") or "")
        if c in conf:
            conf[c] += 1
        r = str(cat.get("risk") or "safe")
        if r in risk:
            risk[r] += 1
        if c == "low":
            low.append(str(cat.get("key")))

    lines = [
        f"# 规则可信度审计（v{data.get('version', '?')}）",
        "",
        "> 本文由 `tools/audit_rules.py` 从 `pc_cleaner/rules.json` 生成，请勿手工编辑。",
        "> 审计目标是“规则是否有可追溯的依据、是否标清风险”，不是在 Windows 上逐条复验路径。",
        "",
        "## 方法与边界",
        "",
        "- 证据等级：`high` = 厂商文档/官方路径 + 可重建缓存；`medium` = 上游规则/实机观察 + 明确保护；`low` = 系统敏感或尚未充分核验。",
        "- 所有路径仍由 Windows 扫描器按环境变量展开；本审计只做静态检查，不执行删除。",
        "- 事件日志（`.evtx`）单独放在 `forensic_logs`：它不是缓存，删除会破坏审计/排障证据，默认不选。",
        "- `confidence` 是保守评级，不把“没在 Windows 上复验”的规则冒充 high。",
        "",
        "## 汇总",
        "",
        "| 指标 | 数值 |",
        "| --- | --- |",
        f"| 分类 | {len(categories)} |",
        f"| 目标 | {targets} |",
        f"| 有证据分类 | {len(categories)} |",
        f"| high / medium / low | {conf['high']} / {conf['medium']} / {conf['low']} |",
        f"| safe / moderate / risky 分类 | {risk['safe']} / {risk['moderate']} / {risk['risky']} |",
        f"| 低置信度分类 | {', '.join(low) if low else '无'} |",
        "",
        "## 证据来源",
        "",
        "| ID | 类型 | 名称 | 链接 |",
        "| --- | --- | --- | --- |",
    ]
    for sid, src in sources.items():
        url = src.get("url") or "（项目内记录）"
        lines.append(
            f"| `{sid}` | {src.get('kind', '?')} | {_cell(src.get('name'), 80)} | {_cell(url, 160)} |"
        )

    lines += [
        "",
        "## 分类总表",
        "",
        "| 分类 | 名称 | 风险 | 目标 | 置信度 | 来源 | 闸门 |",
        "| --- | --- | --- | ---: | --- | --- | --- |",
    ]
    for cat in categories:
        tr = cat.get("trust", {})
        gates = []
        if cat.get("require_admin"):
            gates.append("管理员")
        if cat.get("all_excluded"):
            gates.append("不随 --all")
        if cat.get("deep_only"):
            gates.append("deep_only")
        lines.append(
            "| `{}` | {} | {} | {} | {} | {} | {} |".format(
                cat.get("key"),
                _cell(cat.get("label"), 40),
                cat.get("risk", "safe"),
                len(cat.get("targets", [])),
                tr.get("confidence", "?"),
                ", ".join(f"`{x}`" for x in tr.get("sources", [])),
                " / ".join(gates) or "—",
            )
        )

    total_targets = sum(len(cat.get("targets", [])) for cat in categories)
    lines += [
        "",
        f"## {total_targets} 条目标明细",
        "",
        "| # | 分类 | 类型 | 路径 / 模式 | 说明 | 为什么可信 | 标记 |",
        "| ---: | --- | --- | --- | --- | --- | --- |",
    ]
    n = 0
    for cat in categories:
        for target in cat.get("targets", []):
            n += 1
            flags = []
            if target.get("deep_only"):
                flags.append("deep")
            if target.get("skip_if_in_use"):
                flags.append("占用跳过")
            if target.get("partial_if_in_use"):
                flags.append("部分清理")
            if target.get("older_than_days"):
                flags.append(f"≥{target['older_than_days']}天")
            if target.get("min_size_mb"):
                flags.append(f"≥{target['min_size_mb']}MB")
            if target.get("require_extracted_sibling"):
                flags.append("需同名解压目录")
            if target.get("overlap"):
                flags.append(f"重叠:{target['overlap']}")
            why = target.get("why") or cat.get("note") or ""
            lines.append(
                "| {} | `{}` | {} | {} | {} | {} | {} |".format(
                    n,
                    cat.get("key"),
                    target.get("type", "?"),
                    _cell(_loc(target), 180),
                    _cell(target.get("label"), 60),
                    _cell(why),
                    " / ".join(flags) or "—",
                )
            )
    lines += ["", f"合计 **{n}** 条目标。", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="只校验文档是否同步")
    args = parser.parse_args(argv)
    content = render()
    if args.check:
        if not DOC.exists():
            print(f"缺少 {DOC}", file=sys.stderr)
            return 1
        if DOC.read_text(encoding="utf-8") != content:
            print(f"{DOC} 与 rules.json 不同步，请运行 python tools/audit_rules.py", file=sys.stderr)
            return 1
        print(f"{DOC} 已同步")
        return 0
    DOC.write_text(content, encoding="utf-8", newline="\n")
    print(f"写入 {DOC}（{len(content.splitlines())} 行）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

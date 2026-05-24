"""
皇帝模拟器 —— 史官日志 / 历史回顾模块
查询与展示：全局事实、回合总结、王朝大事记、人物轨迹、派系兴衰、在位总结。
"""

import sqlite3
import json
from typing import Optional

# 数据库路径 —— 可由调用方在每次调用时通过 db_path 参数覆盖
DB_PATH = "/Users/wangyue/Documents/皇帝模拟器/game_save.db"


def _connect(db_path: str = None) -> sqlite3.Connection:
    """获取只读数据库连接"""
    path = db_path or DB_PATH
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


# ── 1. 单回合事实 ──────────────────────────────────────────

def get_round_facts(round_number: int, db_path: str = None) -> list[dict]:
    """
    获取某回合的所有全局事实。

    返回示例：
        [{"round": 5, "description": "张廷玉弹劾刘文昌贪墨", "related_ids": [1, 4]}, ...]
    """
    conn = _connect(db_path)
    rows = conn.execute(
        "SELECT * FROM global_facts WHERE round_number = ? ORDER BY id",
        (round_number,)
    ).fetchall()
    conn.close()

    return [
        {
            "round": r["round_number"],
            "description": r["description"],
            "related_ids": json.loads(r["related_character_ids"]),
        }
        for r in rows
    ]


# ── 2. 回合总结文本 ────────────────────────────────────────

def get_round_summary(round_number: int, db_path: str = None) -> Optional[str]:
    """
    获取某回合的回合总结文本。
    若该回合无总结记录则返回 None。
    """
    conn = _connect(db_path)
    row = conn.execute(
        "SELECT summary FROM round_history WHERE round_number = ?",
        (round_number,)
    ).fetchone()
    conn.close()
    return row["summary"] if row else None


# ── 3. 王朝大事记 ──────────────────────────────────────────

def get_dynasty_timeline(dynasty_name: str = None, db_path: str = None) -> list[dict]:
    """
    获取按时期分组的王朝大事记。

    分期规则：
      - 第 0-1 回合为"开国"
      - 之后每 20 回合为一个时期，每个时期选出至多 5 件重要事件

    返回示例：
        [
            {"period": "开国", "rounds": "0-1", "events": [
                {"round": 0, "desc": "朱元璋建立大明，年号洪武"},
            ]},
            {"period": "洪武前期", "rounds": "2-20", "events": [...]},
            ...
        ]
    """
    conn = _connect(db_path)

    state = conn.execute("SELECT dynasty_name, era_name FROM game_state WHERE id=1").fetchone()
    if not dynasty_name:
        dynasty_name = state["dynasty_name"] if state else ""
    era = state["era_name"] if state else ""

    rows = conn.execute(
        "SELECT * FROM global_facts ORDER BY round_number, id"
    ).fetchall()
    conn.close()

    facts = [
        {"round": r["round_number"], "desc": r["description"]}
        for r in rows
    ]

    if not facts:
        return []

    max_round = max(f["round"] for f in facts)
    periods = []

    # 开国期（第 0-1 回合）
    founding = [f for f in facts if f["round"] <= 1]
    if founding:
        periods.append({
            "period": "开国",
            "rounds": "0-1",
            "events": _pick_key_events(founding),
        })

    # 后续时期（每 20 回合一段）
    period_start = 2
    period_index = 1
    period_labels = ["前期", "中期", "后期", "末年"]

    while period_start <= max_round:
        period_end = min(period_start + 19, max_round)
        in_period = [f for f in facts if period_start <= f["round"] <= period_end]
        if in_period:
            label_idx = min(period_index - 1, len(period_labels) - 1)
            name = f"{era}{period_labels[label_idx]}" if era else f"第{period_index}时期"
            periods.append({
                "period": name,
                "rounds": f"{period_start}-{period_end}",
                "events": _pick_key_events(in_period),
            })
        period_start += 20
        period_index += 1

    return periods


def _pick_key_events(events: list[dict], max_count: int = 5) -> list[dict]:
    """从一个时期的事件中选出至多 max_count 条重要事件。"""
    return events[:max_count]


# ── 4. 人物历史轨迹 ────────────────────────────────────────

def get_character_history(character_name: str, db_path: str = None) -> list[dict]:
    """
    查询某人物有史可查的全部轨迹。
    遍历全局事实源，找出 related_character_ids 中包含该人物的所有记录，按回合排列。
    """
    conn = _connect(db_path)

    char_row = conn.execute(
        "SELECT id FROM characters WHERE name = ?",
        (character_name,)
    ).fetchone()

    if not char_row:
        conn.close()
        return []

    char_id = char_row["id"]

    rows = conn.execute(
        "SELECT * FROM global_facts ORDER BY round_number, id"
    ).fetchall()
    conn.close()

    result = []
    for r in rows:
        related = json.loads(r["related_character_ids"])
        if char_id in related:
            result.append({
                "round": r["round_number"],
                "description": r["description"],
                "related_ids": related,
            })

    return result


# ── 5. 派系历史 ────────────────────────────────────────────

def get_faction_history(faction_name: str, db_path: str = None) -> list[dict]:
    """
    查询某派系的全部历史关联事件。
    匹配规则：全局事实描述中含派系名称，或 related_character_ids 中包含该派系成员。
    """
    conn = _connect(db_path)

    faction_row = conn.execute(
        "SELECT member_ids FROM factions WHERE name = ?",
        (faction_name,)
    ).fetchone()

    member_ids = json.loads(faction_row["member_ids"]) if faction_row else []

    rows = conn.execute(
        "SELECT * FROM global_facts ORDER BY round_number, id"
    ).fetchall()
    conn.close()

    result = []
    for r in rows:
        description = r["description"]
        related = json.loads(r["related_character_ids"])
        if faction_name in description or any(mid in related for mid in member_ids):
            result.append({
                "round": r["round_number"],
                "description": description,
                "related_ids": related,
            })

    return result


# ── 6. 格式化大事记展示 ────────────────────────────────────

def format_timeline_display(timeline: list[dict], db_path: str = None) -> str:
    """
    将 get_dynasty_timeline() 的返回值格式化为适合终端展示的文本。

    输出示例：
        ══════ 大明王朝大事记 ══════

        —— 开国（第0-1回合）——
          · 朱元璋建立大明，年号洪武

        —— 洪武前期（第2-20回合）——
          · ...
    """
    if not timeline:
        return "（暂无史官记录）"

    conn = _connect(db_path)
    state = conn.execute("SELECT dynasty_name FROM game_state WHERE id=1").fetchone()
    conn.close()
    dynasty = state["dynasty_name"] if state else ""

    lines = [f"══════ {dynasty}王朝大事记 ══════", ""]

    for period in timeline:
        lines.append(f"—— {period['period']}（第{period['rounds']}回合）——")
        for event in period["events"]:
            lines.append(f"  · {event['desc']}")
        lines.append("")

    return "\n".join(lines)


# ── 7. 按关键词搜索历史 ────────────────────────────────────

def search_history(keyword: str, db_path: str = None) -> list[dict]:
    """
    在全局事实源的描述中搜索关键词，返回所有匹配事件的列表。

    返回格式同 get_round_facts()。
    """
    conn = _connect(db_path)
    rows = conn.execute(
        "SELECT * FROM global_facts WHERE description LIKE ? ORDER BY round_number, id",
        (f"%{keyword}%",)
    ).fetchall()
    conn.close()

    return [
        {
            "round": r["round_number"],
            "description": r["description"],
            "related_ids": json.loads(r["related_character_ids"]),
        }
        for r in rows
    ]


# ── 8. 皇帝在位总结 ────────────────────────────────────────

def get_emperor_reign_summary(state, db_path: str = None) -> str:
    """
    根据游戏状态生成皇帝在位总结文本，用于禅让或游戏结束时展示。

    state 为 GameState 对象，包含属性：
        emperor_name, era_name, current_round, treasury_balance

    总结内容包括：在位回合、年号、子嗣数量、国库趋势、
    重大成就与主要危机（从全局事实中自动识别）。
    """
    conn = _connect(db_path)

    # 兼容 dict 和 dataclass 两种访问方式
    if hasattr(state, 'emperor_name'):
        emperor = state.emperor_name or "皇帝"
        era = state.era_name or ""
        current_round = state.current_round
    else:
        emperor = state.get("emperor_name", "皇帝") if isinstance(state, dict) else "皇帝"
        era = state.get("era_name", "") if isinstance(state, dict) else ""
        current_round = state.get("current_round", 0) if isinstance(state, dict) else 0

    # 子嗣数量（所有皇子 + 公主）
    child_row = conn.execute(
        "SELECT COUNT(*) as cnt FROM characters WHERE role IN ('皇子', '公主')"
    ).fetchone()
    child_count = child_row["cnt"] if child_row else 0

    # 所有全局事实
    fact_rows = conn.execute(
        "SELECT description FROM global_facts ORDER BY round_number, id"
    ).fetchall()
    all_descs = [r["description"] for r in fact_rows]

    # 自动识别成就与危机
    achievement_kw = ["平定", "大捷", "丰收", "盛世", "改制成功", "新政", "修成",
                      "收复", "开疆", "四方来朝"]
    crisis_kw = ["叛乱", "灾荒", "入侵", "政变", "贪墨", "瘟疫", "民变", "兵变",
                 "国库亏空", "暗杀"]

    achievements = [d for d in all_descs if any(kw in d for kw in achievement_kw)]
    crises = [d for d in all_descs if any(kw in d for kw in crisis_kw)]

    # 国库趋势
    treasury_rows = conn.execute(
        "SELECT agriculture_tax, commerce_tax, salt_iron_revenue, customs_revenue, "
        "military_expense, salary_expense, palace_expense, infrastructure_expense, "
        "intelligence_budget FROM treasury ORDER BY round_number"
    ).fetchall()
    conn.close()

    treasury_trend = _describe_treasury_trend(treasury_rows)

    # 拼接总结
    lines = [
        f"══════ {emperor}在位总结 ══════",
        "",
        f"  ▎在位回合：{current_round} 回合",
        f"  ▎年　　号：{era}",
        f"  ▎子　　嗣：{child_count} 人",
        f"  ▎国库走势：{treasury_trend}",
        "",
    ]

    if achievements:
        lines.append("  ▎重大成就：")
        for a in achievements[:5]:
            lines.append(f"    · {a}")
        lines.append("")

    if crises:
        lines.append("  ▎主要危机：")
        for c in crises[:5]:
            lines.append(f"    · {c}")
        lines.append("")

    if not achievements and not crises:
        lines.append("  ▎史官评曰：在位期间朝局平稳，暂无大事可记。")
        lines.append("")

    lines.append("══════════════════════════")

    return "\n".join(lines)


def _describe_treasury_trend(rows: list) -> str:
    """根据国库记录行描述财政走势。"""
    if len(rows) < 2:
        return "暂无足量记录"

    first_net = _net_income(rows[0])
    last_net = _net_income(rows[-1])

    if last_net > first_net + 50:
        return "日渐充盈，国用充足"
    elif last_net < first_net - 50:
        return "入不敷出，财政堪忧"
    else:
        return "收支大体平稳"


def _net_income(row) -> int:
    """计算单条国库记录的净收入。"""
    income = (
        (row["agriculture_tax"] or 0) +
        (row["commerce_tax"] or 0) +
        (row["salt_iron_revenue"] or 0) +
        (row["customs_revenue"] or 0)
    )
    expense = (
        (row["military_expense"] or 0) +
        (row["salary_expense"] or 0) +
        (row["palace_expense"] or 0) +
        (row["infrastructure_expense"] or 0) +
        (row["intelligence_budget"] or 0)
    )
    return income - expense

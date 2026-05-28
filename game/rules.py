"""
皇帝模拟器 —— 规则引擎
所有数值计算、状态更新规则的实现
"""

import random
from typing import Optional
from .models import (
    Character, Faction, Treasury, GameState, TreasuryStatus, ThreatLevel,
    Gender, CharacterRole,
)


# ── 威胁等级计算 ─────────────────────────────────────────

def calculate_threat_level(c: Character, state: GameState) -> float:
    """
    威胁等级 = (100-忠诚度)×0.4 + (100-好感度)×0.2 + 能力值×3 + 势力值×0.2
    仅对大臣、太监、太后等可能产生威胁的角色计算
    """
    if c.role in (CharacterRole.EMPEROR, CharacterRole.CONSORT,
                   CharacterRole.EMPRESS, CharacterRole.PRINCE,
                   CharacterRole.PRINCESS):
        return 0.0

    threat = ((100 - c.loyalty) * 0.4 +
              (100 - c.affection) * 0.2 +
              c.ability * 3 +
              c.influence * 0.2)

    # 太监的威胁被其权力来源特性修正
    if c.is_eunuch:
        threat *= 0.8  # 太监威胁度天然偏低，因为权力完全依赖皇帝

    return round(threat, 1)


def get_threat_warnings(characters: list[Character]) -> dict:
    """
    根据所有角色的威胁等级，返回预警信号字典
    {character_name: (threat_value, threat_enum, warning_text)}
    """
    warnings = {}
    for c in characters:
        if c.threat_level_value < 30:
            continue
        level = c.get_threat_level_enum()
        if level == ThreatLevel.MILD:
            warning = f"{c.name}在对话中语气敷衍，似有不满"
        elif level == ThreatLevel.MODERATE:
            warning = f"{c.name}近期频繁私下密会其他大臣，需留意"
        else:
            warning = f"⚠ 有情报显示{c.name}似有不轨之心，务必关注"
        warnings[c.name] = (c.threat_level_value, level, warning)
    return warnings


# ── 皇帝属性计算 ─────────────────────────────────────────

def calculate_emperor_influence(state: GameState, factions: list[Faction]) -> int:
    """
    皇帝势力值 = 帝党力量×0.3 + 禁军忠诚×0.2 + 国库加成 + 历史威望
    """
    # 找帝党派系
    emperor_faction = None
    for f in factions:
        if f.name == "帝党":
            emperor_faction = f
            break

    faction_power = emperor_faction.power_value if emperor_faction else 0
    guard_bonus = state.imperial_guard_loyalty * 0.2

    # 国库状态加成
    treas_status = Treasury.get_status(state.treasury_balance)
    treas_bonus = {
        TreasuryStatus.ABUNDANT: 15,
        TreasuryStatus.NORMAL: 5,
        TreasuryStatus.TIGHT: -5,
        TreasuryStatus.CRITICAL: -10,
        TreasuryStatus.COLLAPSED: -20,
    }[treas_status]

    influence = int(faction_power * 0.3 + guard_bonus + treas_bonus + state.emperor_prestige)
    return max(0, min(100, influence))


# ── 国库结算 ─────────────────────────────────────────────

def process_treasury_settlement(state: GameState, characters: list[Character],
                                regions: list = None) -> Treasury:
    """
    每回合国库结算：计算收入、支出、净余额，更新国库余额
    返回本回合的 Treasury 记录。
    regions: 区域列表，若提供则整合区域税收
    """
    t = Treasury(round_number=state.current_round)

    # 整合区域税收
    if regions:
        regional_total = 0
        for r in regions:
            regional_total += r.tax_contribution
        # 区域税收替代基础农业+商业税
        if regional_total > 0:
            t.agriculture_tax = int(regional_total * 0.6)
            t.commerce_tax = int(regional_total * 0.4)

    # 天灾概率
    if random.random() < 0.05:
        t.agriculture_tax = int(t.agriculture_tax * 0.7)

    t.intelligence_budget = 0

    net = t.net_income
    new_balance = state.treasury_balance + net

    state.treasury_balance = new_balance

    if net < 0:
        state.consecutive_deficit_rounds += 1
    else:
        state.consecutive_deficit_rounds = 0

    return t


# ── 区域税收计算 ──────────────────────────────────────────

def calculate_regional_tax(region, governor, military_official) -> float:
    """
    计算单个区域的本回合税收贡献。
    governor: 地方文官 Character
    military_official: 地方武将 Character
    """
    base_tax = region.population * 0.002  # 人均税基
    gov_factor = (governor.ability if governor else 5) / 5.0
    prosperity_factor = region.prosperity / 50.0
    loyalty_factor = (governor.loyalty if governor else 50) / 100.0

    tax = base_tax * gov_factor * prosperity_factor * loyalty_factor
    return max(0, tax)


def calculate_regional_security(region, military_official) -> int:
    """
    计算单个区域的本回合治安变化。
    返回新的 security_level（会修改 region 对象）。
    """
    mil_ability = military_official.ability if military_official else 5
    mil_loyalty = military_official.loyalty if military_official else 50

    change = (mil_ability - 5) * 3 + random.randint(-5, 5)
    # 忠诚度影响：低忠诚的武将可能纵容匪患
    if mil_loyalty < 30:
        change -= random.randint(3, 8)

    region.security_level = max(0, min(100, region.security_level + change))
    region.prosperity = max(0, min(100, region.prosperity + random.randint(-3, 3)))

    return region.security_level


def process_regional_settlement(regions: list, characters: list[Character]) -> list[str]:
    """
    每回合处理所有区域的税收和治安。
    返回事件描述列表（用于密报/随机事件）。
    """
    events = []
    char_map = {c.id: c for c in characters}

    for r in regions:
        gov = char_map.get(r.governor_id)
        mil = char_map.get(r.military_id)
        r.tax_contribution = calculate_regional_tax(r, gov, mil)
        old_security = r.security_level
        new_security = calculate_regional_security(r, mil)

        if new_security < 30 and old_security >= 30:
            events.append(f"⚠ {r.name}治安急剧恶化！（{old_security}→{new_security}）")
        elif new_security < 20:
            events.append(f"🚨 {r.name}匪患猖獗，几乎失控！治安仅余{new_security}。")

    return events


# ── 好感度/忠诚度变化 ────────────────────────────────────

def change_loyalty(c: Character, delta: int, reason: str = ""):
    """修改忠诚度，限制在 0-100"""
    c.loyalty = max(0, min(100, c.loyalty + delta))
    if reason:
        c.memory_summary.append(f"[忠诚度{'+' if delta >= 0 else ''}{delta}] {reason}")


def change_affection(c: Character, delta: int, reason: str = ""):
    """修改好感度，限制在 0-100"""
    c.affection = max(0, min(100, c.affection + delta))
    if reason:
        c.memory_summary.append(f"[好感度{'+' if delta >= 0 else ''}{delta}] {reason}")


def change_influence(c: Character, delta: int, reason: str = ""):
    """修改势力值，限制在 0-100"""
    c.influence = max(0, min(100, c.influence + delta))
    if reason:
        c.memory_summary.append(f"[势力值{'+' if delta >= 0 else ''}{delta}] {reason}")


# ── 后宫-前朝联动规则 ───────────────────────────────────

def apply_harem_court_linkage(
    court_events: list[dict],  # [{"type": "promote"/"demote"/"execute", "target_name": "xxx"}]
    harem_events: list[dict],  # [{"type": "favor"/"neglect"/"pregnant"/"gave_birth", "target_name": "xxx"}]
    all_characters: list[Character],
) -> list[str]:
    """
    后宫-前朝联动规则引擎。
    根据前朝事件调整后宫人物数值，根据后宫事件调整前朝人物数值。
    返回变化摘要列表。
    """
    changes = []

    # 构建名字到角色的映射
    name_to_char = {c.name: c for c in all_characters}

    def find_family_in_court(harem_char: Character) -> list[Character]:
        """找一个后妃在前朝的亲属"""
        result = []
        for conn in harem_char.family_connections:
            target = name_to_char.get(conn.get("name", ""))
            if target and target.role == CharacterRole.MINISTER:
                result.append(target)
        return result

    def find_family_in_harem(court_char: Character) -> list[Character]:
        """找一个大臣在后宫的亲属"""
        result = []
        for conn in court_char.family_connections:
            target = name_to_char.get(conn.get("name", ""))
            if target and target.role in (CharacterRole.CONSORT, CharacterRole.EMPRESS,
                                           CharacterRole.EMPRESS_DOWAGER):
                result.append(target)
        return result

    # 前朝→后宫
    for event in court_events:
        target_char = name_to_char.get(event["target_name"])
        if not target_char:
            continue
        harem_relatives = find_family_in_harem(target_char)

        if event["type"] == "promote":
            for h in harem_relatives:
                change_affection(h, random.randint(5, 10),
                                 f"家族成员{target_char.name}被提拔")
                changes.append(f"{h.name}好感度上升（{target_char.name}被提拔）")

        elif event["type"] == "demote":
            for h in harem_relatives:
                change_affection(h, -random.randint(10, 20),
                                 f"家族成员{target_char.name}被贬谪")
                changes.append(f"{h.name}好感度下降（{target_char.name}被贬谪）")

        elif event["type"] == "execute":
            for h in harem_relatives:
                change_affection(h, -50, f"家族成员{target_char.name}被处死")
                # 态度永久转为"怨恨"——好感度被锁定在极低水平
                h.ai_params.attitude_to_emperor = "怨恨"
                changes.append(f"⚠ {h.name}好感度暴跌（{target_char.name}被处死），态度转为怨恨")

    # 后宫→前朝
    for event in harem_events:
        target_char = name_to_char.get(event["target_name"])
        if not target_char:
            continue
        court_relatives = find_family_in_court(target_char)

        if event["type"] == "favor":
            for c in court_relatives:
                change_influence(c, 3, f"家族成员{target_char.name}连续受宠")
                changes.append(f"{c.name}势力值+3（{target_char.name}连续受宠）")

        elif event["type"] == "neglect":
            for c in court_relatives:
                change_influence(c, -2, f"家族成员{target_char.name}被冷落")
                changes.append(f"{c.name}势力值-2（{target_char.name}被冷落）")

        elif event["type"] == "pregnant":
            for c in court_relatives:
                change_influence(c, 10, f"家族成员{target_char.name}有孕")
                change_loyalty(c, 5, f"家族成员{target_char.name}有孕")
                changes.append(f"{c.name}势力值+10 忠诚度+5（{target_char.name}有孕）")

        elif event["type"] == "gave_birth":
            for c in court_relatives:
                change_influence(c, 20, f"家族成员{target_char.name}诞下皇子/公主")
                changes.append(f"{c.name}势力值+20（{target_char.name}诞下皇嗣）")

    return changes


# ── 冷落惩罚 ─────────────────────────────────────────────

def apply_neglect_penalties(
    dining_history: list[str],    # 最近 N 回合用膳对象名字列表
    sleeping_history: list[str],  # 最近 N 回合就寝对象名字列表
    consorts: list[Character],
) -> list[str]:
    """
    检查后妃是否被连续冷落，施加好感度惩罚。
    返回惩罚摘要列表。
    """
    changes = []

    for c in consorts:
        # 检查连续未被选中用膳或就寝的回合数
        recent_combined = dining_history[-5:] + sleeping_history[-5:]
        if c.name not in recent_combined[-3:]:  # 最近 3 次没有任何互动
            consecutive_neglect = 0
            for i in range(len(recent_combined) - 1, -1, -1):
                if c.name not in [recent_combined[i]]:
                    consecutive_neglect += 1
                else:
                    break
            if consecutive_neglect >= 3:
                change_affection(c, -3, "连续被冷落")
                changes.append(f"{c.name}好感度-3（连续{consecutive_neglect}回合被冷落）")

    return changes


# ── 派系力量更新 ─────────────────────────────────────────

def update_faction_power(faction: Faction, members: list[Character]):
    """
    派系力量值 = 成员势力值之和 × 凝聚力系数
    """
    if not members:
        faction.power_value = 5.0
        return

    total_influence = sum(m.influence for m in members)
    faction.power_value = round(total_influence * faction.cohesion, 1)
    faction.member_ids = [m.id for m in members]


def update_all_faction_powers(factions: list[Faction], all_characters: list[Character]):
    """更新所有派系的力量值"""
    char_map = {c.id: c for c in all_characters}
    for f in factions:
        members = [char_map[mid] for mid in f.member_ids if mid in char_map and char_map[mid].is_alive]
        # 同时检查所有属于该派系的角色（以防 member_ids 不同步）
        faction_members = [c for c in all_characters
                           if c.faction == f.name and c.is_alive]
        all_members = list({m.id: m for m in (members + faction_members)}.values())
        update_faction_power(f, all_members)


# ── 怀孕与生产 ───────────────────────────────────────────

def check_pregnancy(consort: Character) -> bool:
    """
    检查就寝后是否怀孕。
    基础概率 20%，连续侍寝 +5%/次（需跟踪连续侍寝次数）
    """
    base_chance = 0.20

    if consort.role not in (CharacterRole.CONSORT, CharacterRole.EMPRESS):
        return False

    # 年龄修正
    if 18 <= consort.age <= 30:
        base_chance += 0.05
    elif consort.age > 35:
        base_chance -= 0.10

    return random.random() < base_chance


def advance_pregnancies(characters: list[Character]) -> list[dict]:
    """
    推进所有怀孕中后妃的孕期。
    返回本回合生产信息列表：[{"mother": Character, "gender": "男"/"女", "desc": "..."}, ...]
    """
    births = []
    for c in characters:
        if not c.is_pregnant:
            continue
        c.pregnancy_rounds += 1
        if c.pregnancy_rounds >= c.pregnancy_required:
            # 生产
            c.is_pregnant = False
            c.pregnancy_rounds = 0
            # 生产结果
            roll = random.random()
            if roll < 0.02:
                gender = "男"  # 双胞胎简化为一子一女
                desc = f"{c.name}诞下双胞胎（一子一女）"
            elif roll < 0.48:
                gender = "男"
                desc = f"{c.name}诞下一位皇子"
            elif roll < 0.94:
                gender = "女"
                desc = f"{c.name}诞下一位公主"
            else:
                gender = random.choice(["男", "女"])
                desc = f"{c.name}难产，所幸母子平安"

            births.append({"mother": c, "gender": gender, "desc": desc})
    return births


# ── 人物衰老 ─────────────────────────────────────────────

def process_aging(state: GameState, characters: list[Character]) -> list[str]:
    """推进年龄增长，检查衰老事件"""
    events = []

    # 每 10 回合所有人年龄 +1（简单模型）
    # 实际上每回合代表一段时间，这里简化
    # 皇帝衰老
    emperor_age = 25 + state.current_round  # 假设起始 25 岁
    if emperor_age >= 50 and emperor_age % 10 == 0:
        state.max_energy = max(1, state.max_energy - 1)
        if state.emperor_energy > state.max_energy:
            state.emperor_energy = state.max_energy
        events.append(f"皇帝年事渐高（{emperor_age}岁），精力值上限降至 {state.max_energy}")

    if state.max_energy <= 1:
        events.append("陛下年事已高，精力大不如前。或许是时候考虑身后之事了。")

    return events


# ── 皇帝势力值更新 ───────────────────────────────────────

def update_emperor_stats(state: GameState, factions: list[Faction]):
    """每回合结束时重新计算皇帝属性"""
    state.emperor_influence = calculate_emperor_influence(state, factions)

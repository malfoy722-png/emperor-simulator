"""
皇帝模拟器 —— 派系动态演化系统
实现派系分裂、结盟、崛起、衰落与消亡机制
"""

import random
from typing import Optional
from .models import Character, Faction, GameState, GlobalFact
from . import database as db


# ── 模块级状态追踪（跨回合持久化） ────────────────────────

_last_check_round = 0                    # 上次检查演化的回合号
_decline_counters = {}                   # {faction_id: 连续低于阈值的回合数}
_previous_powers = {}                    # {faction_id: 上回合力量值}
_active_alliances = {}                   # {frozenset(fid1, fid2): 已持续回合数}


# ── 主入口 ─────────────────────────────────────────────────

def check_faction_evolution(state: GameState, factions: list[Faction],
                            characters: list[Character]) -> list[str]:
    """
    检查并执行派系演化，返回演化事件描述列表。
    每 5-10 回合检查一次，每次最多触发一种演化事件。
    """
    global _last_check_round

    descriptions = []

    # 更新衰退计数器（无论是否触发检查都要更新，确保连续性）
    _update_decline_counters(factions)

    # 检查是否到了触发周期
    rounds_since = state.current_round - _last_check_round
    if rounds_since < 5:
        return descriptions

    # 随机化触发概率 30-50%，随间隔回合数递增
    base_chance = 0.30 + min(0.20, (rounds_since - 5) * 0.05)
    if random.random() > base_chance:
        return descriptions

    _last_check_round = state.current_round

    # 构建角色映射
    char_map = {c.id: c for c in characters}

    # 1. 派系分裂（优先级最高）
    for faction in factions:
        members = [char_map[mid] for mid in faction.member_ids
                   if mid in char_map and char_map[mid].is_alive]
        # 补充：也检查 faction 字段匹配但不在 member_ids 中的角色
        extra = [c for c in characters
                 if c.faction == faction.name and c.is_alive and c.id not in faction.member_ids]
        all_members = list({m.id: m for m in (members + extra)}.values())

        result = try_faction_split(faction, all_members, factions)
        if result:
            descriptions.append(result["description"])
            _record_event(state, result["description"], result.get("character_ids", []))
            # 更新涉及派系的力量
            _update_affected_factions(result, factions, char_map)
            break

    # 2. 派系结盟
    if not descriptions:
        result = try_faction_alliance(factions, characters, state)
        if result:
            descriptions.append(result["description"])
            _record_event(state, result["description"], [])
            # 更新结盟派系的力量
            for fid in result.get("faction_ids", []):
                for f in factions:
                    if f.id == fid:
                        db.update_faction(f)
                        break
            # 步骤 3 和 4 有 if not descriptions 守卫，自动跳过

    # 3. 新派系崛起
    if not descriptions:
        result = try_new_faction_rise(characters, factions)
        if result:
            descriptions.append(result["description"])
            _record_event(state, result["description"],
                         result.get("character_ids", []))
            _update_affected_factions(result, factions, char_map)

    # 4. 派系衰落
    if not descriptions:
        decline_msgs = check_faction_decline(factions, characters)
        for msg in decline_msgs:
            descriptions.append(msg)
            _record_event(state, msg, [])

    # 更新上一轮力量记录
    for f in factions:
        _previous_powers[f.id] = f.power_value

    return descriptions


# ── 1. 派系分裂 ────────────────────────────────────────────

def try_faction_split(faction: Faction, members: list[Character],
                      all_factions: list[Faction]) -> Optional[dict]:
    """
    尝试派系分裂。
    条件：派系力量 > 60，存在 2+ 个势力值 > 40 的成员，
          且这些成员间好感度或忠诚度差异 > 25。
    返回包含新派系信息的字典，或 None。
    """
    if faction.power_value <= 60 or len(members) < 3:
        return None

    # 找出势力值 > 40 的成员
    high_influence = [m for m in members if m.influence > 40]
    if len(high_influence) < 2:
        return None

    # 检查高势力成员之间的忠诚度/好感度差异
    loyalty_values = [m.loyalty for m in high_influence]
    affection_values = [m.affection for m in high_influence]
    loyalty_gap = max(loyalty_values) - min(loyalty_values)
    affection_gap = max(affection_values) - min(affection_values)

    if loyalty_gap <= 25 and affection_gap <= 25:
        return None  # 差异不够大，不分裂

    # 按综合得分（忠诚度 + 好感度的平均数）对所有成员排序
    scored_members = [(m, (m.loyalty + m.affection) / 2.0) for m in members]
    scored_members.sort(key=lambda x: x[1])

    # 找出相邻成员之间的最大得分间隔，在此处分裂
    max_gap = 0
    split_index = 1
    for i in range(1, len(scored_members)):
        gap = scored_members[i][1] - scored_members[i - 1][1]
        if gap > max_gap:
            max_gap = gap
            split_index = i

    # 如果最大间隔太小（< 10），不分裂
    if max_gap < 10:
        return None

    # 分裂为两组
    group_a = [m for m, _ in scored_members[:split_index]]
    group_b = [m for m, _ in scored_members[split_index:]]

    if len(group_a) < 1 or len(group_b) < 1:
        return None

    # 确定哪个组"离开"——得分较低（忠诚+好感低）的组更可能脱离
    # 得分较高的组保留原派系名称（更忠诚/亲近皇帝的）
    avg_a = sum((m.loyalty + m.affection) / 2.0 for m in group_a) / len(group_a)
    avg_b = sum((m.loyalty + m.affection) / 2.0 for m in group_b) / len(group_b)

    if avg_a >= avg_b:
        stay_group, leave_group = group_a, group_b
        stay_prefix, leave_prefix = "保守", "改革"
    else:
        stay_group, leave_group = group_b, group_a
        stay_prefix, leave_prefix = "保守", "改革"

    # 创建新派系
    new_faction_name = f"{leave_prefix}{faction.name}"
    # 避免名称冲突
    existing_names = {f.name for f in all_factions}
    if new_faction_name in existing_names:
        new_faction_name = f"新兴{faction.name}"

    new_faction = Faction(
        id=0,
        name=new_faction_name,
        description=f"从{faction.name}中分裂而出的派系，主张更{'激进' if leave_prefix == '改革' else '保守'}的路线",
        power_value=0.0,
        cohesion=0.7,
        core_interests=faction.core_interests,
        member_ids=[m.id for m in leave_group],
    )
    new_id = db.insert_faction(new_faction)
    new_faction.id = new_id

    # 更新原派系：移除离开的成员
    old_ids = list(faction.member_ids)
    leave_ids_set = {m.id for m in leave_group}
    faction.member_ids = [mid for mid in old_ids if mid not in leave_ids_set]

    # 补充：确保 stay_group 中不在 member_ids 的人也加入
    for m in stay_group:
        if m.id not in faction.member_ids:
            faction.member_ids.append(m.id)

    # 更新成员 faction 字段并写库
    for m in leave_group:
        m.faction = new_faction_name
        db.update_character(m)

    # 计算并更新两派力量值
    stay_influence = sum(m.influence for m in stay_group)
    leave_influence = sum(m.influence for m in leave_group)
    faction.power_value = round(stay_influence * faction.cohesion, 1)
    new_faction.power_value = round(leave_influence * new_faction.cohesion, 1)

    db.update_faction(faction)
    db.update_faction(new_faction)

    # 返回结果，供后续 steps 使用
    all_factions.append(new_faction)

    leave_names = "、".join(m.name for m in leave_group)
    stay_names = "、".join(m.name for m in stay_group)

    return {
        "description": (
            f"【派系分裂】{faction.name}内部产生严重分歧，一分为二。\n"
            f"  · {new_faction_name}（{leave_names}）——脱离原派系，主张改革路线\n"
            f"  · {faction.name}（{stay_names}）——留守原派系，趋于保守"
        ),
        "character_ids": [m.id for m in members],
        "new_faction": new_faction,
        "original_faction": faction,
        "type": "split",
    }


# ── 2. 派系结盟 ────────────────────────────────────────────

def try_faction_alliance(factions: list[Faction], characters: list[Character],
                         state: GameState) -> Optional[dict]:
    """
    尝试派系结盟。
    条件：两个派系面临共同威胁（第三方力量远超、或被皇帝打压）。
    """
    global _active_alliances

    # 排除帝党和内廷——它们不参与结盟
    eligible = [f for f in factions if f.name not in ("帝党", "内廷") and len(f.member_ids) >= 1]

    if len(eligible) < 2:
        return None

    # 找出所有可能的配对
    for i in range(len(eligible)):
        for j in range(i + 1, len(eligible)):
            f1, f2 = eligible[i], eligible[j]

            # 检查是否已在联盟中
            key = frozenset([f1.id, f2.id])
            if key in _active_alliances:
                # 已有联盟，检查是否瓦解
                rounds = _active_alliances[key]
                if rounds >= 3:
                    # 威胁解除，大概率瓦解
                    if random.random() < 0.7:
                        del _active_alliances[key]
                        # 恢复凝聚力
                        f1.cohesion = min(1.0, f1.cohesion + 0.15)
                        f2.cohesion = min(1.0, f2.cohesion + 0.15)
                        # 但力量会因联盟结束而下降
                        f1.power_value = round(f1.power_value * 0.9, 1)
                        f2.power_value = round(f2.power_value * 0.9, 1)
                        db.update_faction(f1)
                        db.update_faction(f2)
                        return {
                            "description": (
                                f"【联盟瓦解】{f1.name}与{f2.name}的临时联盟已瓦解。\n"
                                f"  共同威胁解除后，双方各自恢复了独立立场。"
                            ),
                            "faction_ids": [f1.id, f2.id],
                            "type": "alliance_break",
                        }
                    else:
                        # 小概率继续维持
                        _active_alliances[key] += 1
                        return None
                else:
                    _active_alliances[key] += 1
                    continue

            # 检查是否有共同威胁
            if not _has_common_threat(f1, f2, factions, state):
                continue

            # 形成联盟
            _active_alliances[key] = 0

            # 联盟效果：凝聚力和力量短期大增
            f1.cohesion = min(1.5, f1.cohesion + 0.3)
            f2.cohesion = min(1.5, f2.cohesion + 0.3)
            # 重新计算力量
            char_map = {c.id: c for c in characters}
            for fi in [f1, f2]:
                members = [char_map[mid] for mid in fi.member_ids
                          if mid in char_map and char_map[mid].is_alive]
                total_inf = sum(m.influence for m in members)
                fi.power_value = round(total_inf * fi.cohesion, 1)
                db.update_faction(fi)

            return {
                "description": (
                    f"【派系结盟】{f1.name}与{f2.name}面对共同威胁，结成临时联盟！\n"
                    f"  两派力量短期大增，在朝堂上将统一立场。\n"
                    f"  但此联盟根基不稳——威胁一旦解除，联盟大概率瓦解。"
                ),
                "faction_ids": [f1.id, f2.id],
                "type": "alliance",
            }

    return None


def _has_common_threat(f1: Faction, f2: Faction, all_factions: list[Faction],
                       state: GameState) -> bool:
    """检查两个派系是否面临共同威胁"""
    # 威胁类型1：存在一个力量远超两者的第三方派系
    for f3 in all_factions:
        if f3.id == f1.id or f3.id == f2.id:
            continue
        if f3.power_value > (f1.power_value + f2.power_value) * 1.2:
            return True

    # 威胁类型2：皇帝势力值很高（> 65），两个派系力量都偏弱（< 35）
    if state.emperor_influence > 65 and f1.power_value < 35 and f2.power_value < 35:
        return True

    # 威胁类型3：两个派系力量都在下降（与上一轮相比）
    global _previous_powers
    prev1 = _previous_powers.get(f1.id, f1.power_value)
    prev2 = _previous_powers.get(f2.id, f2.power_value)
    if f1.power_value < prev1 and f2.power_value < prev2:
        decline1 = prev1 - f1.power_value
        decline2 = prev2 - f2.power_value
        if decline1 > 5 and decline2 > 5:
            return True

    return False


# ── 3. 新派系崛起 ──────────────────────────────────────────

def try_new_faction_rise(characters: list[Character],
                         factions: list[Faction]) -> Optional[dict]:
    """
    尝试新派系崛起。
    条件：某个非派系核心的大臣势力值 > 50，且拥有至少 2 名盟友。
    """
    # 获取所有关系
    all_relations = db.get_all_relations()

    # 找出所有盟友关系
    ally_pairs = {}  # {cid: [target_ids]}
    for r in all_relations:
        if r.relation_type == "ally" and r.strength >= 40:
            ally_pairs.setdefault(r.character_id, []).append(r.target_id)
            ally_pairs.setdefault(r.target_id, []).append(r.character_id)

    # 构建派系成员映射
    faction_members = {}  # {faction_name: [character]}
    for c in characters:
        if not c.is_alive or c.faction not in [f.name for f in factions]:
            continue
        faction_members.setdefault(c.faction, []).append(c)

    # 逐个检查大臣
    ministers = [c for c in characters
                 if c.role.value == "大臣" and c.is_alive]

    # 按势力值降序排列，优先考虑最强大的
    ministers.sort(key=lambda c: c.influence, reverse=True)

    for minister in ministers:
        if minister.influence <= 50:
            continue

        # 检查该大臣是否已是派系核心（势力值最高的成员）
        same_faction_members = faction_members.get(minister.faction, [])
        if same_faction_members:
            max_influence = max(m.influence for m in same_faction_members)
            if minister.influence >= max_influence * 0.9:
                # 该大臣是目前派系中势力最强或接近最强的，属于核心
                continue

        # 检查盟友数量
        allies_ids = set(ally_pairs.get(minister.id, []))
        if len(allies_ids) < 2:
            continue

        # 找出愿意跟随的盟友（同派系且存活）
        follower_ids = []
        for aid in allies_ids:
            ally = next((c for c in characters if c.id == aid and c.is_alive), None)
            if ally and ally.faction == minister.faction:
                follower_ids.append(aid)

        # 至少需要 1 名同派系盟友跟随（加上发起人自己 = 2 人）
        if len(follower_ids) < 1:
            continue

        # 选最多 2 名盟友跟随（避免一次带走太多人）
        follower_ids = follower_ids[:2]

        # 创建新派系
        new_name = _generate_new_faction_name(minister, factions)

        all_followers = [minister.id] + follower_ids
        follower_names = []
        for cid in all_followers:
            c = next((ch for ch in characters if ch.id == cid), None)
            if c:
                follower_names.append(c.name)
                c.faction = new_name
                db.update_character(c)

        new_faction = Faction(
            id=0,
            name=new_name,
            description=f"以{minister.name}为首的新兴派系，从{minister.faction}中独立而出",
            power_value=0.0,
            cohesion=0.75,
            core_interests=f"以{minister.name}的个人目标为核心",
            member_ids=all_followers,
        )
        new_id = db.insert_faction(new_faction)
        new_faction.id = new_id

        # 计算新派系力量
        total_influence = sum(
            next((c.influence for c in characters if c.id == cid), 0)
            for cid in all_followers
        )
        new_faction.power_value = round(total_influence * new_faction.cohesion, 1)
        db.update_faction(new_faction)

        # 更新原派系 member_ids
        for f in factions:
            if f.name == minister.faction:
                f.member_ids = [mid for mid in f.member_ids if mid not in all_followers]
                db.update_faction(f)
                break

        factions.append(new_faction)

        return {
            "description": (
                f"【新派系崛起】{minister.name}势力渐大，自立门户！\n"
                f"  · 从{minister.faction}中分裂而出，创建「{new_name}」\n"
                f"  · 成员：{'、'.join(follower_names)}\n"
                f"  · {minister.name}势力已达{minister.influence}，不甘人下，决意另起炉灶。"
            ),
            "character_ids": all_followers,
            "leader_id": minister.id,
            "new_faction": new_faction,
            "type": "rise",
        }

    return None


def _generate_new_faction_name(leader: Character, existing_factions: list[Faction]) -> str:
    """根据领袖特征生成新派系名称"""
    existing_names = {f.name for f in existing_factions}

    # 候选名称列表
    candidates = []

    # 基于原派系生成
    if leader.faction == "清流派":
        candidates.extend(["新兴文官派", "革新文官派", "实干派"])
    elif leader.faction == "军功派":
        candidates.extend(["边军派", "新兴武官派", "征伐派"])
    elif leader.faction == "外戚派":
        candidates.extend([f"{leader.name}氏", f"{leader.name[0]}氏外戚"])
    else:
        candidates.extend([f"{leader.name}派", f"{leader.name[0]}氏派"])

    # 通用备选
    candidates.extend(["自立派", "新兴势力", "在野派"])

    for name in candidates:
        if name not in existing_names:
            return name

    # 全部重名则加编号
    base = f"{leader.name}派"
    for i in range(2, 100):
        name = f"{base}{i}"
        if name not in existing_names:
            return name

    return f"{leader.name}新派"


# ── 4. 派系衰落与消亡 ──────────────────────────────────────

def check_faction_decline(factions: list[Faction],
                          characters: list[Character]) -> list[str]:
    """
    检查派系衰落。
    条件：派系力量值连续 5+ 回合 < 20。
    排除帝党和内廷（这些派系不会真正衰落）。
    """
    global _decline_counters

    descriptions = []
    non_declinable = {"帝党", "内廷"}

    for f in factions:
        if f.name in non_declinable:
            continue

        if f.power_value < 20:
            _decline_counters[f.id] = _decline_counters.get(f.id, 0) + 1
            rounds_below = _decline_counters[f.id]

            if rounds_below >= 5 and f.cohesion > 0.1:
                # 触发衰落
                f.cohesion = 0.1
                f.power_value = 1.0
                f.description = f"{f.description}（已名存实亡）"
                db.update_faction(f)

                # 成员渐散：部分成员忠诚度微降
                char_map = {c.id: c for c in characters}
                scattered = []
                for mid in f.member_ids:
                    m = char_map.get(mid)
                    if m and m.is_alive:
                        m.loyalty = max(0, m.loyalty - random.randint(3, 8))
                        db.update_character(m)
                        scattered.append(m.name)

                descriptions.append(
                    f"【派系衰落】{f.name}连续{rounds_below}回合力量低迷，已名存实亡。\n"
                    f"  · 成员{'、'.join(scattered[:5])}"
                    f"{'等' if len(scattered) > 5 else ''}人心涣散，忠诚度下降。\n"
                    f"  · 该派系在朝堂上已几乎失去影响力。"
                )

                # 重置计数器避免重复触发
                _decline_counters[f.id] = 0
        else:
            # 力量恢复，重置计数器
            if f.id in _decline_counters and _decline_counters[f.id] > 0:
                _decline_counters[f.id] = max(0, _decline_counters[f.id] - 2)
            else:
                _decline_counters[f.id] = 0

    return descriptions


# ── 辅助函数 ───────────────────────────────────────────────

def _update_decline_counters(factions: list[Faction]):
    """更新所有派系的衰退计数器（每回合调用）"""
    global _decline_counters

    non_declinable = {"帝党", "内廷"}
    for f in factions:
        if f.name in non_declinable:
            continue
        if f.power_value < 20:
            _decline_counters[f.id] = _decline_counters.get(f.id, 0) + 1
        else:
            # 力量恢复时缓慢递减计数器
            current = _decline_counters.get(f.id, 0)
            _decline_counters[f.id] = max(0, current - 2)


def _record_event(state: GameState, description: str, character_ids: list[int]):
    """记录演化事件到全局事实源"""
    db.add_global_fact(GlobalFact(
        id=0,
        round_number=state.current_round,
        description=description,
        related_character_ids=character_ids,
    ))


def _update_affected_factions(result: dict, factions: list[Faction],
                               char_map: dict):
    """
    演化事件后，更新受影响派系的力量值并写库。
    处理 split 和 rise 两种类型。
    """
    evt_type = result.get("type", "")

    if evt_type == "split":
        # 原派系和新派系都已更新
        original = result.get("original_faction")
        new_faction = result.get("new_faction")
        if original:
            db.update_faction(original)
        if new_faction:
            db.update_faction(new_faction)

    elif evt_type == "rise":
        # 新派系已创建，需要更新原派系力量
        new_faction = result.get("new_faction")
        if new_faction:
            db.update_faction(new_faction)
        # 原派系在 try_new_faction_rise 中已更新 member_ids 并写库

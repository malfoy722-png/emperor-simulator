"""
皇帝模拟器 —— 成就系统
独立的成就定义、检查与展示模块。
不修改任何其他文件，由引擎在回合结算时调用 check_achievements()。
"""

from .models import GameState, Character, Faction, CharacterRole


# ── 成就定义库 ─────────────────────────────────────────────
# 19 个成就，分 6 大类。check 签名为 (state, chars, factions, ctx) -> bool

ACHIEVEMENTS: dict[str, dict] = {

    # ════════════════════════════════════════════════════════
    # 盛世类（3 个）
    # ════════════════════════════════════════════════════════

    "glorious_era": {
        "id": "glorious_era",
        "name": "开创盛世",
        "description": "国库充盈、威望崇高、朝野安定",
        "category": "盛世",
        "icon": "👑",
        "check": lambda state, chars, factions, ctx: (
            state.treasury_balance > 5000
            and state.emperor_prestige > 80
            and not any(
                c.threat_level_value >= 50
                for c in chars
                if c.role == CharacterRole.MINISTER and c.is_alive
            )
        ),
    },
    "wealthiest_realm": {
        "id": "wealthiest_realm",
        "name": "富甲天下",
        "description": "国库累计收入突破 50000 两",
        "category": "盛世",
        "icon": "💰",
        "check": lambda state, chars, factions, ctx: ctx.get("total_revenue", 0) >= 50000,
    },
    "hearts_won": {
        "id": "hearts_won",
        "name": "天下归心",
        "description": "所有大臣忠诚度均不低于 70",
        "category": "盛世",
        "icon": "🤝",
        "check": lambda state, chars, factions, ctx: (
            len([c for c in chars
                 if c.role == CharacterRole.MINISTER and c.is_alive]) > 0
            and all(
                c.loyalty >= 70
                for c in chars
                if c.role == CharacterRole.MINISTER and c.is_alive
            )
        ),
    },

    # ════════════════════════════════════════════════════════
    # 武功类（3 个）
    # ════════════════════════════════════════════════════════

    "iron_fist": {
        "id": "iron_fist",
        "name": "铁腕霸主",
        "description": "累计处理 5 次以上高威胁人物",
        "category": "武功",
        "icon": "⚔️",
        "check": lambda state, chars, factions, ctx: ctx.get("threats_handled", 0) >= 5,
    },
    "eternal_emperor": {
        "id": "eternal_emperor",
        "name": "千古一帝",
        "description": "完成「千古一帝」帝王志向",
        "category": "武功",
        "icon": "🐉",
        "check": lambda state, chars, factions, ctx: (
            "千古一帝" in ctx.get("ambitions_completed", [])
        ),
    },
    "realm_unifier": {
        "id": "realm_unifier",
        "name": "扫清六合",
        "description": "经历 3 次以上里程碑事件且全部妥善解决",
        "category": "武功",
        "icon": "🏴",
        "check": lambda state, chars, factions, ctx: ctx.get("milestones_resolved", 0) >= 3,
    },

    # ════════════════════════════════════════════════════════
    # 传承类（3 个）
    # ════════════════════════════════════════════════════════

    "ten_children": {
        "id": "ten_children",
        "name": "十子登科",
        "description": "拥有 10 个以上子嗣",
        "category": "传承",
        "icon": "👶",
        "check": lambda state, chars, factions, ctx: (
            len([c for c in chars
                 if c.role in (CharacterRole.PRINCE, CharacterRole.PRINCESS)
                 and c.is_alive]) >= 10
        ),
    },
    "wise_successor": {
        "id": "wise_successor",
        "name": "培养明君",
        "description": "完成「培养明君」帝王志向，禅让后江山稳固",
        "category": "传承",
        "icon": "🎓",
        "check": lambda state, chars, factions, ctx: (
            "培养明君" in ctx.get("ambitions_completed", [])
        ),
    },
    "three_generations": {
        "id": "three_generations",
        "name": "三代同朝",
        "description": "皇位传承至第三代",
        "category": "传承",
        "icon": "🏛️",
        "check": lambda state, chars, factions, ctx: state.generation >= 3,
    },

    # ════════════════════════════════════════════════════════
    # 后宫类（2 个）
    # ════════════════════════════════════════════════════════

    "harmonious_harem": {
        "id": "harmonious_harem",
        "name": "后宫和睦",
        "description": "所有后妃好感度均不低于 70",
        "category": "后宫",
        "icon": "🌸",
        "check": lambda state, chars, factions, ctx: (
            len([c for c in chars
                 if c.role in (CharacterRole.EMPRESS, CharacterRole.CONSORT)
                 and c.is_alive]) > 0
            and all(
                c.affection >= 70
                for c in chars
                if c.role in (CharacterRole.EMPRESS, CharacterRole.CONSORT)
                and c.is_alive
            )
        ),
    },
    "romantic_emperor": {
        "id": "romantic_emperor",
        "name": "风流帝王",
        "description": "完成「风流帝王」帝王志向",
        "category": "后宫",
        "icon": "💋",
        "check": lambda state, chars, factions, ctx: (
            "风流帝王" in ctx.get("ambitions_completed", [])
        ),
    },

    # ════════════════════════════════════════════════════════
    # 逆袭类（3 个）
    # ════════════════════════════════════════════════════════

    "turn_the_tide": {
        "id": "turn_the_tide",
        "name": "力挽狂澜",
        "description": "从国库赤字恢复至充盈状态",
        "category": "逆袭",
        "icon": "🌊",
        "check": lambda state, chars, factions, ctx: (
            ctx.get("was_deficit", False) and state.treasury_balance > 2000
        ),
    },
    "purge_the_corrupt": {
        "id": "purge_the_corrupt",
        "name": "铲除奸臣",
        "description": "累计处理 3 次以上奸臣（忠诚低下且势力庞大之人）",
        "category": "逆袭",
        "icon": "🗡️",
        "check": lambda state, chars, factions, ctx: (
            ctx.get("corrupt_ministers_handled", 0) >= 3
        ),
    },
    "restoration": {
        "id": "restoration",
        "name": "中兴之主",
        "description": "完成「中兴之主」帝王志向",
        "category": "逆袭",
        "icon": "🔥",
        "check": lambda state, chars, factions, ctx: (
            "中兴之主" in ctx.get("ambitions_completed", [])
        ),
    },

    # ════════════════════════════════════════════════════════
    # 挑战类（5 个）
    # ════════════════════════════════════════════════════════

    "benevolent_ruler": {
        "id": "benevolent_ruler",
        "name": "仁德之君",
        "description": "完成「仁德之君」帝王志向",
        "category": "挑战",
        "icon": "🕊️",
        "check": lambda state, chars, factions, ctx: (
            "仁德之君" in ctx.get("ambitions_completed", [])
        ),
    },
    "long_lived": {
        "id": "long_lived",
        "name": "长寿君王",
        "description": "皇帝年过八十",
        "category": "挑战",
        "icon": "🎂",
        "check": lambda state, chars, factions, ctx: state.emperor_age >= 80,
    },
    "eternal_legacy": {
        "id": "eternal_legacy",
        "name": "百世流芳",
        "description": "游戏结束时威望不低于 90",
        "category": "挑战",
        "icon": "⭐",
        "check": lambda state, chars, factions, ctx: (
            state.game_over and state.emperor_prestige >= 90
        ),
    },
    "diligent_ruler": {
        "id": "diligent_ruler",
        "name": "勤政典范",
        "description": "连续 20 回合勤政不辍",
        "category": "挑战",
        "icon": "📜",
        "check": lambda state, chars, factions, ctx: (
            ctx.get("rounds_not_skipped", 0) >= 20
        ),
    },
    "dynasty_founder": {
        "id": "dynasty_founder",
        "name": "盛世奠基人",
        "description": "完成任意 2 个帝王志向（可跨代完成）",
        "category": "挑战",
        "icon": "🏆",
        "check": lambda state, chars, factions, ctx: (
            len(ctx.get("ambitions_completed", [])) >= 2
        ),
    },
}


# ── 公开接口 ────────────────────────────────────────────────

def check_achievements(
    state: GameState,
    characters: list[Character],
    factions: list[Faction],
    context: dict,
) -> list[dict]:
    """
    检查所有成就条件，返回新解锁的成就列表。

    参数：
        state:      当前游戏状态（GameState）
        characters: 所有角色列表（alive + dead）
        factions:   所有派系列表
        context:    额外上下文，必须包含：
                    - unlocked_ids (list[str]): 已解锁的成就 ID 列表
                    - 以及 init_achievement_tracking() 返回的各项追踪计数器

    返回：
        新解锁的成就信息列表，每项为：
        {"id": "xxx", "name": "xxx", "description": "xxx", "category": "xxx", "icon": "🏆"}
    """
    unlocked_ids = set(context.get("unlocked_ids", []))
    newly_unlocked: list[dict] = []

    for ach_id, ach_def in ACHIEVEMENTS.items():
        if ach_id in unlocked_ids:
            continue
        try:
            if ach_def["check"](state, characters, factions, context):
                newly_unlocked.append({
                    "id": ach_def["id"],
                    "name": ach_def["name"],
                    "description": ach_def["description"],
                    "category": ach_def["category"],
                    "icon": ach_def["icon"],
                })
        except Exception:
            # 单个成就检查异常不中断整体检查
            pass

    return newly_unlocked


def get_achievement_summary(unlocked_ids: list[str]) -> str:
    """
    格式化已解锁成就的展示文本（按分类排列）。

    参数：
        unlocked_ids: 已解锁的成就 ID 列表

    返回：
        多行中文展示文本
    """
    if not unlocked_ids:
        return "暂无成就解锁。"

    # 按分类整理
    by_category: dict[str, list[dict]] = {}
    for ach_id in unlocked_ids:
        ach = ACHIEVEMENTS.get(ach_id)
        if not ach:
            continue
        by_category.setdefault(ach["category"], []).append(ach)

    lines = [f"━━━ 已解锁成就（共 {len(unlocked_ids)} 项）━━━", ""]

    # 固定分类顺序
    for cat in ("盛世", "武功", "传承", "后宫", "逆袭", "挑战"):
        if cat in by_category:
            lines.append(f"【{cat}】")
            for ach in by_category[cat]:
                lines.append(f"  {ach['icon']} {ach['name']} —— {ach['description']}")
            lines.append("")

    return "\n".join(lines)


def init_achievement_tracking() -> dict:
    """
    返回初始的成就追踪计数器字典。

    引擎在新游戏开始时调用此函数获取初始 context，
    并在游戏过程中更新各项计数（total_revenue、threats_handled 等），
    每回合结算后将此 context 传给 check_achievements()。

    返回字典的键说明：
        total_revenue             — 累计国库总收入（含跨代累加）
        threats_handled           — 累计镇压/处理高威胁人物次数
        milestones_resolved       — 成功解决的里程碑事件次数
        rounds_not_skipped        — 连续不跳过回合数
        corrupt_ministers_handled — 累计处理奸臣（忠诚<20 且势力>50）次数
        was_deficit               — 是否曾经历过国库赤字（余额<0）
        ambitions_completed       — 已完成的帝王志向名称列表
        unlocked_ids              — 已解锁的成就 ID 列表
    """
    return {
        "total_revenue": 0,
        "threats_handled": 0,
        "milestones_resolved": 0,
        "rounds_not_skipped": 0,
        "corrupt_ministers_handled": 0,
        "was_deficit": False,
        "ambitions_completed": [],
        "unlocked_ids": [],
    }

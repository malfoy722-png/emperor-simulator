"""
皇帝模拟器 —— 帝王志向追踪系统
追踪 7 种帝王志向的完成进度，检查胜利条件
"""

from dataclasses import dataclass, field
from typing import Optional
from .models import Character, Faction, GameState, TreasuryStatus, CharacterRole


@dataclass
class AmbitionProgress:
    """单次志向检查的结果"""
    ambition_name: str
    conditions: list[dict] = field(default_factory=list)
    # 每项: {"label": str, "current": str, "target": str, "met": bool}
    all_met: bool = False
    summary: str = ""


class AmbitionTracker:
    """帝王志向追踪器 —— 每回合结算时调用"""

    def __init__(self, state: GameState, characters: list[Character],
                 factions: list[Faction]):
        self.state = state
        self.characters = characters
        self.factions = factions

    def check(self) -> AmbitionProgress:
        """根据当前志向检查进度"""
        ambition = self.state.ambition
        if ambition == "中兴之主":
            return self._check_zhongxing()
        elif ambition == "开创盛世":
            return self._check_shengshi()
        elif ambition == "铁腕霸主":
            return self._check_bawang()
        elif ambition == "仁德之君":
            return self._check_rende()
        elif ambition == "风流帝王":
            return self._check_fengliu()
        elif ambition == "培养明君":
            return self._check_mingjun()
        elif ambition == "千古一帝":
            return self._check_qiangu()
        else:
            return self._unknown_ambition()

    # ── 中兴之主 ───────────────────────────────────────

    def _check_zhongxing(self) -> AmbitionProgress:
        progress = AmbitionProgress(ambition_name="中兴之主")

        # 条件1：国库从危急恢复至充盈，持续10回合
        treas_status = TreasuryStatus
        balance = self.state.treasury_balance
        is_abundant = balance > 2000

        if is_abundant:
            self._inc_counter("zhongxing_abundant_rounds", 1)
        else:
            self._reset_counter("zhongxing_abundant_rounds")

        abundant_rounds = self._get_counter("zhongxing_abundant_rounds")
        # 初始是否从危急中来——简化：曾经国库<500 就记录
        was_critical = self._get_counter("zhongxing_was_critical") > 0
        if balance < 500:
            self._set_counter("zhongxing_was_critical", 1)

        cond1_met = was_critical and abundant_rounds >= 10
        progress.conditions.append({
            "label": "国库充盈持续10回合",
            "current": f"{'曾经历危急 ✓' if was_critical else '未经历危急'} | 持续充盈 {abundant_rounds} 回合",
            "target": "经历危急 → 充盈持续10回合",
            "met": cond1_met,
        })

        # 条件2：所有派系力量均衡（差≤20）
        powers = [f.power_value for f in self.factions if f.power_value > 5]
        if len(powers) >= 2:
            max_power = max(powers)
            min_power = min(powers)
            power_diff = max_power - min_power
        else:
            power_diff = 0

        cond2_met = power_diff <= 20
        progress.conditions.append({
            "label": "派系力量均衡",
            "current": f"派系力量差 {power_diff:.0f}",
            "target": "任意两派系力量差 ≤ 20",
            "met": cond2_met,
        })

        progress.all_met = cond1_met and cond2_met
        progress.summary = self._make_summary(progress)
        return progress

    # ── 开创盛世 ───────────────────────────────────────

    def _check_shengshi(self) -> AmbitionProgress:
        progress = AmbitionProgress(ambition_name="开创盛世")

        # 条件1：国库充盈持续20回合
        if self.state.treasury_balance > 2000:
            self._inc_counter("shengshi_abundant_rounds", 1)
        else:
            self._reset_counter("shengshi_abundant_rounds")

        cond1_met = self._get_counter("shengshi_abundant_rounds") >= 20
        progress.conditions.append({
            "label": "国库充盈持续20回合",
            "current": f"持续 {self._get_counter('shengshi_abundant_rounds')} 回合",
            "target": "20 回合",
            "met": cond1_met,
        })

        # 条件2：所有大臣忠诚度≥60
        ministers = [c for c in self.characters
                     if c.role == CharacterRole.MINISTER and c.is_alive]
        min_loyalty = min((m.loyalty for m in ministers), default=0)
        cond2_met = min_loyalty >= 60
        progress.conditions.append({
            "label": "所有大臣忠诚度 ≥ 60",
            "current": f"最低忠诚度 {min_loyalty}",
            "target": "≥ 60",
            "met": cond2_met,
        })

        # 条件3：连续20回合无民变无外患
        # 用 peace_counter 追踪，在 engine 中发生民变/外患时重置
        peace_rounds = self._get_counter("shengshi_peace_rounds")
        cond3_met = peace_rounds >= 20
        progress.conditions.append({
            "label": "连续无民变/外患",
            "current": f"连续 {peace_rounds} 回合",
            "target": "20 回合",
            "met": cond3_met,
        })

        progress.all_met = cond1_met and cond2_met and cond3_met
        progress.summary = self._make_summary(progress)
        return progress

    # ── 铁腕霸主 ───────────────────────────────────────

    def _check_bawang(self) -> AmbitionProgress:
        progress = AmbitionProgress(ambition_name="铁腕霸主")

        # 条件1：所有非帝党派系力量≤10
        non_imperial = [f for f in self.factions
                        if f.name != "帝党" and f.power_value > 0]
        max_non_imperial = max((f.power_value for f in non_imperial), default=0)
        cond1_met = max_non_imperial <= 10
        progress.conditions.append({
            "label": "非帝党派系力量 ≤ 10",
            "current": f"最大非帝党派系力量 {max_non_imperial:.0f}",
            "target": "≤ 10",
            "met": cond1_met,
        })

        # 条件2：皇帝势力值≥80
        cond2_met = self.state.emperor_influence >= 80
        progress.conditions.append({
            "label": "皇帝势力值 ≥ 80",
            "current": str(self.state.emperor_influence),
            "target": "≥ 80",
            "met": cond2_met,
        })

        # 条件3：存活50回合
        cond3_met = self.state.current_round >= 50
        progress.conditions.append({
            "label": "存活 50 回合",
            "current": f"{self.state.current_round} 回合",
            "target": "50 回合",
            "met": cond3_met,
        })

        progress.all_met = cond1_met and cond2_met and cond3_met
        progress.summary = self._make_summary(progress)
        return progress

    # ── 仁德之君 ───────────────────────────────────────

    def _check_rende(self) -> AmbitionProgress:
        progress = AmbitionProgress(ambition_name="仁德之君")

        # 条件1：连续20回合不处死人物
        no_exec_rounds = self._get_counter("rende_no_exec_rounds")
        cond1_met = no_exec_rounds >= 20
        progress.conditions.append({
            "label": "连续不处死人物",
            "current": f"连续 {no_exec_rounds} 回合",
            "target": "20 回合",
            "met": cond1_met,
        })

        # 条件2：赈灾/民生支出占比≥20%
        relief_ratio = self._get_counter("rende_relief_ratio")
        cond2_met = relief_ratio >= 20
        progress.conditions.append({
            "label": "赈灾/民生支出占比 ≥ 20%",
            "current": f"{relief_ratio}%",
            "target": "≥ 20%",
            "met": cond2_met,
        })

        progress.all_met = cond1_met and cond2_met
        progress.summary = self._make_summary(progress)
        return progress

    # ── 风流帝王 ───────────────────────────────────────

    def _check_fengliu(self) -> AmbitionProgress:
        progress = AmbitionProgress(ambition_name="风流帝王")

        # 条件1：后妃≥10人
        consorts = [c for c in self.characters
                    if c.role in (CharacterRole.CONSORT, CharacterRole.EMPRESS)
                    and c.is_alive]
        cond1_met = len(consorts) >= 10
        progress.conditions.append({
            "label": "后妃人数 ≥ 10",
            "current": str(len(consorts)),
            "target": "≥ 10 人",
            "met": cond1_met,
        })

        # 条件2：5位以上皇嗣
        princes = [c for c in self.characters
                   if c.role == CharacterRole.PRINCE and c.is_alive]
        princesses = [c for c in self.characters
                      if c.role == CharacterRole.PRINCESS and c.is_alive]
        total_children = len(princes) + len(princesses)
        cond2_met = total_children >= 5
        progress.conditions.append({
            "label": "拥有 5 位以上皇嗣",
            "current": f"{total_children} 位（皇子{len(princes)}，公主{len(princesses)}）",
            "target": "≥ 5 位",
            "met": cond2_met,
        })

        # 条件3：所有后妃好感度≥50
        min_affection = min((c.affection for c in consorts), default=0)
        cond3_met = min_affection >= 50 and len(consorts) > 0
        progress.conditions.append({
            "label": "所有后妃好感度 ≥ 50",
            "current": f"最低好感度 {min_affection}",
            "target": "≥ 50",
            "met": cond3_met,
        })

        progress.all_met = cond1_met and cond2_met and cond3_met
        progress.summary = self._make_summary(progress)
        return progress

    # ── 培养明君 ───────────────────────────────────────

    def _check_mingjun(self) -> AmbitionProgress:
        progress = AmbitionProgress(ambition_name="培养明君")

        # 条件1：成年皇子能力≥7 忠诚≥80
        princes = [c for c in self.characters
                   if c.role == CharacterRole.PRINCE and c.is_alive and c.is_adult]
        qualified = [p for p in princes if p.ability >= 7 and p.loyalty >= 80]
        cond1_met = len(qualified) >= 1
        progress.conditions.append({
            "label": "拥有一位成年皇子（能力≥7 忠诚≥80）",
            "current": f"成年皇子 {len(princes)} 位，合格 {len(qualified)} 位",
            "target": "≥ 1 位合格",
            "met": cond1_met,
        })

        # 条件2：成功禅让后5回合稳定
        abdicated = self._get_counter("mingjun_abdicated") > 0
        stable_rounds = self._get_counter("mingjun_stable_after_abdication")
        cond2_met = abdicated and stable_rounds >= 5
        progress.conditions.append({
            "label": "禅让后 5 回合内国家稳定",
            "current": "已禅让" if abdicated else "尚未禅让",
            "target": "禅让 + 5 回合稳定",
            "met": cond2_met,
        })

        progress.all_met = cond1_met and cond2_met
        progress.summary = self._make_summary(progress)
        return progress

    # ── 千古一帝 ───────────────────────────────────────

    def _check_qiangu(self) -> AmbitionProgress:
        progress = AmbitionProgress(ambition_name="千古一帝")

        # 子条件1：开创盛世
        shengshi = self._get_counter("qiangu_shengshi_done")
        cond1_met = shengshi > 0
        progress.conditions.append({
            "label": "完成「开创盛世」",
            "current": "已完成 ✓" if cond1_met else "未完成",
            "target": "完成开创盛世全部条件",
            "met": cond1_met,
        })

        # 子条件2：中兴之主
        zhongxing = self._get_counter("qiangu_zhongxing_done")
        cond2_met = zhongxing > 0
        progress.conditions.append({
            "label": "完成「中兴之主」",
            "current": "已完成 ✓" if cond2_met else "未完成",
            "target": "完成中兴之主全部条件",
            "met": cond2_met,
        })

        # 子条件3：版图扩张
        expanded = self._get_counter("qiangu_expanded")
        cond3_met = expanded > 0
        progress.conditions.append({
            "label": "版图扩张 / 邻国称臣",
            "current": "已完成 ✓" if cond3_met else "未触发",
            "target": "至少完成一项",
            "met": cond3_met,
        })

        progress.all_met = cond1_met and cond2_met and cond3_met
        progress.summary = self._make_summary(progress)
        return progress

    def _unknown_ambition(self) -> AmbitionProgress:
        return AmbitionProgress(
            ambition_name="未知",
            summary="未设定帝王志向。",
        )

    # ── 计数器管理（存储在 state 的 JSON 字段中） ──────

    def _get_counters(self) -> dict:
        """从 state 中读取计数器字典"""
        raw = getattr(self.state, 'ambition_counters', None)
        if raw is None or raw == "":
            return {}
        import json
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return {}

    def _save_counters(self, counters: dict):
        """将计数器字典存回 state"""
        import json
        self.state.ambition_counters = json.dumps(counters, ensure_ascii=False)

    def _get_counter(self, key: str) -> int:
        return self._get_counters().get(key, 0)

    def _set_counter(self, key: str, value: int):
        c = self._get_counters()
        c[key] = value
        self._save_counters(c)

    def _inc_counter(self, key: str, delta: int = 1):
        c = self._get_counters()
        c[key] = c.get(key, 0) + delta
        self._save_counters(c)

    def _reset_counter(self, key: str):
        c = self._get_counters()
        c[key] = 0
        self._save_counters(c)

    def _make_summary(self, progress: AmbitionProgress) -> str:
        """生成进度摘要文本"""
        met = sum(1 for c in progress.conditions if c["met"])
        total = len(progress.conditions)
        pct = int(met / total * 100) if total > 0 else 0

        lines = [f"帝王志向「{progress.ambition_name}」进度：{met}/{total} ({pct}%)"]
        for c in progress.conditions:
            icon = "✓" if c["met"] else "○"
            lines.append(f"  {icon} {c['label']}: {c['current']}（目标：{c['target']}）")

        if progress.all_met:
            lines.append("")
            lines.append("✦ 所有条件已达成！帝王志向完成！")

        return "\n".join(lines)


# ── 模块级便捷函数 ───────────────────────────────────────

def check_ambition_progress(state: GameState, characters: list[Character],
                            factions: list[Faction]) -> AmbitionProgress:
    """检查当前帝王志向的完成进度"""
    tracker = AmbitionTracker(state, characters, factions)
    return tracker.check()


def on_peaceful_round(state: GameState):
    """标记一个和平回合（无民变无外患）"""
    tracker = AmbitionTracker(state, [], [])
    tracker._inc_counter("shengshi_peace_rounds", 1)


def on_unrest_event(state: GameState):
    """重置和平计数器（发生了民变或外患）"""
    tracker = AmbitionTracker(state, [], [])
    tracker._reset_counter("shengshi_peace_rounds")


def on_execution(state: GameState):
    """重置不处死计数器"""
    tracker = AmbitionTracker(state, [], [])
    tracker._reset_counter("rende_no_exec_rounds")


def on_no_execution_round(state: GameState):
    """递增不处死计数器"""
    tracker = AmbitionTracker(state, [], [])
    tracker._inc_counter("rende_no_exec_rounds", 1)


def on_abdication(state: GameState):
    """标记禅让事件"""
    tracker = AmbitionTracker(state, [], [])
    tracker._set_counter("mingjun_abdicated", 1)
    tracker._reset_counter("mingjun_stable_after_abdication")


def on_expansion_event(state: GameState):
    """标记版图扩张事件"""
    tracker = AmbitionTracker(state, [], [])
    tracker._set_counter("qiangu_expanded", 1)


def record_sub_ambition_completion(state: GameState, ambition_name: str):
    """记录千古一帝的子条件完成"""
    tracker = AmbitionTracker(state, [], [])
    if ambition_name == "开创盛世":
        tracker._set_counter("qiangu_shengshi_done", 1)
    elif ambition_name == "中兴之主":
        tracker._set_counter("qiangu_zhongxing_done", 1)


def update_counters_after_settlement(state: GameState, had_unrest: bool = False,
                                      had_execution: bool = False,
                                      had_relief_spending: bool = False):
    """
    每回合结算后更新志向追踪计数器。
    由 main.py 在结算展示后调用。

    参数：
    - had_unrest: 本回合是否发生了民变或外患
    - had_execution: 本回合是否处死了任何人物
    - had_relief_spending: 本回合是否有赈灾/民生支出
    """
    tracker = AmbitionTracker(state, [], [])

    # 和平计数器（开创盛世用）
    if had_unrest:
        tracker._reset_counter("shengshi_peace_rounds")
    else:
        tracker._inc_counter("shengshi_peace_rounds", 1)

    # 不处死计数器（仁德之君用）
    if had_execution:
        tracker._reset_counter("rende_no_exec_rounds")
    else:
        tracker._inc_counter("rende_no_exec_rounds", 1)

    # 赈灾比例计数器（仁德之君用）—— 简化：如果有赈灾支出就 +5%，否则 0
    if had_relief_spending:
        current = tracker._get_counter("rende_relief_ratio")
        tracker._set_counter("rende_relief_ratio", min(100, current + 5))

    # 禅让后稳定计数器
    if tracker._get_counter("mingjun_abdicated") > 0:
        if not had_unrest:
            tracker._inc_counter("mingjun_stable_after_abdication", 1)
        else:
            tracker._reset_counter("mingjun_stable_after_abdication")

"""
皇帝模拟器 —— 游戏引擎
回合状态机、各环节处理逻辑、规则引擎的调度
"""

import json
import random
from typing import Optional
from .models import (
    Character, Faction, Treasury, Event, GameState, GlobalFact,
    Gender, CharacterRole, GamePhase, EventStatus, PaceMode,
)
from . import database as db
from .init_data import create_initial_characters, create_initial_factions, create_initial_relations
from .rules import (
    calculate_threat_level, get_threat_warnings,
    process_treasury_settlement, advance_pregnancies,
    change_loyalty, change_affection, change_influence,
    apply_harem_court_linkage, apply_neglect_penalties,
    update_all_faction_powers, update_emperor_stats,
    check_pregnancy, process_aging,
)
from .faction_evolution import check_faction_evolution
from .events import trigger_random_events, format_milestone_brief, get_milestone_options, get_milestone_duration, get_milestone_total_phases
from .children import (
    generate_child_name, create_newborn, progress_child_education,
    trigger_coming_of_age, check_prince_competition,
    designate_heir, get_prince_display_info, get_education_options,
)
from .succession import (
    process_aging as process_emperor_aging,
    can_abdicate, perform_abdication, check_post_abdication_stability,
    format_succession_summary,
)
from .achievements import (
    check_achievements, get_achievement_summary, init_achievement_tracking,
)
from . import save_manager
from .llm import (
    LLMClient, load_llm_config, llm_generate_or_fallback,
    build_game_over_prompt,
)

# ── 晨间密报模板 ─────────────────────────────────────────

INTEL_TEMPLATES = {
    "人物动向": [
        "据报，{name}近日与{target}频繁私下会面。",
        "有眼线称，{name}近期在府中宴请了多位{target}的旧部。",
        "{name}近来称病不朝，但据查其府上近日访客不断。",
        "{name}昨日密会了几名禁军将领，席间所谈之事尚未探明。",
        "据{name}府中内线透露，其近日频繁翻阅兵部旧档，意图不明。",
        "{name}近一月来与地方上的几位大员书信往来异常频繁。",
        "东厂密报：{name}的几位心腹近日被目击与{target}的幕僚暗中接头。",
        "{name}近来一反常态，开始主动结交朝中少壮派官员。",
        "有迹象表明{name}正在秘密调集人手，其目的尚不清楚。",
        "据查，{name}近日在京郊购置了一处隐秘宅院，出入者皆非朝中之人。",
        "{name}近来频频向宫中送礼，其用意值得警惕。",
        "有可靠消息称，{name}与{target}之间嫌隙已深，几近决裂。",
        "{name}府上的管家近日在城中四处放贷，财大气粗不同寻常。",
        "暗线报告：{name}近日私下接触了多位在京候缺的官员。",
        "{name}表面不动声色，实则其门生已开始在朝中为其造势。",
        "据宫门守卫密报，{name}近三日连续深夜入宫，行踪诡秘。",
        "{name}近日在府中举办数场诗会，实则在笼络京城士林人心。",
        "有消息称{name}正通过其家族在地方上的势力，暗中囤积粮食和兵器。",
        "线人报告：{name}近来与一位来历不明的道士过从甚密。",
        "{name}已连续多日未上朝，但其手下的人却比以往更加活跃。",
    ],
    "财政简报": [
        "户部递话：眼下国库尚余{balance:.0f}两，本回合预计收支相抵后净余{net}两。",
        "国库当前存银{balance:.0f}两，户部尚书称'尚可支撑'。",
        "⚠ 国库仅余{balance:.0f}两，户部提请陛下注意开源节流。",
        "户部奏报：本季各项税收共计入库，国库存银{balance:.0f}两，暂可维持。",
        "据度支司核算，上月各项开支汇总后，国库结余{balance:.0f}两。",
        "户部主事呈文：本回合预计净收支{net}两，期末余额约{balance:.0f}两。",
        "⚠ 各地赋税收缴不力，加之军费激增，国库已连续数月入不敷出。",
        "财政简报：当前存银{balance:.0f}两，若遇突发大额开支恐有不足。",
        "户部预警：近三月税收持续走低，国库余额{balance:.0f}两，请陛下关注。",
        "库银盘点：银库实存{balance:.0f}两，与账面相符，暂无亏空。",
        "朝廷各项常例开支后，余银{balance:.0f}两，尚能周转数回合。",
        "⚠ 紧急：国库余额跌破警戒线，仅余{balance:.0f}两，户部请求紧急廷议。",
        "户部呈报：本回合预估收入与支出基本持平，结余约{net}两。",
        "盐铁专卖收入下滑，关税亦有减少，本期净收入为{net}两。",
        "国库充盈，存银{balance:.0f}两，户部建议可适度增加某项开支。",
        "近期军费和俸禄开支合计已超预算，户部提请陛下节制用度。",
        "好消息：江南税收超额完成，国库本回合净入{net}两，余额{balance:.0f}两。",
        "⚠ 多地请求减免赋税，若准奏，国库净收入将降至{net}两。",
        "本年已过去大半，税收完成情况不及预期，国库压力渐增。",
        "户部年度预算已接近用尽，本回合后余额预计为{balance:.0f}两。",
    ],
    "地方情报": [
        "{location}有消息传来：{detail}",
        "据{location}地方官密报，当地{detail}",
        "{location}巡抚呈递密折：{detail}",
        "据{location}知府急报：{detail}",
        "东厂{location}分站飞鸽传书：{detail}",
        "{location}按察使密奏：{detail}",
        "来自{location}的商队透露：{detail}",
        "边关守将密报：{location}方向{detail}",
        "据布政使司呈文，{location}一带{detail}",
        "{location}御史密信：{detail}",
        "京师收到{location}传来的急报：{detail}",
        "{location}的线人回报：{detail}",
        "驿传急报：{location}有重大情况——{detail}",
        "{location}的米价近日波动异常，疑有大事发生。{detail}",
        "据{location}驻军报告：{detail}",
        "{location}漕运近日不通，据查原因是{detail}",
        "两江总督密报：{location}境内{detail}",
        "兵部收到{location}边防急报：{detail}",
        "{location}地方缙绅联名上书反映：{detail}",
        "锦衣卫{location}千户所密呈：{detail}",
    ],
    "宫中风声": [
        "{name}近日神色异常，似有心事。",
        "景仁宫的宫女称，{name}这几日茶饭不思。",
        "太后近侍传话：太后近日对{name}格外关注。",
        "{name}昨日在御花园中独坐良久，面带愁容。",
        "据尚宫局禀报，{name}近日频繁失眠，常深夜在殿中徘徊。",
        "{name}对身边的宫女发了一通无名火，这在以往并不多见。",
        "敬事房记录显示，{name}近日频频向宫外传信。",
        "御医近日多次出入{name}宫中，据说是去为一位贵人诊脉。",
        "{name}与{target}近日在宫中碰面时，气氛颇为微妙。",
        "内务府禀报：{name}近日索要的用度远超常例，不知何故。",
        "有宫女私下议论，{name}近来时常独坐发呆，似有心事。",
        "{name}近日频频到佛堂礼佛，一跪就是半个时辰。",
        "后宫传言：{name}近日偷偷召见了宫外的家人。",
        "永巷的太监称，{name}宫中这几日夜半常有琴声传出。",
        "{name}近来常到御花园赏花，看似悠闲，实则似在等什么人。",
        "宫正司禀报：{name}宫中的一名宫女近日无故失踪，正在暗中追查。",
        "{name}近日与{target}的关系似有缓和，两人昨日在游廊中交谈许久。",
        "太后身边的嬷嬷近日频频出入{name}宫中，不知托了什么话。",
        "{name}近日开始学习骑射，说是'在将门长大，不能丢了本事'。",
        "据可靠消息，{name}近日私下托人从宫外带了些东西进来。",
    ],
}


# ── 回合推演结果模板 ─────────────────────────────────────

SETTLEMENT_TEMPLATES = {
    "常规": [
        "各项政令稳步推行，朝野暂无大事。",
        "本回合风平浪静，各方面运转如常。",
        "朝政运行平稳，各衙门各司其职，无大事可报。",
        "各项事务按部就班推进，六部运转正常。",
        "京师内外，百姓安居乐业，市井之间一派祥和气象。",
        "各地督抚奏报皆称无事，四海升平。",
        "本回合无重大变故，各项政令落实顺利。",
        "朝堂之上风平浪静，各方势力维持着微妙的平衡。",
        "江南江北收成尚可，地方官员履职尽责。",
        "京城物价平稳，边关暂无警报，一切安好。",
        "各部衙门公文往来如常，政务运转有条不紊。",
        "这一回合，朝廷上下难得的一致平静。",
        "几项小事已由相关衙门自行处置，无需惊动陛下。",
        "科举、漕运、边防各项大事均在按计划推进。",
        "本回合朝会顺利，各项议题皆已议决。",
        "京师近日天气晴好，民间秋收在即，一片忙碌景象。",
        "各衙门呈报的日常事务均已批复，暂无遗留问题。",
        "边境无事，内地安宁，朝廷得以专注于日常政务。",
        "本回合太平无事，陛下可将精力用于长远规划。",
        "各地秋粮入库情况良好，户部正在汇总数据。",
    ],
    "财政警告": [
        "⚠ 国库连续亏空，户部尚书赵谦已多次上书请求缩减开支。",
        "⚠ 户部告急：本月俸禄发放后，国库仅余不足百两。",
        "⚠ 军费开支大幅超出预算，国库已难以支撑日常运转。",
        "⚠ 连续数月的赤字导致国库空虚，朝廷需立即采取措施。",
        "⚠ 户部紧急呈报：若再不节流，三个月后国库将彻底告罄。",
        "⚠ 多地请求赈灾拨款，然国库捉襟见肘，恐难应允。",
        "⚠ 盐铁税收大幅下滑，朝廷财政面临严峻考验。",
        "⚠ 国库告急：各地官员俸禄已拖欠两月，怨声载道。",
        "⚠ 紧急：边关军饷发放在即，而国库余额严重不足。",
        "⚠ 户部尚书赵谦请求面圣，称'事关朝廷存亡'。",
        "⚠ 朝廷各项工程因款项不足已半数停工。",
        "⚠ 因财政吃紧，各衙门被迫削减开支，运转困难。",
        "⚠ 国库存量已不足支撑下一季度的正常开支。",
        "⚠ 户部建议暂停所有非必要的宫廷开支以度过难关。",
        "⚠ 商贸停滞导致关税锐减，财政状况雪上加霜。",
        "⚠ 户部呈交了一份紧急节流方案，请陛下裁夺。",
        "⚠ 朝廷债务日益沉重，偿还利息已占国库收入的三成。",
        "⚠ 各地督抚纷纷上奏请求减免赋税，国库收入前景堪忧。",
        "⚠ 若近期再无增收之策，朝廷恐将面临空前的财政危机。",
        "⚠ 户部统计：近三月支出是收入的两倍，长此以往难以维持。",
    ],
    "威胁警告": [
        "⚠ 朝堂暗流涌动，{name}的动向值得警惕。",
        "⚠ {name}的势力近期扩张迅猛，其在朝中的话语权日益增长。",
        "⚠ 据情报分析，{name}已具备了发动政变的能力和动机。",
        "⚠ {name}的门生故吏遍布要害部门，已成尾大不掉之势。",
        "⚠ 禁军中有将领与{name}交往过密，需加意提防。",
        "⚠ {name}近日在朝堂上多次与陛下意见相左，态度越发强硬。",
        "⚠ 多个情报源交叉验证：{name}正在秘密串联各派势力。",
        "⚠ {name}的威胁等级持续上升，已接近高危线。",
        "⚠ 有迹象表明{name}正在准备对陛下不利的行动。",
        "⚠ {name}在朝中的影响力已超过半数大臣，形势堪忧。",
        "⚠ 东厂报告：{name}身边的人近日异常活跃。",
        "⚠ {name}的势力已渗透到后宫，需加意防范。",
        "⚠ {name}近日频繁调动其掌控的军队，名义上是例行换防。",
        "⚠ {name}在地方上的支持者正在向京城靠拢。",
        "⚠ 多名忠臣私下提醒陛下：{name}不可不防。",
        "⚠ {name}已公开对朝廷的若干决策表示不满。",
        "⚠ {name}以各种理由拒绝执行某些政令，实质上是在挑战皇权。",
        "⚠ {name}的势力范围已超出正常限度，对皇权构成了实际威胁。",
        "⚠ {name}正在利用其在朝中的影响力安插私人。",
        "⚠ 情报显示：{name}近日与外部势力有所接触，目的不明。",
    ],
}


# ── 游戏引擎类 ───────────────────────────────────────────

class GameEngine:
    """皇帝模拟器游戏引擎"""

    def __init__(self):
        self.state: Optional[GameState] = None
        self.llm_client: Optional[LLMClient] = None
        self._init_llm()

    def _init_llm(self):
        """加载 LLM 配置。不可用时静默跳过。"""
        config = load_llm_config()
        if config and config.enabled and config.api_key:
            self.llm_client = LLMClient(config)

    # ── 开新局 ────────────────────────────────────────────

    def new_game(self, dynasty_name: str, emperor_name: str, era_name: str,
                 ambition: str, difficulty: str = "普通"):
        """初始化新游戏：建库、插入初始数据。difficulty: '简单'/'普通'/'困难'"""

        db.init_db("game_save.db")

        # 难度修正系数
        diff_mods = {
            "简单": {"loyalty": 10, "treasury": 500, "threat": -10, "affection": 10},
            "普通": {"loyalty": 0, "treasury": 0, "threat": 0, "affection": 0},
            "困难": {"loyalty": -10, "treasury": -500, "threat": 10, "affection": -5},
        }
        mod = diff_mods.get(difficulty, diff_mods["普通"])

        # 插入初始人物（应用难度修正）
        characters = create_initial_characters()
        for c in characters:
            if c.role != CharacterRole.EMPEROR:
                c.loyalty = max(0, min(100, c.loyalty + mod["loyalty"]))
                c.affection = max(0, min(100, c.affection + mod["affection"]))
                c.threat_level_value = max(0, c.threat_level_value + mod["threat"])
            db.insert_character(c)

        # 插入初始派系
        factions = create_initial_factions()
        for f in factions:
            db.insert_faction(f)

        # 插入初始关系
        relations = create_initial_relations()
        for r in relations:
            db.insert_relation(r)

        # 初始化游戏状态
        db.init_game_state_row()
        self.state = GameState(
            dynasty_name=dynasty_name,
            emperor_name=emperor_name,
            era_name=era_name,
            ambition=ambition,
            difficulty=difficulty,
            treasury_balance=2000.0 + mod["treasury"],
        )
        db.save_game_state(self.state)

        # 添加初始全局事实
        db.add_global_fact(GlobalFact(
            id=0, round_number=0,
            description=f"国号{dynasty_name}，皇帝{emperor_name}，年号{era_name}，正式登基。",
        ))

        # 记录初始国库
        t = Treasury(round_number=0)
        t.net_income  # 不取这个值
        db.insert_treasury(t)

        # 初始化成就追踪上下文
        self.achievement_ctx = init_achievement_tracking()
        self.state.achievement_context = json.dumps(self.achievement_ctx, ensure_ascii=False)
        db.save_game_state(self.state)

    def load_game(self) -> bool:
        """加载已有存档"""
        try:
            self.state = db.load_game_state()
            if not self.state or self.state.game_over:
                return False
            # 恢复成就追踪上下文
            try:
                self.achievement_ctx = json.loads(self.state.achievement_context)
            except (json.JSONDecodeError, TypeError):
                self.achievement_ctx = init_achievement_tracking()
            return True
        except Exception:
            return False

    # ── 获取数据 ───────────────────────────────────────────

    def get_state(self) -> GameState:
        return self.state

    def get_all_characters(self) -> list[Character]:
        return db.get_all_characters(alive_only=True)

    def get_ministers(self) -> list[Character]:
        return db.get_characters_by_role(CharacterRole.MINISTER)

    def get_consorts(self) -> list[Character]:
        """获取所有后妃（含皇后）"""
        empress = db.get_characters_by_role(CharacterRole.EMPRESS)
        consorts = db.get_characters_by_role(CharacterRole.CONSORT)
        return empress + consorts

    def get_all_factions(self) -> list[Faction]:
        return db.get_all_factions()

    def get_character(self, cid: int) -> Optional[Character]:
        return db.get_character(cid)

    # ── 回合开始 ──────────────────────────────────────────

    def start_round(self) -> dict:
        """
        开始新回合。执行：
        1. 回合数 +1
        2. 恢复精力值
        3. 推进怀孕
        4. 生成晨间密报
        返回该回合的初始信息
        """
        self.state.current_round += 1
        self.state.current_phase = GamePhase.BRIEFING
        self.state.emperor_energy = self.state.max_energy
        self.state.energy_used_this_study = 0
        self.state.deferred_events = []

        # 推进怀孕
        birth_data = advance_pregnancies(db.get_all_characters(alive_only=False))
        birth_descriptions = []  # 用于展示的文本
        for bd in birth_data:
            mother = bd["mother"]
            child_name = generate_child_name(bd["gender"])
            child = create_newborn(
                self.state.current_round, mother,
                self.state.emperor_name, child_name, bd["gender"]
            )
            child.id = db.insert_character(child)
            db.add_global_fact(GlobalFact(
                id=0, round_number=self.state.current_round,
                description=f"{mother.name}诞下{'皇子' if bd['gender'] == '男' else '公主'}，赐名{child_name}",
            ))
            birth_descriptions.append(f"{bd['desc']}，赐名{child_name}")
            # 更新母妃影响力
            change_influence(mother, 10, "诞下皇嗣")

        # 保存状态
        db.save_game_state(self.state)
        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description=f"第{self.state.current_round}回合开始",
        ))

        # 更新所有角色威胁等级
        self._update_all_threat_levels()

        # 更新派系力量
        update_all_faction_powers(db.get_all_factions(), self.get_all_characters())

        # 生成密报
        intel = self._generate_intel_briefing()

        # 检查是否触发里程碑事件
        milestone = self._check_milestone()

        # 检查是否有紧急事务
        has_urgent = self._check_urgent_matters()

        return {
            "round_number": self.state.current_round,
            "intel_briefing": intel,
            "births": birth_descriptions,
            "milestone": milestone,
            "has_urgent": has_urgent,
            "energy": self.state.emperor_energy,
        }

    def _update_all_threat_levels(self):
        """更新所有角色的威胁等级"""
        characters = self.get_all_characters()
        for c in characters:
            c.threat_level_value = calculate_threat_level(c, self.state)
            db.update_character(c)

    def _generate_intel_briefing(self) -> list[str]:
        """生成晨间密报（规则引擎 + 模板）"""
        intel_items = []
        state = self.state
        characters = self.get_all_characters()
        name_map = {c.id: c.name for c in characters}

        # 1. 人物动向：有威胁等级的角色
        threats = get_threat_warnings(characters)
        for name, (val, level, warning) in threats.items():
            if val >= 45:  # 仅显示较明显的威胁
                intel_items.append(f"[人物] {warning}")

        # 2. 财政简报
        treas = Treasury.get_status(state.treasury_balance)
        if treas.value in ("紧张", "危急", "崩溃"):
            intel_items.append(
                f"[财政] ⚠ 国库{treas.value}，当前存银 {state.treasury_balance:.0f} 两"
            )
        else:
            intel_items.append(
                f"[财政] 国库{treas.value}，存银 {state.treasury_balance:.0f} 两"
            )

        # 3. 后宫风声：检查有异常的后妃
        consorts = self.get_consorts()
        for c in consorts:
            if c.affection < 30:
                intel_items.append(f"[后宫] {c.name}近日神色抑郁，对皇帝态度冷淡")
            if c.is_pregnant:
                remaining = c.pregnancy_required - c.pregnancy_rounds
                intel_items.append(f"[后宫] {c.name}有孕在身，预计{remaining}回合后临产")

        # 如果没有特别内容，补充一条
        if len(intel_items) == 0:
            intel_items.append("今日无特别情报，朝野上下一切如常。")

        return intel_items

    def _check_milestone(self) -> Optional[str]:
        """
        检查里程碑事件。两个入口：
        1. 已有活跃里程碑 → 推进或结束
        2. 没有活跃里程碑 → 检查是否触发新的
        返回事件描述文本（如有）
        """
        # 情况1：有活跃的里程碑事件正在推进
        if self.state.active_milestone:
            self.state.milestone_rounds_active += 1
            self.state.milestone_phase_decided = False

            total_phases = get_milestone_total_phases(self.state.active_milestone)
            max_dur = get_milestone_duration(self.state.active_milestone)[1]

            # 检查是否结束（阶段完成且回合数已够）
            if self.state.milestone_phase > total_phases:
                # 里程碑结束
                finished = self.state.active_milestone
                self.state.active_milestone = ""
                self.state.milestone_phase = 0
                self.state.milestone_rounds_active = 0
                self.state.milestone_phase_decided = False
                self.state.last_milestone_round = self.state.current_round
                db.save_game_state(self.state)
                return f"【里程碑结束】{finished}——事件已了结。"

            brief = format_milestone_brief(self.state.active_milestone, self.state.milestone_phase)
            db.save_game_state(self.state)
            return brief

        # 情况2：检查是否触发新里程碑
        since_last = self.state.current_round - self.state.last_milestone_round
        if since_last < 8:
            return None

        prob = min(1.0, (since_last - 7) / 5.0)
        if random.random() >= prob:
            return None

        # 选择里程碑事件
        milestones = list(get_milestone_content("") or {}) if False else [
            "邻国大举入侵", "黄河大决口", "科举舞弊大案", "皇位继承危机",
            "大瘟疫", "藩王叛乱", "外国使团来访", "地震毁城",
            "边境互市争端", "后宫争宠风波", "禁军哗变", "漕运中断",
            "天降异象", "太后干政危机", "民变暴动", "奸臣结党案",
            "边疆部族来降", "大旱荒年", "东南海寇大举进犯", "先帝遗诏引出争议",
        ]
        available = [m for m in milestones if m not in self.state.triggered_milestones]
        if not available:
            available = milestones

        chosen = random.choice(available)
        self.state.triggered_milestones.append(chosen)
        self.state.last_milestone_round = self.state.current_round
        self.state.active_milestone = chosen
        self.state.milestone_phase = 1
        self.state.milestone_rounds_active = 1
        self.state.milestone_phase_decided = False
        db.save_game_state(self.state)

        return format_milestone_brief(chosen, 1)

    def _check_urgent_matters(self) -> bool:
        """检查本回合是否有紧急事务"""
        # 国库告急
        if self.state.treasury_balance < 100:
            return True
        # 有高威胁角色
        characters = self.get_all_characters()
        for c in characters:
            if c.threat_level_value > 50:
                return True
        return False

    def get_active_milestone_info(self) -> Optional[dict]:
        """获取当前活跃里程碑的详情和决策选项"""
        if not self.state.active_milestone:
            return None

        options = get_milestone_options(self.state.active_milestone, self.state.milestone_phase)
        total_phases = get_milestone_total_phases(self.state.active_milestone)

        return {
            "name": self.state.active_milestone,
            "phase": self.state.milestone_phase,
            "total_phases": total_phases,
            "rounds_active": self.state.milestone_rounds_active,
            "decided": self.state.milestone_phase_decided,
            "options": options,
        }

    def resolve_milestone_decision(self, choice_index: int) -> dict:
        """
        处理玩家在里程碑事件中的决策。
        choice_index: 选项索引（0-based）
        """
        if not self.state.active_milestone:
            return {"error": "没有活跃的里程碑事件"}
        if self.state.milestone_phase_decided:
            return {"error": "当前阶段已做出决策"}

        options = get_milestone_options(self.state.active_milestone, self.state.milestone_phase)
        if choice_index < 0 or choice_index >= len(options):
            return {"error": f"无效的选项索引：{choice_index}"}

        chosen_option = options[choice_index]

        # 应用选项效果
        cost = chosen_option.get("cost", 0)
        effect = chosen_option.get("effect", "neutral")

        if cost > 0:
            self.state.treasury_balance -= cost

        if effect == "prestige":
            self.state.emperor_prestige = min(100, self.state.emperor_prestige + random.randint(3, 8))
        elif effect == "prestige_loss":
            self.state.emperor_prestige = max(0, self.state.emperor_prestige - random.randint(3, 8))
        elif effect == "loyalty":
            characters = self.get_all_characters()
            for c in characters:
                if c.role == CharacterRole.MINISTER and random.random() < 0.3:
                    change_loyalty(c, random.randint(3, 8), f"里程碑事件：{self.state.active_milestone}")
        elif effect == "loyalty_loss":
            characters = self.get_all_characters()
            for c in characters:
                if c.role == CharacterRole.MINISTER and random.random() < 0.3:
                    change_loyalty(c, -random.randint(3, 8), f"里程碑事件：{self.state.active_milestone}")
        elif effect == "affection":
            consorts = self.get_consorts()
            for c in consorts:
                if random.random() < 0.3:
                    change_affection(c, random.randint(3, 8), f"里程碑事件：{self.state.active_milestone}")
        elif effect == "affection_loss":
            consorts = self.get_consorts()
            for c in consorts:
                if random.random() < 0.3:
                    change_affection(c, -random.randint(3, 8), f"里程碑事件：{self.state.active_milestone}")

        # 推进到下一阶段
        self.state.milestone_phase += 1
        self.state.milestone_phase_decided = True

        db.save_game_state(self.state)

        return {
            "milestone": self.state.active_milestone,
            "decision": chosen_option["text"],
            "cost": cost,
            "effect": effect,
            "phase_completed": self.state.milestone_phase - 1,
        }

    # ── 上朝环节 ──────────────────────────────────────────

    def generate_court_reports(self) -> list[dict]:
        """
        生成本回合上朝的大臣奏报列表。
        不用 LLM，用规则引擎 + 模板生成事件描述。
        返回: [{"minister": Character, "report": str, "event": Event}, ...]
        """
        ministers = self.get_ministers()
        alive_ministers = [m for m in ministers if m.is_alive]

        # 优先选择有紧急事务或久未发言的大臣
        # 简化：每回合随机抽 2-4 位
        count = min(random.randint(2, 4), len(alive_ministers))
        chosen = random.sample(alive_ministers, count)

        reports = []
        for m in chosen:
            event_data = self._generate_report_for_minister(m)
            reports.append(event_data)

        return reports

    def _generate_report_for_minister(self, minister: Character) -> dict:
        """为一位大臣生成奏报内容和事件卡"""
        state = self.state

        # 根据大臣的职位和派系生成奏报主题
        report_templates = {
            "首辅大学士": [
                "启奏陛下：近日朝中有人弹劾地方官员贪墨，臣以为当彻查。",
                "启奏陛下：先帝遗留的几项政令尚未落实，臣请陛下明示。",
                "启奏陛下：内阁已拟好今年的施政方略，请陛下过目御批。",
                "启奏陛下：朝中近日有流言，称有人欲结党营私，臣以为不可不察。",
                "启奏陛下：今年会试在即，主考官人选尚未敲定，请陛下示下。",
                "启奏陛下：江南各地近日连续大雨，恐有洪涝之灾，宜早做准备。",
                "启奏陛下：有官员上疏请求修订律令，臣以为事关重大，请陛下定夺。",
                "启奏陛下：陛下登基已有时日，各项大政方针应尽早明确。",
                "启奏陛下：近日各部衙门之间多有推诿扯皮之事，臣请整顿吏治。",
                "启奏陛下：有几位老臣年事已高，请求致仕还乡，请陛下恩准。",
                "启奏陛下：北边有消息传来，邻国似有异动，宜令兵部多加留意。",
                "启奏陛下：今年秋收在即，各地赋税征收方案已拟妥，请陛下御览。",
                "启奏陛下：有御史弹劾某地方大员，事涉多条罪状，请陛下明断。",
                "启奏陛下：朝廷近来的几项人事任命引发了朝中争议，臣请陛下关注。",
                "启奏陛下：今年各地上报的灾情比往年多了不少，需统筹安排赈灾事宜。",
                "启奏陛下：翰林院提请编修先帝实录，臣以为此事务必慎重。",
                "启奏陛下：近来科举取士的标准是否需要调整，朝中意见不一，请陛下裁示。",
                "启奏陛下：有两省巡抚互相弹劾，闹得不可开交，需陛下派人查办。",
            ],
            "兵部尚书": [
                "启奏陛下：北境边防吃紧，臣请增兵三万以固边陲。",
                "启奏陛下：军中粮饷不足，将士多有怨言，请增拨军费。",
                "启奏陛下：西北方向近日有异族兵马集结的迹象，请准许调兵戒备。",
                "启奏陛下：沿海卫所军备废弛，亟需整顿，臣请派员巡查。",
                "启奏陛下：今年的武举考试已准备就绪，请陛下钦定考官。",
                "启奏陛下：边关将士已半年未领到足额军饷，军心浮动，请陛下尽快解决。",
                "启奏陛下：有将领请旨招募新兵以补充边军缺额，是否允准？",
                "启奏陛下：南方的苗疆近来不安分，需要增派兵力维持秩序。",
                "启奏陛下：军械库中的火器陈旧，需要更新换代，请拨专款。",
                "启奏陛下：兵部新拟定了一份边防部署方案，请陛下过目。",
                "启奏陛下：有密报称军中有军官私自吃空饷，臣请严查。",
                "启奏陛下：几位老将请求告老还乡，他们麾下的兵力归属需早作安排。",
                "启奏陛下：今年的军屯收成尚可，但距离自给自足还有差距。",
                "启奏陛下：沿海水师船舰年久失修，有几艘已不堪使用，请拨银修缮。",
                "启奏陛下：兵部请求增加今年的征兵名额，以补足各卫所缺额。",
                "启奏陛下：敌国使臣即将入京，沿途的军事警戒已安排妥当。",
                "启奏陛下：有地方官报告，境内的绿林武装近来活动频繁，需派兵剿灭。",
                "启奏陛下：军中的新式操练方法初见成效，臣请在全军推广。",
            ],
            "大学士": [
                "启奏陛下：江南士林对朝廷颇有微词，臣请选派大臣前往安抚。",
                "启奏陛下：翰林院提请编修国史，请陛下恩准。",
                "启奏陛下：有地方士绅联名上书，请求在当地增设县学，请陛下裁示。",
                "启奏陛下：今年的殿试日期临近，贡士们的策论文章已收集完毕。",
                "启奏陛下：各地书院近来兴起讲学之风，是否需要朝廷加以规范？",
                "启奏陛下：有学者提出修订历法，此事涉及重大，请陛下定夺。",
                "启奏陛下：近日有大臣上书，请求恢复古代的经筵制度，臣以为有益。",
                "启奏陛下：礼部送来了明年祭天大典的初步方案，请陛下指示大致方向。",
                "启奏陛下：各地方志的编纂工作进度不一，有的已拖了多年未成。",
                "启奏陛下：今年内廷的各种典礼和祭祀日程需要提前排定，请陛下安排。",
                "启奏陛下：有读书人上书议论朝政，言辞激烈，请陛下裁夺。",
                "启奏陛下：翰林院拟了一份今年殿试的考题草案，请陛下审定。",
                "启奏陛下：先帝的陵寝修缮工程即将完工，后续的祭祀仪程需提前准备。",
                "启奏陛下：有大臣提议设立'尊贤馆'延揽天下人才，臣以为此议可取。",
                "启奏陛下：各地上报的祥瑞事件日渐增多，真伪难辨，请陛下示下。",
                "启奏陛下：近日京中士子们对朝政议论颇多，有几位言辞颇为尖锐。",
                "启奏陛下：今年的进士科取士名额是否需要增减，请陛下示下。",
                "启奏陛下：有官员提出修订《大明律》中的若干条款，臣正在组织讨论。",
            ],
            "吏部尚书": [
                "启奏陛下：各省多有官职空缺，臣拟了一份补缺名单，请陛下御览。",
                "启奏陛下：有御史弹劾某地方官鱼肉百姓，请陛下定夺。",
                "启奏陛下：今年的官员考课已经完成，拟了一份奖惩名单呈上。",
                "启奏陛下：有几个地方官任期将满，是否调任或留任，请陛下批示。",
                "启奏陛下：朝廷的文选司提了几位拟升迁的人选，请陛下过目。",
                "启奏陛下：有官员因年老体衰请求致仕，其接替人选需要早日确定。",
                "启奏陛下：近日收到几封匿名信，举报某位地方官员贪腐，已派人暗中查访。",
                "启奏陛下：今年到京候缺的进士和前官员众多，需要统筹安排。",
                "启奏陛下：吏部整理了一份近三年未升调官员的名单，请陛下关注。",
                "启奏陛下：有几位官员在考课中得了下等，按例需降职或罢免，请陛下定夺。",
                "启奏陛下：某省布政使与按察使不和，影响政务运转，请陛下裁决。",
                "启奏陛下：今年的京察即将开始，各项准备工作已经就绪。",
                "启奏陛下：有几位宗室子弟请求入朝为官，按祖制需要陛下特批。",
                "启奏陛下：地方上有人冒名顶替，骗取官职，已抓获数人，请陛下严惩。",
                "启奏陛下：今年的外放官员名单已拟好，共二十余人，请陛下御批。",
                "启奏陛下：有几位被弹劾的官员已停职待勘，吏部正在整理相关卷宗。",
                "启奏陛下：朝廷近年的官员调动频繁，地方上反映影响了政务的连续性。",
                "启奏陛下：吏部提案：在考核中增加'民望'一项，以考察官员在民间的口碑。",
            ],
            "户部尚书": [
                "启奏陛下：本季税收已入库，收支相抵略有盈余。但来年若遇天灾则恐不足。",
                "启奏陛下：江南商业繁荣，臣请减商税以促流通，长远可增国库。",
                "启奏陛下：各地今年的赋税完成情况参差不齐，有几个省严重拖欠。",
                "启奏陛下：太仓的存粮数量已统计完毕，可支用三年之需。",
                "启奏陛下：今年的盐铁专卖收入比去年减少了约一成，原因待查。",
                "启奏陛下：沿海各口岸的关税收入稳中有升，建议进一步开放口岸。",
                "启奏陛下：宫廷近年的开销逐年增加，臣请陛下过问内务府的账目。",
                "启奏陛下：各地上报的受灾面积和赈灾需求汇总已毕，总需银两为数不少。",
                "启奏陛下：今年的铸钱量已达标，新钱的成色和重量均符合规制。",
                "启奏陛下：有几个省请求减免今年的赋税，理由各不相同，请陛下裁决。",
                "启奏陛下：朝廷的各项工程开支汇总后，超出了年初预算的两成。",
                "启奏陛下：今年的土地清丈工作已部分完成，新增了不少纳税田亩。",
                "启奏陛下：近日市面上银贵钱贱，百姓用铜钱纳税负担加重，臣请调整。",
                "启奏陛下：我朝人口和耕地的最新统计数字已经汇总完毕，请陛下过目。",
                "启奏陛下：漕运今年的运量有所下降，影响了京师的粮食供应，需要调查原因。",
                "启奏陛下：户部建议设立'预备仓'制度，在丰年多储粮食以备荒年之需。",
                "启奏陛下：各衙门申请的下一年度预算总额比今年多了三成，请陛下审阅。",
                "启奏陛下：今年节余的款项，臣建议部分拨入内库，部分留作来年备用。",
            ],
            "礼部尚书": [
                "启奏陛下：今年祭天大典的仪程已备妥，请陛下过目。",
                "启奏陛下：有大臣奏请恢复古礼，议设乡饮酒礼，请陛下裁示。",
                "启奏陛下：明年是太后六十大寿，寿典的筹备方案需要提前拟定。",
                "启奏陛下：有大臣上书请求为几位前朝忠臣修建祠堂，以彰忠义。",
                "启奏陛下：今年的会试和殿试日期已经确定，各项准备工作正在推进。",
                "启奏陛下：科举取士的配额是否需要调整？南北差异问题一直存在。",
                "启奏陛下：有地方官建议设立'节孝牌坊'表彰当地贞节烈女，是否允准？",
                "启奏陛下：外国使团即将来访，接待的礼仪规格需要提前确定。",
                "启奏陛下：有大臣提出修改朝服的样式和等级标识，臣以为需慎重。",
                "启奏陛下：今年祭祀社稷和先农的日期已经选定，请陛下届时亲临。",
                "启奏陛下：有宗室成员触犯礼法，礼部拟了一份处罚建议，请陛下定夺。",
                "启奏陛下：近日有大臣提出简化某些繁文缛节，朝中意见两极分化。",
                "启奏陛下：鸿胪寺提请增加翻译人员，以应对日益增多的外邦来朝。",
                "启奏陛下：各府州县学的学官名额是否需要调整？有些地方缺员严重。",
                "启奏陛下：有大臣上书请求追封自己的父祖，按制需要陛下特批。",
                "启奏陛下：太庙的祭器有一批需要更换，请拨银购置。",
                "启奏陛下：今年的文武百官朝贺仪程正在排演，有几处细节需陛下指示。",
                "启奏陛下：有大臣提出设立专门的机构管理与外邦的通贡贸易，臣以为可取。",
            ],
            "工部尚书": [
                "启奏陛下：黄河沿岸多处堤坝年久失修，请拨款修缮，以防汛期。",
                "启奏陛下：京师道路多有破损，臣请拨银两修整。",
                "启奏陛下：大运河有几段淤塞严重，影响了漕运，需组织人力疏浚。",
                "启奏陛下：边关几处要塞的城墙需要加固，以防外敌突袭。",
                "启奏陛下：京城的供水系统近年老化严重，有的地段已出现塌陷。",
                "启奏陛下：今年各地上报的水利工程需求汇总后，总共需要银两为数不少。",
                "启奏陛下：新一批的军械制造已经开工，预计三个月后可以交付。",
                "启奏陛下：有一座重要的桥梁在洪水中被冲毁，需立即重建。",
                "启奏陛下：去年的几项工程已完工，臣请派员验收。",
                "启奏陛下：长江中游的一段堤防出现了裂痕，急需抢修。",
                "启奏陛下：内务府报来的修缮宫殿的计划，需要动用大量人力物力。",
                "启奏陛下：有几个矿场产量下降，需要增加投入更新设备。",
                "启奏陛下：今年各地的工程进度不一，有几个项目严重滞后，需要督办。",
                "启奏陛下：新发明的纺织机械效率远超旧式，可在各地推广。",
                "启奏陛下：西南地区的驿道年久失修，商旅通行困难，需修缮。",
                "启奏陛下：有一条重要的灌溉渠因年久失修已经断流，影响了数千亩良田。",
                "启奏陛下：各地的工程建设标准不一，工部拟制定统一的规范。",
                "启奏陛下：有几个大型工程同时开工，工匠和材料供不应求，需要统筹安排。",
            ],
        }

        default_reports = [
            "启奏陛下：臣有本奏，事关国计民生，请陛下圣裁。",
            "启奏陛下：臣近日巡查地方，发现若干问题，请陛下定夺。",
            "启奏陛下：臣受命巡查各州县，发现若干事项需禀报朝廷。",
            "启奏陛下：兹事体大，臣不敢擅专，特来请旨。",
        ]

        reports = report_templates.get(minister.title, default_reports)
        report_text = random.choice(reports)

        # 军功派的兵部尚书有更高概率提军费
        if minister.faction == "军功派" and "军" in minister.title:
            report_text = random.choice([
                "启奏陛下：边防告急！敌国骑兵近日频繁扰边，臣请即刻增兵御敌！",
                "启奏陛下：军中将士已三月未领足饷，军心不稳，请陛下明断！",
                "启奏陛下：北境传来紧急军报，敌国已在边境集结重兵，战事一触即发！",
                "启奏陛下：边关急报！敌军已突破第一道防线，请陛下速速发兵增援！",
            ])

        # 清流派有更高概率弹劾
        if minister.faction == "清流派" and random.random() < 0.3:
            targets = [c for c in self.get_all_characters()
                       if c.faction != "清流派" and c.role == CharacterRole.MINISTER]
            if targets:
                target = random.choice(targets)
                report_text = f"启奏陛下：臣弹劾{target.display_name}，其在任上多有不当之举，请陛下彻查。"

        # 创建事件卡
        urgency = "普通"
        if "告急" in report_text or "弹劾" in report_text:
            urgency = "紧急"
        if "请陛下过目" in report_text or "备妥" in report_text:
            urgency = "例行"

        event = Event(
            id=0,
            round_number=state.current_round,
            phase="上朝",
            event_type="court_report",
            proposer_id=minister.id,
            description=report_text,
            urgency=urgency,
        )
        event.id = db.insert_event(event)

        return {
            "minister": minister,
            "report": report_text,
            "event": event,
        }

    def resolve_court_decision(self, event_id: int, decision_type: str,
                                 decision_text: str = "") -> dict:
        """
        处理皇帝的裁决。
        decision_type: 'approve'(准奏), 'reject'(驳回), 'defer'(暂缓), 'inquire'(追问)
        """
        conn = db.get_conn()
        row = conn.execute('SELECT * FROM events WHERE id=?', (event_id,)).fetchone()
        conn.close()

        if not row:
            return {"error": "事件不存在"}

        event = db._row_to_event(row)

        event.player_decision = decision_text

        if decision_type == "approve":
            event.status = EventStatus.DECIDED
        elif decision_type == "reject":
            event.status = EventStatus.DECIDED
        elif decision_type in ("defer", "inquire"):
            event.status = EventStatus.DEFERRED
            # 加入待决列表
            if event_id not in self.state.deferred_events:
                self.state.deferred_events.append(event_id)

        db.update_event(event)
        db.save_game_state(self.state)

        return {
            "event_id": event_id,
            "status": event.status.value,
            "decision": decision_text,
        }

    # ── 御书房环节 ──────────────────────────────────────────

    def get_study_options(self) -> dict:
        """
        获取御书房可处理的内容：
        - 待决事项列表
        - 奏折列表（生成新的事件卡作为奏折）
        - 可召见人物列表
        """
        # 待决事项
        deferred = []
        for eid in self.state.deferred_events:
            conn = db.get_conn()
            row = conn.execute('SELECT * FROM events WHERE id=?', (eid,)).fetchone()
            conn.close()
            if row:
                deferred.append(db._row_to_event(row))

        # 生成奏折列表（模拟各地呈上来的奏折）
        memorials = self._generate_memorials()

        # 可召见人物
        summonable = self.get_all_characters()
        summonable = [c for c in summonable
                      if c.role != CharacterRole.EMPEROR and c.is_alive]

        return {
            "deferred_events": deferred,
            "memorials": memorials,
            "summonable": summonable,
            "energy_remaining": self.state.emperor_energy - self.state.energy_used_this_study,
        }

    def _generate_memorials(self) -> list[Event]:
        """生成奏折列表（规则引擎 + 模板）"""
        memorials = []
        templates = [
            # ── 天灾类 ──
            ("江南巡抚奏报：今年江南水稻丰收，百姓安居乐业。", "例行"),
            ("四川巡抚奏报：蜀中连日大雨，多地发生山体滑坡。", "紧急"),
            ("山东巡抚奏报：黄河山东段堤防加固工程已完工，请派员验收。", "例行"),
            ("浙江巡抚奏报：钱塘江潮水冲毁海塘数十里，灾民流离，请朝廷赈济。", "紧急"),
            ("安徽巡抚奏报：凤阳府一带发生蝗灾，庄稼损失惨重，请求减免赋税。", "紧急"),
            ("直隶总督奏报：永定河决口，淹没良田千顷，十余万灾民亟待安置。", "紧急"),
            ("河南巡抚急奏：黄河在兰考段决堤，水淹三府十二县，请求朝廷紧急赈灾。", "紧急"),
            ("陕西巡抚奏报：关中平原大旱，连续三季少雨，秋粮绝收已成定局。", "紧急"),
            ("湖广总督奏报：洞庭湖沿岸大水，堤垸溃决，数万灾民流离失所。", "紧急"),
            ("山西巡抚奏报：河东地区发生大地震，房屋倒塌数千间，伤亡惨重。", "紧急"),
            ("江苏巡抚奏报：长江口遭遇罕见台风，沿海渔民损失船只数百艘。", "紧急"),
            ("甘肃巡抚奏报：陇东遭遇严重雹灾，即将收割的麦田毁于一旦。", "普通"),
            ("云南巡抚奏报：滇南连日暴雨，山洪暴发冲毁驿道和桥梁多处。", "普通"),
            ("山东巡抚奏报：蝗蝻萌生，各州县正组织人力全力捕杀。", "普通"),
            ("福建巡抚奏报：闽北山区遭遇山体滑坡，埋没村庄两座，正全力救援。", "紧急"),
            # ── 边患/军事类 ──
            ("两广总督奏请：广东沿海海盗猖獗，请增派水师。", "普通"),
            ("福建水师提督奏报：近日在台湾海峡发现不明船只，已加强巡逻。", "普通"),
            ("甘肃巡抚奏报：沿边一带发现敌军探子，已抓获三人，正在审讯。", "紧急"),
            ("陕甘总督急报：边境狼烟起，敌国骑兵已突破外围防线，请朝廷速作决断。", "紧急"),
            ("兵部呈报：北境边军来报，敌国精锐在三处关隘外集结，总兵力约五万。", "紧急"),
            ("辽东巡抚急奏：女真部落联盟近日频繁越境劫掠，边民苦不堪言。", "紧急"),
            ("云南总兵奏报：缅甸土司率兵犯境，已攻占两个边寨，请调援兵。", "紧急"),
            ("黑龙江将军奏报：沙俄探险队在边境修建木寨，请朝廷交涉或驱逐。", "普通"),
            ("水师提督奏报：东南沿海出现倭寇踪迹，已加强海上巡查。", "普通"),
            ("甘肃提督奏报：西北各部族因草场纠纷爆发武装冲突，波及我边境。", "普通"),
            ("兵部呈文：各卫所今年逃兵数量较去年增加三成，请彻查原因。", "普通"),
            ("延绥总兵密奏：军中有人私自倒卖军械给境外部族，涉及多名军官。", "紧急"),
            # ── 官场/贪腐类 ──
            ("河南道御史密奏：河南知府张某贪赃枉法，证据确凿。", "紧急"),
            ("云贵总督密奏：发现有人在云南私开铜矿，疑有官员包庇。", "紧急"),
            ("都察院左都御史呈报：汇总各省贪污弹劾案，本季共立案二十三件。", "普通"),
            ("江南道御史密奏：两淮盐运使涉嫌私吞盐税，涉案金额达数十万两。", "紧急"),
            ("吏部呈报：今年京察结果已出，共计七名官员被弹劾、四名被罢黜。", "例行"),
            ("刑部呈报：有地方官私设刑狱、鱼肉百姓，民怨沸腾，请派钦差查办。", "紧急"),
            ("山东巡抚自劾奏折：治下发生了冒赈贪污大案，自请处分。", "普通"),
            ("御史台密奏：某亲王在封地僭越礼制，私建宫殿，蓄养私兵。", "紧急"),
            ("吏部尚书呈文：各省官员空缺情况汇总，急需补缺的岗位共计三十余处。", "例行"),
            ("都察院奏报：近期查获一起冒名顶替入仕的大案，涉及前科进士十余人。", "紧急"),
            # ── 民生/经济类 ──
            ("湖广总督奏报：今年赋税收缴顺利，已全部入库。", "例行"),
            ("直隶总督奏报：京师周边各州县今年风调雨顺，秋粮丰收在望。", "例行"),
            ("江西巡抚奏报：今年茶叶产量大增，茶税收入超额完成。", "例行"),
            ("山西巡抚奏报：晋商近日组织大规模运粮北上，缓解了边关粮荒。", "例行"),
            ("江苏巡抚奏报：苏州织造局今年的任务已完成八成，预计可按时交付。", "例行"),
            ("广西巡抚奏报：中越边境互市繁荣，今年关税收入预计增长三成。", "普通"),
            ("漕运总督奏报：今年漕粮北运任务已全部完成，共计运粮三百万石。", "例行"),
            ("户部呈报：全国秋粮征收统计已出，总计入库粮八百三十万石。", "例行"),
            ("顺天府奏报：京师米价上涨三成，百姓怨声载道，请开仓平粜。", "紧急"),
            ("两江总督奏报：江南各织造局今年绸缎产量创下新高，出口激增。", "例行"),
            ("河南巡抚奏报：小麦丰收，粮价下跌，谷贱伤农，请朝廷收购余粮。", "普通"),
            ("四川巡抚奏报：川盐产量下降，导致盐价上涨，民间颇有怨言。", "普通"),
            ("广东巡抚奏报：广州十三行今年外贸税收已突破百万两。", "例行"),
            ("户部呈报：各地常平仓存粮盘点完毕，多处仓廪空虚待补。", "普通"),
            ("浙江巡抚奏报：今年蚕丝丰收，丝绸产量和质量均超往年。", "例行"),
            # ── 治安/刑案类 ──
            ("九门提督奏报：京师各城门盘查抓获多名携带违禁物品者。", "普通"),
            ("湖南巡抚奏报：苗疆土司内部发生冲突，已调兵弹压，局势可控。", "普通"),
            ("刑部呈报：今年秋审死囚名单已拟妥，请陛下勾决。", "例行"),
            ("顺天府尹急奏：京郊近日出现一伙悍匪，已抢劫多处富户，请调兵围剿。", "紧急"),
            ("陕甘总督奏报：河西走廊商道近日屡遭马匪劫掠，商旅裹足不前。", "普通"),
            ("江西巡抚奏报：鄱阳湖水域近日出现大规模盗采砂石，涉及地方势力。", "普通"),
            ("刑部呈报：一桩牵连甚广的谋杀案告破，幕后主使竟是退休老臣。", "紧急"),
            ("山东巡抚奏报：梁山泊一带水匪猖獗，商船不敢通行，请求派兵清剿。", "普通"),
            ("广东巡抚奏报：潮州械斗升级，两姓宗族各聚众数千人，已造成数十人伤亡。", "紧急"),
            ("河南巡抚奏报：豫西山区近日有邪教惑众，聚众数千，请派兵弹压。", "紧急"),
            # ── 工程/水利类 ──
            ("陕甘总督奏请：边境互市已开，请派员管理茶马贸易。", "普通"),
            ("贵州巡抚密奏：当地土司私购兵器，恐有异心，请朝廷关注。", "紧急"),
            ("工部呈报：京师城墙修缮工程预计下月完工，请派员验收。", "例行"),
            ("河道总督奏报：黄河今年汛期安然度过，各处堤防经受住了考验。", "例行"),
            ("漕运总督奏报：大运河淮安段淤塞严重，需征集民工三万疏浚。", "普通"),
            ("四川巡抚奏报：都江堰岁修工程已启动，预计需银八万两。", "例行"),
            ("工部呈报：边关长城多处坍塌，修缮工程量大，需增拨银两。", "普通"),
            ("江南河道总督奏报：长江荆江段堤防出现险情，急需加固。", "紧急"),
            ("直隶总督奏报：永定河治理方案已拟定，共需银二十万两、工期三年。", "普通"),
            ("浙江巡抚奏报：海塘大修工程过半，预计明年春汛前可全部完工。", "例行"),
            # ── 科举/文教类 ──
            ("礼部呈报：今年会试已顺利结束，共取中贡士三百二十名。", "例行"),
            ("翰林院奏报：国史编修工作进度过半，请陛下为若干争议章节定调。", "普通"),
            ("礼部呈文：各省提请增设县学共计十五处，请陛下裁定。", "普通"),
            ("学政奏报：江南乡试发生舞弊事件，已有考生供出涉事考官。", "紧急"),
            ("国子监祭酒奏报：监生名额已满，建议扩大招生以培养更多人才。", "普通"),
            ("礼部呈报：今年殿试三甲已定，状元文章堪称惊艳，请陛下御览。", "例行"),
            # ── 外交/朝贡类 ──
            ("礼部呈报：朝鲜国王遣使朝贡，贡品清单已呈上。", "例行"),
            ("鸿胪寺奏报：安南国遣使请封，并提请增加朝贡次数。", "普通"),
            ("理藩院奏报：准噶尔部遣使请求通商互市，态度颇为恭顺。", "普通"),
            ("礼部呈报：琉球国王遣使来朝，进贡方物并请求册封。", "例行"),
            ("广东巡抚奏报：英国使团抵达广州，请求北上觐见陛下。", "普通"),
            ("兵部转呈：尼泊尔王国请求与我朝结盟以御外敌。", "普通"),
            # ── 后宫/宗室类 ──
            ("宗人府呈报：今年拟定的宗室子弟封爵名单，请陛下御批。", "例行"),
            ("内务府奏报：慈宁宫修缮工程已完工，请陛下和太后过目。", "例行"),
            ("宗人府呈报：某郡王在封地行为不端，地方官联名弹劾。", "普通"),
            ("内务府奏报：后宫年例开支汇总已出，较去年增长一成。", "例行"),
        ]

        count = random.randint(3, 6)
        chosen = random.sample(templates, min(count, len(templates)))

        for desc, urgency in chosen:
            event = Event(
                id=0,
                round_number=self.state.current_round,
                phase="御书房",
                event_type="memorial",
                proposer_id=None,
                description=desc,
                urgency=urgency,
            )
            event.id = db.insert_event(event)
            memorials.append(event)

        return memorials

    def use_study_energy(self) -> bool:
        """消耗 1 点精力。返回 True 表示成功，False 表示精力不足"""
        used = self.state.energy_used_this_study + 1
        if used > self.state.emperor_energy:
            return False
        self.state.energy_used_this_study = used
        db.save_game_state(self.state)
        return True

    # ── 用膳环节 ──────────────────────────────────────────

    def get_dining_options(self) -> list[Character]:
        """获取可共膳的人物列表"""
        characters = self.get_all_characters()
        options = []
        for c in characters:
            if c.role in (CharacterRole.EMPRESS_DOWAGER, CharacterRole.EMPRESS,
                          CharacterRole.CONSORT, CharacterRole.MINISTER,
                          CharacterRole.PRINCE, CharacterRole.PRINCESS):
                options.append(c)
        # 太后通常排第一个
        options.sort(key=lambda c: (
            c.role != CharacterRole.EMPRESS_DOWAGER,
            c.role != CharacterRole.EMPRESS,
            c.id
        ))
        return options

    def process_dining(self, choice_id: int) -> dict:
        """
        处理用膳选择。
        返回效果描述。
        """
        character = db.get_character(choice_id)
        if not character:
            return {"error": "人物不存在"}

        self.state.current_dining_choice = choice_id

        # 基础效果：好感度+10，忠诚度+5
        change_affection(character, 10, "被皇帝赐膳")
        change_loyalty(character, 5, "被皇帝赐膳")

        effects = [f"{character.name} 好感度+10，忠诚度+5"]

        # 太后额外效果
        if character.role == CharacterRole.EMPRESS_DOWAGER:
            effects.append("外戚派忠诚度小幅提升")

        # 大臣额外效果
        if character.role == CharacterRole.MINISTER:
            effects.append("⚠ 其他大臣可能对此产生猜忌")

        # 皇后额外效果
        if character.role == CharacterRole.EMPRESS:
            change_affection(character, 5, "皇后被特别恩宠")
            effects.append(f"{character.name}好感度额外+5")

        db.update_character(character)
        db.save_game_state(self.state)
        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description=f"皇帝与{character.display_name}共进晚膳",
            related_character_ids=[character.id],
        ))

        return {
            "character": character,
            "effects": effects,
        }

    def process_dining_skip(self):
        """快速跳过模式下的用膳：不选人，无效果"""
        self.state.current_dining_choice = None
        db.save_game_state(self.state)

    # ── 就寝环节 ──────────────────────────────────────────

    def get_sleeping_options(self) -> list[Character]:
        """获取可侍寝的后妃列表 + None 表示独寝"""
        return self.get_consorts()

    def process_sleeping(self, choice_id: Optional[int]) -> dict:
        """
        处理就寝选择。
        choice_id 为 None 表示独寝。
        """
        self.state.current_sleeping_choice = choice_id

        if choice_id is None:
            # 独寝
            self.state.emperor_energy = min(
                self.state.max_energy, self.state.emperor_energy + 1
            )
            db.save_game_state(self.state)
            return {
                "type": "alone",
                "message": "你选择独寝。夜色深沉，万籁俱寂，你独自躺在龙床上，思绪万千。",
                "effect": "精力值 +1（恢复到最大值为止）",
            }

        character = db.get_character(choice_id)
        if not character:
            return {"error": "人物不存在"}

        # 基础效果
        change_affection(character, 15, "被皇帝选中侍寝")
        change_loyalty(character, 10, "被皇帝选中侍寝")

        effects = [f"{character.name} 好感度+15，忠诚度+10"]

        # 怀孕检查
        pregnant = False
        if character.role in (CharacterRole.CONSORT, CharacterRole.EMPRESS):
            if check_pregnancy(character):
                character.is_pregnant = True
                character.pregnancy_rounds = 0
                character.pregnancy_required = random.randint(3, 5)
                pregnant = True
                effects.append(f"✨ {character.name} 有孕！预计 {character.pregnancy_required} 回合后生产")

        # 其他后妃的冷落效果
        other_consorts = [c for c in self.get_consorts() if c.id != choice_id]
        for oc in other_consorts:
            if random.random() < 0.3:  # 30% 概率被冷落的后妃不满
                change_affection(oc, -2, f"皇帝选择了{character.name}而非自己")
                effects.append(f"{oc.name}好感度-2（未被选中）")

        db.update_character(character)
        db.save_game_state(self.state)
        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description=f"皇帝召{character.display_name}侍寝" + ("，其有孕在身" if pregnant else ""),
            related_character_ids=[character.id],
        ))

        return {
            "type": "consort",
            "character": character,
            "effects": effects,
            "pregnant": pregnant,
        }

    # ── 子嗣与传承 ──────────────────────────────────────

    def get_all_children(self) -> list[Character]:
        """获取所有皇子/公主（按年龄排序）"""
        children = [c for c in self.get_all_characters()
                    if c.role in (CharacterRole.PRINCE, CharacterRole.PRINCESS) and c.is_alive]
        children.sort(key=lambda c: (c.role != CharacterRole.PRINCE, -c.age))
        return children

    def set_child_education(self, child_id: int, education_type: str) -> dict:
        """为皇子设置教育方式"""
        child = db.get_character(child_id)
        if not child or child.role != CharacterRole.PRINCE:
            return {"error": "对象不是皇子"}
        if child.age < 6:
            return {"error": "皇子尚幼，六岁方可入学"}
        if child.age > 15:
            return {"error": "皇子已过入学年龄"}

        child.education_type = education_type
        db.update_character(child)
        edu_info = get_education_options().get(education_type, {})
        return {
            "child_name": child.name,
            "education": education_type,
            "description": edu_info.get("description", ""),
        }

    def designate_crown_prince(self, prince_id: int) -> dict:
        """册立太子"""
        prince = db.get_character(prince_id)
        if not prince or prince.role != CharacterRole.PRINCE:
            return {"error": "对象不是皇子"}
        if not prince.is_adult:
            return {"error": "皇子尚未成年，不可立储"}
        if prince.loyalty < 50:
            return {"error": f"{prince.name}忠诚度过低（{prince.loyalty}），立储恐生变故"}

        # 取消旧太子
        if self.state.heir_id:
            old_heir = db.get_character(self.state.heir_id)
            if old_heir:
                old_heir.is_heir = False
                db.update_character(old_heir)

        result = designate_heir(self.state, prince)
        db.update_character(prince)
        db.save_game_state(self.state)
        return result

    def attempt_abdication(self, heir_id: int) -> dict:
        """尝试禅让"""
        heir = db.get_character(heir_id)
        if not heir:
            return {"error": "未找到指定的继承人"}

        princes = [c for c in self.get_all_characters()
                   if c.role == CharacterRole.PRINCE and c.is_adult and c.is_alive]
        check = can_abdicate(self.state, princes)
        if not check["can"]:
            return {"error": check["reason"]}

        if heir_id not in [p.id for p in check["eligible_heirs"]]:
            return {"error": "该皇子不具备继承资格（需成年且忠诚度≥60）"}

        all_chars = self.get_all_characters()
        result = perform_abdication(self.state, heir, all_chars)

        # 保存所有变化
        for c in all_chars:
            db.update_character(c)
        db.save_game_state(self.state)

        # 记录史实
        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description=f"第{self.state.generation - 1}代皇帝{result.get('retired_emperor', '')}禅让于{result['new_emperor']}，"
                        f"改元为新朝。",
        ))

        return result

    # ── 回合结算 ──────────────────────────────────────────

    def process_settlement(self) -> dict:
        """
        回合结算：
        1. 国库结算
        2. 更新所有威胁等级
        3. 后宫-前朝联动
        4. 派系力量更新
        5. 皇帝属性更新
        6. 生成回合总结
        7. 推进衰老
        """
        self.state.current_phase = GamePhase.SETTLEMENT
        characters = self.get_all_characters()
        factions = self.get_all_factions()

        results = {
            "round_number": self.state.current_round,
            "treasury": None,
            "threat_updates": [],
            "linkage_updates": [],
            "faction_updates": [],
            "births": [],
            "aging": [],
            "summary": "",
            "game_over": False,
        }

        # 1. 国库结算
        t = process_treasury_settlement(self.state, characters)
        t.id = db.insert_treasury(t)
        results["treasury"] = {
            "income": t.total_income,
            "expense": t.total_expense,
            "net": t.net_income,
            "balance": self.state.treasury_balance,
            "status": Treasury.get_status(self.state.treasury_balance).value,
        }

        # 2. 更新威胁等级
        self._update_all_threat_levels()
        threats = get_threat_warnings(characters)
        results["threat_updates"] = [
            {"name": name, "level": level.value, "warning": warning}
            for name, (val, level, warning) in threats.items()
        ]

        # 3. 后宫-前朝联动（收集本回合朝堂事件和后宫事件）
        round_events = db.get_events_by_round(self.state.current_round)
        court_changes = []
        harem_changes = []

        for e in round_events:
            if e.phase == "上朝" and e.status == EventStatus.DECIDED:
                if "提拔" in e.player_decision or "升" in e.player_decision:
                    if e.proposer_id:
                        proposer = db.get_character(e.proposer_id)
                        if proposer:
                            court_changes.append({"type": "promote", "target_name": proposer.name})
                if "贬" in e.player_decision or "惩处" in e.player_decision:
                    if e.proposer_id:
                        proposer = db.get_character(e.proposer_id)
                        if proposer:
                            court_changes.append({"type": "demote", "target_name": proposer.name})

        # 用膳/就寝
        if self.state.current_dining_choice:
            diner = db.get_character(self.state.current_dining_choice)
            if diner and diner.role in (CharacterRole.CONSORT, CharacterRole.EMPRESS):
                harem_changes.append({"type": "favor", "target_name": diner.name})

        linkage = apply_harem_court_linkage(court_changes, harem_changes, characters)
        results["linkage_updates"] = linkage

        # 4. 派系力量更新
        update_all_faction_powers(factions, characters)
        for f in factions:
            db.update_faction(f)
        results["faction_updates"] = [
            {"name": f.name, "power": f.power_value, "cohesion": f.cohesion}
            for f in factions
        ]

        # 4.5. 派系动态演化检查
        evolution_descriptions = check_faction_evolution(self.state, factions, characters)
        if evolution_descriptions:
            # 演化可能改变了 factions 列表，重新获取并更新 faction_updates
            updated_factions = self.get_all_factions()
            results["faction_updates"] = [
                {"name": f.name, "power": f.power_value, "cohesion": f.cohesion}
                for f in updated_factions
            ]
            results["faction_evolution"] = evolution_descriptions

        # 4.6. 随机事件触发
        random_events = trigger_random_events(self.state, characters, factions)
        for re in random_events:
            re.id = db.insert_event(re)
        results["random_events"] = random_events

        # 5. 皇帝属性更新
        update_emperor_stats(self.state, factions)
        results["emperor_stats"] = {
            "influence": self.state.emperor_influence,
            "prestige": self.state.emperor_prestige,
            "energy": self.state.emperor_energy,
        }

        # 6. 推进皇帝衰老（使用 succession 模块）
        aging_events = process_emperor_aging(self.state)
        results["aging"] = aging_events

        # 7. 推进所有人物年龄（每 10 回合所有人物年龄 +1）
        if self.state.current_round % 10 == 0:
            for c in characters:
                c.age += 1
                db.update_character(c)
                # 皇子成年礼
                if c.role == CharacterRole.PRINCE and c.age >= 16 and not c.is_adult:
                    coming_of_age_result = trigger_coming_of_age(c, self.state)
                    db.update_character(c)
                    results.setdefault("adult_princes", []).append(coming_of_age_result["ceremony_text"])
                    db.add_global_fact(GlobalFact(
                        id=0, round_number=self.state.current_round,
                        description=f"皇子{c.name}年满十六，行冠礼成年。{coming_of_age_result['ceremony_text'][:80]}",
                        related_character_ids=[c.id],
                    ))

        # 7.5. 推进所有皇子教育
        education_results = []
        for c in characters:
            if c.role == CharacterRole.PRINCE and c.is_alive and c.age >= 6:
                edu_text = progress_child_education(c)
                if edu_text:
                    education_results.append(edu_text)
                    db.update_character(c)
        if education_results:
            results["education_updates"] = education_results

        # 7.6. 检查成年皇子竞争
        adult_princes = [c for c in characters
                        if c.role == CharacterRole.PRINCE and c.is_adult and c.is_alive]
        if len(adult_princes) >= 2 and not self.state.heir_id:
            competition = check_prince_competition(adult_princes)
            if competition:
                results["prince_competition"] = competition

        # 8. 生成回合总结
        results["summary"] = self._generate_round_summary(results)

        # 9. 检查游戏结束条件
        results["game_over"] = self._check_game_over(results)
        if results["game_over"]:
            self.state.game_over = True
            db.add_global_fact(GlobalFact(
                id=0, round_number=self.state.current_round,
                description=f"游戏结束：{self.state.game_over_reason}",
            ))
            # LLM 生成游戏结束叙事
            self.state.game_over_narrative = llm_generate_or_fallback(
                self.llm_client,
                build_game_over_prompt(
                    self.state, self.state.game_over_reason,
                    characters, results.get("summary", ""),
                ),
                fallback_text="",
            )

        # 10. 更新成就追踪计数器
        self._update_achievement_context(results, characters)
        results["new_achievements"] = self._check_new_achievements(characters, factions)

        # 保存
        db.save_game_state(self.state)
        db.save_round_summary(self.state.current_round, results["summary"])

        # 更新所有角色到数据库
        for c in characters:
            db.update_character(c)

        return results

    def _update_achievement_context(self, results: dict, characters: list[Character]):
        """根据本回合结算结果更新成就追踪计数器"""
        ctx = self.achievement_ctx

        # 累计国库收入
        if results.get("treasury"):
            ctx["total_revenue"] = ctx.get("total_revenue", 0) + results["treasury"]["income"]

        # 是否经历过国库赤字
        if self.state.treasury_balance < 0:
            ctx["was_deficit"] = True

        # 累计解决的里程碑事件数
        if self.state.milestone_phase_decided:
            # 检查是否是新的里程碑阶段完成
            ctx["milestones_resolved"] = ctx.get("milestones_resolved", 0) + 1

        # 检查是否连续不跳过（由 main.py 在每回合更新）
        # rounds_not_skipped 由调用方通过 update_achievement_counter() 维护

        # 保存上下文
        self.state.achievement_context = json.dumps(ctx, ensure_ascii=False)

    def _check_new_achievements(self, characters: list[Character],
                                 factions: list[Faction]) -> list[dict]:
        """检查是否有新解锁的成就"""
        ctx = self.achievement_ctx
        new_achs = check_achievements(self.state, characters, factions, ctx)
        if new_achs:
            for ach in new_achs:
                ctx.setdefault("unlocked_ids", []).append(ach["id"])
            self.state.achievement_context = json.dumps(ctx, ensure_ascii=False)
        return new_achs

    def update_achievement_counter(self, key: str, delta=1):
        """供 main.py 调用来更新成就追踪计数器的特定字段"""
        self.achievement_ctx[key] = self.achievement_ctx.get(key, 0) + delta
        self.state.achievement_context = json.dumps(self.achievement_ctx, ensure_ascii=False)

    def get_achievement_context(self) -> dict:
        """返回当前成就追踪上下文"""
        return self.achievement_ctx

    def get_unlocked_achievements(self) -> list[str]:
        """返回已解锁的成就 ID 列表"""
        return self.achievement_ctx.get("unlocked_ids", [])

    def mark_ambition_completed(self, ambition_name: str):
        """标记当前帝王志向为已完成"""
        if ambition_name and ambition_name not in self.achievement_ctx.get("ambitions_completed", []):
            self.achievement_ctx.setdefault("ambitions_completed", []).append(ambition_name)
            self.state.achievement_context = json.dumps(self.achievement_ctx, ensure_ascii=False)

    def _generate_round_summary(self, results: dict) -> str:
        """使用模板生成回合总结文本"""
        lines = [f"—— 第{self.state.current_round}回合纪要 ——", ""]

        # 国库
        t = results["treasury"]
        lines.append(f"【国库】收入{t['income']}两，支出{t['expense']}两，"
                      f"净余{t['net']}两。国库存银{t['balance']:.0f}两（{t['status']}）。")

        # 威胁
        if results["threat_updates"]:
            lines.append("")
            lines.append("【朝堂暗流】")
            for t_upd in results["threat_updates"]:
                lines.append(f"  · {t_upd['name']}：{t_upd['level']}——{t_upd['warning']}")

        # 后宫联动
        if results["linkage_updates"]:
            lines.append("")
            lines.append("【后宫动态】")
            for l in results["linkage_updates"]:
                lines.append(f"  · {l}")

        # 派系
        lines.append("")
        lines.append("【派系力量】")
        for f in results["faction_updates"]:
            lines.append(f"  · {f['name']}：力量{f['power']} 凝聚力{f['cohesion']}")

        # 派系演化事件
        if results.get("faction_evolution"):
            lines.append("")
            lines.append("【派系动态】")
            for desc in results["faction_evolution"]:
                lines.append(desc)

        # 皇子教育
        if results.get("education_updates"):
            lines.append("")
            lines.append("【皇子教育】")
            for edu in results["education_updates"]:
                lines.append(f"  · {edu}")

        # 皇子竞争
        if results.get("prince_competition"):
            lines.append("")
            lines.append("【皇子动向】")
            for comp in results["prince_competition"]:
                lines.append(f"  · {comp}")

        # 皇帝状态
        lines.append("")
        lines.append(f"【皇帝状态】势力值{self.state.emperor_influence} "
                      f"| 威望{self.state.emperor_prestige} "
                      f"| 精力{self.state.emperor_energy}/{self.state.max_energy}"
                      f"| 年龄{self.state.emperor_age}岁")

        if results.get("random_events"):
            lines.append("")
            lines.append("【随机事件】")
            for re in results["random_events"]:
                lines.append(f"  · {re.description}")

        if results["aging"]:
            lines.append("")
            for a in results["aging"]:
                lines.append(f"  ⚠ {a}")

        return "\n".join(lines)

    def _check_game_over(self, results: dict) -> bool:
        """检查游戏是否结束"""
        # 国库崩溃连续3回合
        if self.state.consecutive_deficit_rounds >= 3:
            if self.state.treasury_balance < 0:
                self.state.game_over_reason = "国库彻底崩溃，军队哗变，你被迫退位。"
                return True

        # 皇帝势力值过低 + 存在高威胁人物
        if self.state.emperor_influence < 10:
            characters = self.get_all_characters()
            high_threats = [c for c in characters if c.threat_level_value > 70]
            if high_threats:
                names = "、".join(c.name for c in high_threats)
                self.state.game_over_reason = f"朝中大权旁落，{names}发动政变，你被废黜。"
                return True

        # 所有大臣忠诚度极低
        ministers = self.get_ministers()
        if ministers and all(m.loyalty < 15 for m in ministers):
            self.state.game_over_reason = "所有大臣都已背弃你，你已成孤家寡人。"
            return True

        # 太后废帝
        dowager = db.get_characters_by_role(CharacterRole.EMPRESS_DOWAGER)
        if dowager:
            d = dowager[0]
            if d.influence >= 80 and d.affection <= 10:
                self.state.game_over_reason = "太后联合外戚发动政变，另立新君，你被软禁于深宫之中。"
                return True

        # 被暗杀（概率检查，简化：如果存在威胁 > 70 的角色）
        high_threats = [c for c in self.get_all_characters() if c.threat_level_value > 70]
        if high_threats:
            assassin = random.choice(high_threats)
            # 暗杀成功率
            success_rate = 30 + assassin.ability * 3 - (30 if self.state.imperial_guard_loyalty > 50 else 0)
            if random.random() * 100 < success_rate:
                self.state.game_over_reason = f"深夜，{assassin.name}的刺客潜入寝宫……你未能幸免。"
                return True

        return False

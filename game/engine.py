"""
皇帝模拟器 —— 游戏引擎
回合状态机、各环节处理逻辑、规则引擎的调度
"""

import json
import random
import re
from typing import Optional
from .models import (
    Character, Faction, Treasury, Event, GameState, GlobalFact, Region,
    Gender, CharacterRole, GamePhase, EventStatus, PaceMode,
    DialogueSession,
)
from . import database as db
from .init_data import create_initial_characters, create_initial_factions, generate_relations
from .rules import (
    calculate_threat_level, get_threat_warnings,
    process_treasury_settlement, advance_pregnancies,
    process_regional_settlement,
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
        """初始化新游戏：AI 随机生成人物，建库、插入数据。difficulty: '简单'/'普通'/'困难'"""

        db.init_db("game_save.db")

        # 难度修正系数（国库单位：万两）
        diff_mods = {
            "简单": {"loyalty": 10, "treasury": 50, "threat": -10, "affection": 10},
            "普通": {"loyalty": 0, "treasury": 0, "threat": 0, "affection": 0},
            "困难": {"loyalty": -10, "treasury": -8, "threat": 10, "affection": -5},
        }
        mod = diff_mods.get(difficulty, diff_mods["普通"])

        # 初始化游戏状态（先生成 state 以便 prompt 使用）
        db.init_game_state_row()
        self.state = GameState(
            dynasty_name=dynasty_name,
            emperor_name=emperor_name,
            era_name=era_name,
            ambition=ambition,
            difficulty=difficulty,
            treasury_balance=100000.0 + mod["treasury"] * 10000,
        )
        db.save_game_state(self.state)

        # ── 批量生成人物 ─────────────────────────────────────
        all_characters = []
        all_names = []

        llm_config = load_llm_config()
        use_llm = llm_config and llm_config.enabled

        if use_llm:
            print("\n⏳ 正在生成天下人物，请耐心等待……\n")

        # 批次1：京官 14 人
        print("  生成京官（首辅、六部尚书、大学士、侍郎等）...")
        central_chars = self._generate_character_batch("central", 14, 1, all_names)
        all_characters.extend(central_chars)
        all_names.extend(c.name for c in central_chars)
        print(f"  ✓ 京官 {len(central_chars)} 人已就位")

        # 批次2：地方官 12 人
        print("  生成地方官（巡抚、总兵、知府等）...")
        region_names_list = ["江南", "中原", "西北", "西南", "湖广", "山东", "巴蜀", "塞北"]
        regional_chars = self._generate_character_batch(
            "regional", 12, 100, all_names, region_names_list
        )
        all_characters.extend(regional_chars)
        all_names.extend(c.name for c in regional_chars)
        print(f"  ✓ 地方官 {len(regional_chars)} 人已就位")

        # 批次3：后宫 + 太后 + 太监 8 人
        print("  生成后宫与内廷（皇后、妃嫔、太后、太监）...")
        harem_chars = self._generate_character_batch("harem", 8, 200, all_names)
        all_characters.extend(harem_chars)
        all_names.extend(c.name for c in harem_chars)
        print(f"  ✓ 后宫/内廷 {len(harem_chars)} 人已就位")

        # ── 插入所有人物 ─────────────────────────────────────
        char_id_map = {}  # old_temp_id → real_db_id
        for c in all_characters:
            if c.role not in (CharacterRole.EMPEROR, CharacterRole.PRINCE, CharacterRole.PRINCESS):
                c.loyalty = max(0, min(100, c.loyalty + mod["loyalty"]))
                c.affection = max(0, min(100, c.affection + mod["affection"]))
                c.threat_level_value = max(0, c.threat_level_value + mod["threat"])
            real_id = db.insert_character(c)
            char_id_map[c.id if c.id else 0] = real_id
            c.id = real_id

        # 修复 family_connections 中的 -1 占位符
        self._fix_family_placeholders(all_characters)

        # ── 派系：分配 member_ids ─────────────────────────────
        factions = create_initial_factions()
        faction_member_map = {}
        for c in all_characters:
            if c.faction:
                faction_member_map.setdefault(c.faction, []).append(c.id)
        for f in factions:
            f.member_ids = faction_member_map.get(f.name, [])
            db.insert_faction(f)

        # ── 关系 ──────────────────────────────────────────────
        relations = generate_relations(all_characters, factions)
        for r in relations:
            db.insert_relation(r)

        # ── 区域 ──────────────────────────────────────────────
        self._init_regions(regional_chars)

        # 添加初始全局事实
        db.add_global_fact(GlobalFact(
            id=0, round_number=0,
            description=f"国号{dynasty_name}，皇帝{emperor_name}，年号{era_name}，正式登基。",
        ))

        # 记录初始国库
        t = Treasury(round_number=0)
        db.insert_treasury(t)

        # 初始化成就追踪上下文
        self.achievement_ctx = init_achievement_tracking()
        self.state.achievement_context = json.dumps(self.achievement_ctx, ensure_ascii=False)
        db.save_game_state(self.state)

        print(f"\n  ✓ 共生成 {len(all_characters)} 名人物、{len(factions)} 个派系、{len(relations)} 条关系")
        print("  ✓ 天下人物已就位，新朝正式开始！\n")

    def _fix_family_placeholders(self, characters: list[Character]):
        """修复 family_connections 中 character_id=-1 的占位符，尝试按姓名匹配"""
        name_to_id = {c.name: c.id for c in characters}
        for c in characters:
            fixed = []
            for fc in c.family_connections:
                fid = fc.get("character_id", 0)
                if fid == -1 or fid == 0:
                    ref_name = fc.get("name", "")
                    if ref_name and ref_name in name_to_id:
                        fc["character_id"] = name_to_id[ref_name]
                fixed.append(fc)
            c.family_connections = fixed

    def _init_regions(self, regional_chars: list[Character]):
        """根据地方官分配初始化区域数据"""
        region_names = ["江南", "中原", "西北", "西南", "湖广", "山东", "巴蜀", "塞北"]
        # 按区域分组
        region_civils = {}
        region_militaries = {}
        for c in regional_chars:
            if c.region and c.region in region_names:
                if c.role == CharacterRole.REGIONAL_CIVIL:
                    region_civils.setdefault(c.region, []).append(c)
                elif c.role == CharacterRole.REGIONAL_MILITARY:
                    region_militaries.setdefault(c.region, []).append(c)

        for rname in region_names:
            civils = region_civils.get(rname, [])
            militaries = region_militaries.get(rname, [])
            region_obj = Region(
                id=0,
                name=rname,
                governor_id=civils[0].id if civils else 0,
                military_id=militaries[0].id if militaries else 0,
                tax_contribution=0.0,
                security_level=random.randint(35, 70),
                population=random.randint(50000, 500000),
                prosperity=random.randint(30, 70),
            )
            db.insert_region(region_obj)

    def _generate_character_batch(self, batch_type: str, count: int,
                                   start_id: int, existing_names: list[str] = None,
                                   region_names: list[str] = None) -> list[Character]:
        """
        调用 LLM 批量生成人物。LLM 不可用时走兜底模板。
        返回 Character 对象列表（id=0，由调用方 insert 后获得真实 ID）。
        """
        from .llm import build_character_generation_prompt, parse_character_batch_json
        from .init_data import generate_fallback_characters

        state = self.state
        llm_config = load_llm_config()

        if llm_config and llm_config.enabled:
            try:
                client = LLMClient(llm_config)
                messages = build_character_generation_prompt(
                    dynasty_name=state.dynasty_name,
                    emperor_name=state.emperor_name,
                    era_name=state.era_name,
                    difficulty=state.difficulty,
                    batch_type=batch_type,
                    count=count,
                    existing_names=existing_names,
                    region_names=region_names,
                )
                result = client.chat_completion(messages, json_mode=True)
                if result.success and result.text:
                    raw_data = parse_character_batch_json(result.text)
                    if raw_data and len(raw_data) >= count // 2:
                        return self._dicts_to_characters(raw_data, batch_type)
            except Exception:
                pass

        # 兜底
        print(f"  ⚠ {batch_type} 批次 LLM 生成失败，使用规则兜底")
        return generate_fallback_characters(count, batch_type, existing_names, start_id)

    def _dicts_to_characters(self, data: list[dict], batch_type: str) -> list[Character]:
        """将 LLM 返回的 dict 列表转为 Character 对象列表"""
        from .models import AIBehaviorParams

        characters = []
        for d in data:
            try:
                gender_str = d.get("gender", "男")
                gender = Gender.MALE if gender_str in ("男", "male", "Male") else Gender.FEMALE

                role_str = d.get("role", "MINISTER")
                try:
                    role = CharacterRole(role_str)
                except ValueError:
                    role_map = {
                        "MINISTER": CharacterRole.MINISTER,
                        "REGIONAL_CIVIL": CharacterRole.REGIONAL_CIVIL,
                        "REGIONAL_MILITARY": CharacterRole.REGIONAL_MILITARY,
                        "EMPRESS": CharacterRole.EMPRESS,
                        "CONSORT": CharacterRole.CONSORT,
                        "EMPRESS_DOWAGER": CharacterRole.EMPRESS_DOWAGER,
                        "EUNUCH": CharacterRole.EUNUCH,
                    }
                    role = role_map.get(role_str, CharacterRole.MINISTER)

                characters.append(Character(
                    id=0,
                    name=d.get("name", "无名"),
                    gender=gender,
                    age=int(d.get("age", 35)),
                    role=role,
                    title=d.get("title", ""),
                    background=d.get("background", ""),
                    faction=d.get("faction", "清流派"),
                    personality=d.get("personality", []),
                    loyalty=max(0, min(100, int(d.get("loyalty", 50)))),
                    affection=max(0, min(100, int(d.get("affection", 50)))),
                    ability=max(1, min(10, int(d.get("ability", 5)))),
                    influence=max(0, min(100, int(d.get("influence", 10)))),
                    rank=int(d.get("rank", 3)),
                    region=d.get("region", ""),
                    is_central_official=bool(d.get("is_central_official", True)),
                    is_favored=False,
                    months_in_palace=0,
                    generated_by_ai=True,
                    turn_created=0,
                    is_eunuch=(role == CharacterRole.EUNUCH),
                    family_connections=d.get("family_connections", []),
                    facts_ledger=d.get("facts_ledger", []),
                    ai_params=AIBehaviorParams(
                        core_goal=d.get("core_goal", "暂无"),
                        current_concerns=d.get("current_concerns", "暂无"),
                        attitude_to_emperor=d.get("attitude_to_emperor", "暂无"),
                        speech_style=d.get("speech_style", "暂无"),
                    ),
                ))
            except Exception:
                continue

        return characters

    def load_game(self) -> bool:
        """加载已有存档"""
        try:
            # 兼容旧存档：自动创建缺失的表和列
            db.ensure_turn_dialogue_log_table()
            db.ensure_character_new_columns()
            db.ensure_regions_table()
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

    def get_regions(self) -> list[Region]:
        return db.get_all_regions()

    def get_character(self, cid: int) -> Optional[Character]:
        return db.get_character(cid)

    def get_treasury(self) -> Optional[object]:
        """获取最近一次国库记录"""
        return db.get_latest_treasury()

    def set_intelligence_budget(self, amount: int):
        """设置情报预算，更新最近一条国库记录"""
        conn = db.get_conn()
        conn.execute(
            "UPDATE treasury SET intelligence_budget = ? WHERE id = (SELECT id FROM treasury ORDER BY round_number DESC LIMIT 1)",
            (amount,)
        )
        conn.commit()
        conn.close()

    def get_character_by_name(self, name: str) -> Optional[Character]:
        """按姓名模糊查找人物"""
        chars = self.get_all_characters()
        name_lower = name.strip().lower()
        for c in chars:
            if c.name.lower() == name_lower or name_lower in c.name.lower():
                return c
        return None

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

        # ── 统一事后推演：评估上回合所有对话的后果 ──
        consequences = self._process_round_consequences()
        consequence_narrative = consequences.get("narrative", "")

        # ── 构建跨回合上下文 ──
        # 1. 后果推演叙事（史官视角）
        # 2. 上回合对话摘录（每段截60字、去重，最多5段）
        # 3. 上回合随机事件
        ctx_init = []
        if consequence_narrative:
            ctx_init.append(consequence_narrative)

        # 对话摘录
        prev_logs = db.get_dialogue_logs_for_round(self.state.current_round - 1)
        seen_texts = set()
        excerpt_count = 0
        for log in prev_logs:
            text = log.get("dialogue_text", "")
            if not text or text in seen_texts:
                continue
            seen_texts.add(text)
            short = text[:60] + "…" if len(text) > 60 else text
            ctx_init.append(f"[{log.get('phase', '')}]{log.get('speaker_role', '')}：{short}")
            excerpt_count += 1
            if excerpt_count >= 5:
                break

        # 随机事件
        try:
            conn = db.get_conn()
            events = conn.execute(
                "SELECT description FROM events WHERE round_number=? AND event_type='random_event'",
                (self.state.current_round - 1,)
            ).fetchall()
            for e in events:
                ctx_init.append(e["description"])
            conn.close()
        except Exception:
            pass
        self.state.round_context = "；".join(ctx_init) if ctx_init else ""

        # 推进怀孕
        birth_data = advance_pregnancies(db.get_all_characters(alive_only=False))
        # 收集已有子嗣名字，避免重名
        all_chars = self.get_all_characters()
        existing_names = [c.name for c in all_chars if c.role in (CharacterRole.PRINCE, CharacterRole.PRINCESS)]
        used_names = list(existing_names)
        birth_descriptions = []  # 用于展示的文本
        for bd in birth_data:
            mother = bd["mother"]
            child_name = generate_child_name(bd["gender"], used_names)
            used_names.append(child_name)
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

        # 检查是否触发中期事件（科举、选秀等）
        mid_game_event = self._check_mid_game_events()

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
            "mid_game_event": mid_game_event,
            "consequence_narrative": consequence_narrative,
            "consequence_effects": consequences.get("effects_applied", []),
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

    def _check_mid_game_events(self) -> Optional[dict]:
        """
        检查是否触发中期人物生成事件（科举、选秀等）。
        返回 {"type": "exam"/"selection", "candidates": [...], "title": str} 或 None。
        """
        r = self.state.current_round

        # 科举：第 6-10 回合，30% 概率触发
        if 6 <= r <= 10 and random.random() < 0.30:
            # 检查是否已触发过
            facts = db.get_global_facts(limit=20)
            for f in facts:
                if "科举" in f.description:
                    return None
            return self._trigger_exam_event()

        # 选秀：第 8-12 回合，25% 概率触发
        if 8 <= r <= 12 and random.random() < 0.25:
            facts = db.get_global_facts(limit=20)
            for f in facts:
                if "选秀" in f.description:
                    return None
            return self._trigger_selection_event()

        return None

    def _trigger_exam_event(self) -> dict:
        """触发科举事件：生成 3-5 名进士候选人"""
        from .init_data import generate_fallback_characters
        existing = [c.name for c in self.get_all_characters()]
        candidates = generate_fallback_characters(random.randint(3, 5), "central", existing, 500)

        # 进士初始品级设为 7-9
        for c in candidates:
            c.rank = random.randint(7, 9)
            c.title = "新科进士"
            c.influence = random.randint(3, 10)
            c.loyalty = random.randint(50, 70)
            c.generated_by_ai = False

        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description="科举放榜，新科进士名单揭晓。",
        ))
        return {
            "type": "exam",
            "title": "科举放榜",
            "description": "三年一度的会试放榜，以下为新科进士。陛下可择贤录用，授其官职。",
            "candidates": candidates,
        }

    def _trigger_selection_event(self) -> dict:
        """触发选秀事件：生成 3-5 名秀女候选人"""
        from .init_data import generate_fallback_characters, CONSORT_TITLES
        existing = [c.name for c in self.get_all_characters()]
        candidates = generate_fallback_characters(random.randint(3, 5), "harem", existing, 600)

        for i, c in enumerate(candidates):
            if c.role == CharacterRole.EMPRESS or c.role == CharacterRole.EMPRESS_DOWAGER:
                c.role = CharacterRole.CONSORT
            c.title = random.choice(CONSORT_TITLES[2:])  # 从低品级开始
            c.influence = random.randint(5, 15)
            c.generated_by_ai = False

        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description="宫中选秀，各地秀女入京候选。",
        ))
        return {
            "type": "selection",
            "title": "宫中选秀",
            "description": "各地秀女云集京师，以下为初选入围者。陛下可择其入宫。",
            "candidates": candidates,
        }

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

    # ── AI 朝堂对话 ──────────────────────────────────────────

    def _get_court_session(self) -> Optional[dict]:
        """从 state.court_session_json 反序列化朝堂会话"""
        if not self.state.court_session_json:
            return None
        try:
            return json.loads(self.state.court_session_json)
        except (json.JSONDecodeError, TypeError):
            return None

    def _save_court_session(self, session: dict):
        """序列化朝堂会话并写入 state"""
        self.state.court_session_json = json.dumps(session, ensure_ascii=False, default=str)
        db.save_game_state(self.state)

    def _get_study_session(self) -> Optional[dict]:
        """从 state.study_session_json 反序列化召见会话"""
        if not self.state.study_session_json:
            return None
        try:
            return json.loads(self.state.study_session_json)
        except (json.JSONDecodeError, TypeError):
            return None

    def _save_study_session(self, session: dict):
        """序列化召见会话并写入 state"""
        self.state.study_session_json = json.dumps(session, ensure_ascii=False, default=str)
        db.save_game_state(self.state)

    def start_court_dialogue(self) -> Optional[dict]:
        """
        初始化朝堂 AI 对话。LLM 不可用时返回 None。
        返回: {"dialogue": str, "ministers": [Character, ...]}
        """
        if self.llm_client is None or not self.llm_client.is_available():
            return None

        from .llm import build_court_opening_prompt, parse_structured_dialogue_output

        # ── 收集近期真实事件作为议题 ──
        real_topics = []
        try:
            conn = db.get_conn()
            # 最近 5 条全局事实
            facts = conn.execute(
                "SELECT description FROM global_facts ORDER BY id DESC LIMIT 5"
            ).fetchall()
            for f in facts:
                desc = f["description"]
                if desc and "回合开始" not in desc:
                    real_topics.append(desc)
            # 上一回合结算时生成的随机事件
            if self.state.current_round > 1:
                events = conn.execute(
                    "SELECT description, proposer_id FROM events WHERE round_number=? AND event_type='random_event'",
                    (self.state.current_round - 1,)
                ).fetchall()
                for e in events:
                    real_topics.append(e["description"])
            conn.close()
        except Exception:
            pass

        # 选择大臣（平稳期 ≥ 3 回合时削减至 2 人）
        ministers = [c for c in self.get_all_characters()
                     if c.role == CharacterRole.MINISTER and c.is_alive]
        if not ministers:
            return None
        is_calm = self.state.rounds_without_incident >= 3
        max_ministers = 2 if is_calm else 4
        selected = random.sample(ministers, min(random.randint(2, max_ministers), len(ministers)))

        # 为每位大臣分配议题：优先使用真实事件
        ministers_data = []
        topics = []
        urgent_topics = ["边防军费告急", "地方民变", "天灾赈灾", "官员贪腐", "河工失修"]
        routine_topics = ["科举取士", "赋税调整", "人事任免", "礼仪祭祀", "地方政务"]

        # 将真实事件分给大臣（每人至少一个真实事件如果有的话）
        real_idx = 0
        for m in selected:
            if real_idx < len(real_topics):
                topic = real_topics[real_idx]
                real_idx += 1
            elif m.threat_level_value >= 50:
                topic = random.choice(urgent_topics)
            else:
                topic = random.choice(routine_topics + urgent_topics)
            ministers_data.append({"minister": m, "topic": topic})
            topics.append(f"{m.display_name}：{topic}")

        # 剩余未分配的真实事件作为"朝议事项"追加
        if real_idx < len(real_topics):
            topics.append("── 以下为近期朝中大事 ──")
            for t in real_topics[real_idx:]:
                topics.append(f"★ {t}")

        # 调用 LLM 生成开幕（平稳期降低 token 消耗）
        messages = build_court_opening_prompt(ministers_data, self.state, topics)
        max_tok = min(self.llm_client.config.max_tokens, 1024) if is_calm else self.llm_client.config.max_tokens
        result = self.llm_client.chat_completion(messages,
                                                   max_tokens=max_tok,
                                                   temperature=self.llm_client.config.temperature)

        if not result.success:
            return None

        parsed = parse_structured_dialogue_output(result.text)

        # 记录 AI 朝堂开幕叙事到日志
        self._log_dialogue("court", None, "", parsed["dialogue"], "narrator")

        # 创建会话
        session = {
            "scene": "court",
            "messages": messages + [{"role": "assistant", "content": result.text}],
            "exchange_count": 0,
            "participant_ids": [m.id for m in selected],
            "current_topic": "",
            "current_options": parsed.get("options", []),
            "resolved_decisions": [],
        }
        self._save_court_session(session)

        return {
            "dialogue": parsed["dialogue"],
            "ministers": selected,
        }

    def continue_court_dialogue(self, player_input: str) -> dict:
        """
        处理玩家在朝堂上的自由发言。
        返回: {"dialogue": str, "effects_applied": list[str], "options": list[str]}
        """
        session = self._get_court_session()
        if session is None:
            return {"dialogue": "（朝会已结束）", "effects_applied": [], "options": []}

        from .llm import build_court_turn_prompt, parse_structured_dialogue_output

        ministers = [c for c in self.get_all_characters()
                     if c.id in session.get("participant_ids", [])]

        messages = build_court_turn_prompt(session, player_input, self.state, ministers)
        result = self.llm_client.chat_completion(messages,
                                                   max_tokens=self.llm_client.config.max_tokens,
                                                   temperature=self.llm_client.config.temperature)

        if not result.success:
            return {
                "dialogue": "（大臣们面面相觑，无人应答。\n"
                            "  注：AI 朝堂演算暂时不可用，可在下一轮发言重试。）",
                "effects_applied": [], "options": []
            }

        parsed = parse_structured_dialogue_output(result.text)

        # 记录 AI 朝堂叙事到日志
        self._log_dialogue("court", None, "", parsed["dialogue"], "narrator")

        # 更新会话状态
        session["messages"] = messages + [{"role": "assistant", "content": result.text}]
        session["exchange_count"] = session.get("exchange_count", 0) + 1
        session["current_options"] = parsed.get("options", [])

        # 仅提取 facts 写入全局事实（数值效果将由回合后统一推演）
        effects = parsed.get("effects", {})
        if effects:
            self._record_facts(effects)

        self._save_court_session(session)

        return {
            "dialogue": parsed["dialogue"],
            "effects_applied": [],
            "options": parsed.get("options", []),
        }

    def select_court_option(self, option_index: int) -> dict:
        """
        玩家选择了 AI 生成的某个决策选项。
        返回: {"dialogue": str, "effects_applied": list[str], "decision_recorded": str}
        """
        session = self._get_court_session()
        if session is None:
            return {"dialogue": "（朝会已结束）", "effects_applied": [], "decision_recorded": ""}

        from .llm import build_court_option_prompt, parse_structured_dialogue_output

        ministers = [c for c in self.get_all_characters()
                     if c.id in session.get("participant_ids", [])]

        messages = build_court_option_prompt(session, option_index, self.state, ministers)
        result = self.llm_client.chat_completion(messages,
                                                   max_tokens=self.llm_client.config.max_tokens,
                                                   temperature=self.llm_client.config.temperature)

        if not result.success:
            return {"dialogue": "（大臣们领旨，各自记下。）", "effects_applied": [], "decision_recorded": ""}

        parsed = parse_structured_dialogue_output(result.text)

        # 记录决策
        options = session.get("current_options", [])
        chosen = options[option_index] if option_index < len(options) else f"选项{option_index + 1}"
        session["resolved_decisions"].append({
            "decision": chosen,
            "effects": parsed.get("effects", {}),
        })

        # 仅提取 facts 写入全局事实（数值效果将由回合后统一推演）
        effects = parsed.get("effects", {})
        if effects:
            self._record_facts(effects)

        # 更新会话：重置选项和计数，准备下一议题
        session["messages"] = messages + [{"role": "assistant", "content": result.text}]
        session["exchange_count"] = 0
        session["current_options"] = []
        session["current_topic"] = ""

        self._save_court_session(session)

        return {
            "dialogue": parsed["dialogue"],
            "effects_applied": [],
            "decision_recorded": chosen,
        }

    def end_court_dialogue(self) -> dict:
        """
        结束朝堂对话，汇总决议并创建事件记录。
        同时自动生成上下文摘要追加到 round_context。
        """
        session = self._get_court_session()
        total = 0
        ctx_parts = []

        decisions = []
        if session:
            resolved = session.get("resolved_decisions", [])
            for rd in resolved:
                total += 1
                decision = rd.get("decision", "朝堂决议")
                decisions.append(decision)
                ctx_parts.append(f"朝堂上皇帝{decision}")
                try:
                    conn = db.get_conn()
                    conn.execute('''
                        INSERT INTO events (round_number, phase, event_type, proposer_id,
                                           description, player_decision, status, urgency)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        self.state.current_round,
                        GamePhase.MORNING_COURT.value,
                        "court_report",
                        None,
                        decision,
                        decision,
                        EventStatus.DECIDED.value,
                        "普通",
                    ))
                    conn.commit()
                    conn.close()
                except Exception:
                    pass

            if ctx_parts:
                self.append_round_context("；".join(ctx_parts))

            self.state.court_session_json = ""
            db.save_game_state(self.state)

        return {"total_decisions": total, "events_created": total, "decisions": decisions}

    def append_round_context(self, text: str):
        """向本回合上下文追加一段小结，用于串联各环节的 AI 对话"""
        if self.state.round_context:
            self.state.round_context += "\n" + text
        else:
            self.state.round_context = text
        db.save_game_state(self.state)

    def clear_round_context(self):
        """新回合开始时清空上下文"""
        self.state.round_context = ""
        db.save_game_state(self.state)

    def _log_dialogue(self, phase: str, character_id: Optional[int],
                      character_name: str, text: str, speaker_role: str):
        """保存一条对话到永久日志"""
        if not text or not text.strip():
            return
        try:
            db.insert_dialogue_log(
                round_number=self.state.current_round,
                phase=phase,
                character_id=character_id,
                character_name=character_name,
                dialogue_text=text.strip(),
                speaker_role=speaker_role,
            )
        except Exception:
            pass  # 日志写入失败绝不崩溃

    def log_phase_dialogue(self, phase: str, character_id: Optional[int],
                           character_name: str, text: str, speaker_role: str):
        """公开的对话日志接口，供 main.py 调用"""
        self._log_dialogue(phase, character_id, character_name, text, speaker_role)

    def _record_facts(self, effects: dict):
        """从 effects 字典中提取 new_facts，写入 global_facts 表"""
        facts = effects.get("new_facts", [])
        if not facts:
            return
        try:
            conn = db.get_conn()
            for fact in facts:
                conn.execute(
                    "INSERT INTO global_facts (round_number, description) VALUES (?, ?)",
                    (self.state.current_round, fact)
                )
            conn.commit()
            conn.close()
        except Exception:
            pass  # 事实记录失败不崩溃

    def _process_round_consequences(self) -> dict:
        """
        统一事后推演：收集上一回合所有 AI 对话，由 LLM 统一判定后果。
        在 start_round() 中调用（首回合跳过）。
        返回 {"narrative": str, "effects_applied": list[str]}
        """
        prev_round = self.state.current_round - 1
        if prev_round < 1:
            return {"narrative": "", "effects_applied": []}

        # 读取上回合对话日志
        logs = db.get_dialogue_logs_for_round(prev_round)
        if not logs:
            return {"narrative": "", "effects_applied": []}

        # 读取上回合结算摘要
        summaries = db.get_round_history(limit=1)
        settlement = ""
        if summaries and summaries[0]["round_number"] == prev_round:
            settlement = summaries[0]["summary"]

        # 尝试 LLM 推演
        narrative = ""
        effects_applied = []
        if self.llm_client and self.llm_client.is_available():
            from .llm import build_consequences_prompt, parse_consequences_output
            messages = build_consequences_prompt(
                logs, settlement, self.state, self.get_all_characters()
            )
            result = self.llm_client.chat_completion(
                messages,
                max_tokens=self.llm_client.config.max_tokens,
                temperature=self.llm_client.config.temperature,
            )
            if result.success:
                parsed = parse_consequences_output(result.text)
                narrative = parsed.get("narrative", "")
                effects = parsed.get("effects", {})
                if effects:
                    effects = self._validate_effects(effects)
                    effects_applied = self._apply_dialogue_effects(
                        effects, self.get_all_characters()
                    )
            else:
                narrative, effects_applied = self._fallback_consequences(logs)
        else:
            narrative, effects_applied = self._fallback_consequences(logs)

        # 清理 5 回合前的旧日志
        if self.state.current_round > 5:
            db.clear_dialogue_logs_before_round(self.state.current_round - 5)

        return {"narrative": narrative, "effects_applied": effects_applied}

    def _fallback_consequences(self, logs: list[dict]) -> tuple[str, list[str]]:
        """
        规则引擎兜底：当 LLM 不可用时，用简单规则计算后果。
        """
        applied = []
        chars = {c.id: c for c in self.get_all_characters()}
        seen_phases = set()
        affected_chars = {}  # char_id -> (loyalty_delta, affection_delta)

        for log in logs:
            cid = log.get("character_id")
            phase = log.get("phase", "")
            seen_phases.add(phase)
            if cid and cid in chars:
                if cid not in affected_chars:
                    affected_chars[cid] = [0, 0]
                # 用膳 +3 好感
                if phase == "dining":
                    affected_chars[cid][1] += 3
                # 就寝 +5 好感
                elif phase == "sleeping":
                    affected_chars[cid][1] += 5

        # 朝堂参与：每个参与的大臣 +1 忠诚
        if "court" in seen_phases:
            court_participants = set()
            for log in logs:
                if log["phase"] == "court" and log.get("character_id"):
                    court_participants.add(log["character_id"])
            for cid in court_participants:
                if cid in chars:
                    if cid not in affected_chars:
                        affected_chars[cid] = [0, 0]
                    affected_chars[cid][0] += 1

        # 应用累积变化
        for cid, (l_delta, a_delta) in affected_chars.items():
            c = chars[cid]
            if l_delta:
                change_loyalty(c, l_delta, "一日言行之后果推演")
                applied.append(f"忠诚度 {c.name} {'+' if l_delta > 0 else ''}{l_delta}")
            if a_delta:
                change_affection(c, a_delta, "一日言行之后果推演")
                applied.append(f"好感度 {c.name} {'+' if a_delta > 0 else ''}{a_delta}")

        narrative = ""
        phase_labels = {"court": "朝堂议事", "summon": "召见大臣", "dining": "共进晚膳", "sleeping": "就寝"}
        parts = [phase_labels.get(p, p) for p in seen_phases if p in phase_labels]
        if parts:
            narrative = f"是日，{'，'.join(parts)}。"
        return narrative, applied

    def _validate_effects(self, effects: dict) -> dict:
        """
        对 AI 生成的 effects 做合理性验证：
        - loyalty/affection 单次变化不超过 ±30
        - influence 单次变化不超过 ±10
        - treasury 单次变化不超过 ±1000
        """
        for key in ["loyalty_changes", "affection_changes"]:
            for name in list(effects.get(key, {}).keys()):
                delta = effects[key][name]
                if abs(delta) > 30:
                    effects[key][name] = 30 if delta > 0 else -30

        for name in list(effects.get("influence_changes", {}).keys()):
            delta = effects["influence_changes"][name]
            if abs(delta) > 10:
                effects["influence_changes"][name] = 10 if delta > 0 else -10

        for name in list(effects.get("faction_power_changes", {}).keys()):
            delta = effects["faction_power_changes"][name]
            if abs(delta) > 10:
                effects["faction_power_changes"][name] = 10 if delta > 0 else -10

        td = effects.get("treasury_delta", 0)
        if abs(td) > 1000:
            effects["treasury_delta"] = 1000 if td > 0 else -1000

        return effects

    def _find_character_by_name(self, name: str, characters: list) -> Optional[Character]:
        """按姓名查找角色"""
        for c in characters:
            if c.name == name:
                return c
        # 尝试模糊匹配（名字包含关系）
        for c in characters:
            if name in c.name or c.name in name:
                return c
        return None

    def _apply_dialogue_effects(self, effects: dict, characters: list) -> list[str]:
        """将 parsed effects 应用到游戏状态。返回人类可读的效果描述列表。"""
        applied = []

        # loyalty_changes
        for name, delta in effects.get("loyalty_changes", {}).items():
            char = self._find_character_by_name(name, characters)
            if char:
                char.loyalty = max(0, min(100, char.loyalty + delta))
                db.update_character(char)
                applied.append(f"  {name} 忠诚度 {delta:+d}")

        # affection_changes
        for name, delta in effects.get("affection_changes", {}).items():
            char = self._find_character_by_name(name, characters)
            if char:
                char.affection = max(0, min(100, char.affection + delta))
                db.update_character(char)
                applied.append(f"  {name} 好感度 {delta:+d}")

        # influence_changes
        for name, delta in effects.get("influence_changes", {}).items():
            char = self._find_character_by_name(name, characters)
            if char:
                char.influence = max(1, min(100, char.influence + delta))
                db.update_character(char)
                applied.append(f"  {name} 势力值 {delta:+d}")

        # faction_power_changes
        for faction_name, delta in effects.get("faction_power_changes", {}).items():
            factions = self.get_all_factions()
            for f in factions:
                if f.name == faction_name:
                    f.power_value = max(0, min(100, f.power_value + delta))
                    db.update_faction(f)
                    applied.append(f"  {faction_name} 派系力量 {delta:+d}")
                    break

        # treasury_delta
        td = effects.get("treasury_delta", 0)
        if td != 0:
            self.state.treasury_balance += td
            applied.append(f"  国库 {td:+d}两")

        # new_facts
        for fact in effects.get("new_facts", []):
            try:
                gf = GlobalFact(id=0, round_number=self.state.current_round, description=fact)
                db.add_global_fact(gf)
            except Exception:
                pass

        db.save_game_state(self.state)
        return applied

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

    # ── 反制措施 ────────────────────────────────────────────

    def get_countermeasure_targets(self) -> list:
        """返回威胁等级 ≥ 30 的人物列表，按威胁降序排列"""
        chars = self.get_all_characters()
        threats = [c for c in chars
                   if c.threat_level_value >= 30 and c.is_alive]
        threats.sort(key=lambda c: c.threat_level_value, reverse=True)
        return threats

    def execute_countermeasure(self, action: str, target_id: int) -> dict:
        """
        执行反制措施操作。返回 {"success": bool, "message": str, "cost": int}
        """
        target = self.get_character(target_id)
        if target is None:
            return {"success": False, "message": "查无此人。", "cost": 0}

        all_chars = self.get_all_characters()
        changes = []  # 记录变化，供日志使用

        if action == "guard":
            if self.state.treasury_balance < 100:
                return {"success": False, "message": f"国库不足100两，无法拨付禁军赏银。（当前余额：{self.state.treasury_balance:.0f}两）", "cost": 0}
            self.state.treasury_balance -= 100
            self.state.imperial_guard_loyalty = min(100, self.state.imperial_guard_loyalty + 20)
            db.save_game_state(self.state)
            self._log_dialogue("countermeasure", None, "",
                f"皇帝拨银百两犒赏禁军，禁军将士感念皇恩，忠诚度提升至{self.state.imperial_guard_loyalty}。", "史官")
            return {"success": True, "message": f"已拨银百两犒赏禁军。禁军忠诚度 +20（当前 {self.state.imperial_guard_loyalty}）", "cost": 100}

        if action == "surveillance":
            if self.state.treasury_balance < 50:
                return {"success": False, "message": f"国库不足50两，无法安排密探。（当前余额：{self.state.treasury_balance:.0f}两）", "cost": 0}
            self.state.treasury_balance -= 50
            target.threat_level_value = max(0, target.threat_level_value - 15)
            db.add_global_fact(GlobalFact(
                id=0, round_number=self.state.current_round,
                description=f"皇帝派密探暗中监视{target.name}，已掌握部分动向。",
            ))
            db.update_character(target)
            db.save_game_state(self.state)
            self._log_dialogue("countermeasure", target.id, target.name,
                f"皇帝密派东厂番子监视{target.name}，查其行踪往来。{target.name}似乎有所察觉，行事收敛了许多。", "史官")
            return {"success": True, "message": f"已派密探监视{target.name}。威胁值 -15（当前 {target.threat_level_value:.0f}）", "cost": 50}

        if action == "demote":
            target.influence = max(1, target.influence - 30)
            change_affection(target, -20, "明升暗降，实权被削")
            db.update_character(target)
            # 同派系盟友好感 -10
            for c in all_chars:
                if c.id != target.id and c.faction == target.faction and c.is_alive:
                    change_affection(c, -10, f"因{target.name}遭明升暗降而对皇帝心生警惕")
            db.save_game_state(self.state)
            self._log_dialogue("countermeasure", target.id, target.name,
                f"皇帝下旨，将{target.name}明升暗降，调任虚职。{target.name}虽官阶更高，却再无实权，同派之人亦感唇亡齿寒。", "史官")
            return {"success": True, "message": f"已将{target.name}明升暗降。势力 -30，好感 -20。同派系盟友好感 -10。", "cost": 0}

        if action == "arrest":
            if self.state.emperor_influence <= target.influence:
                return {"success": False, "message": f"皇帝势力（{self.state.emperor_influence}）不足以压制{target.name}（势力{target.influence}），强行逮捕恐激起兵变。", "cost": 0}
            target.threat_level_value = 0
            target.influence = max(1, target.influence - 50)
            old_loyalty = target.loyalty
            target.loyalty = 0
            target.is_alive = False
            db.update_character(target)
            self.state.emperor_prestige = max(0, self.state.emperor_prestige - 5)
            # 同派系集体惩罚
            for c in all_chars:
                if c.id != target.id and c.faction == target.faction and c.is_alive:
                    change_loyalty(c, -15, f"因{target.name}被逮捕审讯而对皇帝心生恐惧")
                    change_affection(c, -10, f"因{target.name}被逮捕审讯而对皇帝心生不满")
            db.save_game_state(self.state)
            self._log_dialogue("countermeasure", target.id, target.name,
                f"皇帝降旨，将{target.name}下狱审讯。锦衣卫连夜抄家，搜出罪证若干。{target.name}昔日同党人人自危，朝堂为之震动。皇帝威望稍损。", "史官")
            return {"success": True, "message": f"已将{target.name}逮捕审讯。威胁归零，势力 -50，忠诚归零。皇帝威望 -5。同派系忠诚 -15、好感 -10。", "cost": 0}

        return {"success": False, "message": f"未知操作：{action}", "cost": 0}

    # ── 人事任免（升贬） ────────────────────────────────────

    def get_promotable_officials(self) -> list[Character]:
        """返回可晋升/贬黜的京官列表（按品级排序）"""
        chars = self.get_all_characters()
        officials = [c for c in chars
                     if c.role == CharacterRole.MINISTER and c.is_alive]
        officials.sort(key=lambda c: c.rank)
        return officials

    def promote_character(self, cid: int) -> dict:
        """
        晋升一名京官。
        品级 -1（最低到 1），换更高官职，势力 +10，忠诚 +10。
        返回 {"success": bool, "message": str}
        """
        target = self.get_character(cid)
        if not target or target.role != CharacterRole.MINISTER:
            return {"success": False, "message": "目标不是京官，无法晋升。"}
        if target.rank <= 1:
            return {"success": False, "message": f"{target.name}已是一品大员，位极人臣，无法再升。"}

        from .init_data import CENTRAL_POSTS
        old_rank = target.rank
        new_rank = max(1, old_rank - 1)
        # 找对应该品级的最高职位
        new_title = target.title
        for post in CENTRAL_POSTS:
            if post["rank"] == new_rank:
                new_title = post["title"]
                break
        if new_title == target.title:
            new_title = f"升{new_title}"

        target.rank = new_rank
        target.title = new_title
        target.influence = min(100, target.influence + 10)
        target.loyalty = min(100, target.loyalty + 10)
        db.update_character(target)
        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description=f"皇帝下旨，擢升{target.name}为{new_title}。",
        ))
        self._log_dialogue("promotion", target.id, target.name,
            f"皇帝颁旨：{target.name}擢升为{new_title}，朝野皆以为得人。", "史官")
        return {"success": True,
                "message": f"已擢升{target.name}为{new_title}（{old_rank}品→{new_rank}品）。势力 +10，忠诚 +10。"}

    def demote_character(self, cid: int) -> dict:
        """
        贬黜一名京官。
        品级 +1（最高到 9），换更低官职，势力 -20，忠诚 -20，好感 -15。
        若贬黜的是尚书(rank=2)，从下级选一人补缺。
        返回 {"success": bool, "message": str}
        """
        target = self.get_character(cid)
        if not target or target.role != CharacterRole.MINISTER:
            return {"success": False, "message": "目标不是京官，无法贬黜。"}
        if target.rank >= 9:
            return {"success": False, "message": f"{target.name}已是九品末官，再贬就要革职为民了。"}

        from .init_data import CENTRAL_POSTS
        old_rank = target.rank
        old_title = target.title
        new_rank = min(9, old_rank + 1)
        new_title = f"降为{new_rank}品"
        for post in CENTRAL_POSTS:
            if post["rank"] == new_rank:
                new_title = post["title"]
                break

        target.rank = new_rank
        target.title = new_title
        target.influence = max(1, target.influence - 20)
        target.loyalty = max(0, target.loyalty - 20)
        target.affection = max(0, target.affection - 15)
        db.update_character(target)

        supplement_msg = ""
        # 若是六部尚书（rank=2 的核心职位）被贬，自动补缺
        if old_rank == 2 and old_title in [p["title"] for p in CENTRAL_POSTS if p["rank"] == 2]:
            candidates = [c for c in self.get_all_characters()
                          if c.role == CharacterRole.MINISTER and c.is_alive
                          and c.id != target.id and c.rank in (2, 3, 4)]
            if candidates:
                candidates.sort(key=lambda c: (c.rank, -(c.ability)))
                successor = candidates[0]
                successor.rank = 2
                successor.title = old_title
                successor.influence = min(100, successor.influence + 15)
                successor.loyalty = min(100, successor.loyalty + 10)
                db.update_character(successor)
                supplement_msg = f"\n  {successor.name} 接任 {old_title}。"
                db.add_global_fact(GlobalFact(
                    id=0, round_number=self.state.current_round,
                    description=f"{successor.name}接替{target.name}出任{old_title}。",
                ))
                self._log_dialogue("promotion", successor.id, successor.name,
                    f"因{target.name}被贬，{successor.name}补缺升任{old_title}。", "史官")

        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description=f"皇帝下旨，将{target.name}由{old_title}贬为{new_title}。",
        ))
        self._log_dialogue("promotion", target.id, target.name,
            f"皇帝降旨：{target.name}由{old_title}贬为{new_title}，朝野议论纷纷。{supplement_msg}", "史官")
        return {"success": True,
                "message": f"已将{target.name}由{old_title}贬为{new_title}（{old_rank}品→{new_rank}品）。势力 -20，忠诚 -20，好感 -15。{supplement_msg}"}

    # ── 后宫管理 ────────────────────────────────────

    def get_harem_members(self) -> list[Character]:
        """返回所有后宫成员（皇后+妃嫔+太后）"""
        chars = self.get_all_characters()
        harem_roles = (CharacterRole.EMPRESS, CharacterRole.CONSORT, CharacterRole.EMPRESS_DOWAGER)
        return [c for c in chars if c.role in harem_roles and c.is_alive]

    def depose_empress(self, cid: int) -> dict:
        """废后：降为妃嫔，势力-30，好感-50，家族忠诚-20，皇帝威望-10"""
        target = self.get_character(cid)
        if not target or target.role != CharacterRole.EMPRESS:
            return {"success": False, "message": "目标不是皇后，无法废后。"}

        from .init_data import CONSORT_TITLES
        old_title = target.title
        target.role = CharacterRole.CONSORT
        target.title = random.choice(CONSORT_TITLES[1:])  # 降到妃以下
        target.influence = max(1, target.influence - 30)
        target.affection = max(0, target.affection - 50)
        target.loyalty = max(0, target.loyalty - 20)
        db.update_character(target)

        # 家族惩罚
        all_chars = self.get_all_characters()
        for fc in target.family_connections:
            relative_id = fc.get("character_id", 0)
            relative = self.get_character(relative_id) if relative_id else None
            if relative and relative.is_alive:
                relative.loyalty = max(0, relative.loyalty - 20)
                relative.affection = max(0, relative.affection - 20)
                db.update_character(relative)
                self._log_dialogue("harem", relative.id, relative.name,
                    f"因{target.name}被废，{relative.name}在朝中地位受到动摇。", "史官")

        self.state.emperor_prestige = max(0, self.state.emperor_prestige - 10)
        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description=f"皇帝下诏废后，{target.name}由{old_title}降为{target.title}。朝野震动。",
        ))
        db.save_game_state(self.state)
        self._log_dialogue("harem", target.id, target.name,
            f"皇帝降诏废后，{target.name}由{old_title}降为{target.title}，六宫哗然。皇帝威望受损。", "史官")
        return {"success": True, "message": f"已废后。{target.name}降为{target.title}。势力-30，好感-50。皇帝威望-10。家族忠诚/好感-20。"}

    def install_empress(self, cid: int) -> dict:
        """立后：从妃嫔中选一人立为皇后"""
        target = self.get_character(cid)
        if not target or target.role != CharacterRole.CONSORT:
            return {"success": False, "message": "目标不是妃嫔，无法立后。"}

        # 如果已有皇后，先废
        empresses = [c for c in self.get_all_characters()
                     if c.role == CharacterRole.EMPRESS and c.is_alive]
        for e in empresses:
            e.role = CharacterRole.CONSORT
            e.title = random.choice(["贵妃", "妃"])
            db.update_character(e)

        target.role = CharacterRole.EMPRESS
        target.title = "皇后"
        target.influence = min(100, target.influence + 20)
        target.affection = min(100, target.affection + 20)
        target.loyalty = min(100, target.loyalty + 10)
        db.update_character(target)

        # 家族受益
        for fc in target.family_connections:
            relative_id = fc.get("character_id", 0)
            relative = self.get_character(relative_id) if relative_id else None
            if relative and relative.is_alive:
                relative.loyalty = min(100, relative.loyalty + 15)
                relative.influence = min(100, relative.influence + 10)
                db.update_character(relative)

        self.state.emperor_prestige = min(100, self.state.emperor_prestige + 5)
        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description=f"皇帝册立{target.name}为新皇后。",
        ))
        db.save_game_state(self.state)
        self._log_dialogue("harem", target.id, target.name,
            f"皇帝颁诏册立{target.name}为皇后，母仪天下。朝野称贺。", "史官")
        msg = f"已册立{target.name}为皇后。势力+20，好感+20。皇帝威望+5。"
        if empresses:
            msg += f"（前皇后{','.join(e.name for e in empresses)}已降为妃嫔）"
        return {"success": True, "message": msg}

    def take_consort(self, cid: int) -> dict:
        """纳妃：将一名已有角色纳入后宫（或新生成一个）"""
        target = self.get_character(cid)
        if not target:
            return {"success": False, "message": "查无此人。"}
        if target.role in (CharacterRole.EMPRESS, CharacterRole.CONSORT):
            return {"success": False, "message": f"{target.name}已是后宫之人。"}
        if target.role not in (CharacterRole.REGIONAL_CIVIL, CharacterRole.REGIONAL_MILITARY,
                                CharacterRole.MINISTER, CharacterRole.EUNUCH):
            return {"success": False, "message": "此人身份不适合纳入后宫。"}

        from .init_data import CONSORT_TITLES
        target.role = CharacterRole.CONSORT
        target.title = random.choice(CONSORT_TITLES[2:])  # 从嫔开始
        target.rank = 0
        target.is_central_official = False
        target.months_in_palace = 0
        target.affection = max(0, min(100, target.affection + 30))
        db.update_character(target)
        db.add_global_fact(GlobalFact(
            id=0, round_number=self.state.current_round,
            description=f"皇帝纳{target.name}入后宫，封为{target.title}。",
        ))
        self._log_dialogue("harem", target.id, target.name,
            f"皇帝降旨纳{target.name}入宫，封为{target.title}。宫中又多了一位新主。", "史官")
        return {"success": True, "message": f"已将{target.name}纳入后宫，封为{target.title}。好感+30。"}

    # ── AI 召见多轮对话 ────────────────────────────────────

    def start_summon_dialogue(self, character_id: int) -> Optional[dict]:
        """
        开始御书房多轮召见对话。
        LLM 不可用时返回 None。
        """
        if self.llm_client is None or not self.llm_client.is_available():
            return None

        c = self.get_character(character_id)
        if c is None:
            return None

        from .llm import build_summon_start_prompt

        messages = build_summon_start_prompt(c, self.state)
        result = self.llm_client.chat_completion(messages,
                                                   max_tokens=self.llm_client.config.max_tokens,
                                                   temperature=self.llm_client.config.temperature)

        if not result.success:
            return None

        # 创建会话
        session = {
            "scene": "study_summon",
            "messages": messages + [{"role": "assistant", "content": result.text}],
            "exchange_count": 0,
            "participant_ids": [character_id],
            "current_topic": "",
            "current_options": [],
            "resolved_decisions": [],
        }
        self._save_study_session(session)

        # 过滤可能的 <think> 标签
        import re
        dialogue = re.sub(r"<think>.*?</think>", "", result.text, flags=re.DOTALL).strip()

        self._log_dialogue("summon", c.id, c.name, dialogue, c.name)

        return {"dialogue": dialogue, "character": c}

    def continue_summon_dialogue(self, player_input: str) -> dict:
        """御书房召见的继续对话"""
        session = self._get_study_session()
        if session is None:
            return {"dialogue": "（召见已结束）", "effects_applied": []}

        from .llm import build_summon_continue_prompt

        messages = build_summon_continue_prompt(session, None, self.state, player_input)
        result = self.llm_client.chat_completion(messages,
                                                   max_tokens=self.llm_client.config.max_tokens,
                                                   temperature=self.llm_client.config.temperature)

        if not result.success:
            return {"dialogue": "（此人微微躬身，似乎有所思，但未多言。）", "effects_applied": []}

        import re
        dialogue = re.sub(r"<think>.*?</think>", "", result.text, flags=re.DOTALL).strip()

        # 记录对话日志
        participant_ids = session.get("participant_ids", [])
        if participant_ids:
            c = self.get_character(participant_ids[0])
            if c:
                self._log_dialogue("summon", c.id, c.name, player_input, "皇帝")
                self._log_dialogue("summon", c.id, c.name, dialogue, c.name)

        session["messages"] = messages + [{"role": "assistant", "content": result.text}]
        session["exchange_count"] = session.get("exchange_count", 0) + 1
        self._save_study_session(session)

        return {"dialogue": dialogue, "effects_applied": []}

    def end_summon_dialogue(self) -> dict:
        """结束召见对话"""
        session = self._get_study_session()
        farewell = ""

        if session and self.llm_client and self.llm_client.is_available():
            # 让 AI 生成告退语
            messages = list(session.get("messages", []))
            messages.append({
                "role": "user",
                "content": "皇帝示意你可以告退了。请以你的身份说一句告退的话，1句话即可。"
            })
            result = self.llm_client.chat_completion(messages,
                                                       max_tokens=256,
                                                       temperature=self.llm_client.config.temperature)
            if result.success:
                import re
                farewell = re.sub(r"<think>.*?</think>", "", result.text, flags=re.DOTALL).strip()

                # 记录告退语
                participant_ids = session.get("participant_ids", [])
                if participant_ids:
                    c = self.get_character(participant_ids[0])
                    if c and farewell:
                        self._log_dialogue("summon", c.id, c.name, farewell, c.name)

            # 记录召见事实
            try:
                conn = db.get_conn()
                conn.execute('''
                    INSERT INTO events (round_number, phase, event_type, proposer_id,
                                       description, player_decision, status, urgency)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    self.state.current_round,
                    GamePhase.IMPERIAL_STUDY.value,
                    "private_request",
                    session.get("participant_ids", [0])[0] if session.get("participant_ids") else None,
                    "皇帝召见",
                    "",
                    EventStatus.DECIDED.value,
                    "普通",
                ))
                conn.commit()
                conn.close()
            except Exception:
                pass

        self.state.study_session_json = ""
        db.save_game_state(self.state)

        return {"dialogue": farewell}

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

        # 1. 区域结算（税收+治安）
        regions = db.get_all_regions()
        if regions:
            regional_events = process_regional_settlement(regions, characters)
            for r in regions:
                db.update_region(r)
            for evt in regional_events:
                db.add_global_fact(GlobalFact(
                    id=0, round_number=self.state.current_round,
                    description=evt,
                ))

        # 2. 国库结算
        t = process_treasury_settlement(self.state, characters, regions)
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

        # 4.7. 平稳期计数（用于渐降策略）
        has_incident = bool(random_events) or any(
            "高度" in t.get("level", "") for t in results.get("threat_updates", [])
        )
        if has_incident:
            self.state.rounds_without_incident = 0
        else:
            self.state.rounds_without_incident += 1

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
        results["summary"] = self._generate_compact_summary(results)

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

    def _generate_compact_summary(self, results: dict) -> str:
        """简化版回合总结：仅显示关键变化"""
        lines = [f"—— 第{self.state.current_round}回合纪要 ——", ""]

        # 国库（仅异常时显示）
        t = results["treasury"]
        if t["balance"] < 0:
            lines.append(f"⚠ 国库告急！存银仅{t['balance']:.0f}两，已入不敷出。")
        elif t["status"] != "充盈":
            lines.append(f"国库存银{t['balance']:.0f}两（{t['status']}）。")
        else:
            lines.append(f"国库存银{t['balance']:.0f}两，国库充盈。")

        # 高威胁（仅 ≥50）
        high_threats = [t for t in results.get("threat_updates", [])
                        if any(w in t.get("level", "") for w in ("高度", "中度"))]
        if high_threats:
            lines.append("")
            lines.append("⚠ 朝堂暗流：")
            for t_upd in high_threats:
                lines.append(f"  · {t_upd['name']}——{t_upd['warning']}")

        # 后宫动态
        if results.get("linkage_updates"):
            lines.append("")
            for l in results["linkage_updates"]:
                lines.append(f"· {l}")

        # 生育
        if results.get("births"):
            lines.append("")
            lines.append("✦ 后宫喜讯：")
            for b in results["births"]:
                lines.append(f"  {b}")

        # 皇子成年
        if results.get("adult_princes"):
            lines.append("")
            for a in results["adult_princes"]:
                lines.append(f"✦ {a}")

        # 随机事件
        if results.get("random_events"):
            lines.append("")
            for re in results["random_events"]:
                lines.append(f"⚡ {re.description}")

        # 衰老
        if results.get("aging"):
            for a in results["aging"]:
                lines.append(f"⚠ {a}")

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

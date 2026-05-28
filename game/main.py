"""
皇帝模拟器 —— 命令行入口
"""

import os
import sys

# 确保 game 包可导入
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from game.engine import GameEngine
from game.models import EventStatus, PaceMode, CharacterRole, GlobalFact
from game import database as db
from game.ambition import check_ambition_progress, update_counters_after_settlement
from game.children import get_prince_display_info, get_education_options
from game.succession import can_abdicate, format_succession_summary
from game.achievements import get_achievement_summary
from game import save_manager
from game import history as history_module
from game.llm import (
    llm_generate_or_fallback,
    build_solo_reflection_prompt,
    build_dining_dialogue_prompt,
    build_sleeping_dialogue_prompt,
    build_summon_dialogue_prompt,
)


# ── 终端美化 ─────────────────────────────────────────────

BOLD = "\033[1m"
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
RESET = "\033[0m"


def print_header(title: str):
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD}{title}{RESET}")
    print(f"{BOLD}{'='*60}{RESET}\n")


def print_subheader(title: str):
    print(f"\n{CYAN}── {title} ──{RESET}\n")


def print_warning(msg: str):
    print(f"{YELLOW}{msg}{RESET}")


def print_error(msg: str):
    print(f"{RED}{msg}{RESET}")


def print_success(msg: str):
    print(f"{GREEN}{msg}{RESET}")


def input_prompt(prompt: str) -> str:
    return input(f"{BOLD}> {prompt}{RESET}").strip()


# ── 开局面流程 ───────────────────────────────────────────

def setup_new_game(engine: GameEngine):
    """新建游戏的开局面流程"""
    print_header("皇帝模拟器")

    print("先帝在位二十有三载，励精图治，然天不假年。")
    print("去岁冬月，先帝偶感风寒，竟一病不起，龙驭上宾。")
    print("举国哀恸之际，你作为先帝钦定的皇位继承人，于灵前即位。")
    print("江山社稷之重，自今日起，便落在你的肩上。")

    input("\n按回车键继续...")

    # 玩家自定义
    print_subheader("—— 登基大典 ——")
    dynasty = input_prompt("定国号为（如：永安、天佑）：")
    name = input_prompt("朕之名讳（如：李承渊）：")
    era = input_prompt("定年号为（如：永昌、泰和）：")

    print(f"\n是日，太和殿前，百官朝贺。")
    print(f"国号「{dynasty}」，皇帝「{name}」，年号「{era}」，正式昭告天下。")
    print(f"'吾皇万岁万岁万万岁'的山呼声，响彻殿宇。")

    input("\n按回车键继续...")

    # 选择帝王志向
    ambitions = {
        "1": ("中兴之主", "国库从危急恢复至充盈，持续10回合；所有派系力量均衡"),
        "2": ("开创盛世", "国库充盈持续20回合；所有大臣忠诚度≥60；无民变无外患"),
        "3": ("铁腕霸主", "清除所有反对派系；皇帝势力值≥80；存活50回合"),
        "4": ("仁德之君", "连续20回合不处死任何人物；赈灾支出维持高水平"),
        "5": ("风流帝王", "后妃≥10人；拥有5位以上皇嗣；所有后妃好感度≥50"),
        "6": ("培养明君", "拥有一位能力≥7忠诚≥80的成年皇子，成功禅让"),
        "7": ("千古一帝", "完成开创盛世+中兴之主+版图扩张（最难）"),
    }

    print_subheader("—— 选择帝王志向 ——")
    print("太庙之中，先帝的牌位静静伫立。你跪在蒲团之上，心中默念：")
    print("朕，要做怎样的皇帝？\n")

    for key, (title, desc) in ambitions.items():
        print(f"  [{key}] {title} —— {desc}")

    while True:
        choice = input_prompt("请选择（1-7）：").strip()
        if choice in ambitions:
            ambition_name = ambitions[choice][0]
            break
        print_error("无效选择，请输入 1-7")

    # 选择难度
    print_subheader("—— 选择难度 ——")
    print("  [1] 简单 —— 初始忠诚+10，国库60万两，威胁-10（推荐新手）")
    print("  [2] 普通 —— 标准开局，国库10万两（推荐）")
    print("  [3] 困难 —— 初始忠诚-10，国库2万两，威胁+10（挑战）")

    while True:
        diff_choice = input_prompt("请选择（1-3，回车=2）：").strip()
        if diff_choice == "" or diff_choice == "2":
            difficulty = "普通"
            break
        if diff_choice == "1":
            difficulty = "简单"
            break
        if diff_choice == "3":
            difficulty = "困难"
            break
        print_error("无效选择，请输入 1、2 或 3")

    # 初始化游戏
    engine.new_game(dynasty, name, era, ambition_name, difficulty)
    print_success(f"\n✦ 新游戏已创建！帝王志向：{ambition_name} | 难度：{difficulty}")

    # 人物卡展示
    show_character_cards(engine)

    input("\n按回车键开始你的帝王生涯...")


def show_character_cards(engine: GameEngine):
    """展示初始人物卡（动态生成版本）"""
    characters = engine.get_all_characters()

    print_header("—— 天下人物 ——")

    # 京官（按品级排序）
    ministers = sorted(
        [c for c in characters if c.role == CharacterRole.MINISTER and c.is_alive],
        key=lambda c: c.rank
    )
    if ministers:
        print_subheader(f"【京官（{len(ministers)}人）】")
        for c in ministers[:12]:  # 展示核心12人
            print(f"  {c.display_name}（{c.age}岁） [{c.faction}] 品{c.rank}")
            print(f"    忠{c.loyalty} 好{c.affection} 能{c.ability} 势{c.influence} "
                  f"| {'、'.join(c.personality[:2])}")
            if c.family_connections:
                fam = "、".join(f"{x['relation']}:{x['name']}" for x in c.family_connections[:2])
                print(f"    亲族：{fam}")
        if len(ministers) > 12:
            print(f"  ... 还有 {len(ministers) - 12} 位京官")

    # 后宫
    harem = [c for c in characters if c.role in (CharacterRole.EMPRESS, CharacterRole.CONSORT,
              CharacterRole.EMPRESS_DOWAGER) and c.is_alive]
    if harem:
        print_subheader(f"【后宫（{len(harem)}人）】")
        for c in harem[:10]:
            role_tag = "皇后" if c.role == CharacterRole.EMPRESS else \
                       "太后" if c.role == CharacterRole.EMPRESS_DOWAGER else c.title
            print(f"  {c.name} | {role_tag} | {c.age}岁 | [{c.faction}] "
                  f"忠{c.loyalty} 好{c.affection}")

    # 太监
    eunuchs = [c for c in characters if c.role == CharacterRole.EUNUCH and c.is_alive]
    if eunuchs:
        print_subheader(f"【内廷】")
        for c in eunuchs:
            print(f"  {c.display_name} | {c.age}岁 | 忠{c.loyalty} 能{c.ability}")

    # 地方官摘要
    regional = [c for c in characters if c.role in (CharacterRole.REGIONAL_CIVIL,
                CharacterRole.REGIONAL_MILITARY) and c.is_alive]
    if regional:
        print_subheader(f"【地方官员（{len(regional)}人）】")
        regions = engine.get_regions()
        for r in regions[:6]:
            gov = next((c for c in regional if c.id == r.governor_id), None)
            mil = next((c for c in regional if c.id == r.military_id), None)
            g_str = gov.name if gov else "空缺"
            m_str = mil.name if mil else "空缺"
            print(f"  {r.name}: 文{g_str} / 武{m_str} | 人口{r.population} 治安{r.security_level}")
    print()


# ── 节奏控制 ─────────────────────────────────────────────

def choose_round_pace(has_urgent: bool, has_milestone: bool) -> str:
    """让玩家选择本回合的处理节奏。
    返回 PaceMode 的 value（'深度参与' / '简略处理' / '快速跳过'）。
    """
    print_subheader("—— 本回合节奏 ——")
    print("  [1] 深度参与 —— 逐环节完整交互（默认）")
    print("  [2] 简略处理 —— 跳过描述文本，仅做选择")

    skip_label = "快速跳过"
    skip_disabled = has_urgent or has_milestone
    if skip_disabled:
        print(f"  [3] 快速跳过 —— （不可用：有紧急事务或重大事件）")
    else:
        print(f"  [3] 快速跳过 —— 本回合自动以保守策略处理")

    while True:
        choice = input_prompt("请选择（1-3，回车=1）：").strip()
        if choice == "":
            return PaceMode.FULL.value
        if choice == "1":
            return PaceMode.FULL.value
        if choice == "2":
            return PaceMode.SIMPLIFIED.value
        if choice == "3":
            if skip_disabled:
                print_error("有紧急事务或重大事件，不可快速跳过。")
                continue
            return PaceMode.SKIP.value
        print_error("请输入 1、2 或 3")


# ── 新手引导 ─────────────────────────────────────────────

def show_tutorial(engine: GameEngine):
    """首次游玩的新手引导"""
    print_header("—— 新手引导 ——")
    print("太傅在你耳边低语，将朝堂之事简要道来……\n")

    guides = [
        ("上朝议政", "大臣们会在早朝上奏报国事。你可【准奏】、【驳回】或【暂缓】他们的请求。\n"
                    "暂缓的事项会转入御书房，你可从容处理。遇到重大事件（里程碑），需当场作出决策。"),
        ("御书房理政", "退朝后移步御书房，此处可批阅奏折、处理待决事项、召见大臣。\n"
                    "每次操作消耗 1 点精力。精力有限，当择要务而为之。\n"
                    "御书房中还设有「子嗣事务」与「身后之事」两项，可管理皇嗣教育与禅让事宜。"),
        ("用膳与就寝", "用膳时可选择与后妃或大臣共进，增进感情。就寝时翻牌子可绵延子嗣。\n"
                    "独寝则恢复 1 点精力。后宫和睦有助于前朝稳定。"),
        ("国库与威胁", "时刻关注国库盈亏——连续亏空将导致朝局动荡。\n"
                    "留神朝臣的威胁等级。高能力+低忠诚=最大危险，需及时处置。"),
        ("帝王志向", "你在登基时选定了帝王志向，这是你一生的目标。\n"
                    "每回合结算后会显示志向进度，完成志向即可功成身退。"),
    ]

    for title, text in guides:
        print(f"  {BOLD}▎{title}{RESET}")
        for line in text.split("\n"):
            print(f"    {line}")
        print()

    print("太傅退下。朝堂之上，百官已列队等候。\n")
    input("按回车键开始早朝...")


# ── 游戏主循环 ───────────────────────────────────────────

def main_loop(engine: GameEngine):
    """游戏主循环：逐回合推进四个环节"""
    state = engine.get_state()

    while not state.game_over:
        round_num = state.current_round

        # ═══ 新手引导（仅第1回合） ═══
        if round_num == 1 and not state.tutorial_completed:
            show_tutorial(engine)
            state.tutorial_completed = True
            db.save_game_state(state)

        # ═══ 回合开始 ═══
        round_info = engine.start_round()

        print_header(f"第 {round_info['round_number']} 回合")

        # 志向提示
        state = engine.get_state()
        if state.ambition:
            from game.ambition import check_ambition_progress
            chars = engine.get_all_characters()
            factions = engine.get_all_factions()
            ap = check_ambition_progress(state, chars, factions)
            first_line = ap.summary.split("\n")[0] if ap.summary else ""
            if first_line:
                print(f"  {YELLOW}🎯 {first_line}{RESET}\n")

        # 晨间密报
        print_subheader("晨间密报")
        print("（执事太监王忠低声禀报……）\n")
        for item in round_info["intel_briefing"]:
            print(f"  {item}")
        # 将密报内容加入上下文，供后续环节 AI 引用
        if round_info["intel_briefing"]:
            engine.append_round_context("晨间密报：" + "；".join(
                i for i in round_info["intel_briefing"] if i and not i.startswith("（")
            ))

        if round_info["births"]:
            print()
            for birth in round_info["births"]:
                print_success(f"  ✦ {birth}")

        # 昨日回顾（统一推演后果）
        if round_info.get("consequence_narrative"):
            print()
            print_subheader("昨日回顾")
            print(f"{CYAN}{round_info['consequence_narrative']}{RESET}")
            effects = round_info.get("consequence_effects", [])
            if effects:
                print()
                for e in effects:
                    if "✦" in e or "怀孕" in e:
                        print_success(f"  ✦ {e}")
                    elif "⚠" in e or "威胁" in e:
                        print_warning(f"  ⚠ {e}")
                    else:
                        print(f"  · {e}")

        if round_info["milestone"]:
            print()
            print_warning("╔" + "═" * 58 + "╗")
            for line in round_info["milestone"].split("\n"):
                print_warning(f"║ {line}" + " " * (57 - len(line)) + "║")
            print_warning("╚" + "═" * 58 + "╝")

        # 中期事件：科举/选秀
        mid_event = round_info.get("mid_game_event")
        if mid_event:
            print()
            print_header(f"—— {mid_event['title']} ——")
            print(f"\n{mid_event['description']}\n")
            candidates = mid_event["candidates"]
            for i, c in enumerate(candidates):
                role_tag = "秀女" if mid_event["type"] == "selection" else "进士"
                print(f"  [{i+1}] {c.name} | {c.age}岁 | {role_tag} "
                      f"| 能{c.ability} | {c.background}")

            if mid_event["type"] == "exam":
                print(f"\n  输入编号录用（空格分隔多个编号），或输入 0 全部不录用：")
            else:
                print(f"\n  输入编号纳入后宫（空格分隔多个编号），或输入 0 全部不选：")

            choice = input_prompt("请选择：").strip()
            if choice and choice != "0":
                selected = []
                for part in choice.split():
                    try:
                        idx = int(part) - 1
                        if 0 <= idx < len(candidates):
                            selected.append(candidates[idx])
                    except ValueError:
                        pass

                for c in selected:
                    cid = db.insert_character(c)
                    c.id = cid
                    if mid_event["type"] == "exam":
                        print_success(f"✓ 录用{c.name}，授{c.title}（品{c.rank}）")
                        db.add_global_fact(GlobalFact(
                            id=0, round_number=engine.get_state().current_round,
                            description=f"皇帝录用新科进士{c.name}，授{c.title}。",
                        ))
                    else:
                        c.role = CharacterRole.CONSORT
                        c.title = c.title or "常在"
                        c.rank = 0
                        c.is_central_official = False
                        db.update_character(c)
                        print_success(f"✓ {c.name}纳入后宫，封为{c.title}")

        has_urgent = round_info.get("has_urgent", False)
        if has_urgent:
            print_warning("\n  ⚠ 本回合有紧急事务，请注意处理。")

        # 节奏选择
        pace = choose_round_pace(has_urgent, round_info.get("milestone") is not None)

        if pace == PaceMode.SKIP.value:
            # ── 快速跳过：全自动保守处理 ──
            print_warning("\n  ⏭ 快速跳过模式：本回合各环节自动以保守策略处理。")
            engine.update_achievement_counter("rounds_not_skipped", -engine.get_achievement_context().get("rounds_not_skipped", 0))  # 重置连续计数

            # 上朝：不裁决，里程碑自动保守选择
            milestone_info = engine.get_active_milestone_info()
            if milestone_info and not milestone_info["decided"]:
                # 自动选择花费最小的选项
                best_idx = 0
                best_cost = float("inf")
                for j, opt in enumerate(milestone_info["options"]):
                    if opt.get("cost", 0) < best_cost:
                        best_cost = opt.get("cost", 0)
                        best_idx = j
                engine.resolve_milestone_decision(best_idx)

            reports = engine.generate_court_reports()
            for r in reports:
                engine.resolve_court_decision(r["event"].id, "defer", "留中（快速跳过）")

            # 御书房：不消耗精力
            # 用膳：独自
            # 就寝：独寝
            engine.process_dining_skip()
            engine.process_sleeping(None)

            print("  本回合已跳过。")
        else:
            # 非跳过回合：递增勤政计数
            engine.update_achievement_counter("rounds_not_skipped")
            simplified = (pace == PaceMode.SIMPLIFIED.value)

            if not simplified:
                input("\n按回车键进入上朝...")

            # ═══ 环节一：上朝 ═══
            run_morning_court(engine, simplified)

            if _check_game_over_after_phase(engine):
                return

            # ═══ 环节二：御书房 ═══
            run_imperial_study(engine, simplified)

            if _check_game_over_after_phase(engine):
                return

            # ═══ 环节三：用膳 ═══
            run_dining(engine, simplified)

            if _check_game_over_after_phase(engine):
                return

            # ═══ 环节四：就寝 ═══
            run_sleeping(engine, simplified)

            if _check_game_over_after_phase(engine):
                return

        # ═══ 回合结算 ═══
        results = engine.process_settlement()

        print_header(f"第 {round_num} 回合结算")
        print(results["summary"])

        # ── 更新志向计数器（每回合自动推进） ──
        state = engine.get_state()
        update_counters_after_settlement(state)

        # ── 帝王志向进度 ──
        ambition_progress = None
        if state.ambition:
            characters = engine.get_all_characters()
            factions = engine.get_all_factions()
            ambition_progress = check_ambition_progress(state, characters, factions)
            print()
            print_subheader("—— 帝王志向 ——")
            print(ambition_progress.summary)

            if ambition_progress.all_met:
                print_success("\n✦ 恭喜！帝王志向「{}」已经完成！".format(state.ambition))
                print_success("你可以选择继续游玩，或在下一个回合选择禅让退位。")
                engine.mark_ambition_completed(state.ambition)

        # ── 新解锁成就 ──
        new_achs = results.get("new_achievements", [])
        if new_achs:
            print()
            print_success("═" * 40)
            print_success("🏆 新成就解锁！")
            for ach in new_achs:
                print_success(f"  {ach['icon']} {ach['name']} —— {ach['description']}")
            print_success("═" * 40)

        if results["game_over"]:
            print()
            print_error(f"═══ 游戏结束 ═══")
            print_error(f"原因：{state.game_over_reason}")
            print_error(f"你共在位 {state.current_round} 个回合。")
            # LLM 生成的游戏结束叙事
            if state.game_over_narrative:
                print()
                print(f"{CYAN}{state.game_over_narrative}{RESET}")
            # 检查志向是否完成
            if ambition_progress and ambition_progress.all_met:
                print_success(f"\n帝王志向「{state.ambition}」——已完成！")
            elif ambition_progress:
                print_error(f"\n帝王志向「{state.ambition}」——未能完成。")
            return

        input("\n按回车键进入下一回合...")
        state = engine.get_state()

    # 正常退出
    if state.game_over:
        print()
        print_error(f"═══ 游戏结束 ═══")
        print_error(f"原因：{state.game_over_reason}")
        if state.game_over_narrative:
            print(f"\n{CYAN}{state.game_over_narrative}{RESET}")


def _check_game_over_after_phase(engine: GameEngine) -> bool:
    """在每个环节结束后检查是否触发了立即结束条件（如暗杀）"""
    state = engine.get_state()
    if state.game_over:
        print()
        print_error(f"═══ 游戏结束 ═══")
        print_error(f"原因：{state.game_over_reason}")
        print_error(f"你共在位 {state.current_round} 个回合。")
        if state.game_over_narrative:
            print(f"\n{CYAN}{state.game_over_narrative}{RESET}")
        return True
    return False


# ── 上朝 ─────────────────────────────────────────────────

def run_morning_court(engine: GameEngine, simplified: bool = False):
    """上朝环节 —— AI 驱动的多轮朝堂对话"""
    print_header("上 朝")

    if simplified:
        _run_morning_court_simplified(engine)
        return

    # 尝试 AI 驱动
    opening = engine.start_court_dialogue()

    if opening is None:
        # LLM 不可用，回退到旧模板流程
        _run_morning_court_fallback(engine)
        return

    # 显示开幕叙事
    print(f"\n{CYAN}{opening['dialogue']}{RESET}\n")

    # 对话主循环
    while True:
        session = engine._get_court_session()
        if session is None:
            break

        options = session.get("current_options", [])
        if options:
            print(f"\n{YELLOW}── 可选决策 ──{RESET}")
            for i, opt in enumerate(options):
                print(f"  [{i+1}] {opt}")
            print(f"  [0] 自由发言")
            print(f"  输入 /退朝 结束早朝")
        else:
            print(f"\n  输入 /退朝 结束早朝，或直接输入你想说的话：")

        player_input = input_prompt("陛下请旨：").strip()

        if player_input == "/退朝":
            result = engine.end_court_dialogue()
            print(f"\n── 退朝 ──")
            decisions = result.get("decisions", [])
            if decisions:
                print(f"\n  {CYAN}【朝堂纪要】{RESET}")
                for d in decisions:
                    print(f"  ▸ {d}")
                print(f"\n  {YELLOW}详细影响将在明日晨间密报中揭晓。{RESET}")
            else:
                print(f"  本朝共处理 {result.get('total_decisions', 0)} 项决议。")
            break

        if not player_input:
            continue

        # /查 命令：查看人物信息
        if player_input.startswith("/查 "):
            name = player_input[3:].strip()
            found = engine.get_character_by_name(name)
            if found:
                threat_bar = "█" * min(int(found.threat_level_value / 10), 10)
                print(f"\n  {YELLOW}【{found.display_name}】{RESET}")
                print(f"  派系：{found.faction}  |  忠诚：{found.loyalty}  |  好感：{found.affection}")
                print(f"  能力：{found.ability}  |  势力：{found.influence}  |  威胁：{found.threat_level_value:.0f} {threat_bar}")
                if found.personality:
                    print(f"  性格：{'、'.join(found.personality)}")
            else:
                print(f"\n  查无此人：「{name}」")
            continue

        # 记录皇帝发言
        engine.log_phase_dialogue("court", None, "", player_input, "皇帝")

        # 尝试数字选项
        if options and player_input.isdigit():
            idx = int(player_input) - 1
            if 0 <= idx < len(options):
                result = engine.select_court_option(idx)
            elif player_input == "0":
                continue  # 重新提示输入
            else:
                # 非选项数字，当作自由文本
                result = engine.continue_court_dialogue(player_input)
        else:
            result = engine.continue_court_dialogue(player_input)

        print(f"\n{CYAN}{result.get('dialogue', '')}{RESET}\n")

        if result.get("effects_applied"):
            pass  # 效果静默应用，不打断叙事流


def _run_morning_court_fallback(engine: GameEngine):
    """上朝回退模式 —— 使用旧模板流程（逐条奏报 + 1/2/3 选择）"""
    print("（太和殿，百官列立，钟鼓齐鸣……）\n")

    # ── 里程碑事件决策（优先处理） ──
    milestone_info = engine.get_active_milestone_info()
    if milestone_info and not milestone_info["decided"]:
        print_warning("═══ 重大事件决策 ═══")
        print_warning(f"「{milestone_info['name']}」—— 第{milestone_info['phase']}/{milestone_info['total_phases']}阶段")
        print()
        print("  请陛下做出决策：")
        for j, opt in enumerate(milestone_info["options"]):
            cost_str = f"（消耗{opt['cost']}两）" if opt.get("cost") else ""
            print(f"    [{j+1}] {opt['text']} {cost_str}")
        print()

        while True:
            choice = input_prompt(f"  请选择（1-{len(milestone_info['options'])}）：").strip()
            try:
                idx = int(choice) - 1
                if 0 <= idx < len(milestone_info["options"]):
                    break
            except ValueError:
                pass
            print_error(f"  请输入 1-{len(milestone_info['options'])}")

        result = engine.resolve_milestone_decision(idx)
        if "error" not in result:
            print_success(f"\n  ✓ 陛下决定：{result['decision']}")
            if result.get("cost"):
                print(f"    国库支出：{result['cost']}两")
        print()

    reports = engine.generate_court_reports()

    if not reports:
        print("今日无事，退朝。")
        return

    for i, r in enumerate(reports):
        minister = r["minister"]
        event = r["event"]

        print(f"{BOLD}[{i+1}] {minister.display_name} 奏报：{RESET}")
        print(f"    「{r['report']}」")
        print(f"    （紧急程度：{event.urgency}）\n")

        # 玩家裁决
        print("  请裁决：")
        print("    [1] 准奏 —— 当场批准")
        print("    [2] 驳回 —— 当场拒绝")
        print("    [3] 暂缓 —— 容后再议（延至御书房处理）")

        while True:
            choice = input_prompt("  请选择（1-3）：").strip()
            if choice in ("1", "2", "3"):
                break
            print_error("  请输入 1、2 或 3")

        if choice == "1":
            decision_text = input_prompt("  准奏。你的旨意（可输入补充指示，直接回车跳过）：")
            result = engine.resolve_court_decision(event.id, "approve",
                                                    decision_text or "准奏")
            print_success(f"  ✓ 已批复：准奏")
        elif choice == "2":
            decision_text = input_prompt("  驳回。你的理由（可输入，直接回车跳过）：")
            result = engine.resolve_court_decision(event.id, "reject",
                                                    decision_text or "驳回")
            print_warning(f"  ✗ 已批复：驳回")
        else:
            decision_text = input_prompt("  暂缓。备注（可输入，直接回车跳过）：")
            result = engine.resolve_court_decision(event.id, "defer",
                                                    decision_text or "暂缓再议")
            print(f"  ○ 已暂缓，将延至御书房处理")

        print()

    print("—— 退朝 ——")


def _run_morning_court_simplified(engine: GameEngine):
    """简略模式：快速处理朝政"""
    reports = engine.generate_court_reports()
    if reports:
        print(f"\n  今日共 {len(reports)} 件奏报，简略模式自动保守处理。")
        for r in reports:
            engine.resolve_court_decision(r["event"].id, "defer", "简略模式自动暂缓")
    else:
        print(f"\n  今日无大臣奏报。")


# ── 御书房 ───────────────────────────────────────────────

def run_imperial_study(engine: GameEngine, simplified: bool = False):
    """御书房环节"""
    state = engine.get_state()

    print_header("御 书 房")
    if not simplified:
        print("（退朝后，你移步御书房。案头堆着各地奏折……）\n")
    print(f"精力值：{state.emperor_energy - state.energy_used_this_study} / {state.emperor_energy}\n")

    options = engine.get_study_options()

    # 0. 情报预算设置
    treasury = engine.get_treasury()
    current_budget = treasury.intelligence_budget if treasury else 0
    print_subheader(f"—— 情报预算（当前：{current_budget}两/回合）——")
    print("  密探系统需要经费支持。投入越多，密报越详细。")
    print(f"  [1] 不投入（0两/回合）")
    print(f"  [2] 少量投入（50两/回合）")
    print(f"  [3] 正常投入（100两/回合）")
    print(f"  [4] 大力投入（200两/回合）")
    print(f"  [0] 保持当前（{current_budget}两/回合）")
    budget_choice = input_prompt("请选择：").strip()
    budget_map = {"1": 0, "2": 50, "3": 100, "4": 200}
    if budget_choice in budget_map:
        engine.set_intelligence_budget(budget_map[budget_choice])
        print_success(f"情报预算已设为 {budget_map[budget_choice]} 两/回合。")
    print()

    # 1. 处理待决事项
    deferred = options["deferred_events"]
    if deferred:
        print_subheader("—— 待决事项 ——")
        print(f"从上朝暂缓下来的 {len(deferred)} 件事项：\n")
        for i, e in enumerate(deferred):
            # 查找奏报人姓名
            proposer_name = ""
            if e.proposer_id:
                proposer = engine.get_character(e.proposer_id)
                if proposer:
                    proposer_name = f"（{proposer.display_name} 奏报）"
            print(f"  [{i+1}] {e.description} {proposer_name}")
        print(f"  [0] 暂不处理")
        print()

        while True:
            choice = input_prompt(f"请选择要处理的待决事项（0-{len(deferred)}），或输入回车跳过：").strip()
            if choice == "":
                break
            if choice == "0":
                break
            if choice.isdigit() and 1 <= int(choice) <= len(deferred):
                idx = int(choice) - 1
                e = deferred[idx]
                if not engine.use_study_energy():
                    print_error("精力不足，无法处理。")
                    break

                decision = input_prompt("你的最终裁决（输入文字描述）：")
                e.player_decision = decision
                e.status = EventStatus.DECIDED
                conn = db.get_conn()
                conn.execute(
                    "UPDATE events SET player_decision=?, status=? WHERE id=?",
                    (decision, EventStatus.DECIDED.value, e.id)
                )
                conn.commit()
                conn.close()
                print_success(f"✓ 已裁决：{decision}")
                break
            print_error("无效选择")

    # 2. 批阅奏折
    memorials = options["memorials"]
    if memorials:
        print_subheader("—— 奏 折 ——")
        print(f"各地呈上来的奏折 {len(memorials)} 份：\n")
        for i, m in enumerate(memorials[:5]):  # 最多展示5份
            print(f"  [{i+1}] [{m.urgency}] {m.description}")

        print(f"\n  精力剩余：{state.emperor_energy - state.energy_used_this_study}")
        choice = input_prompt("输入要批阅的奏折编号（逗号分隔，如 1,3），或回车全部留中（暂不处理，搁置）：").strip()

        if choice:
            indices = [int(x.strip()) for x in choice.split(",") if x.strip().isdigit()]
            for idx in indices:
                if 1 <= idx <= len(memorials):
                    m = memorials[idx - 1]
                    if not engine.use_study_energy():
                        print_error(f"精力不足，第{idx}份及其后奏折留中（暂不处理）。")
                        break
                    decision = input_prompt(f"  [{m.urgency}] {m.description}\n  你的批示：")
                    m.player_decision = decision
                    m.status = EventStatus.DECIDED
                    conn = db.get_conn()
                    conn.execute(
                        "UPDATE events SET player_decision=?, status=? WHERE id=?",
                        (decision, EventStatus.DECIDED.value, m.id)
                    )
                    conn.commit()
                    conn.close()
            print_success("奏折处理完毕。未批阅的奏折已由内阁留中（暂不处理，搁置）。")
        else:
            print("所有奏折留中（暂不处理，搁置），由内阁大学士代为处理。")

    # 3. 召见人物
    remaining_energy = state.emperor_energy - state.energy_used_this_study
    if remaining_energy > 0:
        print_subheader("—— 召见人物 ——")
        print(f"可选择召见一人对话（消耗1精力，剩余{remaining_energy}精力）\n")

        summonable = options["summonable"]
        for i, c in enumerate(summonable[:10]):  # 最多显示10人
            print(f"  [{i+1}] {c.display_name} [{c.faction}]")
        print(f"  [0] 不召见任何人")

        choice = input_prompt("请选择（输入编号）：").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(summonable):
            if engine.use_study_energy():
                c = summonable[int(choice) - 1]

                # ── 召见人物（AI 多轮对话）──
                result = engine.start_summon_dialogue(c.id)
                if result:
                    print(f"\n{CYAN}{c.name}步入御书房，向你行礼。{RESET}")
                    print(f"{CYAN}「{result['dialogue']}」{RESET}\n")

                    while True:
                        msg = input_prompt("你想说什么？（输入 /退下 结束召见）：").strip()
                        if msg == "/退下":
                            farewell = engine.end_summon_dialogue()
                            if farewell.get("dialogue"):
                                print(f"\n{CYAN}{c.name}：「{farewell['dialogue']}」{RESET}\n")
                            break
                        if not msg:
                            continue
                        # 记录皇帝发言（continue_summon 内部也会记录 AI 回应）
                        engine.log_phase_dialogue("summon", c.id, c.name, msg, "皇帝")
                        resp = engine.continue_summon_dialogue(msg)
                        print(f"\n{CYAN}{c.name}：「{resp.get('dialogue', '')}」{RESET}\n")
                else:
                    # LLM 不可用，回退到旧的单轮对话
                    print(f"\n你召见了{c.display_name}。")
                    print(f"  性格：{'、'.join(c.personality)}")
                    msg = input_prompt("你想说什么？（输入对话内容，或回车跳过）：")
                    if msg:
                        engine.log_phase_dialogue("summon", c.id, c.name, msg, "皇帝")
                        state = engine.get_state()
                        messages = build_summon_dialogue_prompt(c, state, msg)
                        response = llm_generate_or_fallback(
                            engine.llm_client, messages,
                            fallback_text=f"（{c.name}微微躬身，似乎有所思，但未多言。）"
                        )
                        engine.log_phase_dialogue("summon", c.id, c.name, response, c.name)
                        print(f"\n{CYAN}{c.name}：「{response}」{RESET}")
            else:
                print_error("精力不足。")

    # 3.4 人事任免
    if remaining_energy > 0:
        officials = engine.get_promotable_officials()
        if officials:
            print_subheader(f"—— 人事任免（剩余{remaining_energy}精力）——")
            print(f"以下京官可晋升或贬黜（各消耗1精力）：\n")
            for i, o in enumerate(officials[:15]):
                faction_tag = f"[{o.faction}]" if o.faction else ""
                print(f"  [{i+1:2d}] {o.display_name} {faction_tag} "
                      f"品{o.rank} | 忠{o.loyalty} 好{o.affection} 能{o.ability} 势{o.influence}")
            print(f"  操作：P<编号> 晋升 | D<编号> 贬黜 | 0 返回\n")

            choice = input_prompt("请选择人事操作：").strip().upper()
            if choice.startswith("P") and choice[1:].strip().isdigit():
                idx = int(choice[1:].strip()) - 1
                if 0 <= idx < len(officials):
                    if engine.use_study_energy():
                        result = engine.promote_character(officials[idx].id)
                        if result["success"]:
                            print_success(f"✓ {result['message']}")
                        else:
                            print_error(result["message"])
            elif choice.startswith("D") and choice[1:].strip().isdigit():
                idx = int(choice[1:].strip()) - 1
                if 0 <= idx < len(officials):
                    if engine.use_study_energy():
                        result = engine.demote_character(officials[idx].id)
                        if result["success"]:
                            print_success(f"✓ {result['message']}")
                        else:
                            print_error(result["message"])
            elif choice == "0":
                pass

    # 3.5 地方政务一览
    if remaining_energy > 0:
        regions = engine.get_regions()
        if regions:
            print_subheader(f"—— 地方政务一览 ——")
            chars = engine.get_all_characters()
            char_map = {c.id: c for c in chars}
            for r in regions:
                gov = char_map.get(r.governor_id)
                mil = char_map.get(r.military_id)
                gov_str = f"{gov.name}(能{gov.ability}忠{gov.loyalty})" if gov else "空缺"
                mil_str = f"{mil.name}(能{mil.ability}忠{mil.loyalty})" if mil else "空缺"
                sec_bar = "█" * (r.security_level // 10) + "░" * (10 - r.security_level // 10)
                print(f"  {r.name:4s} | 税:{r.tax_contribution:6.0f}两 | "
                      f"治安:{sec_bar} {r.security_level} | 繁荣:{r.prosperity}")
                print(f"       文: {gov_str} | 武: {mil_str}")
            print()

    # 3.6 反制措施
    if remaining_energy > 0:
        targets = engine.get_countermeasure_targets()
        if targets:
            print_subheader("—— 反制措施 ——")
            print(f"以下人物威胁较高，可采取反制（消耗1精力，剩余{remaining_energy}精力）：\n")
            for i, t in enumerate(targets[:5]):
                threat_bar = "█" * min(int(t.threat_level_value / 10), 10)
                print(f"  [{i+1}] {t.display_name} [{t.faction}] "
                      f"威胁:{t.threat_level_value:.0f} {threat_bar} "
                      f"忠诚:{t.loyalty} 势力:{t.influence}")
            print(f"  [G] 加强禁军 —— 拨银百两犒赏，禁军忠诚 +20")
            print(f"  操作：S1-S5 监视 | D1-D5 明升暗降 | A1-A5 逮捕")
            print(f"  [0] 不执行反制\n")

            choice = input_prompt("请选择反制操作：").strip().upper()
            if choice == "G":
                if engine.use_study_energy():
                    result = engine.execute_countermeasure("guard", 0)
                    if result["success"]:
                        print_success(f"✓ {result['message']}")
                    else:
                        print_error(result["message"])
            elif choice.startswith("S") and choice[1:].isdigit():
                idx = int(choice[1:]) - 1
                if 0 <= idx < len(targets):
                    if engine.use_study_energy():
                        result = engine.execute_countermeasure("surveillance", targets[idx].id)
                        if result["success"]:
                            print_success(f"✓ {result['message']}")
                        else:
                            print_error(result["message"])
            elif choice.startswith("D") and choice[1:].isdigit():
                idx = int(choice[1:]) - 1
                if 0 <= idx < len(targets):
                    if engine.use_study_energy():
                        result = engine.execute_countermeasure("demote", targets[idx].id)
                        if result["success"]:
                            print_success(f"✓ {result['message']}")
                        else:
                            print_error(result["message"])
            elif choice.startswith("A") and choice[1:].isdigit():
                idx = int(choice[1:]) - 1
                if 0 <= idx < len(targets):
                    if engine.use_study_energy():
                        result = engine.execute_countermeasure("arrest", targets[idx].id)
                        if result["success"]:
                            print_success(f"✓ {result['message']}")
                        else:
                            print_error(result["message"])
            elif choice == "0":
                pass

    # 3.7 后宫管理
    if remaining_energy > 0:
        harem = engine.get_harem_members()
        if harem:
            print_subheader(f"—— 后宫管理（剩余{remaining_energy}精力）——")
            for i, h in enumerate(harem):
                role_tag = "皇后" if h.role == CharacterRole.EMPRESS else \
                           "太后" if h.role == CharacterRole.EMPRESS_DOWAGER else "妃嫔"
                fav_tag = " ★得宠" if h.is_favored else ""
                print(f"  [{i+1}] {h.name} | {role_tag} | {h.title}{fav_tag} "
                      f"| 忠{h.loyalty} 好{h.affection} 势{h.influence}")
            print(f"  操作：E<编号> 废后(仅皇后) | Q<编号> 立后(仅妃嫔) | N<编号> 纳妃 | 0 返回\n")

            choice = input_prompt("请选择后宫操作：").strip().upper()
            if choice.startswith("E") and choice[1:].strip().isdigit():
                idx = int(choice[1:].strip()) - 1
                if 0 <= idx < len(harem):
                    if engine.use_study_energy():
                        result = engine.depose_empress(harem[idx].id)
                        if result["success"]:
                            print_success(f"✓ {result['message']}")
                        else:
                            print_error(result["message"])
            elif choice.startswith("Q") and choice[1:].strip().isdigit():
                idx = int(choice[1:].strip()) - 1
                if 0 <= idx < len(harem):
                    if engine.use_study_energy():
                        result = engine.install_empress(harem[idx].id)
                        if result["success"]:
                            print_success(f"✓ {result['message']}")
                        else:
                            print_error(result["message"])
            elif choice.startswith("N") and choice[1:].strip().isdigit():
                idx = int(choice[1:].strip()) - 1
                if 0 <= idx < len(harem):
                    print_error("纳妃操作针对已有宫中人物无效。请使用「召见」功能。")
            elif choice == "0":
                pass

    # 4. 子嗣事务
    children = engine.get_all_children()
    if children:
        print_subheader("—— 子嗣事务 ——")
        for i, child in enumerate(children):
            print(f"  [{i+1}] {get_prince_display_info(child)}")
        print()

        # 皇子教育
        young_princes = [c for c in children
                        if c.role == CharacterRole.PRINCE and 6 <= c.age <= 15 and c.is_alive]
        if young_princes and remaining_energy > 0:
            print("可为适龄皇子指定教育方式：")
            edu_opts = get_education_options()
            # 显示尚未指定教育的皇子
            uneducated = [p for p in young_princes if not p.education_type]
            if uneducated:
                for p in uneducated:
                    print(f"  {p.name}（{p.age}岁）—— 尚未指定教育")
                print()
                choice = input_prompt("输入皇子名设置教育（或回车跳过）：").strip()
                if choice:
                    matched = [p for p in uneducated if p.name == choice]
                    if matched:
                        prince = matched[0]
                        print("  教育方式：")
                        for j, (k, v) in enumerate(edu_opts.items()):
                            print(f"    [{j+1}] {k} —— {v['description'][:50]}...")
                        edu_choice = input_prompt(f"  为{prince.name}选择（1-4）：").strip()
                        if edu_choice.isdigit() and 1 <= int(edu_choice) <= 4:
                            edu_type = list(edu_opts.keys())[int(edu_choice) - 1]
                            result = engine.set_child_education(prince.id, edu_type)
                            if "error" not in result:
                                print_success(f"  ✓ {prince.name}开始接受「{edu_type}」教育。")
                            else:
                                print_error(f"  ✗ {result['error']}")

    # 5. 禅让
    if state.emperor_age >= 50 or state.max_energy <= 2:
        princes = [c for c in children
                   if c.role == CharacterRole.PRINCE and c.is_adult and c.is_alive]
        if princes:
            print_subheader("—— 身后之事 ——")
            print(f"陛下年已{state.emperor_age}岁，精力渐衰。若有成年皇子可承大统，可考虑禅让。")
            abd_check = can_abdicate(state, princes)
            if abd_check["can"]:
                print(f"可继承皇位的皇子：")
                for p in abd_check["eligible_heirs"]:
                    heir_mark = " [太子]" if p.is_heir else ""
                    print(f"  [{p.id}] {p.name}{heir_mark} | 忠{p.loyalty} 能{p.ability} | {p.personality_trait or '未定型'}")
                print(f"  [0] 暂不考虑")
                abd_choice = input_prompt("输入要禅让的皇子ID（或0跳过）：").strip()
                if abd_choice.isdigit() and int(abd_choice) != 0:
                    heir_id = int(abd_choice)
                    confirm = input_prompt(f"确认禅让？这将结束当前皇帝的统治。（输入'禅让'确认）：").strip()
                    if confirm == "禅让":
                        result = engine.attempt_abdication(heir_id)
                        if "error" in result:
                            print_error(f"✗ {result['error']}")
                        else:
                            print_success("\n" + "=" * 50)
                            print_success(format_succession_summary(result))
                            print_success("=" * 50)
                            print_success(f"\n新朝已立！{result['new_emperor']}皇帝即位，改元新朝。")
                            print_success("你的统治在新的时代继续……")
                            return  # 禅让后结束本回合
            else:
                print(f"  {abd_check['reason']}")

    # 6. 成就总览
    unlocked = engine.get_unlocked_achievements()
    if unlocked:
        print_subheader("—— 成就总览 ——")
        print(get_achievement_summary(unlocked))
    else:
        print_subheader("—— 成就总览 ——")
        print("  暂无成就解锁。勤政爱民，功业自成。")

    # 7. 历史回顾
    print_subheader("—— 史官日志 ——")
    print("  [1] 查看本回合大事记")
    print("  [2] 查看王朝编年史")
    print("  [3] 查看人物历史轨迹")
    print("  [0] 暂不查看")
    hist_choice = input_prompt("请选择：").strip()
    if hist_choice == "1":
        facts = history_module.get_round_facts(state.current_round)
        if facts:
            print(f"\n  第{state.current_round}回合大事记：")
            for f in facts:
                print(f"    · {f['description']}")
        else:
            print("  本回合暂无大事记载。")
    elif hist_choice == "2":
        timeline = history_module.get_dynasty_timeline(state.dynasty_name)
        if timeline:
            print()
            print(history_module.format_timeline_display(timeline))
        else:
            print("  暂无编年史记录。")
    elif hist_choice == "3":
        name = input_prompt("  输入要查询的人物姓名：").strip()
        if name:
            char_hist = history_module.get_character_history(name)
            if char_hist:
                print(f"\n  「{name}」的历史轨迹：")
                for entry in char_hist[:10]:
                    print(f"    第{entry['round']}回合：{entry['description']}")
            else:
                print(f"  未找到与「{name}」相关的记录。")

    print()
    print(f"御书房事务处理完毕。剩余精力：{state.emperor_energy - state.energy_used_this_study}")


# ── 用膳 ─────────────────────────────────────────────────

def run_dining(engine: GameEngine, simplified: bool = False):
    """用膳环节"""
    print_header("用 膳")
    if not simplified:
        print("（傍晚时分，御膳房准备了精美的晚膳。你决定与谁共进……）\n")

    options = engine.get_dining_options()

    for i, c in enumerate(options):
        relation = ""
        if c.affection >= 80:
            relation = " 💚"
        elif c.affection <= 30:
            relation = " ⚠"
        print(f"  [{i+1}] {c.display_name} [{c.faction}] "
              f"好感度:{c.affection} 忠诚度:{c.loyalty}{relation}")

    print(f"  [0] 独自用膳（无效果）")

    while True:
        choice = input_prompt("请选择与谁共进晚膳：").strip()
        if choice == "0":
            print("你独自用膳。一个人吃饭，倒也清静。")
            break
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            c = options[int(choice) - 1]
            result = engine.process_dining(c.id)
            print()
            print(f"你与{c.display_name}共进晚膳。")
            # LLM 生成用餐开场对话
            messages = build_dining_dialogue_prompt(c, engine.get_state())
            dialogue = llm_generate_or_fallback(
                engine.llm_client, messages,
                fallback_text=f"{c.name}微笑入座，与你共进晚膳。"
            )
            engine.log_phase_dialogue("dining", c.id, c.name, dialogue, c.name)
            print(f"\n{CYAN}{c.name}：「{dialogue}」{RESET}\n")

            # 用膳多轮对话循环
            dining_messages = list(messages) + [
                {"role": "assistant", "content": dialogue}
            ] if dialogue else list(messages)
            while True:
                msg = input_prompt("你想说些什么？（输入 /用膳完毕 结束）：").strip()
                if msg == "/用膳完毕":
                    print("你放下碗筷，这顿膳就到这里了。")
                    break
                if not msg:
                    continue
                # 记录皇帝发言
                engine.log_phase_dialogue("dining", c.id, c.name, msg, "皇帝")
                # 构建继续对话的 messages
                dining_messages.append({"role": "user", "content": msg})
                reply = llm_generate_or_fallback(
                    engine.llm_client, dining_messages,
                    fallback_text=f"{c.name}微微一笑，没有多言。"
                )
                engine.log_phase_dialogue("dining", c.id, c.name, reply, c.name)
                print(f"\n{CYAN}{c.name}：「{reply}」{RESET}\n")
                dining_messages.append({"role": "assistant", "content": reply})

            print_subheader("效果：")
            for effect in result["effects"]:
                print(f"  · {effect}")
            break
        print_error("无效选择")


# ── 就寝 ─────────────────────────────────────────────────

def run_sleeping(engine: GameEngine, simplified: bool = False):
    """就寝环节"""
    print_header("就 寝")
    if not simplified:
        print("（夜深了。敬事房太监端来了牌子……）\n")

    options = engine.get_sleeping_options()

    for i, c in enumerate(options):
        status = ""
        if c.is_pregnant:
            status = " （有孕在身）"
        print(f"  [{i+1}] {c.name}（{c.title}）"
              f" 好感度:{c.affection}{status}")

    print(f"  [0] 独寝 —— 不召任何人，恢复1点精力")
    print()

    while True:
        choice = input_prompt("请翻牌子（选择侍寝对象或独寝）：").strip()
        if choice == "0":
            result = engine.process_sleeping(None)
            print()
            print(f"你选择独寝。")
            print(f"夜色深沉，万籁俱寂。")
            # LLM 生成内心独白
            state = engine.get_state()
            characters = engine.get_all_characters()
            messages = build_solo_reflection_prompt(state, characters)
            soliloquy = llm_generate_or_fallback(
                engine.llm_client, messages,
                fallback_text="夜色深沉，万籁俱寂。你独自躺在龙床上，思绪万千。"
            )
            engine.log_phase_dialogue("sleeping", None, "", soliloquy, "皇帝")
            print(f"\n{CYAN}{soliloquy}{RESET}\n")
            print_success(f"精力值 +1")
            break
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            c = options[int(choice) - 1]
            result = engine.process_sleeping(c.id)

            if result["type"] == "consort":
                print()
                print(f"你翻了{c.name}的牌子。")
                # LLM 生成睡前对话
                messages = build_sleeping_dialogue_prompt(c, engine.get_state())
                bed_dialogue = llm_generate_or_fallback(
                    engine.llm_client, messages,
                    fallback_text=f"夜色已深，{c.name}在你身边安静地躺下。"
                )
                engine.log_phase_dialogue("sleeping", c.id, c.name, bed_dialogue, c.name)
                print(f"\n{CYAN}{c.name}：「{bed_dialogue}」{RESET}\n")
                print_subheader("效果：")
                for effect in result["effects"]:
                    if "有孕" in effect:
                        print_success(f"  ✦ {effect}")
                    else:
                        print(f"  · {effect}")
            break
        print_error("无效选择")


# ── 入口 ─────────────────────────────────────────────────

def main():
    """程序入口"""
    engine = GameEngine()

    # 检查是否有存档
    has_save = os.path.exists("game_save.db")

    if has_save:
        print_header("皇帝模拟器")
        print("检测到已有存档。")
        print("  [1] 继续游戏")
        print("  [2] 开始新游戏")
        print("  [3] 存档管理")
        choice = input_prompt("请选择：").strip()

        if choice == "1":
            if engine.load_game():
                print_success("存档已加载。")
                main_loop(engine)
                return
            else:
                print_error("存档损坏或游戏已结束，将开始新游戏。")
                os.remove("game_save.db")
        elif choice == "3":
            show_save_menu()
            # 管理后回到主菜单
            main()
            return

    # 新游戏流程
    setup_new_game(engine)
    input("\n按回车键正式开始...")
    main_loop(engine)


def show_save_menu():
    """存档管理菜单"""
    print_header("存档管理")

    saves = save_manager.list_all_saves()
    for s in saves:
        print(f"  {save_manager.format_save_summary(s)}")

    print()
    print("  [L] 加载存档（输入 L1/L2/L3/LA）")
    print("  [S] 保存当前游戏（输入 S1/S2/S3）")
    print("  [D] 删除存档（输入 D1/D2/D3/DA）")
    print("  [0] 返回主菜单")

    choice = input_prompt("请输入操作：").strip().upper()

    if choice == "0":
        return

    if choice.startswith("L"):
        slot_str = choice[1:]
        slot = _parse_slot(slot_str)
        if slot is not None:
            meta = save_manager.get_save_metadata(slot)
            if meta and meta.get("exists"):
                print()
                confirm = input_prompt(f"确认加载存档{slot}？当前游戏进度将丢失！（输入'确认'）：").strip()
                if confirm == "确认":
                    if save_manager.load_from_slot(slot):
                        print_success(f"存档{slot}已加载。请重新进入游戏。")
                    else:
                        print_error("加载失败。")
            else:
                print_error(f"存档{slot}不存在。")

    elif choice.startswith("S"):
        slot_str = choice[1:]
        if slot_str.isdigit():
            slot = int(slot_str)
            if slot in (1, 2, 3):
                if save_manager.save_to_slot(slot):
                    print_success(f"已保存到存档{slot}。")
                else:
                    print_error("保存失败。")
        else:
            print_error("无效的存档位，请输入 S1/S2/S3")

    elif choice.startswith("D"):
        slot_str = choice[1:]
        slot = _parse_slot(slot_str)
        if slot is not None:
            meta = save_manager.get_save_metadata(slot)
            if meta and meta.get("exists"):
                confirm = input_prompt(f"确认删除存档{slot}？此操作不可恢复！（输入'删除'）：").strip()
                if confirm == "删除":
                    if save_manager.delete_slot(slot):
                        print_success(f"存档{slot}已删除。")
                    else:
                        print_error("删除失败。")
            else:
                print_error(f"存档{slot}不存在。")

    input("\n按回车键返回...")


def _parse_slot(s: str):
    """解析存档位字符串为 slot 参数"""
    if s.isdigit() and int(s) in (1, 2, 3):
        return int(s)
    if s.upper() == "A":
        return "auto"
    return None


if __name__ == "__main__":
    main()

"""
皇帝模拟器 —— 禅让与代际传承模块
处理皇帝衰老、禅让条件、皇位交接、新朝稳定检查等所有代际传承逻辑。
"""

import random
from typing import Optional
from .models import Character, GameState, CharacterRole, Gender, Faction


# ── 衰老处理 ────────────────────────────────────────────────

def process_aging(state: GameState) -> list[str]:
    """
    处理皇帝衰老。
    每 10 回合 emperor_age += 1。
    根据年龄区间确定 max_energy，生成衰老描述文本。
    """

    events: list[str] = []

    # 每 10 回合更新一次年龄
    if state.current_round <= 0 or state.current_round % 10 != 0:
        return events

    state.emperor_age += 1
    old_max = state.max_energy

    # 根据年龄区间确定精力上限
    if state.emperor_age < 40:
        state.max_energy = 5
    elif state.emperor_age < 50:
        state.max_energy = 4 if state.max_energy != 4 else state.max_energy
    elif state.emperor_age < 60:
        state.max_energy = 3
    elif state.emperor_age < 70:
        state.max_energy = 2
    else:
        state.max_energy = 1

    # 若上限降低，钳制当前精力值
    if state.max_energy < old_max:
        state.emperor_energy = min(state.emperor_energy, state.max_energy)
        age_str = str(state.emperor_age)
        events.append(_get_aging_flavor(state.emperor_age, old_max, state.max_energy))

    # 精力降至最低时的提示
    if state.max_energy <= 1:
        events.append("陛下年事已高，精力大不如前。或许是时候考虑身后之事了。")

    return events


def _get_aging_flavor(age: int, old_energy: int, new_energy: int) -> str:
    """生成衰老事件的描述文本"""
    templates = {
        (5, 4): [
            f"岁月不居，时节如流。陛下已至不惑之年（{age}岁），精力不再如往昔充沛。（精力上限 {old_energy} → {new_energy}）",
            f"陛下年届{age}，虽春秋鼎盛，然日理万机之下，渐感力不从心。御医建言宜多加调养。（精力上限 {old_energy} → {new_energy}）",
            f"时光荏苒，陛下已是{age}岁的人了。朝政繁重，不可再如年轻时那般日夜操劳。（精力上限 {old_energy} → {new_energy}）",
        ],
        (4, 3): [
            f"陛下年过半百（{age}岁），鬓边已见华发。批阅奏章至深夜，渐觉神疲力倦。（精力上限 {old_energy} → {new_energy}）",
            f"天命之年，陛下{age}岁了。朝堂之上站得久了，腿脚便有些发酸，岁月终究不饶人。（精力上限 {old_energy} → {new_energy}）",
            f"暮鼓声中，陛下望着铜镜里的白发，忽觉光阴似箭。精力不复壮年时。（精力上限 {old_energy} → {new_energy}）",
        ],
        (3, 2): [
            f"花甲之年（{age}岁），陛下龙体时有小恙。虽雄心不减，然身体已发出警讯。（精力上限 {old_energy} → {new_energy}）",
            f"六十而耳顺，陛下{age}岁了。太医每次请脉，总劝陛下少操心、多休息。（精力上限 {old_energy} → {new_energy}）",
            f"陛下已是{age}岁高龄，每日上朝后便觉疲惫不堪。江山代有才人出，或许该考虑身后之事了。（精力上限 {old_energy} → {new_energy}）",
        ],
        (2, 1): [
            f"古稀之年（{age}岁），陛下的身体每况愈下。朝中大臣看着龙椅上那位白发苍苍的老人，无不忧心忡忡。（精力上限 {old_energy} → {new_energy}）",
            f"陛下{age}岁了，上朝都需人搀扶。大限将至，禅位之事已是迫在眉睫。（精力上限 {old_energy} → {new_energy}）",
            f"落日余晖里，陛下独坐殿中。{age}个春秋过去，纵有万般不舍，也该为新君让路了。（精力上限 {old_energy} → {new_energy}）",
        ],
    }

    key = (old_energy, new_energy)
    if key in templates:
        return random.choice(templates[key])

    return f"陛下年岁渐长（{age}岁），精力不再如从前。（精力上限 {old_energy} → {new_energy}）"


# ── 禅让条件检查 ────────────────────────────────────────────

def can_abdicate(state: GameState, princes: list[Character]) -> dict:
    """
    检查是否满足禅让条件。
    返回 {"can": bool, "reason": str, "eligible_heirs": list[Character]}
    """

    if state.abdicated:
        return {"can": False, "reason": "皇位已然禅让，不可再次禅让。", "eligible_heirs": []}

    if state.game_over:
        return {"can": False, "reason": "游戏已结束。", "eligible_heirs": []}

    # 过滤成年且存活皇子
    adult_princes = [
        p for p in princes
        if p.is_alive and p.is_adult and p.role == CharacterRole.PRINCE
    ]

    if not adult_princes:
        return {
            "can": False,
            "reason": "没有成年的皇子可以继承大统。皇子需年满十六方可即位。",
            "eligible_heirs": [],
        }

    # 忠诚度 ≥ 60 的成年皇子
    eligible = [p for p in adult_princes if p.loyalty >= 60]

    if not eligible:
        names = "、".join(p.name for p in adult_princes)
        return {
            "can": False,
            "reason": f"虽有成年皇子（{names}），但忠诚度均不足。若强行禅让，恐生内乱。",
            "eligible_heirs": [],
        }

    return {
        "can": True,
        "reason": f"共 {len(eligible)} 位皇子具备继承资格。",
        "eligible_heirs": eligible,
    }


# ── 执行禅让 ────────────────────────────────────────────────

def perform_abdication(
    state: GameState,
    heir: Character,
    all_characters: list[Character],
) -> dict:
    """
    执行禅让大典。
    返回完整的结果字典，包含仪式文本、忠诚度变化、新朝信息等。
    """

    # 找出现任皇帝
    old_emperor = None
    for c in all_characters:
        if c.is_emperor and c.is_alive:
            old_emperor = c
            break

    if not old_emperor:
        # 皇帝在 GameState 中但尚未作为 Character 存在
        old_emperor_name = state.retired_emperor_name or state.emperor_name
    else:
        old_emperor_name = old_emperor.name

    if heir.role != CharacterRole.PRINCE or not heir.is_adult:
        return {"error": "继承者必须是成年皇子。"}

    ceremony_text = get_abdication_flavor_text(
        old_emperor_name, heir.name, state.era_name, state.generation
    )

    # 1. 旧皇帝退位为太上皇
    if old_emperor:
        old_emperor.is_emperor = False
        old_emperor.title = "太上皇"
    state.abdicated = True
    state.retired_emperor_name = old_emperor_name

    # 2. 新皇帝即位
    heir.is_emperor = True
    heir.is_heir = False
    heir.role = CharacterRole.EMPEROR
    state.emperor_name = heir.name

    # 3. 代际传承
    state.generation += 1
    state.emperor_age = 16
    state.emperor_energy = 5
    state.max_energy = 5
    state.heir_id = None

    # 4. 忠诚度继承修正
    loyalty_changes = apply_succession_loyalty_modifier(all_characters)

    # 检测大幅度下降的大臣
    warnings: list[str] = []
    for lc in loyalty_changes:
        drop = lc["old"] - lc["new"]
        if drop >= 20:
            warnings.append(
                f"⚠ {lc['name']}的忠诚度大幅下降（{lc['old']} → {lc['new']}），"
                f"此人对新君或有不服之心。"
            )
        elif drop >= 10:
            warnings.append(
                f"{lc['name']}的忠诚度有所下降（{lc['old']} → {lc['new']}），需加意安抚。"
            )

    return {
        "ceremony_text": ceremony_text,
        "new_emperor": heir.name,
        "retired_emperor": state.retired_emperor_name,
        "loyalty_changes": loyalty_changes,
        "warnings": warnings,
        "generation": state.generation,
    }


# ── 忠诚度继承修正 ──────────────────────────────────────────

def apply_succession_loyalty_modifier(characters: list[Character]) -> list[dict]:
    """
    禅让后对所有大臣施加忠诚度继承修正。
    new_loyalty = loyalty × 0.7 + random.randint(-10, 10)，限制在 0-100。
    返回变化列表。
    """

    changes: list[dict] = []
    target_roles = {
        CharacterRole.MINISTER,
        CharacterRole.EMPRESS_DOWAGER,
    }

    for c in characters:
        if not c.is_alive or c.is_emperor:
            continue
        if c.role not in target_roles:
            continue

        old_val = c.loyalty
        # 对新君的初始忠诚 = 旧忠诚 × 0.7 + 随机波动
        new_base = int(old_val * 0.7) + random.randint(-10, 10)
        new_val = max(0, min(100, new_base))
        c.loyalty = new_val

        if old_val != new_val:
            changes.append({
                "id": c.id,
                "name": c.name,
                "role": c.role.value,
                "old": old_val,
                "new": new_val,
            })

    # 按变化幅度降序排列
    changes.sort(key=lambda x: abs(x["old"] - x["new"]), reverse=True)
    return changes


# ── 禅让后稳定检查 ──────────────────────────────────────────

def check_post_abdication_stability(
    state: GameState,
    characters: list[Character],
    factions: Optional[list[Faction]] = None,
) -> dict:
    """
    检查禅让后国家稳定性（用于"培养明君"志向判定）。
    返回 {"stable": bool, "issues": list[str]}
    """

    issues: list[str] = []

    # 1. 检查大臣忠诚度
    for c in characters:
        if not c.is_alive or c.is_emperor:
            continue
        if c.role not in (CharacterRole.MINISTER,):
            continue
        if c.loyalty < 20:
            issues.append(
                f"大臣{c.name}忠诚度仅剩{c.loyalty}，有背叛之虞。"
            )

    # 2. 检查派系坐大
    if factions:
        for f in factions:
            if f.power_value > 60:
                issues.append(
                    f"「{f.name}」派系力量已达{f.power_value:.0f}，超出安全线，恐威胁皇权。"
                )

    # 3. 检查财政
    if state.treasury_balance < 0:
        issues.append(
            f"国库余额为{state.treasury_balance:.0f}两，财政已崩溃。"
        )
    elif state.treasury_balance < 100:
        issues.append(
            f"国库余额仅剩{state.treasury_balance:.0f}两，财政极度紧张。"
        )

    return {
        "stable": len(issues) == 0,
        "issues": issues,
    }


# ── 禅让大典氛围文本 ────────────────────────────────────────

def get_abdication_flavor_text(
    old_emperor: str,
    new_emperor: str,
    era: str,
    generation: int,
) -> str:
    """
    生成禅让大典的氛围文本。
    根据世代数选择不同风格的模板。
    """

    # 第一代禅让：垂范后世，用庄严风格
    if generation == 1:
        return random.choice(_TEMPLATES["庄严"]).format(
            old=old_emperor, new=new_emperor, era=era, gen=generation
        )

    # 后续世代：随机风格
    style = random.choice(["庄严", "感慨", "豪迈", "悲凉", "平淡"])
    return random.choice(_TEMPLATES[style]).format(
        old=old_emperor, new=new_emperor, era=era, gen=generation
    )


_TEMPLATES: dict[str, list[str]] = {
    "庄严": [
        """—— 禅让大典 ——

太和殿前，钟鼓齐鸣，文武百官分列两班。
{old}身披龙袍，手持玉玺，缓步走上丹陛。
"朕自登基以来，夙夜忧勤，不敢有负祖宗基业。
今皇太子{new}，仁孝天成，德才兼备，深孚众望。
朕决意禅位于太子，以安社稷，以顺天命。"

{new}跪伏于地，双手接过传国玉玺。
司礼监太监高声宣诏：
"奉天承运皇帝，诏曰——今禅位于皇太子{new}，改元新纪。
布告天下，咸使闻知。"

百官齐声山呼万岁。一代新君，就此登基。
史官秉笔记录："{era}年间，{old}禅位于{new}，开启本朝第{gen}代盛世。" """,

        """—— 传位大典 ——

冬至日，天朗气清。
{old}端坐于太和殿龙椅之上，环顾群臣，目光沉静如水。
"朕在位多年，赖诸卿辅佐，方有今日之江山。如今年事已高，
是时候交托于后人。太子{new}，你过来。"

{new}趋步上前，跪于丹陛之前。
{old}将玉玺亲手交到{new}手中，沉声道：
"这玉玺虽轻，江山却重。愿你勤政爱民，勿负朕之所托。"

{new}俯首叩拜："儿臣谨记父皇教诲，定当竭尽全力，守护这万里河山。"

三声钟响，百官叩首。新君{new}登基，大赦天下。""",
    ],

    "感慨": [
        """—— 禅让之日 ——

{old}站在乾清宫的高台上，望着夜色中灯火通明的紫禁城。
数十年的帝王生涯，如同一场大梦。

"传位诏书已拟好。太子{new}……他会是个好皇帝的。"
身旁的老太监悄然抹去泪水。

大典之上，{old}亲手为{new}披上龙袍。
"这龙袍，朕穿了半辈子。如今交给你，愿你穿得比朕更从容。"
{new}含泪叩首："父皇……"

玉玺交接的那一刻，{old}在{new}耳边轻声说了句什么。
没有人听清那句话。只看到{new}用力地点了点头。

史载："{old}感于年迈，主动禅位于{new}。
此乃本朝第{gen}代君王的开始，亦是{old}一代的落幕。" """,

        """—— 江山换了新主 ——

{old}最后一次坐在龙椅上，抚摸着扶手上被岁月磨出的光滑木纹。
他想起了年轻时第一次坐上这把椅子的惶恐，想起了无数个批阅奏章的深夜。

"{new}，"他轻声唤道，"你准备好了吗？"

{new}郑重跪下："儿臣准备好了。"

{old}站起身来，将{new}引到龙椅前。
"坐上去。感受一下。"

{new}坐下的那一刻，{old}的眼角有光一闪而过。
那是欣慰，是不舍，也是一个时代终结的余晖。

百官跪迎，山呼万岁。江山换了新主，而{old}成了这座宫殿里
最尊贵也最寂寞的看客。""",
    ],

    "豪迈": [
        """—— 薪火相传 ——

金鼓齐鸣，号角震天。
{old}站在太和殿最高处，声音洪亮如钟：
"朕在位数十载，开疆拓土，治理万民。今日朕将这铁打江山，
完好无损地交给{new}！"

{new}昂首挺胸走上丹陛，目光坚定。
"儿臣定不负父皇所托。这江山，儿臣不仅要守住，还要让它更强更大！"

{old}大笑着将宝剑与玉玺一同交到{new}手中：
"好！这才是我{old}的儿子！剑，以镇四方；玺，以治万民！"

满朝文武热血沸腾。有人低声议论：
"先帝霸气，新君更是豪气干云。我朝兴盛，正当其时！"

{era}年的这一天，{old}以最豪迈的方式结束了自��的统治。
而{new}，开启了本朝第{gen}代的崭新篇章。""",

        """—— 天命所归 ——

{old}召集群臣，朗声道：
"朕今日不是退位，而是传火。这把火烧了朕这一代，
如今传到{new}手中。朕相信，它会烧得更旺！"

{old}转向{new}，目光炯炯：
"{new}，你记住了——皇帝不是坐在龙椅上享福的，
是站在刀尖上为天下人谋太平的。你敢不敢？"

{new}挺直脊背："父皇敢做之事，儿臣无不敢为！"

{old}放声大笑，声震屋瓦。满殿文武无不为之动容。

大典之后，{old}对身边的老臣说：
"朕这辈子，做过最得意的事不是开疆拓土——
而是为这天下，选了一个好皇帝。"
史官录下此言，传之后世。""",
    ],

    "悲凉": [
        """—— 暮色苍茫 ——

那是一个阴沉的秋日。落叶铺满了通往太和殿的甬道。
{old}走得很慢，每一步都像是在丈量自己的一生。

大典之礼按部就班地进行。钟声、玉玺、诏书。
一切都在程序之中，一切都不带温度。

{old}看了一眼跪在面前的{new}——他的儿子，他的继承者。
他突然有些恍惚：什么时候，这个孩子已经长大成这般模样了？

"朕……退位。"{old}的声音很轻，轻到御座旁的太监都差点没听清。
{new}抬起头，看到父皇眼中一闪而过的脆弱。

但那就是一瞬间。下一秒，{old}已然恢复了帝王的气度：
"{new}，这个天下，就交给你了。"

退朝之后，{old}独自一人走在空旷的殿廊里。
风起了，吹动他鬓边的白发。江山依旧，君王已老。

史载此日："{old}禅位，百官垂泪，市井百姓多有叹息者。" """,

        """—— 落日孤影 ——

禅让大典结束后的夜里，{old}一个人坐在空荡荡的寝宫里。
玉玺已经不在了。龙案上空了一大块。

他忽然想起年轻时，第一次拿到玉玺的那天晚上。
他兴奋得睡不着觉，反复把玩那方玉石，想象着自己的帝王生涯。

如今，玉玺传到了{new}手中。而他，成了这座宫殿里的"太上皇"。
多么尊贵的名号，多么寂寞的位置。

窗外传来远处新君登基宴会的丝竹之声。那是属于{new}的时代了。
{old}吹灭了案头最后一盏灯，黑暗将他包围。

"好好做，"他对着黑暗说，"别像我，老了才发现……
做了这么多年的皇帝，却没好好做过一天自己。"

夜凉如水。一个时代悄然落幕。""",
    ],

    "平淡": [
        """—— 禅让如常 ——

{old}禅位于{new}，一切按部就班。大典礼成，百官叩贺。
{new}即位，{old}退居太上皇宫殿。

朝政平稳过渡，未起波澜。""",

        """—— 新君即位 ——

{old}召集群臣，当众宣读禅位诏书。
{new}跪受玉玺，三叩九拜，正式即位。

{old}退居后殿，{new}开始处理政务。
两代之间，交接顺利，天下安堵。""",
    ],
}


# ── 总结格式化 ─────────────────────────────────────────────

def format_succession_summary(results: dict) -> str:
    """
    将禅让结果字典格式化为可展示的总结文本。
    """

    if "error" in results:
        return f"禅让失败：{results['error']}"

    lines: list[str] = []
    lines.append("━━━ 禅让大典 ━━━")
    lines.append("")
    lines.append(results.get("ceremony_text", ""))
    lines.append("")

    # 忠诚度变化汇总
    loyalty_changes = results.get("loyalty_changes", [])
    if loyalty_changes:
        lines.append("━━━ 朝臣忠诚度变化 ━━━")
        lines.append("")

        up_count = sum(1 for lc in loyalty_changes if lc["new"] > lc["old"])
        down_count = sum(1 for lc in loyalty_changes if lc["new"] < lc["old"])
        lines.append(f"共 {len(loyalty_changes)} 位大臣受影响，{up_count} 人上升，{down_count} 人下降。")
        lines.append("")

        # 显示变化最大的前 8 位
        for lc in loyalty_changes[:8]:
            arrow = "↑" if lc["new"] > lc["old"] else "↓" if lc["new"] < lc["old"] else "→"
            lines.append(f"  {arrow} {lc['name']}（{lc['role']}）：{lc['old']} → {lc['new']}")

        if len(loyalty_changes) > 8:
            lines.append(f"  ... 其余 {len(loyalty_changes) - 8} 人详见存档。")
        lines.append("")

    # 警告
    warnings = results.get("warnings", [])
    if warnings:
        lines.append("━━━ 需关注事项 ━━━")
        lines.append("")
        for w in warnings:
            lines.append(f"  {w}")
        lines.append("")

    # 新朝展望
    lines.append("━━━ 新朝展望 ━━━")
    lines.append("")
    new_emperor = results.get("new_emperor", "新君")
    old_emperor = results.get("retired_emperor", "先帝")
    gen = results.get("generation", 1)
    lines.append(f"  {new_emperor}即位，改元新纪。这是本朝第 {gen} 代皇帝。")
    lines.append(f"  {old_emperor}退居太上皇宫，颐养天年。")
    lines.append("")
    lines.append("  新君年少，朝中老臣或有不臣之心。陛下需：")
    lines.append("  1. 通过御书房召见大臣，了解各方态度，巩固君臣关系。")
    lines.append("  2. 关注忠诚度下降幅度大的大臣，适时给予恩赏或敲打。")
    lines.append("  3. 若志向为「培养明君」，请确保禅让后 5 回合内国家稳定（无财政崩溃、无重臣叛变、无派系坐大）。")
    lines.append("  4. 新皇的精力值已恢复至 5/5，可全力投入朝政。")
    lines.append("")

    lines.append("━━━━━━━━━━━━━━━━━━━━")

    return "\n".join(lines)

"""
皇帝模拟器 —— 初始游戏数据
12 个预设人物卡（兜底模板）+ 名字池 + 官职模板 + 动态生成器
"""

import random
from .models import (
    Character, Faction, CharacterRelation, AIBehaviorParams,
    Gender, CharacterRole,
)


# ══════════════════════════════════════════════════════════════
# 名字池
# ══════════════════════════════════════════════════════════════

_SURNAMES = [
    "张", "李", "王", "刘", "陈", "杨", "赵", "黄", "周", "吴",
    "徐", "孙", "胡", "朱", "高", "林", "何", "郭", "马", "罗",
    "梁", "宋", "郑", "谢", "韩", "唐", "冯", "于", "董", "萧",
    "程", "曹", "袁", "邓", "许", "傅", "沈", "曾", "彭", "吕",
    "苏", "卢", "蒋", "蔡", "贾", "丁", "魏", "薛", "叶", "阎",
]

_GIVEN_MALE = [
    "文远", "明德", "承志", "守正", "景行", "弘毅", "克明",
    "维翰", "秉文", "德润", "光烈", "崇礼", "延庆", "启瑞",
    "绍祖", "修文", "泰和", "致远", "思齐", "存诚", "怀瑾",
    "世安", "廷玉", "文昌", "景桓", "伯安", "子敬", "元直",
    "子衡", "仲达", "叔和", "季通", "彦升", "公明", "君实",
]

_GIVEN_FEMALE = [
    "婉清", "淑宁", "昭阳", "灵犀", "蕙质", "兰心",
    "月华", "星遥", "宁和", "瑾瑜", "瑶光", "云裳",
    "静姝", "芷若", "若兰", "玉兰", "秀英", "慧娘",
    "素心", "妙音", "碧落", "琼华", "明珠", "芳华",
]

_GIVEN_EUNUCH = [
    "王忠", "李福", "张顺", "刘安", "陈喜", "高寿",
    "德全", "进忠", "福来", "如意", "小安子", "春喜",
]


def _random_name(gender: str, used_names: list[str] = None) -> str:
    """随机生成中文名字（姓+名），避免重复"""
    used = set(used_names) if used_names else set()
    if gender == "男":
        pool = _GIVEN_MALE
    elif gender == "女":
        pool = _GIVEN_FEMALE
    else:
        pool = _GIVEN_EUNUCH

    for _ in range(200):
        surname = random.choice(_SURNAMES)
        given = random.choice(pool)
        full = surname + given
        if full not in used:
            return full

    # 兜底：加随机后缀
    surname = random.choice(_SURNAMES)
    given = random.choice(pool)
    return f"{surname}{given}{random.randint(1, 99)}"


# ══════════════════════════════════════════════════════════════
# 中央官职模板
# ══════════════════════════════════════════════════════════════

CENTRAL_POSTS = [
    {"title": "首辅大学士", "rank": 1, "max_holders": 1, "faction_weight": {"清流派": 3, "帝党": 2}},
    {"title": "吏部尚书", "rank": 2, "max_holders": 1, "faction_weight": {"清流派": 2, "外戚派": 2}},
    {"title": "户部尚书", "rank": 2, "max_holders": 1, "faction_weight": {"清流派": 3}},
    {"title": "兵部尚书", "rank": 2, "max_holders": 1, "faction_weight": {"军功派": 3}},
    {"title": "礼部尚书", "rank": 2, "max_holders": 1, "faction_weight": {"清流派": 3}},
    {"title": "工部尚书", "rank": 2, "max_holders": 1, "faction_weight": {"军功派": 1, "清流派": 1}},
    {"title": "刑部尚书", "rank": 2, "max_holders": 1, "faction_weight": {"清流派": 2}},
    {"title": "大学士", "rank": 3, "max_holders": 4, "faction_weight": {"清流派": 2, "帝党": 1}},
    {"title": "侍郎", "rank": 4, "max_holders": 8, "faction_weight": {}},
    {"title": "御史", "rank": 5, "max_holders": 6, "faction_weight": {"清流派": 2}},
    {"title": "翰林学士", "rank": 5, "max_holders": 4, "faction_weight": {"清流派": 2}},
]

REGIONAL_CIVIL_POSTS = [
    {"title": "巡抚", "rank": 4},
    {"title": "布政使", "rank": 5},
    {"title": "知府", "rank": 6},
    {"title": "知州", "rank": 7},
]

REGIONAL_MILITARY_POSTS = [
    {"title": "总兵", "rank": 4},
    {"title": "副将", "rank": 5},
    {"title": "参将", "rank": 6},
    {"title": "守备", "rank": 7},
]

CONSORT_TITLES = [
    "贵妃", "妃", "嫔", "贵人", "常在", "答应",
]

# 八大区域
REGION_NAMES = ["江南", "中原", "西北", "西南", "湖广", "山东", "巴蜀", "塞北"]


# ══════════════════════════════════════════════════════════════
# 预设人物卡模板（从旧 12 人抽取结构，用于兜底生成参考）
# ══════════════════════════════════════════════════════════════

_PERSONALITY_POOLS = {
    "清流派": [
        ["刚正不阿", "老成持重", "门生遍朝野"],
        ["温和谨慎", "知书达理", "深藏不露"],
        ["精于计算", "沉默寡言", "廉洁自律"],
        ["迂腐守旧", "一丝不苟", "重视名节"],
        ["博学多才", "清高孤傲", "不慕名利"],
        ["勤勉务实", "明察秋毫", "不偏不倚"],
    ],
    "军功派": [
        ["性格刚烈", "粗中有细", "重情重义"],
        ["勇武过人", "治军严整", "忠心耿耿"],
        ["胆识超群", "豪爽直率", "身先士卒"],
        ["沉稳务实", "善于用奇", "百折不挠"],
    ],
    "外戚派": [
        ["圆滑世故", "善于钻营", "贪财好权"],
        ["精明强干", "八面玲珑", "野心勃勃"],
        ["骄奢跋扈", "目中无人", "倚仗权势"],
    ],
    "帝党": [
        ["忠诚不二", "谨慎小心", "唯命是从"],
        ["年轻有为", "锐意进取", "忠心可嘉"],
    ],
    "内廷": [
        ["忠诚", "细心", "谨慎", "八面玲珑"],
        ["机敏", "深沉", "善于察言观色"],
    ],
}

_BACKGROUND_POOL = {
    "清流派": ["科举进士，寒门出身", "书香门第，科举榜眼", "三代翰林，家学渊源", "进士出身，官宦世家"],
    "军功派": ["将门世家，行伍出身", "边军宿将，屡立战功", "工匠世家，由军功派举荐入朝", "世袭指挥使，弓马娴熟"],
    "外戚派": ["名门望族，太后之侄", "皇亲国戚，倚仗后宫关系", "世家大族，与皇室联姻"],
    "帝党": ["皇帝潜邸旧臣", "由皇帝亲自提拔", "近侍出身，得皇帝信任"],
    "内廷": ["自幼入宫，伺候多年", "先帝最信任的内侍"],
}

_CORE_GOAL_POOL = {
    "清流派": [
        "维护清流派的地位，确保朝政清明",
        "管好分内之事，不辜负寒门出身的清白名声",
        "维护礼法制度的尊严",
    ],
    "军功派": [
        "为军方争取更多军费和话语权",
        "搞好实务，用实绩证明自己的价值",
    ],
    "外戚派": [
        "利用家族关系扩大势力，争取更多官职",
        "维护家族利益，确保皇帝不脱离影响范围",
    ],
    "帝党": [
        "辅佐皇帝，制衡各派系",
        "做皇帝最可靠的亲信",
    ],
    "内廷": [
        "确保皇帝的绝对信任，做皇帝最可靠的耳目",
        "保持皇帝对自己的信任，维护内廷地位",
    ],
}


# ══════════════════════════════════════════════════════════════
# 创建固定派系（不变）
# ══════════════════════════════════════════════════════════════

def create_initial_factions() -> list[Faction]:
    """创建 5 个初始派系。成员 ID 在新游戏生成人物后动态分配。"""
    return [
        Faction(
            id=1, name="清流派",
            description="科举出身的文官集团，主张以文治国，反对武功滥赏，重视礼法和制度",
            power_value=65.0, cohesion=0.9,
            core_interests="维护文官体系和科举制度，控制朝堂话语权",
            member_ids=[],
        ),
        Faction(
            id=2, name="军功派",
            description="以武将和边疆统帅为核心的势力，要求增加军费，重视军功封赏",
            power_value=45.0, cohesion=0.85,
            core_interests="增加军费、保障武将地位、防止文官过度干预军事",
            member_ids=[],
        ),
        Faction(
            id=3, name="外戚派",
            description="太后及皇后的亲属势力，利用与皇室的姻亲关系谋取政治利益",
            power_value=40.0, cohesion=0.7,
            core_interests="为家族成员争取官职和特权，扩大外戚影响力",
            member_ids=[],
        ),
        Faction(
            id=4, name="帝党",
            description="直接效忠于皇帝的近臣和亲信，核心利益是维护皇权、打压其他派系",
            power_value=20.0, cohesion=0.95,
            core_interests="维护皇帝权威，制衡各派系力量",
            member_ids=[],
        ),
        Faction(
            id=5, name="内廷",
            description="以司礼监为首的宦官势力，负责宫廷内务和情报网络，权力完全来源于皇帝",
            power_value=15.0, cohesion=1.0,
            core_interests="保持皇帝对他们的信任，维护内廷在情报和宫务上的垄断地位",
            member_ids=[],
        ),
    ]


# ══════════════════════════════════════════════════════════════
# 动态关系生成
# ══════════════════════════════════════════════════════════════

def generate_relations(characters: list[Character], factions: list[Faction]) -> list[CharacterRelation]:
    """
    根据人物派系和家族关系自动生成初始关系网。
    规则：
    - 同派系核心人物为 ally（强度 50-70）
    - 清流派 vs 军功派核心人物为 enemy（强度 50-70）
    - 后妃与其父兄为 family 关系
    - 外戚派 vs 清流派为 enemy
    """
    relations = []
    rid = 0
    char_map = {c.id: c for c in characters}

    # 同派系盟友
    faction_members = {}
    for c in characters:
        if c.faction and c.role in (CharacterRole.MINISTER,):
            faction_members.setdefault(c.faction, []).append(c)

    for fname, members in faction_members.items():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                rid += 1
                relations.append(CharacterRelation(
                    id=rid, character_id=members[i].id, target_id=members[j].id,
                    relation_type="ally", strength=random.randint(50, 70),
                ))

    # 派系对立（清流派 vs 军功派核心人物）
    qingliu = faction_members.get("清流派", [])[:2]
    jungong = faction_members.get("军功派", [])[:2]
    for q in qingliu:
        for j in jungong:
            rid += 1
            relations.append(CharacterRelation(
                id=rid, character_id=q.id, target_id=j.id,
                relation_type="enemy", strength=random.randint(50, 70),
            ))

    # 外戚派 vs 清流派
    waiqi = faction_members.get("外戚派", [])[:2]
    for w in waiqi:
        for q in qingliu[:2]:
            rid += 1
            relations.append(CharacterRelation(
                id=rid, character_id=w.id, target_id=q.id,
                relation_type="enemy", strength=random.randint(40, 60),
            ))

    # 家族关系（从 family_connections 自动生成）
    for c in characters:
        for fc in c.family_connections:
            target_id = fc.get("character_id", 0)
            if target_id and target_id in char_map:
                rid += 1
                relations.append(CharacterRelation(
                    id=rid, character_id=c.id, target_id=target_id,
                    relation_type="family", strength=80,
                ))

    return relations


# ══════════════════════════════════════════════════════════════
# 兜底模板生成器（LLM 不可用时）
# ══════════════════════════════════════════════════════════════

def _make_ai_params(faction: str, role: CharacterRole) -> AIBehaviorParams:
    """根据派系和角色类型构建 AI 行为参数"""
    faction = faction if faction in _CORE_GOAL_POOL else "清流派"

    if role == CharacterRole.EUNUCH or faction == "内廷":
        pool = _CORE_GOAL_POOL["内廷"]
    else:
        pool = _CORE_GOAL_POOL.get(faction, _CORE_GOAL_POOL["清流派"])

    return AIBehaviorParams(
        core_goal=random.choice(pool),
        current_concerns="新君即位，时局未定，需观望形势",
        attitude_to_emperor="谨慎观察新君的作为，暂持观望态度",
        speech_style="言辞恭敬，但话中有话" if faction != "军功派" else "直来直去，不讲虚礼",
    )


def _random_personality(faction: str) -> list[str]:
    pool = _PERSONALITY_POOLS.get(faction, _PERSONALITY_POOLS["清流派"])
    return random.choice(pool)


def _random_background(faction: str) -> str:
    pool = _BACKGROUND_POOL.get(faction, _BACKGROUND_POOL["清流派"])
    return random.choice(pool)


def _assign_rank_and_title(role: CharacterRole, index: int) -> tuple[int, str]:
    """根据角色类型和批次索引分配品级和官衔"""
    if role == CharacterRole.MINISTER:
        if index < len(CENTRAL_POSTS):
            post = CENTRAL_POSTS[index]
            return post["rank"], post["title"]
        else:
            return random.randint(5, 7), random.choice(["主事", "郎中", "员外郎", "给事中"])
    elif role == CharacterRole.REGIONAL_CIVIL:
        post = random.choice(REGIONAL_CIVIL_POSTS)
        return post["rank"], post["title"]
    elif role == CharacterRole.REGIONAL_MILITARY:
        post = random.choice(REGIONAL_MILITARY_POSTS)
        return post["rank"], post["title"]
    elif role == CharacterRole.EMPRESS:
        return 0, "皇后"
    elif role == CharacterRole.CONSORT:
        return 0, random.choice(CONSORT_TITLES)
    elif role == CharacterRole.EMPRESS_DOWAGER:
        return 0, "太后"
    elif role == CharacterRole.EUNUCH:
        return 0, random.choice(["司礼监掌印太监", "御前总管", "东厂提督"])
    return 3, ""


def _pick_faction_for_role(role: CharacterRole) -> str:
    """根据角色类型随机选择一个合理的派系"""
    if role == CharacterRole.MINISTER:
        return random.choice(["清流派", "清流派", "军功派", "外戚派", "帝党"])
    elif role == CharacterRole.REGIONAL_CIVIL:
        return random.choice(["清流派", "清流派", "帝党", "外戚派"])
    elif role == CharacterRole.REGIONAL_MILITARY:
        return random.choice(["军功派", "军功派", "帝党"])
    elif role == CharacterRole.EMPRESS:
        return random.choice(["清流派", "外戚派", "军功派"])
    elif role == CharacterRole.CONSORT:
        return random.choice(["清流派", "军功派", "外戚派", "帝党"])
    elif role == CharacterRole.EMPRESS_DOWAGER:
        return "外戚派"
    elif role == CharacterRole.EUNUCH:
        return "内廷"
    return "帝党"


def generate_fallback_characters(
    count: int,
    role_type: str,
    existing_names: list[str] = None,
    start_id: int = 100,
) -> list[Character]:
    """
    规则兜底：批量生成人物。

    role_type: 'central' | 'regional' | 'harem'
    """
    used = list(existing_names) if existing_names else []
    characters = []
    fid = start_id

    if role_type == "central":
        roles = [CharacterRole.MINISTER] * count
    elif role_type == "regional":
        half_civil = count // 2
        roles = [CharacterRole.REGIONAL_CIVIL] * half_civil + \
                [CharacterRole.REGIONAL_MILITARY] * (count - half_civil)
    elif role_type == "harem":
        # 1 皇后 + 4-6 妃嫔 + 1 太后 + 1 太监
        roles = [CharacterRole.EMPRESS]
        roles += [CharacterRole.CONSORT] * max(0, count - 3)
        roles += [CharacterRole.EMPRESS_DOWAGER, CharacterRole.EUNUCH]

    for i, role in enumerate(roles):
        gender = Gender.FEMALE if role.value.startswith("后") or role.value.startswith("妃") or \
                  role == CharacterRole.EMPRESS or role == CharacterRole.CONSORT or \
                  role == CharacterRole.EMPRESS_DOWAGER or role == CharacterRole.PRINCESS \
                  else Gender.MALE

        name = _random_name(gender.value, used)
        used.append(name)

        faction = _pick_faction_for_role(role)
        rank, title = _assign_rank_and_title(role, i)

        is_central = role in (CharacterRole.MINISTER, CharacterRole.EUNUCH,
                              CharacterRole.EMPRESS_DOWAGER)

        # 区域分配
        region = ""
        if role in (CharacterRole.REGIONAL_CIVIL, CharacterRole.REGIONAL_MILITARY):
            region = REGION_NAMES[i % len(REGION_NAMES)]

        # 数值随机化
        ability = random.choices([3, 4, 5, 6, 7, 8, 9], weights=[1, 2, 3, 4, 3, 2, 1])[0]
        loyalty = random.randint(40, 75)
        affection = random.randint(40, 70)
        influence = random.randint(10, 40) if rank <= 3 else random.randint(5, 20)

        characters.append(Character(
            id=0,
            name=name,
            gender=gender,
            age=random.randint(25, 60),
            role=role,
            title=title,
            background=_random_background(faction),
            faction=faction,
            personality=_random_personality(faction),
            loyalty=loyalty,
            affection=affection,
            ability=ability,
            influence=influence,
            rank=rank,
            region=region,
            is_central_official=is_central,
            is_favored=False,
            months_in_palace=0,
            generated_by_ai=False,
            turn_created=0,
            ai_params=_make_ai_params(faction, role),
            facts_ledger=[],
        ))
        fid += 1

    return characters


# ══════════════════════════════════════════════════════════════
# 保留旧版 12 人创建函数（供参考，不再被 new_game 直接调用）
# ══════════════════════════════════════════════════════════════

def create_initial_characters() -> list[Character]:
    """
    旧版：创建 12 个预设人物。
    仅在新游戏 LLM 完全不可用 + 兜底生成也失败时作为终极回退。
    """
    characters = []

    # ── 1. 张廷玉 | 首辅大学士 | 清流派 ──
    characters.append(Character(
        id=1, name="张廷玉", gender=Gender.MALE, age=62,
        role=CharacterRole.MINISTER,
        title="首辅大学士", background="科举进士，三朝元老",
        faction="清流派",
        personality=["刚正不阿", "老成持重", "门生遍朝野"],
        loyalty=65, affection=50, ability=9, influence=75,
        rank=1,
        ai_params=AIBehaviorParams(
            core_goal="维护清流派的地位，确保朝政清明",
            current_concerns="新君年轻，担心外戚和军功派趁机做大",
            attitude_to_emperor="谨慎的忠诚——你是先帝指定的继承人，但你需要证明自己配得上这个位置",
            speech_style="引经据典，说话慢而有力，每句话都像在写奏折",
        ),
        facts_ledger=["先帝在位二十三年，临终托孤于你",
                      "萧景桓与他政见不合多年",
                      "门生遍布六部及地方，消息灵通"],
    ))

    # ── 2. 萧景桓 | 兵部尚书 | 军功派 ──
    characters.append(Character(
        id=2, name="萧景桓", gender=Gender.MALE, age=47,
        role=CharacterRole.MINISTER,
        title="兵部尚书", background="将门世家，行伍出身",
        faction="军功派",
        personality=["性格刚烈", "粗中有细", "重情重义"],
        loyalty=55, affection=45, ability=8, influence=60,
        rank=2,
        ai_params=AIBehaviorParams(
            core_goal="为军方争取更多军费和话语权，压制文官对军事的干涉",
            current_concerns="北境边防吃紧，奏请增兵但被清流派以国库为由阻挠",
            attitude_to_emperor="观察中——你对军方的态度将决定他对你的态度",
            speech_style="直来直去，不懂弯弯绕，偶尔因直言犯上而自觉失言",
        ),
        facts_ledger=["曾率军平定西南叛乱，军功赫赫",
                      "女儿萧氏为德妃",
                      "与张廷玉政见不合多年"],
        family_connections=[
            {"character_id": 10, "relation": "女儿", "name": "德妃萧氏"},
        ],
    ))

    # ── 3. 沈衡 | 大学士 | 清流派 ──
    characters.append(Character(
        id=3, name="沈衡", gender=Gender.MALE, age=58,
        role=CharacterRole.MINISTER,
        title="大学士", background="科举榜眼，书香门第",
        faction="清流派",
        personality=["温和谨慎", "知书达理", "深藏不露"],
        loyalty=70, affection=60, ability=7, influence=55,
        rank=3,
        ai_params=AIBehaviorParams(
            core_goal="保护女儿沈皇后的地位，同时维护清流派的整体利益",
            current_concerns="女儿入宫三年无所出，在太后面前处境微妙",
            attitude_to_emperor="你是他的女婿，也是他的君主——这个双重身份让他的忠诚和私心常常交织",
            speech_style="措辞文雅，从不直接冒犯任何人，但话里藏着深意",
        ),
        facts_ledger=["女儿沈氏为皇后",
                      "与张廷玉同属清流派，但并非事事一致",
                      "在江南有深厚的家族根基"],
        family_connections=[
            {"character_id": 9, "relation": "女儿", "name": "皇后沈氏"},
        ],
    ))

    # ── 4. 刘文昌 | 吏部尚书 | 外戚派 ──
    characters.append(Character(
        id=4, name="刘文昌", gender=Gender.MALE, age=52,
        role=CharacterRole.MINISTER,
        title="吏部尚书", background="名门望族，太后之侄",
        faction="外戚派",
        personality=["圆滑世故", "善于钻营", "贪财好权"],
        loyalty=40, affection=45, ability=6, influence=50,
        rank=2,
        ai_params=AIBehaviorParams(
            core_goal="利用太后关系扩大外戚势力，为自己家族争取更多官职",
            current_concerns="想把自己的儿子安排进户部，需要皇帝点头",
            attitude_to_emperor="表面的恭敬，内心的算计——你在位一天，他就能捞一天好处",
            speech_style="说话滴水不漏，最喜欢说'此举于国于民皆为幸事'，你永远不知道他真实想法",
        ),
        facts_ledger=["崇庆太后的侄子",
                      "掌控吏部多年，门生故吏众多",
                      "在外戚派中有举足轻重的地位"],
        family_connections=[
            {"character_id": 8, "relation": "姑母", "name": "崇庆太后"},
        ],
    ))

    # ── 5. 赵谦 | 户部尚书 | 清流派 ──
    characters.append(Character(
        id=5, name="赵谦", gender=Gender.MALE, age=45,
        role=CharacterRole.MINISTER,
        title="户部尚书", background="科举进士，寒门出身",
        faction="清流派",
        personality=["精于计算", "沉默寡言", "廉洁自律"],
        loyalty=60, affection=50, ability=8, influence=40,
        rank=2,
        ai_params=AIBehaviorParams(
            core_goal="管好国库，确保收支平衡，不辜负寒门出身的清白名声",
            current_concerns="国库虽然尚可，但军费开支和宫廷开销逐年增长，忧心忡忡",
            attitude_to_emperor="希望皇帝能体恤民力，不要大兴土木或穷兵黩武",
            speech_style="喜欢用数字说话，奏报中总是列出精确的收支明细",
        ),
        facts_ledger=["寒门出身，靠真才实学做到户部尚书",
                      "对财政数字极为敏感，无人能在账目上糊弄他"],
    ))

    # ── 6. 周世安 | 礼部尚书 | 清流派 ──
    characters.append(Character(
        id=6, name="周世安", gender=Gender.MALE, age=55,
        role=CharacterRole.MINISTER,
        title="礼部尚书", background="科举进士，世代书香",
        faction="清流派",
        personality=["迂腐守旧", "一丝不苟", "重视名节"],
        loyalty=65, affection=55, ability=5, influence=35,
        rank=2,
        ai_params=AIBehaviorParams(
            core_goal="维护礼法制度的尊严，确保一切程序符合祖制",
            current_concerns="新君即位，各项典礼和祭祀需要按规矩办妥",
            attitude_to_emperor="只要皇帝不违背礼法和祖制，他就忠诚不二",
            speech_style="三句话不离'礼法''祖制''成例'，对任何创新都保持警惕",
        ),
        facts_ledger=["女儿周氏为贤妃",
                      "对任何违背传统的事都持反对态度"],
        family_connections=[
            {"character_id": 11, "relation": "女儿", "name": "贤妃周氏"},
        ],
    ))

    # ── 7. 马援 | 工部尚书 | 军功派 ──
    characters.append(Character(
        id=7, name="马援", gender=Gender.MALE, age=50,
        role=CharacterRole.MINISTER,
        title="工部尚书", background="工匠世家，由军功派举荐入朝",
        faction="军功派",
        personality=["实干", "不善言辞", "吃苦耐劳"],
        loyalty=55, affection=50, ability=7, influence=30,
        rank=2,
        ai_params=AIBehaviorParams(
            core_goal="搞好水利和城防工程，用实绩证明自己的价值",
            current_concerns="黄河沿岸堤防年久失修，需要拨款修缮",
            attitude_to_emperor="只要你是个肯干事的皇帝，他就跟你干",
            speech_style="不善辞令，说话简短直接，但提及工程细节时能说上半天",
        ),
        facts_ledger=["从最底层工匠做到尚书，全凭实干",
                      "与萧景桓关系密切，同属军功派"],
    ))

    # ── 8. 崇庆太后 ──
    characters.append(Character(
        id=8, name="崇庆太后", gender=Gender.FEMALE, age=55,
        role=CharacterRole.EMPRESS_DOWAGER,
        title="太后", background="名门望族，先帝皇后",
        faction="外戚派",
        personality=["强势", "护短", "精明", "爱子心切"],
        loyalty=80, affection=85, ability=7, influence=70,
        rank=0,
        ai_params=AIBehaviorParams(
            core_goal="维护家族利益，确保皇帝不脱离她的影响范围",
            current_concerns="担心新君年少气盛，所做的决策不够成熟，需要她来把关",
            attitude_to_emperor="你是她的亲儿子，她爱你，但她也习惯了控制一切",
            speech_style="对皇帝说话时慈爱与威严并存，对其他人的话不容置疑",
        ),
        facts_ledger=["先帝的正宫皇后，在先帝晚年实际参与朝政",
                      "侄子刘文昌是吏部尚书",
                      "对沈皇后三年无所出一事颇有微词"],
        family_connections=[
            {"character_id": 4, "relation": "侄子", "name": "刘文昌"},
        ],
    ))

    # ── 9. 皇后沈氏 ──
    characters.append(Character(
        id=9, name="沈皇后", gender=Gender.FEMALE, age=23,
        role=CharacterRole.EMPRESS,
        title="皇后", background="大学士沈衡之女，书香门第",
        faction="清流派",
        personality=["知书达理", "温婉端庄", "心思细腻"],
        loyalty=85, affection=75, ability=6, influence=35,
        rank=0,
        ai_params=AIBehaviorParams(
            core_goal="诞下皇子以巩固后位，同时在不惹怒太后的前提下关心皇帝",
            current_concerns="入宫三年无所出，在太后面前处境微妙，内心焦虑",
            attitude_to_emperor="发自内心地敬爱你，但她的家族身份让她偶尔身不由己",
            speech_style="说话轻柔而有分寸，从不在公开场合失态，私下与皇帝相处时才会流露真实情感",
        ),
        facts_ledger=["先帝指婚的正妻",
                      "父亲沈衡是大学士",
                      "入宫三年，尚未生育"],
        family_connections=[
            {"character_id": 3, "relation": "父亲", "name": "沈衡"},
        ],
    ))

    # ── 10. 德妃萧氏 ──
    characters.append(Character(
        id=10, name="德妃萧氏", gender=Gender.FEMALE, age=21,
        role=CharacterRole.CONSORT,
        title="德妃", background="将门世家，兵部尚书萧景桓之女",
        faction="军功派",
        personality=["活泼外向", "爽朗大方", "偶尔任性"],
        loyalty=70, affection=65, ability=5, influence=25,
        rank=0,
        ai_params=AIBehaviorParams(
            core_goal="获得皇帝的专宠，为父亲在朝中争取更多话语权",
            current_concerns="父亲最近在朝堂上屡次被清流派驳斥，想让皇帝多偏袒父亲一些",
            attitude_to_emperor="她真心喜欢你——不只是因为你是皇帝，而是觉得你和她父亲一样是个有血性的人",
            speech_style="说话爽快，不像其他后妃那样拐弯抹角，偶尔会说出不符合宫廷礼仪的直白话",
        ),
        facts_ledger=["父亲萧景桓是兵部尚书",
                      "从小在将门长大，骑射皆通"],
        family_connections=[
            {"character_id": 2, "relation": "父亲", "name": "萧景桓"},
        ],
    ))

    # ── 11. 贤妃周氏 ──
    characters.append(Character(
        id=11, name="贤妃周氏", gender=Gender.FEMALE, age=24,
        role=CharacterRole.CONSORT,
        title="贤妃", background="礼部尚书周世安之女",
        faction="清流派",
        personality=["温婉内敛", "知书达理", "心思深沉"],
        loyalty=75, affection=60, ability=6, influence=20,
        rank=0,
        ai_params=AIBehaviorParams(
            core_goal="在宫中站稳脚跟，暗中帮助父亲和清流派",
            current_concerns="觉得自己不如德妃受宠，在寻找更巧妙的争宠方式",
            attitude_to_emperor="恭敬中带着期待——她希望你能看到她的好，不只是因为她是周世安的女儿",
            speech_style="说话轻柔而有礼，从不说伤人的话，但你总觉得她有些话没说出来",
        ),
        facts_ledger=["父亲周世安是礼部尚书",
                      "自小饱读诗书，琴棋书画皆通"],
        family_connections=[
            {"character_id": 6, "relation": "父亲", "name": "周世安"},
        ],
    ))

    # ── 12. 王忠 | 司礼监掌印太监 ──
    characters.append(Character(
        id=12, name="王忠", gender=Gender.MALE, age=38,
        role=CharacterRole.EUNUCH,
        title="司礼监掌印太监", background="自幼入宫，伺候先帝二十余年",
        faction="内廷",
        personality=["忠诚", "细心", "谨慎", "八面玲珑"],
        loyalty=90, affection=85, ability=8, influence=40,
        is_eunuch=True, rank=0,
        ai_params=AIBehaviorParams(
            core_goal="确保皇帝的绝对信任，维护内廷的运转，做皇帝最可靠的耳目",
            current_concerns="朝中新旧交替，需要帮皇帝尽快掌握各方情报",
            attitude_to_emperor="你是他唯一的主子。太监的一切权力都来自皇帝的信任——他比任何人都明白这一点",
            speech_style="低声细语，从不张扬，汇报事情时不带个人情绪，只说事实",
        ),
        facts_ledger=["先帝最信任的内侍",
                      "掌管内廷所有眼线和东厂",
                      "所有人的秘密他都知道一些，但从不说多余的话"],
    ))

    return characters


def create_initial_relations() -> list[CharacterRelation]:
    """
    旧版：创建固定初始关系。
    仅在新游戏完全回退到旧 12 人时使用。
    """
    relations = [
        CharacterRelation(id=1, character_id=1, target_id=2,
                          relation_type="enemy", strength=70),
        CharacterRelation(id=2, character_id=3, target_id=4,
                          relation_type="enemy", strength=50),
        CharacterRelation(id=3, character_id=1, target_id=3,
                          relation_type="ally", strength=60),
        CharacterRelation(id=4, character_id=1, target_id=5,
                          relation_type="ally", strength=55),
        CharacterRelation(id=5, character_id=2, target_id=7,
                          relation_type="ally", strength=65),
    ]
    return relations

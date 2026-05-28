"""
皇帝模拟器 —— 子嗣系统
皇子/公主的生成、教育、成年、竞争与册立
"""

import random
from typing import Optional
from .models import Character, GameState, CharacterRole, Gender, AIBehaviorParams


# ══════════════════════════════════════════════════════════════
# 名字池
# ══════════════════════════════════════════════════════════════

_PRINCE_NAMES = [
    "承乾", "明德", "文远", "武安", "怀瑾", "弘毅",
    "允文", "克明", "思齐", "致远", "景行", "泰和",
    "延庆", "启瑞", "绍祖", "修文", "景明", "维翰",
    "秉文", "德润", "存诚", "守正", "光烈", "崇礼",
]

_PRINCESS_NAMES = [
    "婉清", "淑宁", "昭阳", "灵犀", "蕙质", "兰心",
    "月华", "星遥", "宁和", "瑾瑜", "瑶光", "云裳",
    "静姝", "芷若", "若兰",
]


def _normalize_gender(gender) -> str:
    """将各种性别表示统一为 '男' 或 '女'"""
    if isinstance(gender, Gender):
        return gender.value
    if isinstance(gender, str):
        if gender in ("男", "male", "Male", "MALE"):
            return "男"
        if gender in ("女", "female", "Female", "FEMALE"):
            return "女"
    return "男"  # 默认


def generate_child_name(gender, used_names: list[str] = None) -> str:
    """根据性别随机生成名字，避免与已用名字重复。"""
    g = _normalize_gender(gender)
    pool = _PRINCE_NAMES if g == "男" else _PRINCESS_NAMES
    if used_names:
        available = [n for n in pool if n not in used_names]
        if available:
            return random.choice(available)
        # 名字池耗尽时，给原名加序号
        base = random.choice(pool)
        idx = 2
        while f"{base}{idx}" in used_names:
            idx += 1
        return f"{base}{idx}"
    return random.choice(pool)


# ══════════════════════════════════════════════════════════════
# 新生儿创建
# ══════════════════════════════════════════════════════════════

def create_newborn(
    round_number: int,
    mother: Character,
    emperor_name: str,
    child_name: str,
    gender,
) -> Character:
    """
    创建新生儿人物卡。
    id=0 由调用方在 insert 后获得真实 ID。
    gender 接受 Gender 枚举、'男'/'女'、'male'/'female'
    """
    is_male = (_normalize_gender(gender) == "男")
    role = CharacterRole.PRINCE if is_male else CharacterRole.PRINCESS

    family = [
        {"character_id": mother.id, "relation": "母妃", "name": mother.name},
        {"character_id": 0, "relation": "父皇", "name": emperor_name},
    ]

    return Character(
        id=0,
        name=child_name,
        gender=Gender.MALE if is_male else Gender.FEMALE,
        age=0,
        role=role,
        title="",
        background=f"{emperor_name}与{mother.name}所出",
        faction="帝党",
        personality=[],
        loyalty=100,
        affection=100,
        ability=1,
        influence=0,
        is_alive=True,
        is_emperor=False,
        is_eunuch=False,
        is_pregnant=False,
        pregnancy_rounds=0,
        pregnancy_required=0,
        parent_id=mother.id,
        is_adult=False,
        education_type="",
        education_progress=0,
        personality_trait="",
        faction_tendency="",
        is_heir=False,
        birth_round=round_number,
        family_connections=family,
        ai_params=AIBehaviorParams(
            core_goal="健康快乐地成长",
            current_concerns="尚在襁褓之中",
            attitude_to_emperor="父皇是天下最伟大的人",
            speech_style="呀呀学语",
        ),
    )


# ══════════════════════════════════════════════════════════════
# 教育系统
# ══════════════════════════════════════════════════════════════

_EDUCATION_OPTIONS = {
    "帝王之学": {
        "description": "由太傅亲授经史子集、帝王心术与治国方略，为继承大统做准备。",
        "effect_ability": 3,
        "effect_loyalty": 2,
        "focus": "全面治国",
    },
    "文治": {
        "description": "修习四书五经、诗赋文章与理政之道，培养成一位文采斐然、治理有方的贤王。",
        "effect_ability": 2,
        "effect_loyalty": 1,
        "focus": "文官路线",
    },
    "武略": {
        "description": "学习兵法韬略、骑射武艺与军中调度，磨砺成一位能征善战、镇守边疆的将才。",
        "effect_ability": 2,
        "effect_loyalty": 1,
        "focus": "武将路线",
    },
    "放任": {
        "description": "皇子自由发展，由宫人和伴读陪同玩耍，不设课业约束。虽得天性自由，但可能荒废才能。",
        "effect_ability": 0,
        "effect_loyalty": -2,
        "focus": "自由发展",
    },
}


def get_education_options() -> dict:
    """返回四种教育方式的定义"""
    return dict(_EDUCATION_OPTIONS)


# ══════════════════════════════════════════════════════════════
# 性格池
# ══════════════════════════════════════════════════════════════

_EMPEROR_TRAITS = [
    "沉稳大气，喜怒不形于色，凡事三思而后行",
    "仁厚宽和，以德服人，视天下苍生为己任",
    "心思缜密，善察人心，于无声处听惊雷",
    "刚毅果决，遇事不拖沓，雷厉风行",
    "博学多才，通晓古今，常引经据典以喻当下",
    "胸有丘壑，目光长远，不为眼前小利所动",
    "精明强干，善用权术，恩威并施",
    "宽严相济，知人善任，群臣各尽其才",
    "清心寡欲，勤勉克己，以身作则",
    "志存高远，锐意进取，不满足于守成",
]

_CIVIL_TRAITS = [
    "文采斐然，出口成章，才思敏捷",
    "温文尔雅，谦逊有礼，待人接物得体大方",
    "好读经史，博闻强识，学问渊博",
    "清廉自守，不慕权贵，以文章报国",
    "心思细腻，善于揣摩上意，处事周全",
    "口才出众，辩才无碍，有理有据",
    "循规蹈矩，恪守礼法，举止端庄",
    "才情横溢，诗词歌赋样样精通",
]

_MARTIAL_TRAITS = [
    "勇武过人，力能扛鼎，胆识超群",
    "治军严整，令行禁止，将士用命",
    "胆大心细，战场上镇定自若，指挥若定",
    "豪爽直率，重义轻利，军中威望极高",
    "坚韧不拔，百折不挠，遇强则强",
    "机巧灵变，善于用奇，出奇制胜",
    "沉稳务实，不尚空谈，以实战论英雄",
    "体魄强健，骑射俱佳，身先士卒",
]

_FREE_TRAITS = [
    "天性自由，不受拘束，行事随心",
    "机敏聪慧，悟性极高，学什么都快",
    "沉默寡言，独自钻研，自有天地",
    "善于交际，左右逢源，结交甚广",
    "固执倔强，认定的事九头牛也拉不回",
    "懒散闲逸，不爱用功，但天资尚可",
    "心高气傲，不甘人后，处处争强",
    "多愁善感，情感丰富，易受触动",
    "深藏不露，外表平静如水，内心波涛汹涌",
    "好奇心强，凡事都想探个究竟",
]


def generate_prince_personality(child: Character) -> str:
    """根据教育类型生成皇子性格特质文本"""
    edu = child.education_type
    if edu == "帝王之学":
        return random.choice(_EMPEROR_TRAITS)
    elif edu == "文治":
        return random.choice(_CIVIL_TRAITS)
    elif edu == "武略":
        return random.choice(_MARTIAL_TRAITS)
    else:
        return random.choice(_FREE_TRAITS)


# ══════════════════════════════════════════════════════════════
# 教育进度推进
# ══════════════════════════════════════════════════════════════

_EDUCATION_COMPLETION_TEMPLATES = {
    "帝王之学": [
        "{name}在太傅的悉心教导下，对治国之道有了深刻见解，帝王气象初显。",
        "经过多年帝王之学的熏陶，{name}已能从容谈论天下大势，令群臣刮目相看。",
        "{name}研习历代兴衰，心中已有了一套自己的治国理念，令人期待。",
    ],
    "文治": [
        "{name}博览群书，满腹经纶，举手投足间已显儒雅风范。",
        "多年的文治教育让{name}才华横溢，文章诗词皆为一绝。",
        "{name}通晓经典，深谙为政之道，是一位不可多得的贤才。",
    ],
    "武略": [
        "{name}在校场上箭无虚发，兵法谋略更是烂熟于心。",
        "经过严苛的武略训练，{name}已是能文能武的一方将才。",
        "{name}精通战阵，临危不乱，颇有乃祖之风。",
    ],
    "放任": [
        "{name}天马行空，自由成长，有了属于自己的一套行事风格。",
        "虽无严格管束，{name}却在自由中摸索出了自己的道路。",
        "{name}的成长之路与众不同，却也自有其独特之处。",
    ],
}


def progress_child_education(child: Character) -> str:
    """
    每回合推进皇子教育进度。
    仅处理 6-15 岁已指定教育方式的皇子。
    返回描述文本（可能为空）。
    """
    # 只处理 6-15 岁、有教育方式的皇子
    if child.role != CharacterRole.PRINCE:
        return ""
    if child.age < 6 or child.age > 15:
        return ""
    if not child.education_type:
        return ""

    increment = random.randint(10, 15)
    child.education_progress = min(child.education_progress + increment, 100)

    if child.education_progress < 100:
        return ""

    # 教育完成，施加效果
    edu = child.education_type
    options = _EDUCATION_OPTIONS.get(edu, {})

    if edu == "帝王之学":
        child.ability = min(child.ability + 3, 10)
        child.loyalty = min(child.loyalty + 5, 100)
    elif edu == "文治":
        child.ability = min(child.ability + 2, 10)
        child.loyalty = min(child.loyalty + 3, 100)
    elif edu == "武略":
        child.ability = min(child.ability + 2, 10)
        child.loyalty = min(child.loyalty + 3, 100)
    else:  # 放任
        child.ability = min(child.ability + 1, 10)
        child.loyalty = max(child.loyalty - 2, 0)

    # 生成性格
    if not child.personality_trait:
        child.personality_trait = generate_prince_personality(child)

    templates = _EDUCATION_COMPLETION_TEMPLATES.get(edu, _EDUCATION_COMPLETION_TEMPLATES["放任"])
    return random.choice(templates).format(name=child.name)


# ══════════════════════════════════════════════════════════════
# 成年礼
# ══════════════════════════════════════════════════════════════

_COMING_OF_AGE_TEMPLATES = {
    "帝王之学": [
        "加冠礼成！{name}身着玄端，在太庙前接受百官朝贺。{trait}，满朝文武无不动容。",
        "{name}行冠礼于太庙，{trait}，先帝若在天有灵，当感欣慰。",
    ],
    "文治": [
        "{name}成年礼成，文采风流，{trait}。朝中文臣纷纷示好，引为同道。",
        "弱冠之年，{name}已是满腹经纶。{trait}，日后必为一代贤王。",
    ],
    "武略": [
        "{name}跨马弯弓，在校场完成成人礼。{trait}，军中将士一片欢呼。",
        "加冠之日，{name}在校场连中三箭，{trait}，军功派大臣们纷纷颔首。",
    ],
    "放任": [
        "{name}成年了。虽然没有特别出彩之处，但{trait}，也是个性情中人。",
        "冠礼从简，{name}显得云淡风轻。{trait}，自有其处世之道。",
    ],
}


def trigger_coming_of_age(child: Character, emperor: GameState) -> dict:
    """
    皇子成年礼。要求 age >= 16 且 is_adult == False。
    返回字典包含典礼文本、新能力值、派系倾向等信息。
    """
    if child.age < 16 or child.is_adult:
        return {"ceremony_text": "", "new_ability": child.ability, "faction_tendency": child.faction_tendency}

    child.is_adult = True
    child.ability = min(child.ability + 1, 10)

    # 综合决定派系倾向
    child.faction_tendency = _determine_faction_tendency(child)

    if not child.personality_trait:
        child.personality_trait = generate_prince_personality(child)

    edu = child.education_type or "放任"
    templates = _COMING_OF_AGE_TEMPLATES.get(edu, _COMING_OF_AGE_TEMPLATES["放任"])
    ceremony_text = random.choice(templates).format(
        name=child.name, trait=child.personality_trait
    )

    return {
        "ceremony_text": ceremony_text,
        "new_ability": child.ability,
        "faction_tendency": child.faction_tendency,
    }


def _determine_faction_tendency(child: Character) -> str:
    """根据教育方式和性格综合判定派系倾向"""
    edu = child.education_type or "放任"

    tendencies = {
        "帝王之学": ["帝党", "帝党", "帝党", "清流派"],
        "文治": ["帝党", "清流派", "清流派", "外戚派"],
        "武略": ["帝党", "军功派", "军功派", "地方实力派"],
        "放任": ["帝党", "清流派", "军功派", "外戚派"],
    }

    pool = tendencies.get(edu, ["帝党"])
    return random.choice(pool)


# ══════════════════════════════════════════════════════════════
# 皇子竞争
# ══════════════════════════════════════════════════════════════

_COMPETITION_TEMPLATES = [
    "{a}在朝堂上就边关军务与{b}意见相左，两人唇枪舌剑，争论不休。",
    "{a}结交友人之时，{b}的门客散布了一些对其不利的传言。",
    "有大臣私下比较{a}与{b}的才能，议论纷纷，朝中隐有站队之势。",
    "在太后寿宴上，{a}与{b}明面上把酒言欢，暗中却较着劲。",
    "{a}的母族近来频繁活动，试图拉拢朝臣支持其夺嫡。",
    "{b}的门人在地方上立了功，舆论对{a}造成了不小的压力。",
    "{a}在文会上当众质疑{b}的策论，场面一度十分尴尬。",
    "皇城内外已有谣传，称{a}与{b}各自在军中结交将领，似有所图。",
    "在春猎之中，{a}与{b}为争头功暗中较量，气氛颇为微妙。",
    "{a}上书建议某项改革，{b}随后上奏委婉批评，针锋相对。",
]


def check_prince_competition(princes: list[Character]) -> list[str]:
    """
    检查成年皇子间的竞争关系。
    当有多个成年皇子且未立太子时，生成竞争描述。
    """
    eligible = [
        p for p in princes
        if p.is_adult and not p.is_heir and p.role == CharacterRole.PRINCE
    ]
    if len(eligible) < 2:
        return []

    events = []
    pairs = list(zip(eligible, eligible[1:] + [eligible[0]]))
    for a, b in pairs:
        if a.id == b.id:
            continue
        if random.random() < 0.5:
            template = random.choice(_COMPETITION_TEMPLATES)
            events.append(template.format(a=a.name, b=b.name))

    return events


# ══════════════════════════════════════════════════════════════
# 册立太子
# ══════════════════════════════════════════════════════════════

_DESIGNATION_TEMPLATES = [
    "朕意已决，册立{name}为皇太子，着礼部择吉日行册封大典。望{name}勤勉修德，不负朕望。",
    "圣旨既下，天下皆知。{name}即日起入主东宫，为国之储君。百官朝贺，天下归心。",
    "册立太子，国之根本。{name}德行兼备，堪当大任。愿尔承继祖业，光耀万世。",
    "在太庙先祖灵前，朕亲授{name}太子宝册。望尔以天下苍生为念，勿负朕之重托。",
]


def designate_heir(state: GameState, prince: Character) -> dict:
    """
    册立太子。设置 prince.is_heir=True, state.heir_id=prince.id。
    返回册立描述。
    """
    prince.is_heir = True
    state.heir_id = prince.id

    text = random.choice(_DESIGNATION_TEMPLATES).format(name=prince.name)

    return {
        "prince_name": prince.name,
        "prince_id": prince.id,
        "designation_text": text,
    }


# ══════════════════════════════════════════════════════════════
# 展示信息
# ══════════════════════════════════════════════════════════════

def get_prince_display_info(child: Character) -> str:
    """
    格式化皇子/公主的展示信息。
    格式示例：[太子] 二皇子 承乾 | 12岁 | 帝王之学(45%) | 忠100 好100 能3 | 性格：沉稳大气
    """
    # 排行（临时用 name 代替，实际排行由调用方决定）
    heir_tag = "[太子] " if child.is_heir else ""

    role_label = "皇子" if child.role == CharacterRole.PRINCE else "公主"

    age_info = f"{child.age}岁"

    if child.role == CharacterRole.PRINCE and child.education_type:
        edu_info = f"{child.education_type}({child.education_progress}%)"
    elif child.role == CharacterRole.PRINCE:
        edu_info = "未受教"
    else:
        edu_info = ""

    main = f"{heir_tag}{role_label} {child.name} | {age_info}"

    if edu_info:
        main += f" | {edu_info}"

    main += f" | 忠{child.loyalty} 好{child.affection} 能{child.ability}"

    if child.personality_trait:
        main += f" | 性格：{child.personality_trait}"

    if child.is_adult and child.faction_tendency:
        main += f" | 倾向：{child.faction_tendency}"

    return main

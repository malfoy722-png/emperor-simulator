"""
皇帝模拟器 —— 随机事件与里程碑事件系统
每回合概率触发随机事件；里程碑事件提供多回合重大危机
"""

import random
from typing import Optional
from .models import Event, GameState, Character, Faction, EventStatus, CharacterRole

# ═══════════════════════════════════════════════════════════════
# 随机事件库
# 格式: (描述模板, 紧急程度, 类别)
# ═══════════════════════════════════════════════════════════════

RANDOM_EVENTS = [
    # ── 天灾类（20条） ──
    ("急报：{location}发生地震，城墙多处开裂，民居倒塌数百间。", "紧急", "天灾"),
    ("{location}巡抚急报：蝗虫遮天蔽日，所过之处颗粒无收。", "紧急", "天灾"),
    ("{location}大水，河堤决口，淹没良田万顷，灾民数十万。", "紧急", "天灾"),
    ("{location}遭遇百年不遇的大旱，河流干涸，庄稼枯死。", "紧急", "天灾"),
    ("{location}连日暴雨引发泥石流，冲毁三个村庄。", "紧急", "天灾"),
    ("{location}附近海域发生海啸，沿海渔村被毁，死伤无数。", "紧急", "天灾"),
    ("{location}突降暴雪，积雪压垮民房，冻死牲畜无数。", "紧急", "天灾"),
    ("{location}发生瘟疫，感染者数以千计，地方医馆人满为患。", "紧急", "天灾"),
    ("{location}出现严重雹灾，即将收割的麦田全部被毁。", "普通", "天灾"),
    ("{location}发生山崩，埋没了一座山脚下的村庄。", "紧急", "天灾"),
    ("钦天监奏报：昨夜有流星坠于{location}方向，恐为不祥之兆。", "普通", "天灾"),
    ("{location}报告：当地出现日食，百姓恐慌，市井骚动。", "普通", "天灾"),
    ("{location}江河暴涨，沿岸多处渡口被淹，交通中断。", "普通", "天灾"),
    ("{location}发现大批蝗蝻，若不及时扑灭，恐酿成大灾。", "普通", "天灾"),
    ("{location}今春风雪过多，春耕推迟，秋收前景堪忧。", "普通", "天灾"),
    ("{location}突发森林大火，火势蔓延百里，浓烟蔽日。", "紧急", "天灾"),
    ("{location}一带有彗星经天，百姓议论纷纷，人心惶惶。", "普通", "天灾"),
    ("{location}近海出现赤潮，大量鱼虾死亡，渔民损失惨重。", "普通", "天灾"),
    ("{location}发生严重霜冻，果树和桑树大部冻死，来年丝绸业将受影响。", "普通", "天灾"),
    ("{location}地方上报：当地出现一种怪病，患者全身发黄，医者束手无策。", "紧急", "天灾"),

    # ── 边患/军事类（20条） ──
    ("边关急报：敌军突袭{location}隘口，守军伤亡惨重，请求增援。", "紧急", "边患"),
    ("兵部呈报：{location}边境发现敌军大规模集结，意图不明。", "紧急", "边患"),
    ("{location}边将奏报：击退了一股入侵的敌军，斩首百余级。", "普通", "边患"),
    ("情报显示：敌国新君登基，可能在边境挑起战事以立威。", "普通", "边患"),
    ("{location}边民报告：境外部落近日频繁越境放牧，与我边民发生冲突。", "普通", "边患"),
    ("兵部急报：{location}驻军发生哗变，起因是军饷拖欠三月。", "紧急", "边患"),
    ("{location}总兵密奏：军中发现了敌国安插的细作，已秘密逮捕。", "普通", "边患"),
    ("水师提督奏报：{location}外海出现不明舰队，悬挂的旗帜从未见过。", "普通", "边患"),
    ("{location}巡抚急报：边疆互市发生武装冲突，双方各有死伤。", "紧急", "边患"),
    ("兵部呈报：{location}军械库失火，大量军器被焚，疑有人纵火。", "紧急", "边患"),
    ("{location}守将奏报：边境新出现的一股马贼约两千余人，来历不明。", "普通", "边患"),
    ("急报：{location}境外有大规模部族迁徙，可能是受到更远方强敌的挤压。", "普通", "边患"),
    ("{location}驻军来报：抓获一名企图潜入军营绘制地图的奸细。", "普通", "边患"),
    ("{location}方向连日有烽火信号，疑似相邻卫所之间在传递军情。", "普通", "边患"),
    ("兵部转呈：{location}边将请求退役还乡，其部属的安置问题需早作安排。", "普通", "边患"),
    ("{location}报：一支巡逻队在边境遭遇伏击，全军覆没。", "紧急", "边患"),
    ("{location}一带有流寇啸聚山林，号称'替天行道'，已发展至数千人。", "紧急", "边患"),
    ("{location}水师抓获一艘走私船，船上载有大量违禁的铁器和火药。", "普通", "边患"),
    ("情报：敌国内部发生了政变，新政权对我朝的态度尚不明朗。", "普通", "边患"),
    ("{location}地方报告：一伙散兵游勇在乡间劫掠，已有多处村庄受害。", "紧急", "边患"),

    # ── 官场/贪腐类（20条） ──
    ("都察院呈报：御史弹劾{location}布政使贪墨，涉案金额惊人。", "紧急", "官场"),
    ("{location}爆发民变，起因是当地知县横征暴敛、贪赃枉法。", "紧急", "官场"),
    ("吏部报：{location}知府任期将满，政绩考核为下等，按例当降调。", "普通", "官场"),
    ("有匿名揭帖在京城散布，揭发{location}某大员与商贾勾结分赃。", "普通", "官场"),
    ("刑部呈报：审讯一名贪官时，其供出了多名朝中同党。", "紧急", "官场"),
    ("{location}乡绅联名上书，为当地知县请功，称其廉洁爱民。", "例行", "官场"),
    ("都察院弹劾{location}巡抚任人唯亲，其治下官员多为同乡同年。", "普通", "官场"),
    ("{location}发生科举冒籍大案，多名考生的功名来路不正。", "紧急", "官场"),
    ("吏部：今年大计考核中，{location}有多名官员被评为'卓异'。", "例行", "官场"),
    ("{location}按察使与巡抚不和，互相弹劾，闹得不可开交。", "普通", "官场"),
    ("京城传闻：有人花三万两银子买了一个知府实缺。", "紧急", "官场"),
    ("户部查账发现，{location}去年的赋税征收存在重大出入。", "紧急", "官场"),
    ("{location}一桩杀人案竟牵出当地官员包庇真凶的丑闻。", "紧急", "官场"),
    ("吏部提议：从今年起，所有地方官三年一轮调，以防坐大。", "普通", "官场"),
    ("{location}一名小吏的妻子告御状，称丈夫被上司陷害致死。", "普通", "官场"),
    ("{location}知府擅自加征'火耗'，百姓负担倍增，激起公愤。", "紧急", "官场"),
    ("朝廷收到{location}的联名万民书，请求挽留即将调任的清官。", "例行", "官场"),
    ("有京官在{location}购置大量田产，疑为受贿所得的洗钱之举。", "普通", "官场"),
    ("{location}几名官员因酒后口角引发斗殴，传为官场笑谈。", "普通", "官场"),
    ("都察院奏请：在{location}设立巡查御史常驻，以加强监督。", "普通", "官场"),

    # ── 民生/经济类（20条） ──
    ("户部报：{location}今年粮食大丰收，粮价大跌，谷贱伤农。", "普通", "民生"),
    ("{location}商会联名上书，请求官府打击囤积居奇的奸商。", "普通", "民生"),
    ("{location}一带出现流民潮，数万人拖家带口向京城方向移动。", "紧急", "民生"),
    ("好消息：{location}发现了新的铜矿，可大幅增加铸钱量。", "普通", "民生"),
    ("{location}的新式农具推广效果显著，亩产提高近两成。", "例行", "民生"),
    ("{location}的丝绸商路重新开通，商队络绎不绝，关税大增。", "例行", "民生"),
    ("{location}物价飞涨，米价已较年初翻了三倍，百姓生计艰难。", "紧急", "民生"),
    ("{location}入冬以来连日大雪，道路不通，商旅断绝，城中缺粮。", "紧急", "民生"),
    ("{location}的棉花种植面积大幅扩大，纺织业前景光明。", "例行", "民生"),
    ("{location}今年茶叶品质极佳，各地茶商争相抢购。", "例行", "民生"),
    ("{location}一带盗铸私钱猖獗，成色低劣，扰乱市场秩序。", "普通", "民生"),
    ("{location}盐价暴涨，私盐贩子横行，官盐滞销。", "普通", "民生"),
    ("{location}有富商捐资修建书院和桥梁，乡民称颂。", "例行", "民生"),
    ("{location}地方兴修水利大获成功，新增灌溉良田数万亩。", "例行", "民生"),
    ("{location}的酒坊研发出新配方，产品远销京城和江南。", "例行", "民生"),
    ("{location}有饥民抢粮仓，地方官弹压不力，事态扩大。", "紧急", "民生"),
    ("{location}的瓷器窑场试制出一种全新的釉色，轰动业界。", "例行", "民生"),
    ("{location}今年的药材收成不错，几味名贵药材价格回落。", "例行", "民生"),
    ("{location}镇上出现了一家新式钱庄，发行银票，汇通天下。", "普通", "民生"),
    ("{location}城内发生大规模火灾，烧毁了半条商业街。", "紧急", "民生"),

    # ── 后宫/皇室类（20条） ──
    ("太后懿旨：{name}温柔贤淑，应当晋封位份，以示天恩。", "普通", "后宫"),
    ("敬事房禀报：{name}近日频繁召太医，据说是身体不适。", "普通", "后宫"),
    ("宫中传闻：{name}与{target}在御花园中大吵了一架。", "普通", "后宫"),
    ("{name}的贴身宫女被发现试图在{target}的食物中下药。", "紧急", "后宫"),
    ("内务府奏报：{name}宫中丢失了一件贵重首饰，正在追查。", "普通", "后宫"),
    ("太后设宴，席间当众夸奖{name}贤惠，对{target}则颇多微词。", "普通", "后宫"),
    ("{name}突发急病，御医称需静养数日。", "普通", "后宫"),
    ("{name}的娘家人进宫请安，在宫门外与侍卫发生了争执。", "普通", "后宫"),
    ("有匿名密信举报，称{name}曾私下诅咒皇帝。", "紧急", "后宫"),
    ("{name}向陛下请求出宫省亲，思念家人。", "普通", "后宫"),
    ("御医为{name}请平安脉时发现，其已怀孕两个多月。", "例行", "后宫"),
    ("内务府禀报：{name}索要的燕窝和人参数量突然大增。", "普通", "后宫"),
    ("{name}于佛前发愿，要茹素三个月为陛下祈福。", "普通", "后宫"),
    ("尚宫局传言：{name}苛待宫女，已有三人请求调离。", "普通", "后宫"),
    ("{name}宫中的一名宫女被发现上吊自尽，原因不明。", "紧急", "后宫"),
    ("{name}向陛下献上了一幅亲手绣的龙袍图案，工巧异常。", "例行", "后宫"),
    ("太后近来身体欠安，御医每日请脉，各宫轮流侍疾。", "普通", "后宫"),
    ("{name}在宫中办了一场诗会，请来了京城最有名的几位才女。", "普通", "后宫"),
    ("有太监私下议论，{name}近日频繁在深夜召见一位不知名的道士。", "紧急", "后宫"),
    ("{name}为陛下诞育皇嗣有功，按例应加封其家族。", "例行", "后宫"),

    # ── 外交/朝贡类（15条） ──
    ("礼部呈报：{location}国遣使来朝，贡品中有罕见的奇珍异兽。", "例行", "外交"),
    ("鸿胪寺急报：{location}国使团在边境与我朝官员发生冲突。", "紧急", "外交"),
    ("{location}国王遣使请求联姻，愿以公主嫁入天朝。", "普通", "外交"),
    ("{location}国新君登基，遣使请求我朝册封。", "普通", "外交"),
    ("{location}国发生内乱，其王子逃至我朝请求庇护。", "普通", "外交"),
    ("{location}国请求在边境增设互市口岸，扩大贸易规模。", "普通", "外交"),
    ("{location}国派来了一位通晓汉语的特使，递交国书请求通商。", "普通", "外交"),
    ("{location}国指责我朝边将擅自越境，要求赔礼道歉。", "紧急", "外交"),
    ("礼部讨论：{location}国新君性情暴戾，是否应降低接待规格？", "普通", "外交"),
    ("{location}国请求派留学生来我朝学习儒家经典和律令制度。", "普通", "外交"),
    ("{location}国贡使在京城与人斗殴，惊动了顺天府。", "普通", "外交"),
    ("{location}国请求朝廷派工匠去帮助他们建设水利工程。", "普通", "外交"),
    ("理藩院呈报：{location}汗王请求赐予封号和印信。", "普通", "外交"),
    ("{location}国以武力威胁，要求我朝开放更多的通商口岸。", "紧急", "外交"),
    ("{location}国的几位高僧来华交流佛法，沿途讲经说法。", "例行", "外交"),

    # ── 祥瑞/异象类（10条） ──
    ("{location}上报祥瑞：田中生出并蒂双穗稻，百姓称奇。", "例行", "祥瑞"),
    ("{location}山中捕获一只白鹿，地方官认为是圣君临朝的吉兆。", "例行", "祥瑞"),
    ("{location}黄河水变清了三日，当地百姓奔走相告。", "例行", "祥瑞"),
    ("{location}地方官报告：枯死多年的古树突然发芽，是为祥瑞。", "例行", "祥瑞"),
    ("钦天监奏报：紫微星格外明亮，预示国运昌隆。", "例行", "祥瑞"),
    ("{location}有五彩云气聚于山顶，三日不散，百姓争睹。", "例行", "祥瑞"),
    ("{location}一株麦子结出五个穗，村民奉为神迹。", "例行", "祥瑞"),
    ("{location}渔民捕获一条巨鱼，长三丈，百姓奔走相告。", "普通", "祥瑞"),
    ("{location}出现麒麟的传闻，虽未被证实但已传得沸沸扬扬。", "普通", "祥瑞"),
    ("{location}一夜之间开了满山的杜鹃花，时值隆冬，堪称奇观。", "例行", "祥瑞"),
]

# 地名池：用于替换事件模板中的 {location}
LOCATION_POOL = [
    "江南", "河南", "山东", "山西", "陕西", "甘肃", "四川", "湖广", "浙江", "福建",
    "广东", "广西", "云南", "贵州", "直隶", "辽东", "江西", "安徽", "江苏", "湖南",
    "湖北", "塞北", "河西", "岭南", "闽南", "浙东", "陕南", "松江", "河套", "淮北",
    "燕山", "汉中", "巴蜀", "荆楚", "齐鲁", "幽燕", "关外", "雁门", "武威", "锦州",
    "潼关", "徐州", "扬州", "荆州", "凉州", "沧州", "登州", "泉州", "明州", "苏州",
]


# ═══════════════════════════════════════════════════════════════
# 里程碑事件库
# 每个里程碑有：名称、各阶段描述、决策选项
# ═══════════════════════════════════════════════════════════════

MILESTONE_EVENTS = {
    "邻国大举入侵": {
        "duration": (3, 5),
        "phases": [
            {
                "phase": 1,
                "title": "烽火初燃",
                "description": "边关传来八百里加急军报：敌国集结十万大军，已突破边境防线，连克三城。朝堂震动，群臣议论纷纷。主战派力主皇帝御驾亲征，主和派则建议遣使议和。",
                "options": [
                    {"text": "御驾亲征，调集全国精锐迎敌", "cost": 800, "effect": "prestige"},
                    {"text": "派遣大将统兵抵御，朝廷坐镇调度", "cost": 500, "effect": "neutral"},
                    {"text": "遣使议和，纳贡求和", "cost": 1200, "effect": "prestige_loss"},
                ]
            },
            {
                "phase": 2,
                "title": "战局胶着",
                "description": "前方战事陷入胶着。敌军据守已占城池不出，而我军粮草供应出现困难。朝中有人私下议论，认为此战消耗过大，应当适时收手。",
                "options": [
                    {"text": "增拨军费，不惜代价收复失地", "cost": 600, "effect": "prestige"},
                    {"text": "维持现状，以守为攻消耗敌军", "cost": 300, "effect": "neutral"},
                    {"text": "接受对方条件，割地赔款", "cost": 1500, "effect": "prestige_loss"},
                ]
            },
            {
                "phase": 3,
                "title": "终局",
                "description": "战局到了关键时刻。继续消耗下去国库恐难支撑，但若此时退让，不仅丧失领土，更会威信扫地。周边属国也在观望朝廷的应对。",
                "options": [
                    {"text": "背水一战，拿出所有家底决一死战", "cost": 500, "effect": "prestige"},
                    {"text": "和谈休战，以较小的代价结束战争", "cost": 400, "effect": "neutral"},
                ]
            },
        ]
    },
    "黄河大决口": {
        "duration": (2, 4),
        "phases": [
            {
                "phase": 1,
                "title": "堤溃水涌",
                "description": "黄河在豫东段大决口，洪水如猛兽般席卷三府十二县。初步上报：淹没良田数十万亩，灾民近百万人。地方官仓存粮远不足以赈济。",
                "options": [
                    {"text": "立即拨银二十万两、开仓放粮赈灾", "cost": 400, "effect": "loyalty"},
                    {"text": "拨银十万两，其余由地方自行筹措", "cost": 200, "effect": "neutral"},
                    {"text": "仅象征性拨款，要地方官自己想办法", "cost": 50, "effect": "loyalty_loss"},
                ]
            },
            {
                "phase": 2,
                "title": "追责与重建",
                "description": "洪水渐退，但留下的满目疮痍触目惊心。调查发现，河道总督近年贪污了修堤专款，导致堤防年久失修。是否彻查此案？",
                "options": [
                    {"text": "彻查到底，所有涉案官员一律严惩", "cost": 0, "effect": "prestige"},
                    {"text": "只惩办直接责任人，不扩大牵连", "cost": 0, "effect": "neutral"},
                    {"text": "从轻处理，维持稳定优先", "cost": 0, "effect": "loyalty_loss"},
                ]
            },
        ]
    },
    "科举舞弊大案": {
        "duration": (2, 3),
        "phases": [
            {
                "phase": 1,
                "title": "案发",
                "description": "今年会试放榜后，落第举子聚众抗议，声称考官收受贿赂、徇私舞弊。经初步调查，确有试卷被篡改、名次被调换的痕迹。涉案者可能涉及多位朝中高官。",
                "options": [
                    {"text": "下令彻查，不管查到谁都绝不姑息", "cost": 0, "effect": "prestige"},
                    {"text": "成立专案组，但划定调查范围以免扩大", "cost": 0, "effect": "neutral"},
                    {"text": "低调处理，给落第举子一些安抚即可", "cost": 100, "effect": "prestige_loss"},
                ]
            },
            {
                "phase": 2,
                "title": "结案",
                "description": "调查结果指向了朝中几位重臣——他们暗中运作，为自家子弟和门生谋取功名。如何处理，考验皇帝的政治智慧。",
                "options": [
                    {"text": "严惩不贷，主犯革职流放，永不叙用", "cost": 0, "effect": "prestige"},
                    {"text": "区别对待：重处首恶，其余从轻发落", "cost": 0, "effect": "neutral"},
                    {"text": "罚酒三杯，高高举起轻轻放下", "cost": 0, "effect": "prestige_loss"},
                ]
            },
        ]
    },
    "皇位继承危机": {
        "duration": (3, 5),
        "phases": [
            {
                "phase": 1,
                "title": "立储之议",
                "description": "某位年长的皇子已经成年，其母妃的家族开始在朝中活动。奏请立储的奏折接连不断，各派系围绕储位展开了激烈博弈。太后也表达了对此事的关注。",
                "options": [
                    {"text": "顺应众议，明确立储意向", "cost": 0, "effect": "neutral"},
                    {"text": "暂时搁置，待皇子们历练更多再议", "cost": 0, "effect": "loyalty_loss"},
                    {"text": "严厉警告，禁止朝臣议论立储", "cost": 0, "effect": "prestige"},
                ]
            },
            {
                "phase": 2,
                "title": "暗流汹涌",
                "description": "储位之争愈演愈烈。几位皇子之间的关系日益紧张，各自的支持者在朝中明争暗斗，甚至出现了互相攻讦、弹劾对方支持者的局面。",
                "options": [
                    {"text": "召集皇子严加训诫，要求兄弟和睦", "cost": 0, "effect": "prestige"},
                    {"text": "平衡各派，给每位皇子一些恩宠和职务", "cost": 0, "effect": "neutral"},
                    {"text": "打压最强势的一方，避免尾大不掉", "cost": 0, "effect": "loyalty_loss"},
                ]
            },
        ]
    },
    "大瘟疫": {
        "duration": (3, 4),
        "phases": [
            {
                "phase": 1,
                "title": "疫情爆发",
                "description": "京城及周边地区爆发瘟疫。患者高烧不退、全身出疹，传染性极强。短短半月已有数千人染病，死亡数百人。太医院正在研究药方，但进展缓慢。",
                "options": [
                    {"text": "立即组织抗疫：拨专款、派御医、设隔离区", "cost": 300, "effect": "prestige"},
                    {"text": "拨少量资金，主要由地方自行应对", "cost": 100, "effect": "neutral"},
                    {"text": "封锁消息，以免引起恐慌", "cost": 0, "effect": "prestige_loss"},
                ]
            },
            {
                "phase": 2,
                "title": "宫廷危机",
                "description": "疫情蔓延至宫中。一位重要的后宫人物出现了症状。是否将她送出宫去隔离治疗？这关系到她的生死，也关系到其他人的安全。",
                "options": [
                    {"text": "全力救治，不惜代价派最好的御医", "cost": 200, "effect": "affection"},
                    {"text": "送出宫去专门的医馆治疗", "cost": 100, "effect": "neutral"},
                    {"text": "任其自然，听天由命", "cost": 0, "effect": "affection_loss"},
                ]
            },
        ]
    },
    "藩王叛乱": {
        "duration": (3, 5),
        "phases": [
            {
                "phase": 1,
                "title": "藩旗高举",
                "description": "急报：某藩王在封地起兵叛乱了！他以'清君侧'为名，聚集了数万兵马，已经攻占了临近的两个州府。沿途地方官或降或逃，叛军声势日益壮大。",
                "options": [
                    {"text": "立即调动中央大军前往平叛", "cost": 600, "effect": "prestige"},
                    {"text": "派使者前往谈判，允诺不追究从众以分化瓦解", "cost": 100, "effect": "neutral"},
                    {"text": "暂不行动，先观察局势发展", "cost": 0, "effect": "prestige_loss"},
                ]
            },
            {
                "phase": 2,
                "title": "平叛决策",
                "description": "经过一番周旋，叛军势头有所减弱。此时关键问题摆在面前：平定叛乱之后，如何处理叛王及其家属？",
                "options": [
                    {"text": "首恶必诛，胁从不问，体现皇恩浩荡", "cost": 0, "effect": "prestige"},
                    {"text": "满门抄斩，以儆效尤", "cost": 0, "effect": "loyalty_loss"},
                    {"text": "削爵圈禁，保其性命但终身监禁", "cost": 0, "effect": "neutral"},
                ]
            },
        ]
    },
    "外国使团来访": {
        "duration": (1, 2),
        "phases": [
            {
                "phase": 1,
                "title": "使团抵京",
                "description": "一个强大邻国的大型使团抵达京城，规模空前——使团人数超过三百人。使臣提出了三项要求：联姻（求娶公主）、通商（增开五个口岸）、称臣（要我朝承认其国君的皇帝称号）。",
                "options": [
                    {"text": "强硬回应：只同意通商一项，其余免谈", "cost": 0, "effect": "prestige"},
                    {"text": "各让一步：允婚、通商，不承认其帝号", "cost": 0, "effect": "neutral"},
                    {"text": "委曲求全：尽量满足对方以换取和平", "cost": 0, "effect": "prestige_loss"},
                ]
            },
        ]
    },
    "地震毁城": {
        "duration": (2, 4),
        "phases": [
            {
                "phase": 1,
                "title": "地动山摇",
                "description": "一场剧烈的地震袭击了京畿地区。城墙多处开裂、宫殿的琉璃瓦纷纷坠落、民房倒塌不计其数。初步统计死亡人数已超过万人。钦天监称此为'地龙翻身'，是上天的警示。",
                "options": [
                    {"text": "全力救灾，拨款重建，下罪己诏检讨自身", "cost": 500, "effect": "prestige"},
                    {"text": "拨款救灾，但不发罪己诏", "cost": 300, "effect": "neutral"},
                    {"text": "仅做象征性赈灾，主要靠民间自救", "cost": 100, "effect": "prestige_loss"},
                ]
            },
        ]
    },
    "边境互市争端": {
        "duration": (2, 3),
        "phases": [
            {
                "phase": 1,
                "title": "互市冲突",
                "description": "在西北边境的互市上，我朝商人与境外商人因价格问题爆发了大规模斗殴，造成数人死亡。境外部落的首领要求朝廷严惩凶手并赔偿损失，否则将关闭互市并采取报复行动。",
                "options": [
                    {"text": "公正调查，依法处理，同时安抚对方", "cost": 200, "effect": "prestige"},
                    {"text": "偏袒我方商人，以强硬姿态回应", "cost": 0, "effect": "neutral"},
                    {"text": "全盘接受对方要求，息事宁人", "cost": 300, "effect": "prestige_loss"},
                ]
            },
        ]
    },
    "后宫争宠风波": {
        "duration": (2, 3),
        "phases": [
            {
                "phase": 1,
                "title": "暗流涌动",
                "description": "后宫近日不太平。多位妃子之间的明争暗斗已经表面化——有人被举报使用巫蛊之术诅咒竞争对手，有人在太后的寿宴上故意出言讽刺，还有人说自己在膳食中吃出了异物。",
                "options": [
                    {"text": "亲自介入调停，查清真相，赏罚分明", "cost": 0, "effect": "prestige"},
                    {"text": "交给皇后和太后处理", "cost": 0, "effect": "neutral"},
                    {"text": "不予理会，后宫之事不值得分心", "cost": 0, "effect": "affection_loss"},
                ]
            },
        ]
    },
    "禁军哗变": {
        "duration": (2, 3),
        "phases": [
            {
                "phase": 1,
                "title": "军中惊变",
                "description": "驻扎京郊的一支禁军突然哗变！士兵们称已有三个月未领到足额军饷，饥寒交迫之下忍无可忍。他们占领了营区，扣押了数名军官作为人质，要求朝廷立即解决军饷问题。",
                "options": [
                    {"text": "立即筹银补发军饷，安抚哗变士兵", "cost": 500, "effect": "loyalty"},
                    {"text": "派兵镇压，严惩为首者", "cost": 200, "effect": "prestige"},
                    {"text": "派使者谈判，答应部分要求", "cost": 300, "effect": "neutral"},
                ]
            },
        ]
    },
    "漕运中断": {
        "duration": (2, 3),
        "phases": [
            {
                "phase": 1,
                "title": "漕道断绝",
                "description": "大运河的关键河段因严重干旱而水位暴跌，漕运被迫中断。江南的数百万石漕粮无法北运，京师粮仓仅够维持不到两个月。若不尽快解决，京城将面临饥荒。",
                "options": [
                    {"text": "紧急调拨陆路运输，不计成本运粮入京", "cost": 400, "effect": "prestige"},
                    {"text": "开仓平粜、鼓励商人从附近调粮", "cost": 200, "effect": "neutral"},
                    {"text": "实行粮食配给制，勒紧腰带等水涨", "cost": 50, "effect": "loyalty_loss"},
                ]
            },
        ]
    },
    "天降异象": {
        "duration": (1, 2),
        "phases": [
            {
                "phase": 1,
                "title": "天象示警",
                "description": "今夜天降异象：一颗耀眼的大星划过整个夜空，最终坠落在西北方向，发出震天巨响。钦天监连夜入宫求见，称此乃'荧惑守心'之象，预示着帝王有难或朝中将有大变。",
                "options": [
                    {"text": "下罪己诏，斋戒三日，祭天祈福", "cost": 0, "effect": "prestige"},
                    {"text": "不予理会，让钦天监不要危言耸听", "cost": 0, "effect": "neutral"},
                    {"text": "处死钦天监正使，以止谣言", "cost": 0, "effect": "prestige_loss"},
                ]
            },
        ]
    },
    "太后干政危机": {
        "duration": (2, 3),
        "phases": [
            {
                "phase": 1,
                "title": "懿旨压圣旨",
                "description": "太后近日频繁干预朝政。今日更是直接下了一道懿旨，推翻了皇帝之前的一项人事任命——将一个重要官职换成了太后娘家的亲戚。此举在朝中引起了轩然大波。",
                "options": [
                    {"text": "坚持己见，以皇帝权威驳回太后懿旨", "cost": 0, "effect": "prestige"},
                    {"text": "私下与太后沟通，争取达成妥协", "cost": 0, "effect": "neutral"},
                    {"text": "顺从太后之意，但心中记下此事", "cost": 0, "effect": "prestige_loss"},
                ]
            },
        ]
    },
    "民变暴动": {
        "duration": (2, 4),
        "phases": [
            {
                "phase": 1,
                "title": "民怨沸腾",
                "description": "某省爆发大规模民变！起因是当地连年灾荒而官员不但不赈济反而加征赋税。愤怒的民众攻占了县衙，杀死了知县，开仓放粮。叛乱迅速蔓延至邻近几个州县。",
                "options": [
                    {"text": "剿抚并用：先派兵弹压，再减免赋税安抚民心", "cost": 400, "effect": "prestige"},
                    {"text": "铁腕镇压，格杀勿论", "cost": 300, "effect": "loyalty_loss"},
                    {"text": "派钦差前往安抚，全盘接受民众要求", "cost": 200, "effect": "neutral"},
                ]
            },
        ]
    },
    "奸臣结党案": {
        "duration": (2, 3),
        "phases": [
            {
                "phase": 1,
                "title": "暗结朋党",
                "description": "东厂密报：朝中有数位大臣暗中结成了一个秘密团体，名为'诗文社'实为政治联盟。他们互通消息、统一立场、排斥异己，已经形成了不小的势力。其中涉及的人物名单令人震惊。",
                "options": [
                    {"text": "下令东厂深入调查，拿到确凿证据", "cost": 0, "effect": "prestige"},
                    {"text": "召见为首之人旁敲侧击，给其改过自新机会", "cost": 0, "effect": "neutral"},
                    {"text": "暂且搁置，静观其变", "cost": 0, "effect": "loyalty_loss"},
                ]
            },
        ]
    },
    "边疆部族来降": {
        "duration": (1, 2),
        "phases": [
            {
                "phase": 1,
                "title": "远方来归",
                "description": "一个边疆的游牧部族因遭受更强大部族的侵略，全族数万人南迁至边境，请求归附我朝。首领表示愿率部众改牧为农、效忠天朝。但接纳他们也意味着需要划拨土地和粮食。",
                "options": [
                    {"text": "接纳归附，划拨土地妥善安置", "cost": 300, "effect": "prestige"},
                    {"text": "允许暂住边境，但不给正式安置", "cost": 100, "effect": "neutral"},
                    {"text": "拒绝接纳，令其另寻去处", "cost": 0, "effect": "prestige_loss"},
                ]
            },
        ]
    },
    "大旱荒年": {
        "duration": (3, 4),
        "phases": [
            {
                "phase": 1,
                "title": "赤地千里",
                "description": "全国多地遭遇罕见大旱。连续数月滴雨未下，河流断流、井水干涸、庄稼全部枯死。百姓以树皮和观音土充饥，甚至出现了易子而食的惨剧。各地官府存粮即将告罄。",
                "options": [
                    {"text": "开仓放粮、免征赋税、朝廷从富裕省份调粮", "cost": 600, "effect": "prestige"},
                    {"text": "开仓放粮但数量有限，优先保障城镇", "cost": 300, "effect": "neutral"},
                    {"text": "要求各地自筹粮食，朝廷爱莫能助", "cost": 50, "effect": "loyalty_loss"},
                ]
            },
        ]
    },
    "东南海寇大举进犯": {
        "duration": (3, 5),
        "phases": [
            {
                "phase": 1,
                "title": "海疆告急",
                "description": "东南沿海同时遭到多股海寇的大规模侵扰！他们拥有精良的火器和大型战船，不同于以往的散兵游勇。沿海数个县城被洗劫，数千百姓被掳走。水师初战不利，损失了数艘战船。",
                "options": [
                    {"text": "调集水师主力迎击，同时招募渔民组建民兵", "cost": 500, "effect": "prestige"},
                    {"text": "加强沿海防御，以守为主", "cost": 300, "effect": "neutral"},
                    {"text": "与海寇谈判，以通商换取和平", "cost": 200, "effect": "prestige_loss"},
                ]
            },
        ]
    },
    "先帝遗诏引出争议": {
        "duration": (2, 3),
        "phases": [
            {
                "phase": 1,
                "title": "遗诏风波",
                "description": "有人在宫中旧档中发现了一份据称是先帝的遗诏。遗诏中提到了一项从未被执行过的旨意——涉及皇位继承的表述与当今皇帝的继位过程有微妙出入。这份遗诏的真伪引发了激烈争议。",
                "options": [
                    {"text": "公开鉴定遗诏真伪，以正视听说服天下", "cost": 0, "effect": "prestige"},
                    {"text": "宣布遗诏为伪造，追查持有者背后的主谋", "cost": 0, "effect": "neutral"},
                    {"text": "低调处理，封锁消息，慢慢消化此事", "cost": 0, "effect": "loyalty_loss"},
                ]
            },
        ]
    },
}


# ═══════════════════════════════════════════════════════════════
# 公共函数
# ═══════════════════════════════════════════════════════════════

def trigger_random_events(state: GameState, characters: list[Character],
                          factions: list[Faction]) -> list[Event]:
    """
    每回合结算时调用，按概率触发随机事件。
    返回生成的 Event 列表。
    """
    events = []

    # 基础触发概率：30%
    roll = random.random()
    if roll >= 0.30:
        return events

    # 根据国库状况调整触发数量
    treasury = state.treasury_balance
    if treasury < 0:
        count = random.randint(2, 4)  # 财政困难时更多坏事
    elif treasury < 500:
        count = random.randint(1, 3)
    else:
        count = random.randint(1, 2)

    # 随机选取事件
    chosen = random.sample(RANDOM_EVENTS, min(count, len(RANDOM_EVENTS)))

    # 收集可用的人名和地名
    alive_characters = [c for c in characters if c.is_alive and c.role != CharacterRole.EMPEROR]
    name_pool = [c.name for c in alive_characters] if alive_characters else ["某大臣"]

    for desc_template, urgency, category in chosen:
        # 替换模板变量
        desc = desc_template.format(
            location=random.choice(LOCATION_POOL),
            name=random.choice(name_pool),
            target=random.choice(name_pool) if len(name_pool) > 1 else "某人",
        )

        event = Event(
            id=0,
            round_number=state.current_round,
            phase="结算",
            event_type="random_event",
            proposer_id=None,
            description=f"【{category}】{desc}",
            urgency=urgency,
        )

        # 确定财政影响
        if "赈" in desc or "救灾" in desc or "拨款" in desc or "赈济" in desc:
            event.financial_impact = "需要赈灾拨款"
        elif "税" in desc or "免" in desc:
            event.financial_impact = "影响税收"
        elif "军" in desc or "兵" in desc or "战" in desc:
            event.financial_impact = "涉及军费"
        elif "丰收" in desc or "增长" in desc or "繁荣" in desc:
            event.financial_impact = "利好财政"

        events.append(event)

    return events


def get_milestone_content(milestone_name: str) -> Optional[dict]:
    """获取里程碑事件的详细内容"""
    return MILESTONE_EVENTS.get(milestone_name)


def format_milestone_brief(milestone_name: str, phase: int) -> str:
    """格式化里程碑事件的阶段描述"""
    content = MILESTONE_EVENTS.get(milestone_name)
    if not content or phase > len(content["phases"]):
        return f"重大事件：{milestone_name}（第{phase}阶段）"

    phase_data = content["phases"][phase - 1]
    lines = [
        f"═══ {milestone_name} ═══",
        f"【{phase_data['title']}】",
        phase_data["description"],
    ]
    return "\n".join(lines)


def get_milestone_options(milestone_name: str, phase: int) -> list[dict]:
    """获取里程碑事件当前阶段的决策选项"""
    content = MILESTONE_EVENTS.get(milestone_name)
    if not content or phase > len(content["phases"]):
        return []

    return content["phases"][phase - 1]["options"]


def get_milestone_duration(milestone_name: str) -> tuple:
    """获取里程碑事件的持续回合数范围"""
    content = MILESTONE_EVENTS.get(milestone_name)
    if not content:
        return (1, 2)
    return content["duration"]


def get_milestone_total_phases(milestone_name: str) -> int:
    """获取里程碑事件的总阶段数"""
    content = MILESTONE_EVENTS.get(milestone_name)
    if not content:
        return 1
    return len(content["phases"])

"""
皇帝模拟器 —— 核心数据模型
定义所有游戏实体的 Python dataclass
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ── 枚举类型 ─────────────────────────────────────────────

class Gender(Enum):
    MALE = "男"
    FEMALE = "女"


class CharacterRole(Enum):
    EMPEROR = "皇帝"
    MINISTER = "大臣"
    CONSORT = "后妃"
    EMPRESS = "皇后"
    EMPRESS_DOWAGER = "太后"
    PRINCE = "皇子"
    PRINCESS = "公主"
    EUNUCH = "太监"
    REGIONAL_CIVIL = "地方文官"
    REGIONAL_MILITARY = "地方武将"


class GamePhase(Enum):
    BRIEFING = "晨间密报"
    MORNING_COURT = "上朝"
    IMPERIAL_STUDY = "御书房"
    DINING = "用膳"
    SLEEPING = "就寝"
    SETTLEMENT = "回合结算"


class EventStatus(Enum):
    PENDING = "待决"
    DECIDED = "已决"
    DEFERRED = "暂缓"
    SETTLED = "已结算"


class TreasuryStatus(Enum):
    ABUNDANT = "充盈"      # > 2000
    NORMAL = "正常"        # 500-2000
    TIGHT = "紧张"         # 100-500
    CRITICAL = "危急"      # 0-100
    COLLAPSED = "崩溃"     # < 0


class ThreatLevel(Enum):
    SAFE = "安全"           # < 30
    MILD = "轻度威胁"       # 30-50
    MODERATE = "中度威胁"   # 50-70
    HIGH = "高度威胁"       # > 70


class PaceMode(Enum):
    FULL = "深度参与"
    SIMPLIFIED = "简略处理"
    SKIP = "快速跳过"


class Difficulty(Enum):
    EASY = "简单"
    NORMAL = "普通"
    HARD = "困难"


# ── AI 行为驱动参数 ──────────────────────────────────────

@dataclass
class AIBehaviorParams:
    """注入 LLM system prompt 的角色行为参数"""
    core_goal: str = ""                 # 核心目标
    current_concerns: str = ""          # 当前关心的议题
    attitude_to_emperor: str = ""       # 对皇帝的态度描述
    speech_style: str = ""              # 说话风格


# ── 核心数据类 ───────────────────────────────────────────

@dataclass
class Character:
    """人物卡"""
    id: int
    name: str
    gender: Gender
    age: int
    role: CharacterRole
    title: str                          # 职位/封号
    background: str                     # 出身
    faction: str                        # 派系名称
    personality: list[str]              # 性格特点
    loyalty: int = 50                   # 忠诚度 0-100
    affection: int = 50                 # 好感度 0-100
    ability: int = 5                    # 能力值 1-10
    influence: int = 10                 # 势力值 1-100
    is_alive: bool = True
    is_emperor: bool = False
    is_eunuch: bool = False

    # 官职系统
    rank: int = 3                       # 品级 1-9（1最高），0=无品级（后妃/皇族）
    region: str = ""                    # 管辖区域（空=京官/后宫）
    is_central_official: bool = True    # True=京官(参与朝堂), False=地方官

    # 后妃专用
    is_pregnant: bool = False
    pregnancy_rounds: int = 0           # 已怀孕回合数
    pregnancy_required: int = 4         # 需要怀孕的总回合数(3-5随机)
    is_favored: bool = False            # 是否当前得宠
    months_in_palace: int = 0           # 入宫月数

    # 皇子/公主专用
    parent_id: Optional[int] = None     # 母妃的 character_id
    is_adult: bool = False              # 是否成年(≥16岁)
    education_type: str = ""            # 教育方式：'帝王之学'/'文治'/'武略'/'放任'
    education_progress: int = 0         # 教育进度 0-100
    personality_trait: str = ""         # 性格特质描述
    faction_tendency: str = ""          # 派系倾向
    is_heir: bool = False               # 是否为太子
    birth_round: int = 0                # 出生回合

    # 家族关联 ── 存储关联角色的 ID 列表
    family_connections: list[dict] = field(default_factory=list)
    # 格式: [{"character_id": 3, "relation": "父亲", "name": "沈衡"}, ...]

    # 生成追踪
    generated_by_ai: bool = False       # 是否由AI生成（False=规则兜底）
    turn_created: int = 0               # 在第几回合被创建

    # AI 行为驱动参数
    ai_params: AIBehaviorParams = field(default_factory=AIBehaviorParams)

    # 记忆系统
    facts_ledger: list[str] = field(default_factory=list)      # 事实账本
    memory_summary: list[str] = field(default_factory=list)    # 记忆摘要(最近N回合)

    # 威胁相关
    threat_level_value: float = 0.0     # 威胁等级数值(0-100)

    def get_threat_level_enum(self) -> ThreatLevel:
        v = self.threat_level_value
        if v < 30: return ThreatLevel.SAFE
        if v < 50: return ThreatLevel.MILD
        if v < 70: return ThreatLevel.MODERATE
        return ThreatLevel.HIGH

    @property
    def display_name(self) -> str:
        """人物显示名称：职位 + 姓名"""
        if self.title:
            return f"{self.title} {self.name}"
        return self.name

    @property
    def short_info(self) -> str:
        """一行摘要"""
        return (f"[{self.faction}] {self.display_name} "
                f"| 忠{self.loyalty} 好{self.affection} 能{self.ability} 势{self.influence}")


@dataclass
class DialogueSession:
    """管理一个多轮 AI 对话场景的会话状态，序列化为 JSON 存储"""
    scene: str                          # "court" | "study_summon"
    messages: list[dict] = field(default_factory=list)  # OpenAI chat 格式的对话历史
    exchange_count: int = 0             # 已完成的来回对话轮数
    participant_ids: list[int] = field(default_factory=list)  # 参与角色 ID
    current_topic: str = ""             # 当前讨论议题简述
    current_options: list[str] = field(default_factory=list)  # AI 生成的决策选项
    resolved_decisions: list[dict] = field(default_factory=list)  # 已作出的裁决


@dataclass
class Faction:
    """派系"""
    id: int
    name: str
    description: str
    power_value: float = 20.0           # 派系力量值
    cohesion: float = 1.0               # 凝聚力系数
    core_interests: str = ""            # 核心利益描述
    member_ids: list[int] = field(default_factory=list)  # 成员 character_id 列表


@dataclass
class CharacterRelation:
    """人物之间的关系"""
    id: int
    character_id: int
    target_id: int
    relation_type: str                  # 'ally', 'enemy', 'family'
    strength: int = 50                  # 关系强度 0-100


@dataclass
class Region:
    """区域／地方行省"""
    id: int
    name: str                           # 区域名（如"江南"、"西北"）
    governor_id: int = 0                # 文官一把手 character_id
    military_id: int = 0                # 武将一把手 character_id
    tax_contribution: float = 0.0       # 本回合贡献税收
    security_level: int = 50            # 治安 0-100
    population: int = 100000            # 人口
    prosperity: int = 50                # 繁荣度 0-100


@dataclass
class Treasury:
    """国库（单回合记录）"""
    round_number: int
    agriculture_tax: int = 500
    commerce_tax: int = 200
    salt_iron_revenue: int = 150
    customs_revenue: int = 100
    military_expense: int = 300
    salary_expense: int = 200
    palace_expense: int = 100
    infrastructure_expense: int = 50
    intelligence_budget: int = 0        # 情报投入

    @property
    def total_income(self) -> int:
        return (self.agriculture_tax + self.commerce_tax +
                self.salt_iron_revenue + self.customs_revenue)

    @property
    def total_expense(self) -> int:
        return (self.military_expense + self.salary_expense +
                self.palace_expense + self.infrastructure_expense +
                self.intelligence_budget)

    @property
    def net_income(self) -> int:
        return self.total_income - self.total_expense

    @staticmethod
    def get_status(balance: float) -> TreasuryStatus:
        if balance > 2000: return TreasuryStatus.ABUNDANT
        if balance >= 500: return TreasuryStatus.NORMAL
        if balance >= 100: return TreasuryStatus.TIGHT
        if balance >= 0: return TreasuryStatus.CRITICAL
        return TreasuryStatus.COLLAPSED


@dataclass
class Event:
    """事件卡"""
    id: int
    round_number: int
    phase: str                          # 对应 GamePhase
    event_type: str                     # 'court_report', 'memorial', 'private_request', 'secret_order'
    proposer_id: Optional[int]          # 谁提出的
    description: str                    # 事件描述
    player_decision: str = ""           # 玩家的裁决/批示
    status: EventStatus = EventStatus.PENDING
    consequence: str = ""               # 推演结果
    urgency: str = "普通"               # 紧急程度：'紧急', '普通', '例行'
    financial_impact: str = ""          # 财政影响描述


@dataclass
class GameState:
    """全局游戏状态"""
    # 皇帝信息
    dynasty_name: str = ""              # 国号
    emperor_name: str = ""              # 皇帝名讳
    era_name: str = ""                  # 年号

    # 回合
    current_round: int = 1
    current_phase: GamePhase = GamePhase.BRIEFING

    # 皇帝属性
    emperor_energy: int = 5             # 精力值(初始5)
    max_energy: int = 5
    emperor_influence: int = 30         # 皇帝势力值
    emperor_prestige: int = 20          # 威望值
    imperial_guard_loyalty: int = 70    # 禁军忠诚度

    # 国库
    treasury_balance: float = 2000.0    # 国库总余额

    # 志向
    ambition: str = ""                  # 帝王志向
    ambition_counters: str = ""         # 志向追踪计数器（JSON）

    # 代际传承
    emperor_age: int = 20               # 皇帝年龄
    heir_id: Optional[int] = None       # 太子 character_id
    abdicated: bool = False             # 是否已禅让
    retired_emperor_name: str = ""      # 太上皇名号
    generation: int = 1                 # 当前第几代皇帝

    # 游戏设置
    difficulty: str = "普通"            # 难度：'简单'/'普通'/'困难'
    tutorial_completed: bool = False    # 新手引导是否完成

    # 状态
    game_over: bool = False
    game_over_reason: str = ""
    game_over_narrative: str = ""       # LLM 生成的游戏结束叙事文本
    consecutive_deficit_rounds: int = 0  # 连续亏空回合数
    rounds_without_incident: int = 0     # 连续平稳回合数(用于渐降策略)

    # 成就追踪（JSON 字符串，存储 init_achievement_tracking() 返回的字典）
    achievement_context: str = "{}"

    # 里程碑
    last_milestone_round: int = 0
    triggered_milestones: list[str] = field(default_factory=list)
    active_milestone: str = ""              # 当前活跃的里程碑事件名
    milestone_phase: int = 0                # 当前阶段（0=无活跃里程碑）
    milestone_rounds_active: int = 0        # 当前里程碑已持续的回合数
    milestone_phase_decided: bool = False   # 当前阶段是否已做决策

    # 当前回合的临时状态
    deferred_events: list[int] = field(default_factory=list)  # 待决事件ID列表
    current_dining_choice: Optional[int] = None
    current_sleeping_choice: Optional[int] = None  # None 表示独寝
    energy_used_this_study: int = 0     # 本回合御书房已消耗的精力

    # AI 对话会话（JSON 序列化）
    court_session_json: str = ""        # 朝堂对话会话
    study_session_json: str = ""        # 御书房召见会话
    round_context: str = ""             # 本回合各环节的上下文串联（累积文本）


@dataclass
class GlobalFact:
    """全局事实源中的一条记录"""
    id: int
    round_number: int
    description: str                    # 事实描述
    related_character_ids: list[int] = field(default_factory=list)

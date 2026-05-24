"""
皇帝模拟器 —— LLM 接入模块
OpenAI 兼容 API 的轻量客户端（纯标准库），以及各场景的提示构建器。
"""

import json
import os
import re
import urllib.request
import urllib.error
import socket
from dataclasses import dataclass, field
from typing import Optional

# ── 配置路径 ─────────────────────────────────────────────

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "llm_config.json")


# ── 数据类 ───────────────────────────────────────────────

@dataclass
class LLMConfig:
    enabled: bool = True
    api_key: str = ""
    base_url: str = "https://api.minimaxi.com/v1"
    model: str = "MiniMax-M2.7"
    max_tokens: int = 2048
    temperature: float = 0.8
    timeout_seconds: int = 30


@dataclass
class LLMCallResult:
    success: bool
    text: str = ""
    error: str = ""
    tokens_used: int = 0


# ── 配置加载 ─────────────────────────────────────────────

def load_llm_config(config_path: str = None) -> Optional[LLMConfig]:
    """
    从 llm_config.json 加载配置。
    文件不存在或 disabled 时返回 None（静默，不报错）。
    """
    path = config_path or _CONFIG_PATH
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not data.get("enabled", True):
            return None
        if not data.get("api_key"):
            return None
        return LLMConfig(
            enabled=True,
            api_key=data["api_key"],
            base_url=data.get("base_url", "https://api.minimaxi.com/v1"),
            model=data.get("model", "MiniMax-M2.7"),
            max_tokens=data.get("max_tokens", 1024),
            temperature=data.get("temperature", 0.8),
            timeout_seconds=data.get("timeout_seconds", 30),
        )
    except (json.JSONDecodeError, KeyError, OSError):
        return None


# ── LLM 客户端 ───────────────────────────────────────────

class LLMClient:
    """无状态的 LLM 客户端。一次创建，多次复用。"""

    def __init__(self, config: LLMConfig):
        self.config = config

    def is_available(self) -> bool:
        return bool(self.config and self.config.enabled and self.config.api_key)

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> LLMCallResult:
        """
        发送一次 chat completion 请求。
        所有异常都捕获为 LLMCallResult(success=False)，绝不抛出。
        """
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        body = {
            "model": self.config.model,
            "messages": messages,
            "max_tokens": max_tokens or self.config.max_tokens,
            "temperature": temperature or self.config.temperature,
        }
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.api_key}",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
                result = json.loads(raw)
                content = result["choices"][0]["message"]["content"]
                # 过滤推理模型的 <think>...</think> 块
                content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
                usage = result.get("usage", {})
                tokens = usage.get("total_tokens", 0)
                return LLMCallResult(success=True, text=content, tokens_used=tokens)
        except (urllib.error.URLError, socket.timeout, OSError) as e:
            return LLMCallResult(success=False, error=f"网络错误：{e}")
        except (json.JSONDecodeError, KeyError, IndexError) as e:
            return LLMCallResult(success=False, error=f"响应解析错误：{e}")
        except Exception as e:
            return LLMCallResult(success=False, error=f"未知错误：{e}")


# ── 便捷调用 ─────────────────────────────────────────────

def llm_generate_or_fallback(
    client: Optional[LLMClient],
    messages: list[dict[str, str]],
    fallback_text: str = "",
) -> str:
    """
    如果 client 可用且调用成功，返回 LLM 文本；否则返回 fallback_text。
    这是所有调用方在 main.py / engine.py 中使用的统一入口。
    """
    if client is None or not client.is_available():
        return fallback_text
    result = client.chat_completion(messages)
    if result.success:
        return result.text
    return fallback_text


# ═══════════════════════════════════════════════════════════
# 提示构建器（每个场景一个函数，返回 messages 数组）
# ═══════════════════════════════════════════════════════════

def _format_facts(facts: list[str], max_items: int = 5) -> str:
    """格式化事实账本为提示文本"""
    if not facts:
        return "（无特别记录）"
    return "\n".join(f"  - {f}" for f in facts[:max_items])


def _format_memories(memories: list[str], max_items: int = 3) -> str:
    """格式化最近记忆为提示文本"""
    if not memories:
        return "（无近期记忆）"
    return "\n".join(f"  - {m}" for m in memories[-max_items:])


def _state_brief(state) -> str:
    """生成游戏状态的简短摘要文本"""
    from .models import Treasury
    balance = state.treasury_balance
    status = Treasury.get_status(balance).value
    return (
        f"国号：{state.dynasty_name}，年号：{state.era_name}\n"
        f"皇帝：{state.emperor_name}，{state.emperor_age}岁\n"
        f"在位第{state.current_round}回合，第{state.generation}代\n"
        f"国库：{balance:.0f}两（{status}）\n"
        f"威望：{state.emperor_prestige} | 势力值：{state.emperor_influence}\n"
        f"禁军忠诚：{state.imperial_guard_loyalty}\n"
        f"帝王志向：{state.ambition or '未选定'}\n"
        f"难度：{state.difficulty}"
    )


def _character_card(c, scene: str, topic_boundary: str) -> str:
    """生成角色的系统提示卡"""
    lines = [
        f"【你的角色卡】",
        f"姓名：{c.name}",
        f"身份：{c.title}，{c.age}岁",
        f"性别：{c.gender.value if hasattr(c.gender, 'value') else c.gender}",
        f"出身：{c.background}",
        f"性格：{'、'.join(c.personality)}",
        f"派系：{c.faction}",
        f"忠诚度：{c.loyalty} | 好感度：{c.affection}",
        f"能力值：{c.ability} | 势力值：{c.influence}",
        "",
        f"【你对皇帝的态度】",
        f"{c.ai_params.attitude_to_emperor}",
        "",
        f"【你的核心目标】",
        f"{c.ai_params.core_goal}",
        "",
        f"【你当前关心的事】",
        f"{c.ai_params.current_concerns}",
        "",
        f"【你的说话风格】",
        f"{c.ai_params.speech_style}",
        "",
        f"【你知道的事实】",
        f"{_format_facts(c.facts_ledger)}",
        "",
        f"【近期记忆】",
        f"{_format_memories(c.memory_summary)}",
        "",
        f"【当前场景】",
        f"{scene}",
        f"氛围：{topic_boundary}",
    ]
    return "\n".join(lines)


# ── 1. 独寝内心独白 ─────────────────────────────────────

def build_solo_reflection_prompt(state, characters: list) -> list[dict]:
    """皇帝独寝时的内心独白"""
    from .database import get_conn
    brief = _state_brief(state)

    # 获取最近的事实
    recent_items = []
    try:
        conn = get_conn()
        rows = conn.execute(
            "SELECT description FROM global_facts ORDER BY id DESC LIMIT 5"
        ).fetchall()
        conn.close()
        recent_items = [r["description"] for r in rows]
    except Exception:
        pass

    recent_text = "\n".join(f"  - {r}" for r in recent_items) if recent_items else "（朝中无事）"

    system = (
        "你是一位中国古代文学的叙事者。请用优美的文言白话风格（明清小说体），"
        "撰写一段2-4句话的皇帝内心独白。\n"
        "\n"
        f"当前背景：\n{brief}\n"
        "\n"
        f"最近发生的事：\n{recent_text}\n"
        "\n"
        '请以第一人称"朕"的口吻写一段就寝前的内心独白，反映皇帝今夜的心境。'
        "可以思虑国事，可以感慨人生，也可以思念某人。"
        "只输出独白内容，不要额外解释，不要引号包裹。"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "请开始。"},
    ]


# ── 2. 用膳对话 ─────────────────────────────────────────

def build_dining_dialogue_prompt(character, state) -> list[dict]:
    """皇帝与某人共进晚膳时的对话"""
    card = _character_card(character, "御膳房，晚膳时分", "私密、放松")
    brief = _state_brief(state)

    system = (
        f"{card}\n"
        "\n"
        f"【朝廷概况】\n{brief}\n"
        "\n"
        "你正在与皇帝共进晚膳。这是一个放松的私人场合。\n"
        "话题边界：可以谈个人感受、家庭琐事、宫中见闻、儿时回忆。"
        "不要谈论朝政公事、不要递奏折、不要弹劾他人。\n"
        "\n"
        "请以你的人物身份和口吻，自然地说一段话。"
        "你可以主动挑起话题，可以表达对皇帝的关心，可以分享一件小事，"
        "也可以只是安静地陪伴。文言白话风格（明清小说体）。\n"
        "只输出对话内容，不要额外解释，不要用引号包裹。"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "请开始。"},
    ]


# ── 3. 就寝侍寝对话 ─────────────────────────────────────

def build_sleeping_dialogue_prompt(character, state) -> list[dict]:
    """皇帝翻牌子就寝时的睡前对话"""
    card = _character_card(character, "寝宫，就寝时分", "极度私密、温柔")

    # 附加状态
    extras = []
    if character.is_pregnant:
        extras.append(f"你目前有孕在身（已怀{character.pregnancy_rounds}回合）。")
    if character.affection >= 80:
        extras.append("皇帝近来对你宠爱有加，你心中充满温暖。")
    elif character.affection <= 30:
        extras.append("皇帝近来对你颇为冷淡，你心中有些失落。")

    extra_text = "\n".join(extras) if extras else ""

    system = (
        f"{card}\n"
        f"{extra_text}\n"
        "\n"
        f"夜深了，皇帝翻了你的牌子。这是你们最私密的时刻。\n"
        f"话题边界：只说枕边私语。"
        f"不要谈论朝政、不要提要求、不要抱怨。\n"
        "\n"
        "请以你的人物身份和口吻，说一段睡前枕边话。"
        "可以是温柔的关切，可以是轻轻的撒娇，也可以是安静的依偎。"
        "语气要柔软、私密，像是在耳边轻语。文言白话风格（明清小说体）。\n"
        "只输出对话内容，1-3句话即可，不要额外解释，不要引号包裹。"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "请开始。"},
    ]


# ── 4. 御书房召见对话 ───────────────────────────────────

def build_summon_dialogue_prompt(character, state, player_message: str) -> list[dict]:
    """皇帝在御书房召见某人时的对话"""
    card = _character_card(character, "御书房召见", "半正式、君臣奏对")

    system = (
        f"{card}\n"
        "\n"
        "你被皇帝召至御书房。这是一个半正式的场合——"
        "比上朝轻松，但比私下会面正式。\n"
        "话题边界：可以谈国事、可以谈个人想法、可以回应皇帝的询问。"
        "但注意分寸，不可过于放肆。\n"
        "\n"
        "皇帝对你说了一句话。请以你的人物身份和口吻做出回应。"
        "文言白话风格（明清小说体）。\n"
        "只输出你的回应内容，不要额外解释，不要用引号包裹。"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": f"皇帝说：「{player_message}」\n\n请你做出回应："},
    ]


# ── 5. 游戏结束叙事 ─────────────────────────────────────

def build_game_over_prompt(state, reason: str, characters: list, summary: str) -> list[dict]:
    """游戏结束时生成史官叙事"""
    from .models import Treasury
    brief = _state_brief(state)

    # 统计关键数据
    princes = [c for c in characters if c.role.value in ("皇子",) and c.is_alive]
    ministers = [c for c in characters if c.role.value == "大臣" and c.is_alive]
    consorts = [c for c in characters if c.role.value in ("皇后", "后妃") and c.is_alive]

    stats = (
        f"在位回合：{state.current_round}\n"
        f"存世皇子：{len(princes)}人\n"
        f"存世大臣：{len(ministers)}人\n"
        f"后妃人数：{len(consorts)}人\n"
        f"国库余额：{state.treasury_balance:.0f}两\n"
        f"帝王志向：{state.ambition or '未选定'}\n"
        f"传至第{state.generation}代\n"
        f"结局原因：{reason}"
    )

    check_amb = ""
    try:
        from .ambition import check_ambition_progress
        prog = check_ambition_progress(state, characters, [])  # 派系传空
        check_amb = f"帝王志向完成情况：{'已完成' if prog.all_met else '未完成'}"
    except Exception:
        check_amb = ""

    system = (
        "你是一位中国古代的史官，正在为一位驾崩或被废的皇帝撰写《本纪》的结尾。"
        '请以"太史公曰"或"史臣曰"的史书纪传体文风，撰写一段200-400字的叙事。\n'
        "\n"
        f"【在位概况】\n{stats}\n"
        f"{check_amb}\n"
        "\n"
        f"【在位大事记】\n{summary[:500]}\n"
        "\n"
        "请撰写这段历史的终结叙事。可以是悲剧性的、讽刺性的、"
        "或客观平静的历史叙述。要有史官的笔法和评价。文言白话风格。\n"
        "只输出叙事内容，以「史臣曰」或「太史公曰」开头。"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "请开始。"},
    ]


# ── 6. 批量上朝奏报（第二级，可选优化） ─────────────────

def build_batch_court_reports_prompt(
    ministers_data: list[dict], state
) -> list[dict]:
    """
    批量生成上朝奏报。
    ministers_data: [{"minister": Character, "topic": str}, ...]
    """
    brief = _state_brief(state)

    minister_texts = []
    for i, md in enumerate(ministers_data):
        m = md["minister"]
        topic = md.get("topic", "有事启奏")
        minister_texts.append(
            f"[大臣{i+1}]\n"
            f"姓名：{m.name}\n"
            f"职位：{m.title}\n"
            f"派系：{m.faction}\n"
            f"性格：{'、'.join(m.personality)}\n"
            f"说话风格：{m.ai_params.speech_style}\n"
            f"对皇帝态度：{m.ai_params.attitude_to_emperor}\n"
            f"忠诚度：{m.loyalty} | 势力值：{m.influence}\n"
            f"奏报主题：{topic}"
        )

    ministers_block = "\n\n".join(minister_texts)

    system = (
        "你正在模拟中国古代朝会。多位大臣将依次向你（皇帝）奏报。\n"
        "请为每位大臣撰写一段奏报文本，以该大臣的口吻说出。\n"
        "\n"
        f"【朝廷概况】\n{brief}\n"
        "\n"
        f"【今日上朝大臣】\n{ministers_block}\n"
        "\n"
        "请按以下格式输出（每个大臣一段，用标记分隔）：\n"
        "[大臣1]\n"
        "（大臣1的奏报内容，用该大臣的口吻）\n"
        "[大臣2]\n"
        "（大臣2的奏报内容）\n"
        "...\n"
        "\n"
        "要点：\n"
        "- 每个大臣的奏报要符合他的性格、派系和说话风格\n"
        "- 清流派大臣可能弹劾他人，军功派大臣可能谈边防\n"
        "- 奏报内容要具体、有实质内容，不要笼统\n"
        "- 文风：文言白话风格（明清小说体）\n"
        "- 只输出标记格式的奏报，不要额外解释"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "请开始。"},
    ]


# ── 7. 批量奏折（第二级，可选优化） ─────────────────────

def build_batch_memorials_prompt(
    memorial_topics: list[dict], state
) -> list[dict]:
    """
    批量生成御书房奏折。
    memorial_topics: [{"topic": str, "category": str}, ...]
    """
    brief = _state_brief(state)

    topics_text = "\n".join(
        f"  {i+1}. [{t['category']}] {t['topic']}"
        for i, t in enumerate(memorial_topics)
    )

    system = (
        "你正在模拟中国古代的奏折批阅场景。以下是从各地呈上来的奏折摘要。\n"
        "请为每份奏折撰写完整的奏折文本，以呈递官员的口吻书写。\n"
        "\n"
        f"【朝廷概况】\n{brief}\n"
        "\n"
        f"【奏折列表】\n{topics_text}\n"
        "\n"
        "请按以下格式输出（每份奏折用标记分隔）：\n"
        "[奏折1]\n"
        '（奏折全文，以地方官或相关大臣的口吻，包含"臣某某谨奏"的开头）\n'
        "[奏折2]\n"
        "...\n"
        "\n"
        "要点：\n"
        "- 每份奏折要有正式的格式和敬语\n"
        "- 内容要具体、详实，不要笼统\n"
        "- 紧急事项语气要急迫，例行事项可以平淡\n"
        "- 文风：文言白话风格（明清小说体）\n"
        "- 只输出标记格式的奏折文本，不要额外解释"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "请开始。"},
    ]

"""
皇帝模拟器 —— LLM 接入模块
OpenAI 兼容 API 的轻量客户端（纯标准库），以及各场景的提示构建器。
"""

import json
import os
import re
import sys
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
        # 等待提示：在发出请求前刷新输出，确保玩家不会面对空白屏幕
        print("  ⏳ 正在进行实时演算，请耐心等待……", end="", flush=True)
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
                print("\r" + " " * 40 + "\r", end="", flush=True)  # 清除等待提示
                result = json.loads(raw)
                content = result["choices"][0]["message"]["content"]
                # 过滤推理模型的 <think>...</think> 块
                content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
                usage = result.get("usage", {})
                tokens = usage.get("total_tokens", 0)
                return LLMCallResult(success=True, text=content, tokens_used=tokens)
        except (urllib.error.URLError, socket.timeout, OSError) as e:
            print("\r" + " " * 40 + "\r", end="", flush=True)  # 清除等待提示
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
    rank_info = ""
    if c.rank > 0:
        rank_info = f" | 品级：{c.rank}品"
    region_info = ""
    if c.region:
        region_info = f" | 辖区：{c.region}"

    lines = [
        f"【你的角色卡】",
        f"姓名：{c.name}",
        f"身份：{c.title}，{c.age}岁{rank_info}{region_info}",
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
    ctx = f"今日宫中：{state.round_context}\n" if state.round_context else ""

    system = (
        "你是一位中国古代文学的叙事者。请用优美的文言白话风格（明清小说体），"
        "撰写一段2-4句话的皇帝内心独白。\n"
        "\n"
        f"当前背景：\n{brief}\n"
        "\n"
        f"最近发生的事：\n{recent_text}\n"
        "\n"
        f"{ctx}"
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

    ctx = f"【今日宫中发生的事】\n{state.round_context}\n\n" if state.round_context else ""
    system = (
        f"{card}\n"
        "\n"
        f"【朝廷概况】\n{brief}\n"
        "\n"
        f"{ctx}"
        "你正在与皇帝共进晚膳。这是一个放松的私人场合。\n"
        "话题边界：可以谈个人感受、家庭琐事、宫中见闻、儿时回忆。"
        "如果今日宫中发生了什么事，你可以自然地提起。"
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

    ctx = f"【今日宫中发生的事】\n{state.round_context}\n\n" if state.round_context else ""
    system = (
        f"{card}\n"
        f"{extra_text}\n"
        "\n"
        f"{ctx}"
        f"夜深了，皇帝翻了你的牌子。这是你们最私密的时刻。\n"
        f"话题边界：只说枕边私语。"
        f"如果今日宫中发生了什么事，你可以轻声提起一两句，但不要长篇大论。"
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


# ═══════════════════════════════════════════════════════════
# 结构化输出解析器
# ═══════════════════════════════════════════════════════════

def _structured_output_instruction(include_options: bool = False) -> str:
    """生成追加到 system prompt 末尾的输出格式指令"""
    lines = [
        "",
        "═══════════════════════════════════════════",
        "【输出格式要求 —— 必须严格遵守】",
        "",
        "请按以下格式输出你的回复：",
        "",
        "<dialogue>",
        "（在此处撰写朝堂叙事和大臣对话。文言白话风格，明清小说体。",
        " 应包含场景描写、人物动作、人物对话。）",
        "</dialogue>",
        "",
        "<effects>",
        "（在此处列出本段对话中发生的关键事件。每行一条，格式如下：",
        " fact:一段事实描述       —— 例：fact:皇帝在朝堂上驳回了萧景桓的增兵请求",
        " fact:另一段事实         —— 例：fact:张廷玉因赈灾方案被采纳而面露得色",
        " 如果本轮没有任何值得记录的事实，请写：none",
        " 注意：不需要写数值变化（忠诚/好感/势力/国库等的增减将在回合结束后由史官统一推演评估）。",
        " 只需忠实记录发生了什么。）",
        "</effects>",
    ]
    if include_options:
        lines += [
            "",
            "<options>",
            "（重要：请基于刚才朝堂上各位大臣的发言，生成3个供皇帝选择的决策选项。",
            "",
            "【选项生成规则 —— 必须遵守】",
            "1. 选项必须以皇帝「朕」的第一人称视角书写，是皇帝的裁决，不是大臣的行为",
            "2. 每个选项应对应某位大臣的立场或方案，格式示例：",
            "   1. 采纳张廷玉之议：从国库拨银二十万两，即刻赈济江南灾民",
            "   2. 依萧景桓所奏：暂缓赈灾拨款，优先保障北境边防军需",
            "   3. 折衷处置：拨十万两赈灾，余款用于边防，不足之数令地方自筹",
            "3. 三个选项应覆盖不同的决策方向（如：偏文官立场 / 偏武将立场 / 折衷平衡）",
            "4. 选项要具体——包含明确的人名、数字、措施——使皇帝的选择能直接产生游戏后果",
            "5. 严禁生成让皇帝替大臣决定他们该做什么的选项。皇帝只做裁决：支持谁、不支持谁。）",
            "</options>",
        ]
    else:
        lines += [
            "",
            "<options>",
            "none",
            "</options>",
        ]
    lines.append("═══════════════════════════════════════════")
    return "\n".join(lines)


def _parse_effects_block(text: str) -> dict:
    """逐行解析 effects 块，返回结构化字典"""
    effects = {
        "loyalty_changes": {},
        "affection_changes": {},
        "influence_changes": {},
        "faction_power_changes": {},
        "treasury_delta": 0,
        "new_facts": [],
    }
    if not text or text.strip().lower() == "none":
        return effects

    for line in text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue

        for prefix, key in [("loyalty:", "loyalty_changes"),
                            ("affection:", "affection_changes"),
                            ("influence:", "influence_changes")]:
            if line.lower().startswith(prefix):
                match = re.match(rf"{re.escape(prefix)}\s*(.+?)\s*([+-]\d+)", line, re.IGNORECASE)
                if match:
                    effects[key][match.group(1).strip()] = int(match.group(2))
                break

        if line.lower().startswith("faction:"):
            match = re.match(r"faction:\s*(.+?)\s*([+-]\d+)", line, re.IGNORECASE)
            if match:
                effects["faction_power_changes"][match.group(1).strip()] = int(match.group(2))

        if line.lower().startswith("treasury:"):
            match = re.match(r"treasury:\s*([+-]?\d+)", line, re.IGNORECASE)
            if match:
                effects["treasury_delta"] = int(match.group(1))

        if line.lower().startswith("fact:"):
            fact_text = line[5:].strip()
            if fact_text:
                effects["new_facts"].append(fact_text)

    return effects


def _parse_options_block(text: str) -> list[str]:
    """解析 options 块为选项列表"""
    if not text or text.strip().lower() == "none":
        return []
    options = []
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        # 去掉可能的 <option>...</option> 包裹
        line = re.sub(r"</?option>\s*", "", line, flags=re.IGNORECASE)
        # 去掉可能的 option: 文本前缀
        line = re.sub(r"^option:\s*", "", line, flags=re.IGNORECASE)
        # 去掉行首的数字编号
        cleaned = re.sub(r"^\d+[\.\、\)）]\s*", "", line)
        if cleaned.strip():
            options.append(cleaned.strip())
    return options[:3]


def parse_structured_dialogue_output(raw_text: str) -> dict:
    """
    解析 LLM 输出中的结构化部分。
    100% 容错——任何标签解析失败都不崩溃。
    """
    result = {
        "dialogue": raw_text,
        "effects": {},
        "options": [],
    }

    d_match = re.search(r"<dialogue>\s*(.*?)\s*</dialogue>", raw_text, re.DOTALL)
    if d_match:
        result["dialogue"] = d_match.group(1).strip()

    e_match = re.search(r"<effects>\s*(.*?)\s*</effects>", raw_text, re.DOTALL)
    if e_match:
        result["effects"] = _parse_effects_block(e_match.group(1).strip())

    o_match = re.search(r"<options>\s*(.*?)\s*</options>", raw_text, re.DOTALL)
    if o_match:
        result["options"] = _parse_options_block(o_match.group(1).strip())

    return result


# ═══════════════════════════════════════════════════════════
# 8. 朝堂开幕
# ═══════════════════════════════════════════════════════════

def build_court_opening_prompt(
    ministers_data: list[dict],
    state,
    topics: list[str],
) -> list[dict]:
    """生成朝会开幕场景的 system + user messages"""
    brief = _state_brief(state)

    ministers_text_parts = []
    for md in ministers_data:
        m = md["minister"]
        topic = md.get("topic", "有事启奏")
        card = _character_card(m, "太和殿朝会", "正式、庄重")
        ministers_text_parts.append(f"{card}\n今日奏对主题：{topic}")

    ministers_block = "\n\n───\n\n".join(ministers_text_parts)
    topics_text = "\n".join(f"  - {t}" for t in topics)

    system = (
        '你是一个中国古代朝会的「叙事导演」。你负责以明清小说体的文言白话风格，'
        "生动地描绘朝堂场景和人物互动。\n"
        "\n"
        "【你的职责】\n"
        "- 描述朝堂氛围、人物神态和动作\n"
        "- 决定哪位大臣在何时发言、如何发言\n"
        "- 让大臣们根据自身性格、派系和立场进行奏对、辩驳\n"
        "- 在皇帝做出裁决后，推演大臣们的反应\n"
        "- 不同派系的大臣可能互相弹劾、反驳或附议\n"
        "\n"
        f"【朝廷概况】\n{brief}\n"
        "\n"
        f"【今日朝议议题】\n{topics_text}\n"
        "\n"
        f"【今日上朝大臣】\n{ministers_block}\n"
        "\n"
        "【场景规则】\n"
        "- 这是正式朝会，太和殿上，庄严肃穆\n"
        "- 大臣奏对须持笏板出班，口称「陛下」或「皇上」\n"
        "- 大臣之间的插话和辩驳是允许的，尤其政见不合者\n"
        "- 首辅大学士通常率先奏报\n"
        "- 太监王忠（若在场）负责唱喏和传话\n"
        "- 皇帝发言后，相关大臣应立即做出回应\n"
        "\n"
        "首次开幕：请生成今日朝堂的开场叙事。先以一段场景描写开篇，"
        "然后让第一位奏事的大臣出班发言。叙事应自然流畅，明清小说体。\n"
        "\n"
        f"{_structured_output_instruction(include_options=False)}"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "朝会开始。请生成今日朝堂的开场叙事。"},
    ]


# ═══════════════════════════════════════════════════════════
# 9. 朝堂自由发言回合
# ═══════════════════════════════════════════════════════════

def build_court_turn_prompt(
    session: dict,
    player_message: str,
    state,
    ministers: list,
) -> list[dict]:
    """玩家在朝堂上自由发言后，构建完整的 messages 发给 LLM"""
    include_options = (
        session.get("exchange_count", 0) >= 1
        and not session.get("current_options", [])
    )

    messages = list(session.get("messages", []))

    if include_options:
        user_content = (
            f"{player_message}\n\n"
            f"（注意：请在生成本轮朝堂叙事回复的同时，额外生成3个供皇帝选择的"
            f"决策选项放在 <options> 标签中。选项必须是皇帝的第一人称裁决"
            f"（如「采纳某大臣之议」「折衷两派意见」），"
            f"必须基于本段对话中大臣们提出的具体主张。"
            f"严禁让皇帝替大臣选择他们该怎么做。）"
        )
    else:
        user_content = player_message

    messages.append({"role": "user", "content": user_content})
    return messages


# ═══════════════════════════════════════════════════════════
# 10. 朝堂选项执行
# ═══════════════════════════════════════════════════════════

def build_court_option_prompt(
    session: dict,
    option_index: int,
    state,
    ministers: list,
) -> list[dict]:
    """玩家选择了 AI 生成的某个决策选项后，构建 messages 发给 LLM"""
    options = session.get("current_options", [])
    chosen = options[option_index] if option_index < len(options) else f"选项{option_index + 1}"

    messages = list(session.get("messages", []))

    user_content = (
        f"皇帝选择了以下决策：「{chosen}」\n\n"
        "请以叙事导演的身份，描述皇帝做出此决策后的朝堂场景："
        "大臣们的反应、接下来发生的事情。"
        "如果这个决策意味着某项政务已尘埃落定，"
        "请在叙事中自然地给出本议题的收尾。\n\n"
        f"{_structured_output_instruction(include_options=False)}"
    )

    messages.append({"role": "user", "content": user_content})
    return messages


# ═══════════════════════════════════════════════════════════
# 11. 御书房召见开场
# ═══════════════════════════════════════════════════════════

def build_summon_start_prompt(character, state) -> list[dict]:
    """替代当前的 build_summon_dialogue_prompt，生成召见开场白"""
    card = _character_card(character, "御书房召见", "半正式、君臣奏对")
    brief = _state_brief(state)

    ctx = f"【今日宫中发生的事】\n{state.round_context}\n\n" if state.round_context else ""
    system = (
        f"{card}\n"
        "\n"
        f"【朝廷概况】\n{brief}\n"
        "\n"
        f"{ctx}"
        "你被皇帝召至御书房。这是一个半正式的场合——"
        "比上朝轻松，但比私下会面正式。\n"
        "话题边界：可以谈国事、可以谈个人想法、可以回应皇帝的询问。"
        "如果今日朝堂上发生了什么事，你可以自然地提及。"
        "但注意分寸，不可过于放肆。\n"
        "\n"
        "请以你的人物身份和口吻，说一段开场白。"
        "你刚刚进入御书房，向皇帝行礼，等待皇帝开口。"
        "文言白话风格（明清小说体）。\n"
        "只输出你的开场话语和行为描述，不要额外解释，不要用引号包裹。"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "你进入御书房，向皇帝行礼。请开始。"},
    ]


# ═══════════════════════════════════════════════════════════
# 12. 御书房召见继续对话
# ═══════════════════════════════════════════════════════════

def build_summon_continue_prompt(
    session: dict,
    character,
    state,
    player_message: str,
) -> list[dict]:
    """御书房召见的多轮对话延续"""
    messages = list(session.get("messages", []))
    messages.append({"role": "user", "content": player_message})
    return messages


# ═══════════════════════════════════════════════════════════
# 13. 后果推演（史官视角）
# ═══════════════════════════════════════════════════════════

def build_consequences_prompt(
    dialogue_logs: list[dict],
    settlement_summary: str,
    state,
    characters: list,
) -> list[dict]:
    """
    构建"史官推演"prompt：汇总上一回合所有对话，统一判定数值后果。
    """
    # 整理对话文本（按时间顺序，标注场景）
    dialogue_text = ""
    for i, log in enumerate(dialogue_logs):
        phase_label = {
            "court": "朝堂",
            "summon": "御书房召见",
            "dining": "用膳",
            "sleeping": "就寝",
            "countermeasure": "反制措施",
        }.get(log["phase"], log["phase"])
        dialogue_text += (
            f"[{i+1}] ({phase_label}) {log['speaker_role']}：{log['dialogue_text']}\n"
        )

    if not dialogue_text:
        dialogue_text = "（本回合无对话记录）"

    # 人物摘要
    chars_text = ""
    for c in characters[:8]:  # 最多 8 人，控制 token
        chars_text += (
            f"- {c.name}（{c.faction}派），忠诚{c.loyalty}，好感{c.affection}，势力{c.influence}\n"
        )

    brief = _state_brief(state)

    system = (
        "你是当朝史官，负责记录和评估皇帝一日的言行及其产生的后果。\n"
        "你需要审阅以下一日内发生的所有对话，以客观、冷静的笔触，"
        "判断这些对话将产生怎样的实际影响。\n"
        "\n"
        "【评判尺度】\n"
        "- 忠诚度变化通常为 ±1 到 ±8\n"
        "- 好感度变化通常为 ±1 到 ±8\n"
        "- 势力变化通常为 ±1 到 ±5\n"
        "- 国库变化通常为 ±50 到 ±500\n"
        "- 重大的赏罚、人事任免可以有更大变化\n"
        "- 如果对话只是日常寒暄，可能不产生显著变化\n"
        "\n"
        "【输出格式 —— 必须严格遵守】\n"
        "<narrative>\n"
        "（2-4句话，以史官口吻概述这一日朝堂和后宫发生的事及其影响。"
        "文言白话风格。例如：\"是日，上于朝堂驳萧景桓增兵之议，"
        "清流派颇感失望。晚间召德妃共膳，帝妃相谈甚欢。\"）\n"
        "</narrative>\n"
        "\n"
        "<effects>\n"
        "loyalty:人物名+数值\n"
        "affection:人物名+数值\n"
        "influence:人物名+数值\n"
        "treasury:数值\n"
        "fact:事实描述\n"
        "（只列出真正发生变化的值，无变化则写 none）\n"
        "</effects>\n"
    )

    user = (
        f"【朝廷概况】\n{brief}\n"
        f"\n"
        f"【人物状态】\n{chars_text}\n"
        f"\n"
        f"【本回合结算摘要】\n{settlement_summary}\n"
        f"\n"
        f"【本日全部对话记录】\n{dialogue_text}\n"
        f"\n"
        f"请以史官身份，推演这一日对话产生的后果。"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def parse_consequences_output(raw_text: str) -> dict:
    """
    解析后果推演输出，返回 {"narrative": str, "effects": dict}
    effects 格式与 _parse_effects_block 一致。
    """
    result = {"narrative": "", "effects": _parse_effects_block("")}

    # 提取 <narrative>...</narrative>
    narrative_match = re.search(
        r"<narrative>(.*?)</narrative>", raw_text, re.DOTALL
    )
    if narrative_match:
        result["narrative"] = narrative_match.group(1).strip()

    # 提取 <effects>...</effects>
    effects_match = re.search(
        r"<effects>(.*?)</effects>", raw_text, re.DOTALL
    )
    if effects_match:
        result["effects"] = _parse_effects_block(effects_match.group(1).strip())

    return result


# ══════════════════════════════════════════════════════════════
# 人物批量生成 prompt builder
# ══════════════════════════════════════════════════════════════

def build_character_generation_prompt(
    dynasty_name: str,
    emperor_name: str,
    era_name: str,
    difficulty: str,
    batch_type: str,
    count: int,
    existing_names: list[str] = None,
    region_names: list[str] = None,
) -> list[dict]:
    """
    构建人物批量生成的 messages。

    batch_type: 'central'（京官）| 'regional'（地方官）| 'harem'（后宫+太后+太监）
    """
    existing_hint = ""
    if existing_names:
        existing_hint = f"\n已有人物姓名（请避免重名）：{'、'.join(existing_names)}"

    if batch_type == "central":
        role_desc = f"""你需要生成 {count} 名中央京官。
官职分配：首辅大学士(1人)、六部尚书各1人(吏户礼兵刑工)、大学士(2-4人)、侍郎(若干)、御史(若干)、翰林学士(若干)。
品级 1-5，首辅为 1 品，尚书 2 品，大学士 3 品，其余 4-5 品。
派系分布：清流派约占50%、军功派约20%、外戚派约15%、帝党约15%。
要求：至少3-4人有家族关系（父女、兄妹、姻亲等），标注在 family_connections 中。"""
    elif batch_type == "regional":
        region_str = "、".join(region_names) if region_names else "江南、中原、西北、西南、湖广、山东、巴蜀、塞北"
        role_desc = f"""你需要生成 {count} 名地方官员。
其中一半为地方文官(REGIONAL_CIVIL)，一半为地方武将(REGIONAL_MILITARY)。
分配到以下区域：{region_str}（每个区域至少1文1武）。
文官品级 4-7（巡抚、布政使、知府、知州），武官品级 4-7（总兵、副将、参将、守备）。
地方官不参与中央朝堂，但影响地方税收和治安。"""
    elif batch_type == "harem":
        role_desc = f"""你需要生成 {count} 名后宫与内廷人物。
包含：皇后1人(EMPRESS)、妃嫔{count - 3}人(CONSORT，品级包括贵妃、妃、嫔、贵人、常在、答应)、太后1人(EMPRESS_DOWAGER)、太监1人(EUNUCH)。
至少2名后妃与已生成的京官有家族关系（标注在 family_connections 中，用 character_id=-1 占位，relation 写清楚如"某某大臣之女"）。
太后应与某位京官或后妃有家族关系。"""
    else:
        role_desc = f"生成 {count} 名人物。"

    system_prompt = f"""你是中国古代人物设计大师，精通明清官制和人物塑造。

背景：国号{dynasty_name}，皇帝{emperor_name}，年号{era_name}，难度{difficulty}。新君即位，天下初定。

{role_desc}
{existing_hint}

输出格式：严格的 JSON 数组，每个人物一个对象，包含以下字段：

```json
[
  {{
    "name": "姓名（2-3字，用中文）",
    "gender": "男 或 女",
    "age": 年龄(25-65),
    "role": "角色枚举值",
    "title": "官职/封号",
    "background": "出身背景（一句话）",
    "faction": "派系（清流派/军功派/外戚派/帝党/内廷）",
    "personality": ["性格标签1", "性格标签2", "性格标签3"],
    "loyalty": 忠诚度(30-80),
    "affection": 好感度(30-70),
    "ability": 能力(3-9),
    "influence": 势力(5-50,与品级正相关),
    "rank": 品级(0-7,0为后妃/太后/太监),
    "region": "管辖区域（京官和后宫为空字符串）",
    "is_central_official": true/false,
    "core_goal": "核心政治目标（一句话）",
    "current_concerns": "当前关心的事",
    "attitude_to_emperor": "对新皇帝的态度和看法",
    "speech_style": "说话风格描述",
    "facts_ledger": ["背景事实1", "背景事实2"],
    "family_connections": [{{"character_id": -1, "relation": "关系描述", "name": "亲属姓名(暂用占位)"}}]
  }}
]
```

要求：
- 名字不能重复，必须各不相同
- 人物性格各异，不要脸谱化
- 派系分布合理，清流派（文官）占比最高
- 能力值 3-9，正态分布（5-6 居多，7-8 较少，9 极少）
- 忠诚度不全是满值，留有一些隐患空间
- 必须输出纯 JSON 数组，不要任何额外文字"""

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"请为{dynasty_name}朝廷生成{count}名{batch_type}类型人物。"},
    ]


def parse_character_batch_json(raw_text: str) -> list[dict]:
    """
    解析 LLM 返回的人物 JSON 数组。
    容错：尝试从文本中提取 JSON 数组，去掉 markdown 标记和 think 块。
    返回 dict 列表，解析失败返回空列表。
    """
    text = raw_text.strip()
    # 过滤 think 块
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    # 去掉 markdown 代码块标记
    text = re.sub(r"```json\s*", "", text)
    text = re.sub(r"```\s*", "", text)

    # 找第一个 [ 和最后一个 ]
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or start >= end:
        return []

    json_str = text[start:end + 1]
    try:
        data = json.loads(json_str)
        if isinstance(data, list):
            return data
    except json.JSONDecodeError:
        pass

    return []

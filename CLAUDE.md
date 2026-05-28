# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

中国古代皇帝模拟器 —— 回合制策略角色扮演游戏（v2.0）。玩家扮演皇帝，经历"昨日回顾→晨间密报→上朝→御书房→用膳→就寝→回合结算"的回合循环。核心玩法由 LLM AI 实时驱动，所有 NPC 对话、朝堂叙事均由大模型生成。CLI 终端界面。

完整游戏设计见 `游戏设计文档.md`（v2.0），所有机制以该文档为准。

## 运行方式

```bash
cd "/Users/wangyue/Documents/皇帝模拟器"
python3 game/main.py
```

- 删除 `game_save.db` 即可重新开始
- LLM 配置文件 `llm_config.json`（已 gitignore），格式见 `llm_config.example.json`

## 技术栈

- Python 3（仅标准库，零第三方依赖）
- SQLite 单文件数据库
- LLM：OpenAI 兼容 API（`urllib.request`，非 `openai` 包），当前使用 MiniMax-M2.7

## 架构层次

```
main.py              ── CLI 交互界面、游戏主循环、各环节展示
engine.py            ── 游戏引擎：回合状态机、规则调度、AI 会话管理、后果推演、反制措施、人物生成、官职升降、后宫管理、中期事件
rules.py             ── 规则引擎：威胁/派系/国库/好感度/后宫联动/怀孕计算/区域税收治安
database.py          ── SQLite 持久化：建表、CRUD、自动迁移（characters/regions 等）
models.py            ── 数据模型：所有 dataclass（Character/Region/GameState/Event 等）
init_data.py         ── 人物兜底模板生成器 + 名字池 + 官职模板 + 动态关系生成

llm.py               ── LLM 客户端 + 14 个 prompt builder（含人物生成）+ 结构化输出解析器
achievements.py      ── 19 个成就（6 大类），回合结算时检查
ambition.py          ── 7 种帝王志向追踪，胜利条件检查
children.py          ── 子嗣生成、教育、成年、竞争、册立
events.py            ── 随机事件 + 里程碑多回合危机事件
faction_evolution.py ── 派系分裂/结盟/崛起/衰落/消亡
history.py           ── 史官日志：全局事实、编年史、人物轨迹、在位总结
save_manager.py      ── 3 个存档位 + 自动存档
succession.py        ── 禅让、代际传承、新朝稳定检查
```

**依赖方向**：`main → engine → {rules, database, llm, achievements, ...} → models`（单向，无循环）

## 核心数据

### 数据库

- 单文件 SQLite，`game_save.db`，`engine.new_game()` 时由 `database.init_db()` 创建
- `database.get_conn()` 每次新建连接，用完需 `close()`
- `game_state` 表只有一行（id=1）
- JSON 字段通过 `json.dumps/loads` 序列化，新列通过循环 `ALTER TABLE ADD COLUMN` 兼容迁移
- 新表通过 `ensure_*` 系列函数兼容旧存档（`load_game()` 时自动调用）：
  - `ensure_turn_dialogue_log_table()` — 对话日志表
  - `ensure_character_new_columns()` — Character 的 7 个新列（rank/region/is_central_official 等）
  - `ensure_regions_table()` — 区域表
- `_row_to_character()` 使用 `_col()` 安全读取辅助函数，兼容旧数据库缺少新列的情况

### 关键数值

| 属性 | 范围 | 说明 |
|------|------|------|
| 忠诚度/好感度 | 0-100 | 核心人物关系 |
| 能力值 | 1-10 | 高能力+低忠诚=最大危险 |
| 势力值 | 1-100 | 朝中/宫中影响力 |
| 威胁等级 | 0-100 | ≥30 可反制，≥50 中度，≥70 高度 |
| 国库余额 | 浮点数 | >2000 充盈，<0 崩溃 |
| 精力值 | 1-5 | 御书房每回合可用操作次数 |
| 禁军忠诚度 | 0-100 | 影响刺杀成功率，可通过反制加强 |
| 情报预算 | 0/50/100/200 | 每回合密探经费，影响密报详细度 |

### 人物系统（AI 随机生成 + 兜底模板）

每周目新游戏，由 LLM 分三批随机生成约 34 名初始人物：
- **京官 14 人**（首辅、六部尚书、大学士、侍郎、御史、翰林学士等，品级 1-5）
- **地方官 12 人**（6 文官+6 武将，分配至 8 个区域，品级 4-7）
- **后宫/内廷 8 人**（皇后、5 妃嫔、太后、太监）

LLM 不可用时走 `init_data.py` 兜底模板规则生成。旧版 12 个固定人物保留作为终极回退。
新增角色类型：地方文官(`REGIONAL_CIVIL`)、地方武将(`REGIONAL_MILITARY`)。
Character 新增字段：`rank`(品级1-9)、`region`(管辖区)、`is_central_official`、`is_favored`、`months_in_palace`、`generated_by_ai`、`turn_created`。

### 区域系统

8 个区域（江南、中原、西北、西南、湖广、山东、巴蜀、塞北），存于 `regions` 表。每回合计算税收（受文官能力/忠诚/繁荣度影响）和治安（受武将能力/忠诚影响）。不参与朝堂但通过密报和随机事件影响游戏。

## 统一事后效果系统（核心架构）

**设计原则**：朝堂对话不实时生效。所有对话文本先存入 `turn_dialogue_log` 表，下一回合开始时由 LLM（以"史官"角色）统一推演后果。参考《历史模拟器崇祯》。

数据流：
```
回合N: 朝堂/召见/用膳/就寝 → 所有对话写入 turn_dialogue_log
  ↓
回合N+1.start_round():
  1. _process_round_consequences() → 读取上回合日志 → LLM 推演 → 解析 narrative + effects
  2. _validate_effects() 限幅 → _apply_dialogue_effects() 执行
  3. narrative 展示为"昨日回顾"，并注入 round_context
  4. 清理 5 回合前的旧日志
```

### LLM 不可用时的降级

`_fallback_consequences()` 规则兜底：上朝参与大臣 +1 忠诚、共膳 +3 好感、侍寝 +5 好感。

## LLM 系统关键设计

### AI 朝堂对话

朝堂采用 **"叙事导演"模式**——AI 不扮演单个大臣，而是控制整个朝堂场景：决定谁发言、谁插话、谁反驳。输出为明清小说体叙事 + 人物对话。

**对话流程**：
1. `start_court_dialogue()` → 生成朝堂开幕叙事 + 大臣率先奏报
2. 玩家自由发言或数字选选项 → `continue_court_dialogue()` / `select_court_option()` → AI 推演回应
3. 第 2 轮起，AI 自动生成 **3 个决策选项**（玩家可数字选择或继续自由打字）
4. 输入 `/退朝` → `end_court_dialogue()` → 展示"朝堂纪要" → 提示"详细影响将在明日揭晓"

**结构化输出格式**：AI 每次回复包含三部分（XML 标签分隔）：
```
<dialogue>叙事文本（展示给玩家）</dialogue>
<effects>仅记录 fact: 行（事实描述），不写数值变化。数值将在下回合由史官统一推演。</effects>
<options>3 个决策选项（第 2 轮起）</options>
```

解析器 100% 容错——标签解析失败不崩溃。

**朝堂 effects 现在是 facts-only**：`_structured_output_instruction()` 只要求 AI 输出 `fact:` 行。数值效果（loyalty/affection/influence/treasury）不由朝堂 AI 决定，而是交给后果推演判定。`continue_court_dialogue()` 和 `select_court_option()` 只调用 `_record_facts()` 写入 `global_facts`，不再调用 `_validate_effects()` + `_apply_dialogue_effects()`。

**选项生成规则**（第 2 轮起自动触发）：
- 选项必须以皇帝「朕」的第一人称视角书写（如「采纳张廷玉之议：拨款二十万两赈灾」）
- 每个选项对应某位大臣的具体提案，覆盖不同决策方向（偏文官/偏武将/折衷）
- 严禁生成「让皇帝替大臣决定他们该怎么做」的选项

**朝堂议题来源**：`start_court_dialogue()` 从 DB 读取最近 5 条 `global_facts` 和上一回合 `random_event`，按优先级分配给上朝大臣。真实事件优先，兜底用模板主题。

### 后果推演（build_consequences_prompt）

`llm.py` 中的 prompt builder。LLM 角色为"史官"。输入：上回合所有对话日志（按时间顺序、标注场景）+ 人物卡摘要 + 国库状态 + 结算摘要。输出 `<narrative>`（2-4句史官叙事）+ `<effects>`（数值变化）。由 `parse_consequences_output()` 解析。

### 跨回合上下文串联（round_context）

`GameState.round_context` 初始化现在包含三层信息（按优先级）：
1. 后果推演叙事（史官视角的"昨日回顾"）
2. 上回合对话摘录（每段截60字、去重、最多5段）
3. 上回合随机事件

后续环节（用膳、就寝、召见、独白）的 LLM prompt 均注入 `round_context`。

### 对话日志（turn_dialogue_log）

所有 AI 对话和玩家发言均写入该表（phase: court/summon/dining/sleeping/countermeasure）。埋点位置：
- `engine.py`：`start_court_dialogue()`, `continue_court_dialogue()`, `start_summon_dialogue()`, `continue_summon_dialogue()`, `end_summon_dialogue()`
- `main.py`：朝堂玩家输入、召见玩家输入、用膳 AI 开场/玩家消息/AI 回复、就寝独白/侍寝对话

### 降级策略

LLM 不可用时，`start_court_dialogue()` / `start_summon_dialogue()` 返回 `None`，main.py 自动回退到模板流程。`_process_round_consequences()` 走 `_fallback_consequences()` 规则兜底。

### 会话状态

朝堂和召见会话序列化为 JSON 存储在 `GameState.court_session_json` / `study_session_json` 中。会话存完整 OpenAI 格式 messages 历史。

### Effects 安全验证

`_validate_effects()` 硬限幅：loyalty/affection ±30，influence ±10，faction_power ±10，treasury ±1000。

### API 配置

`llm_config.json`（已 gitignore）包含 `enabled, api_key, base_url, model, max_tokens, temperature, timeout_seconds`。`load_llm_config()` 文件不存在或 disabled 时返回 None。

## 反制措施系统

御书房环节可执行，各消耗 1 精力。入口：威胁 ≥30 的人物列表。

| 操作 | 代价 | 效果 |
|------|------|------|
| **加强禁军** `G` | 100两 | `imperial_guard_loyalty +20` |
| **派员监视** `S1-S5` | 50两 | 目标威胁 -15，记录 global_fact |
| **明升暗降** `D1-D5` | 0两 | 目标势力 -30、好感 -20，同派系盟友好感 -10 |
| **逮捕审讯** `A1-A5` | 0两 | 需皇帝势力 > 目标势力。目标威胁归零、势力 -50、忠诚归零、处死。同派系忠诚/好感 -15/-10。皇帝威望 -5 |

反制操作自动写入 `turn_dialogue_log`（phase='countermeasure'），纳入下回合后果推演。实现：`engine.get_countermeasure_targets()` + `engine.execute_countermeasure()`。

## 其他系统

### 平稳期渐降

`GameState.rounds_without_incident` 追踪连续无事件回合。≥3 时：上朝大臣减至 2 人，LLM max_tokens 降至 1024。结算时若有随机事件或高度威胁则归零。

### 情报预算

御书房顶部可设置情报预算（0/50/100/200 两/回合），存入 `treasury.intelligence_budget`。通过 `engine.get_treasury()` + `engine.set_intelligence_budget()` 操作。

### 动态官职升降

御书房「人事任免」：`promote_character(cid)` / `demote_character(cid)`。晋升品级-1、势力+10、忠诚+10。贬黜品级+1、势力-20、忠诚-20、好感-15。若六部尚书被贬，自动从下级选人补缺。各消耗 1 精力。

### 后宫管理

御书房「后宫管理」：`depose_empress(cid)` 废后（降为妃嫔，势力-30，好感-50，家族惩罚），`install_empress(cid)` 立后（从妃嫔中选，势力+20，好感+20，家族受益），`take_consort(cid)` 纳妃。各消耗 1 精力。

### 中期人物事件

`_check_mid_game_events()` 每回合检查：
- **科举**（第6-10回合，30%）：生成 3-5 名进士，玩家选择录用
- **选秀**（第8-12回合，25%）：生成 3-5 名秀女，玩家选择纳入后宫
- 已触发过的事件不会重复（通过 global_facts 检查）

### 子嗣名字防重

`children.generate_child_name(gender, used_names)` 接受已用名字列表，避免重名。`start_round()` 中从已有子嗣收集名字。

### 朝堂内命令

- `/退朝` —— 结束早朝，展示"朝堂纪要"（本朝决策摘要）+ 提示详细影响明日揭晓
- `/查 <姓名>` —— 模糊查找人物，显示人物卡摘要（派系、忠诚、好感、能力、势力、威胁）。实现：`engine.get_character_by_name()`

## 回合内数据流

```
start_round()
  ├─ _process_round_consequences() → 读取上回合对话日志 → LLM 推演后果 → 应用数值变化
  ├─ 构建 round_context（后果叙事 + 对话摘录 + 随机事件）
  ├─ _check_mid_game_events() → 科举/选秀等中期人物事件检测
  ├─ 推进怀孕/威胁/派系/密报/里程碑/区域结算
  └─ 返回 round_info（含 consequence_narrative, mid_game_event 等）
  ↓
晨间密报前：展示"昨日回顾"（后果叙事 + 效果列表）+ 志向进度提示
  ├─ 科举/选秀事件：展示候选人 → 玩家选择录用/纳入
  ├─ 晨间密报：展示密报 → append_round_context()
  ├─ 上朝：AI 朝堂多轮对话(/退朝结束) → 退朝展示朝堂纪要
  ├─ 御书房：情报预算/待决事项/人事任免/后宫管理/地方政务/反制措施/召见多轮对话(/退下结束)/子嗣/禅让/成就/史官
  ├─ 用膳：选人 → LLM 开场对话 → 多轮自由聊天(/用膳完毕结束)
  ├─ 就寝：LLM 独白或侍寝对话
  └─ 结算：process_regional_settlement() → process_treasury_settlement() → _generate_compact_summary()
```

## 注意事项

- `llm_config.json` 含 API Key，**严禁提交到 Git**
- 中文引号 `「」` 在 Python 字符串中用单引号包裹，避免与 ASCII 双引号冲突
- MiniMax M2.7 输出含 `<think>...</think>` 推理块，`LLMClient.chat_completion()` 中已用正则过滤
- MiniMax 要求 messages 至少有一条 user 消息，所有 prompt builder 必须在 system 后追加 user 消息
- 朝堂使用 `/退朝` 结束，御书房召见使用 `/退下` 结束，用膳使用 `/用膳完毕` 结束
- 朝堂「留中」操作表示暂不处理/搁置，UI 中已附注 `（暂不处理，搁置）` 解释
- 待决事件显示时需附带 `proposer_id` 对应的人物名称（通过 `engine.get_character()` 查询）
- 旧存档自动兼容：`load_game()` 调用 `ensure_turn_dialogue_log_table()` 创建缺失的表
- 对话日志写入失败不崩溃（`_log_dialogue()` 内部 catch 所有异常）
- `_record_facts()` 写入 `global_facts` 时必须同时填入 `round_number`（该列 NOT NULL 且无默认值）
- `_row_to_character()` 使用 `_col(key, default)` 辅助函数安全读取新列，兼容旧数据库缺列情况
- 新游戏人物生成分三批（central/regional/harem），每批失败自动走 `init_data.generate_fallback_characters()` 兜底
- `family_connections` 中的 `character_id=-1` 占位符在 `new_game()` 末尾由 `_fix_family_placeholders()` 按姓名匹配修复
- 所有 LLM API 调用经 `LLMClient.chat_completion()` 统一入口，已内置等待提示（`⏳ 正在进行实时演算...`），请求返回后自动清除

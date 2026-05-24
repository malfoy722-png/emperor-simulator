# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

中国古代皇帝模拟器 —— 回合制策略角色扮演游戏。玩家扮演皇帝，经历"晨间密报→上朝→御书房→用膳→就寝→回合结算"的回合循环。目前为第 1 阶段：纯 Python + SQLite 的命令行骨架版本（无 UI、无 LLM 接入）。

完整游戏设计见 `游戏设计文档.md`（v2.0），所有机制以该文档为准。

## 技术栈

- Python 3（仅标准库，无第三方依赖）
- SQLite（单文件数据库，即存档文件 `game_save.db`）
- 未来：React + LLM API + Electron 桌面端

## 运行方式

```bash
cd "/Users/wangyue/Documents/皇帝模拟器"
python3 game/main.py
```

数据库自动创建在项目根目录的 `game_save.db`。删掉该文件即可重新开始。

## 架构层次

```
main.py          ── CLI 交互界面、游戏主循环、各环节的终端展示
engine.py        ── 游戏引擎：回合状态机、各环节处理、规则调度、回合结算
rules.py         ── 规则引擎：威胁等级/派系力量/国库结算/好感度变化/后宫联动/怀孕等计算
database.py      ── SQLite 持久化：建表、所有 CRUD 操作
models.py        ── 数据模型：Character/Faction/Event/Treasury/GameState 等 dataclass
init_data.py     ── 12 个初始人物卡 + 5 个派系 + 初始关系网
```

**依赖方向**：`main → engine → {rules, database, init_data} → models`（单向，无循环依赖）

## 核心数据

### 数据库

- 单文件 SQLite，路径 `game_save.db`，在 `engine.new_game()` 时由 `database.init_db()` 创建
- `database.get_conn()` 获取连接，每次调用新建连接（用完需 `close()`）
- `game_state` 表只有一行（id=1），存全局状态
- JSON 字段：`personality`、`family_connections`、`member_ids`、`deferred_events` 等，用 `json.dumps/loads` 序列化

### 关键数值范围

| 属性 | 范围 | 说明 |
|------|------|------|
| 忠诚度/好感度 | 0-100 | 核心人物关系指标 |
| 能力值 | 1-10 | 高能力+低忠诚=最大危险 |
| 势力值 | 1-100 | 人物在朝中/宫中的影响力 |
| 威胁等级 | 0-100 | 由公式计算，≥50中度威胁，≥70高度威胁 |
| 国库余额 | 浮点数 | >2000充盈，500-2000正常，<0崩溃 |
| 精力值 | 1-5 | 每回合御书房可用操作次数 |

### 人物 ID

初始 12 人固定 ID：1 张廷玉、2 萧景桓、3 沈衡、4 刘文昌、5 赵谦、6 周世安、7 马援、8 崇庆太后、9 沈皇后、10 德妃萧氏、11 贤妃周氏、12 王忠（太监）。

### 回合内主要变动数据（在内存中，结算后写入 DB）

- `GameState.emperor_energy` / `energy_used_this_study`：御书房精力消耗
- `GameState.deferred_events`：上朝暂缓的事件 ID 列表
- `GameState.current_dining_choice` / `current_sleeping_choice`：本回合用膳/就寝选择
- `Character.loyalty` / `affection` / `influence`：在各环节中被 rules.py 函数修改

## LLM 接入预留点

以下位置已预留 AI 接入接口（当前为模板占位文本），接入 LLM 时从这里改：

1. **engine.py `_generate_report_for_minister()`** —— 上朝大臣奏报内容 → 替换模板为 LLM 生成
2. **engine.py `_generate_intel_briefing()`** —— 晨间密报 → 替换模板为 LLM 生成
3. **engine.py `_generate_memorials()`** —— 御书房奏折 → 替换模板为 LLM 生成
4. **engine.py `_generate_round_summary()`** —— 回合总结 → 替换模板为 LLM 生成
5. **main.py 各环节对话处** —— 用膳/就寝/召见对话 → 注释标注"在完整版本中，此处将由AI生成"
6. **engine.py `_check_game_over()`** —— 暗杀/政变叙事文本 → 替换模板为 LLM 生成

LLM 调用的三级生成策略（模板/批量/关键对话）详见设计文档 9.5 节。

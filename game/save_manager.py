"""
皇帝模拟器 —— 多存档管理器
支持 3 个存档位 + 自动存档
"""

import os
import shutil
import sqlite3
from datetime import datetime
from typing import Optional

# ── 路径配置 ─────────────────────────────────────────────

SAVE_DIR = "/Users/wangyue/Documents/皇帝模拟器"
MAIN_DB = "game_save.db"
BACKUP_DB = "save_backup.db"

SAVE_SLOTS = {
    1: "save_slot1.db",
    2: "save_slot2.db",
    3: "save_slot3.db",
    "auto": "save_auto.db",
}

_current_slot: Optional[int] = None  # 当前游戏加载自哪个存档位


# ── 内部辅助 ─────────────────────────────────────────────

def _main_db_path() -> str:
    return os.path.join(SAVE_DIR, MAIN_DB)


def _backup_db_path() -> str:
    return os.path.join(SAVE_DIR, BACKUP_DB)


def _format_timestamp(filepath: str) -> str:
    """返回文件的修改时间，格式化的字符串"""
    try:
        timestamp = os.path.getmtime(filepath)
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")
    except OSError:
        return "未知"


# ── 基础路径函数 ─────────────────────────────────────────

def get_save_slot_path(slot) -> str:
    """
    返回存档位对应的完整文件路径。
    slot 可以是 1, 2, 3 或 "auto"。
    """
    if slot not in SAVE_SLOTS:
        raise ValueError(f"无效的存档位: {slot}，可用值: 1, 2, 3, 'auto'")
    return os.path.join(SAVE_DIR, SAVE_SLOTS[slot])


# ── 存档元数据 ───────────────────────────────────────────

def get_save_metadata(slot) -> Optional[dict]:
    """
    读取存档文件的元数据（不加载完整游戏）。
    检查文件是否存在，读取 game_state 表的关键信息。

    返回格式:
        {
            "exists": True/False,
            "dynasty_name": str,
            "emperor_name": str,
            "era_name": str,
            "current_round": int,
            "treasury_balance": float,
            "emperor_age": int,
            "ambition": str,
            "generation": int,
            "game_over": bool,
            "last_modified": str,  # 文件修改时间，格式 "YYYY-MM-DD HH:MM"
        }

    如果文件不存在，返回 {"exists": False}。
    如果读取失败，返回 None。
    """
    filepath = get_save_slot_path(slot)

    if not os.path.exists(filepath):
        return {"exists": False}

    conn = None
    try:
        conn = sqlite3.connect(filepath)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        c.execute("SELECT * FROM game_state WHERE id = 1")
        row = c.fetchone()

        if row is None:
            return {"exists": False}

        return {
            "exists": True,
            "dynasty_name": row["dynasty_name"] or "",
            "emperor_name": row["emperor_name"] or "",
            "era_name": row["era_name"] or "",
            "current_round": row["current_round"] or 0,
            "treasury_balance": row["treasury_balance"] or 0.0,
            "emperor_age": row["emperor_age"] or 0,
            "ambition": row["ambition"] or "",
            "generation": row["generation"] or 1,
            "game_over": bool(row["game_over"]),
            "last_modified": _format_timestamp(filepath),
        }
    except (sqlite3.Error, sqlite3.DatabaseError):
        return None
    finally:
        if conn:
            conn.close()


def list_all_saves() -> list[dict]:
    """
    列出所有存档位的信息，按 slot 排序（1, 2, 3, auto）。

    返回:
        [
            {"slot": 1, **metadata},
            {"slot": 2, **metadata},
            {"slot": 3, **metadata},
            {"slot": "auto", **metadata},
        ]
    """
    results = []
    for slot in [1, 2, 3, "auto"]:
        metadata = get_save_metadata(slot)
        entry = {"slot": slot}
        if metadata:
            entry.update(metadata)
        else:
            entry["exists"] = False
        results.append(entry)
    return results


# ── 存档操作 ─────────────────────────────────────────────

def save_to_slot(slot) -> bool:
    """
    将当前游戏（game_save.db）复制到指定存档位。
    使用 shutil.copy2 保留文件元数据。

    返回 True 表示成功，False 表示失败。
    """
    src = _main_db_path()
    dst = get_save_slot_path(slot)

    if not os.path.exists(src):
        return False

    try:
        dst_dir = os.path.dirname(dst)
        if dst_dir:
            os.makedirs(dst_dir, exist_ok=True)
        shutil.copy2(src, dst)
        return True
    except (OSError, shutil.Error):
        return False


def load_from_slot(slot) -> bool:
    """
    将指定存档位复制为当前游戏（game_save.db）。
    先备份当前 game_save.db 到 save_backup.db，然后复制存档。
    加载后记录 _current_slot。

    返回 True 表示成功，False 表示失败。
    """
    global _current_slot
    src = get_save_slot_path(slot)

    if not os.path.exists(src):
        return False

    main_db = _main_db_path()
    backup_db = _backup_db_path()

    try:
        # 先备份当前存档
        if os.path.exists(main_db):
            shutil.copy2(main_db, backup_db)

        # 复制目标存档为当前游戏
        shutil.copy2(src, main_db)

        # 记录加载来源（auto 存档不计入 _current_slot）
        _current_slot = slot if isinstance(slot, int) else None

        return True
    except (OSError, shutil.Error):
        # 如果备份成功了但复制失败，尝试恢复
        if os.path.exists(backup_db) and not os.path.exists(main_db):
            try:
                shutil.copy2(backup_db, main_db)
            except OSError:
                pass
        return False


def delete_slot(slot) -> bool:
    """
    删除指定存档位的文件。

    返回 True 表示成功（或文件本来就不存在），False 表示删除失败。
    """
    filepath = get_save_slot_path(slot)

    if not os.path.exists(filepath):
        return True

    try:
        os.remove(filepath)
        return True
    except OSError:
        return False


def auto_save(slot: int = 1) -> bool:
    """
    自动存档。
    如果当前游戏是从某个存档位加载的（_current_slot 不为 None），
    就存回那个位；否则使用指定的 slot（默认 1）。

    返回 True 表示成功，False 表示失败。
    """
    target = _current_slot if _current_slot is not None else slot
    return save_to_slot(target)


def get_current_slot() -> Optional[int]:
    """
    返回当前游戏是从哪个存档位加载的。
    新游戏（从未加载过存档）返回 None。
    从 auto 存档加载也返回 None。
    """
    return _current_slot


# ── 显示格式化 ───────────────────────────────────────────

def format_save_summary(slot_info: dict) -> str:
    """
    格式化单个存档的信息为一行展示文本。

    输入: slot_info 字典，包含 slot 编号和元数据字段（与 list_all_saves 返回的格式一致）。

    示例输出:
        [存档1] 大明 | 朱元璋 | 洪武 | 第15回合 | 国库2300两 | 洪武大帝 | 2024-01-15 14:30
        [存档2] 空
    """
    slot = slot_info.get("slot", "?")
    slot_label = f"[存档{slot}]"

    if not slot_info.get("exists", False):
        return f"{slot_label} 空"

    dynasty = slot_info.get("dynasty_name", "") or "???"
    emperor = slot_info.get("emperor_name", "") or "???"
    era = slot_info.get("era_name", "") or "???"
    round_num = slot_info.get("current_round", 0)
    treasury = slot_info.get("treasury_balance", 0.0)
    ambition = slot_info.get("ambition", "") or ""
    last_mod = slot_info.get("last_modified", "")

    parts = [
        slot_label,
        dynasty,
        emperor,
        era,
        f"第{round_num}回合",
        f"国库{treasury:.0f}两",
    ]
    if ambition:
        parts.append(ambition)
    if last_mod:
        parts.append(last_mod)

    return " | ".join(parts)

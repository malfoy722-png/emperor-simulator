"""
皇帝模拟器 —— 数据库层
SQLite 建表、CRUD 操作、数据持久化
"""

import sqlite3
import json
import os
from typing import Optional
from .models import (
    Character, Faction, CharacterRelation, Treasury, Region,
    Event, GameState, GlobalFact, AIBehaviorParams,
    Gender, CharacterRole, GamePhase, EventStatus,
    PaceMode
)

DB_PATH = None  # 在 init_db 时设置


def set_db_path(path: str):
    global DB_PATH
    DB_PATH = path


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# ── 建表 ─────────────────────────────────────────────────

def init_db(db_path: str):
    """初始化数据库，建表"""
    set_db_path(db_path)

    # 如果数据库文件已存在，删除重建（新游戏）
    if os.path.exists(db_path):
        os.remove(db_path)

    conn = get_conn()
    c = conn.cursor()

    # 角色表
    c.execute('''
        CREATE TABLE characters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            gender TEXT NOT NULL,
            age INTEGER NOT NULL,
            role TEXT NOT NULL,
            title TEXT DEFAULT '',
            background TEXT DEFAULT '',
            faction TEXT DEFAULT '',
            personality TEXT DEFAULT '[]',
            loyalty INTEGER DEFAULT 50,
            affection INTEGER DEFAULT 50,
            ability INTEGER DEFAULT 5,
            influence INTEGER DEFAULT 10,
            is_alive INTEGER DEFAULT 1,
            is_emperor INTEGER DEFAULT 0,
            is_eunuch INTEGER DEFAULT 0,
            is_pregnant INTEGER DEFAULT 0,
            pregnancy_rounds INTEGER DEFAULT 0,
            pregnancy_required INTEGER DEFAULT 4,
            parent_id INTEGER,
            is_adult INTEGER DEFAULT 0,
            education_type TEXT DEFAULT '',
            education_progress INTEGER DEFAULT 0,
            personality_trait TEXT DEFAULT '',
            faction_tendency TEXT DEFAULT '',
            is_heir INTEGER DEFAULT 0,
            birth_round INTEGER DEFAULT 0,
            family_connections TEXT DEFAULT '[]',
            core_goal TEXT DEFAULT '',
            current_concerns TEXT DEFAULT '',
            attitude_to_emperor TEXT DEFAULT '',
            speech_style TEXT DEFAULT '',
            facts_ledger TEXT DEFAULT '[]',
            memory_summary TEXT DEFAULT '[]',
            threat_level_value REAL DEFAULT 0.0,
            rank INTEGER DEFAULT 3,
            region TEXT DEFAULT '',
            is_central_official INTEGER DEFAULT 1,
            is_favored INTEGER DEFAULT 0,
            months_in_palace INTEGER DEFAULT 0,
            generated_by_ai INTEGER DEFAULT 0,
            turn_created INTEGER DEFAULT 0
        )
    ''')

    # 派系表
    c.execute('''
        CREATE TABLE factions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            power_value REAL DEFAULT 20.0,
            cohesion REAL DEFAULT 1.0,
            core_interests TEXT DEFAULT '',
            member_ids TEXT DEFAULT '[]'
        )
    ''')

    # 人物关系表
    c.execute('''
        CREATE TABLE character_relations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            character_id INTEGER NOT NULL,
            target_id INTEGER NOT NULL,
            relation_type TEXT NOT NULL,
            strength INTEGER DEFAULT 50,
            FOREIGN KEY (character_id) REFERENCES characters(id),
            FOREIGN KEY (target_id) REFERENCES characters(id)
        )
    ''')

    # 国库记录表（每回合一条）
    c.execute('''
        CREATE TABLE treasury (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            round_number INTEGER NOT NULL,
            agriculture_tax INTEGER DEFAULT 500,
            commerce_tax INTEGER DEFAULT 200,
            salt_iron_revenue INTEGER DEFAULT 150,
            customs_revenue INTEGER DEFAULT 100,
            military_expense INTEGER DEFAULT 300,
            salary_expense INTEGER DEFAULT 200,
            palace_expense INTEGER DEFAULT 100,
            infrastructure_expense INTEGER DEFAULT 50,
            intelligence_budget INTEGER DEFAULT 0
        )
    ''')

    # 事件卡表
    c.execute('''
        CREATE TABLE events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            round_number INTEGER NOT NULL,
            phase TEXT DEFAULT '',
            event_type TEXT DEFAULT '',
            proposer_id INTEGER,
            description TEXT DEFAULT '',
            player_decision TEXT DEFAULT '',
            status TEXT DEFAULT 'pending',
            consequence TEXT DEFAULT '',
            urgency TEXT DEFAULT '普通',
            financial_impact TEXT DEFAULT ''
        )
    ''')

    # 游戏状态表（单行）
    c.execute('''
        CREATE TABLE game_state (
            id INTEGER PRIMARY KEY DEFAULT 1,
            dynasty_name TEXT DEFAULT '',
            emperor_name TEXT DEFAULT '',
            era_name TEXT DEFAULT '',
            current_round INTEGER DEFAULT 1,
            current_phase TEXT DEFAULT '晨间密报',
            emperor_energy INTEGER DEFAULT 5,
            max_energy INTEGER DEFAULT 5,
            emperor_influence INTEGER DEFAULT 30,
            emperor_prestige INTEGER DEFAULT 20,
            imperial_guard_loyalty INTEGER DEFAULT 70,
            treasury_balance REAL DEFAULT 2000.0,
            ambition TEXT DEFAULT '',
            ambition_counters TEXT DEFAULT '',
            emperor_age INTEGER DEFAULT 20,
            heir_id INTEGER,
            abdicated INTEGER DEFAULT 0,
            retired_emperor_name TEXT DEFAULT '',
            generation INTEGER DEFAULT 1,
            difficulty TEXT DEFAULT '普通',
            tutorial_completed INTEGER DEFAULT 0,
            game_over INTEGER DEFAULT 0,
            game_over_reason TEXT DEFAULT '',
            consecutive_deficit_rounds INTEGER DEFAULT 0,
            rounds_without_incident INTEGER DEFAULT 0,
            last_milestone_round INTEGER DEFAULT 0,
            triggered_milestones TEXT DEFAULT '[]',
            active_milestone TEXT DEFAULT '',
            milestone_phase INTEGER DEFAULT 0,
            milestone_rounds_active INTEGER DEFAULT 0,
            milestone_phase_decided INTEGER DEFAULT 0,
            deferred_events TEXT DEFAULT '[]',
            current_dining_choice INTEGER,
            current_sleeping_choice INTEGER,
            energy_used_this_study INTEGER DEFAULT 0,
            achievement_context TEXT DEFAULT '{}',
            game_over_narrative TEXT DEFAULT ''
        )
    ''')

    # 兼容旧数据库：尝试添加新列
    for col, default in [
        ("achievement_context", "'{}'"),
        ("game_over_narrative", "''"),
        ("court_session_json", "''"),
        ("study_session_json", "''"),
        ("round_context", "''"),
    ]:
        try:
            c.execute(f"ALTER TABLE game_state ADD COLUMN {col} TEXT DEFAULT {default}")
        except sqlite3.OperationalError:
            pass

    # 全局事实源表
    c.execute('''
        CREATE TABLE global_facts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            round_number INTEGER NOT NULL,
            description TEXT DEFAULT '',
            related_character_ids TEXT DEFAULT '[]'
        )
    ''')

    # 回合历史表
    c.execute('''
        CREATE TABLE round_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            round_number INTEGER NOT NULL,
            summary TEXT DEFAULT ''
        )
    ''')

    # 对话日志表（每回合各环节的对话文本）
    try:
        c.execute('''
            CREATE TABLE turn_dialogue_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                round_number INTEGER NOT NULL,
                phase TEXT NOT NULL,
                character_id INTEGER,
                character_name TEXT DEFAULT '',
                dialogue_text TEXT NOT NULL,
                speaker_role TEXT NOT NULL
            )
        ''')
    except sqlite3.OperationalError:
        pass  # 表已存在（兼容旧数据库）

    # 区域表
    c.execute('''
        CREATE TABLE IF NOT EXISTS regions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            governor_id INTEGER DEFAULT 0,
            military_id INTEGER DEFAULT 0,
            tax_contribution REAL DEFAULT 0.0,
            security_level INTEGER DEFAULT 50,
            population INTEGER DEFAULT 100000,
            prosperity INTEGER DEFAULT 50
        )
    ''')

    conn.commit()
    conn.close()


# ── 角色 CRUD ────────────────────────────────────────────

def _row_to_character(row) -> Character:
    """将数据库行转为 Character 对象"""
    def _col(key, default=None):
        """安全读取列，兼容旧数据库缺少新列的情况"""
        try:
            val = row[key]
            return val if val is not None else default
        except (KeyError, IndexError):
            return default

    return Character(
        id=row['id'],
        name=row['name'],
        gender=Gender(row['gender']),
        age=row['age'],
        role=CharacterRole(row['role']),
        title=row['title'],
        background=row['background'],
        faction=row['faction'],
        personality=json.loads(row['personality']),
        loyalty=row['loyalty'],
        affection=row['affection'],
        ability=row['ability'],
        influence=row['influence'],
        is_alive=bool(row['is_alive']),
        is_emperor=bool(row['is_emperor']),
        is_eunuch=bool(row['is_eunuch']),
        is_pregnant=bool(row['is_pregnant']),
        pregnancy_rounds=row['pregnancy_rounds'],
        pregnancy_required=row['pregnancy_required'],
        parent_id=row['parent_id'],
        is_adult=bool(row['is_adult']),
        education_type=row['education_type'] or '',
        education_progress=row['education_progress'] or 0,
        personality_trait=row['personality_trait'] or '',
        faction_tendency=row['faction_tendency'] or '',
        is_heir=bool(row['is_heir']),
        birth_round=row['birth_round'] or 0,
        family_connections=json.loads(row['family_connections']),
        ai_params=AIBehaviorParams(
            core_goal=row['core_goal'],
            current_concerns=row['current_concerns'],
            attitude_to_emperor=row['attitude_to_emperor'],
            speech_style=row['speech_style'],
        ),
        facts_ledger=json.loads(row['facts_ledger']),
        memory_summary=json.loads(row['memory_summary']),
        threat_level_value=row['threat_level_value'],
        rank=int(_col('rank', 3)),
        region=str(_col('region', '')),
        is_central_official=bool(_col('is_central_official', 1)),
        is_favored=bool(_col('is_favored', 0)),
        months_in_palace=int(_col('months_in_palace', 0)),
        generated_by_ai=bool(_col('generated_by_ai', 0)),
        turn_created=int(_col('turn_created', 0)),
    )


def insert_character(c: Character) -> int:
    conn = get_conn()
    cur = conn.execute('''
        INSERT INTO characters (
            name, gender, age, role, title, background, faction,
            personality, loyalty, affection, ability, influence,
            is_alive, is_emperor, is_eunuch,
            is_pregnant, pregnancy_rounds, pregnancy_required,
            parent_id, is_adult,
            education_type, education_progress, personality_trait,
            faction_tendency, is_heir, birth_round,
            family_connections, core_goal, current_concerns,
            attitude_to_emperor, speech_style,
            facts_ledger, memory_summary, threat_level_value,
            rank, region, is_central_official,
            is_favored, months_in_palace,
            generated_by_ai, turn_created
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        c.name, c.gender.value, c.age, c.role.value,
        c.title, c.background, c.faction,
        json.dumps(c.personality, ensure_ascii=False),
        c.loyalty, c.affection, c.ability, c.influence,
        int(c.is_alive), int(c.is_emperor), int(c.is_eunuch),
        int(c.is_pregnant), c.pregnancy_rounds, c.pregnancy_required,
        c.parent_id, int(c.is_adult),
        c.education_type, c.education_progress, c.personality_trait,
        c.faction_tendency, int(c.is_heir), c.birth_round,
        json.dumps(c.family_connections, ensure_ascii=False),
        c.ai_params.core_goal, c.ai_params.current_concerns,
        c.ai_params.attitude_to_emperor, c.ai_params.speech_style,
        json.dumps(c.facts_ledger, ensure_ascii=False),
        json.dumps(c.memory_summary, ensure_ascii=False),
        c.threat_level_value,
        c.rank, c.region, int(c.is_central_official),
        int(c.is_favored), c.months_in_palace,
        int(c.generated_by_ai), c.turn_created,
    ))
    conn.commit()
    cid = cur.lastrowid
    conn.close()
    return cid


def update_character(c: Character):
    conn = get_conn()
    conn.execute('''
        UPDATE characters SET
            name=?, gender=?, age=?, role=?, title=?, background=?, faction=?,
            personality=?, loyalty=?, affection=?, ability=?, influence=?,
            is_alive=?, is_emperor=?, is_eunuch=?,
            is_pregnant=?, pregnancy_rounds=?, pregnancy_required=?,
            parent_id=?, is_adult=?,
            education_type=?, education_progress=?, personality_trait=?,
            faction_tendency=?, is_heir=?, birth_round=?,
            family_connections=?, core_goal=?, current_concerns=?,
            attitude_to_emperor=?, speech_style=?,
            facts_ledger=?, memory_summary=?, threat_level_value=?,
            rank=?, region=?, is_central_official=?,
            is_favored=?, months_in_palace=?,
            generated_by_ai=?, turn_created=?
        WHERE id=?
    ''', (
        c.name, c.gender.value, c.age, c.role.value,
        c.title, c.background, c.faction,
        json.dumps(c.personality, ensure_ascii=False),
        c.loyalty, c.affection, c.ability, c.influence,
        int(c.is_alive), int(c.is_emperor), int(c.is_eunuch),
        int(c.is_pregnant), c.pregnancy_rounds, c.pregnancy_required,
        c.parent_id, int(c.is_adult),
        c.education_type, c.education_progress, c.personality_trait,
        c.faction_tendency, int(c.is_heir), c.birth_round,
        json.dumps(c.family_connections, ensure_ascii=False),
        c.ai_params.core_goal, c.ai_params.current_concerns,
        c.ai_params.attitude_to_emperor, c.ai_params.speech_style,
        json.dumps(c.facts_ledger, ensure_ascii=False),
        json.dumps(c.memory_summary, ensure_ascii=False),
        c.threat_level_value,
        c.rank, c.region, int(c.is_central_official),
        int(c.is_favored), c.months_in_palace,
        int(c.generated_by_ai), c.turn_created,
        c.id,
    ))
    conn.commit()
    conn.close()


def get_character(cid: int) -> Optional[Character]:
    conn = get_conn()
    row = conn.execute('SELECT * FROM characters WHERE id=?', (cid,)).fetchone()
    conn.close()
    return _row_to_character(row) if row else None


def get_all_characters(alive_only: bool = True) -> list[Character]:
    conn = get_conn()
    if alive_only:
        rows = conn.execute('SELECT * FROM characters WHERE is_alive=1 ORDER BY id').fetchall()
    else:
        rows = conn.execute('SELECT * FROM characters ORDER BY id').fetchall()
    conn.close()
    return [_row_to_character(r) for r in rows]


def get_characters_by_role(role: CharacterRole) -> list[Character]:
    conn = get_conn()
    rows = conn.execute(
        'SELECT * FROM characters WHERE role=? AND is_alive=1 ORDER BY id',
        (role.value,)
    ).fetchall()
    conn.close()
    return [_row_to_character(r) for r in rows]


def get_characters_by_faction(faction_name: str) -> list[Character]:
    conn = get_conn()
    rows = conn.execute(
        'SELECT * FROM characters WHERE faction=? AND is_alive=1 ORDER BY id',
        (faction_name,)
    ).fetchall()
    conn.close()
    return [_row_to_character(r) for r in rows]


# ── 派系 CRUD ────────────────────────────────────────────

def _row_to_faction(row) -> Faction:
    return Faction(
        id=row['id'],
        name=row['name'],
        description=row['description'],
        power_value=row['power_value'],
        cohesion=row['cohesion'],
        core_interests=row['core_interests'],
        member_ids=json.loads(row['member_ids']),
    )


def insert_faction(f: Faction) -> int:
    conn = get_conn()
    cur = conn.execute('''
        INSERT INTO factions (name, description, power_value, cohesion, core_interests, member_ids)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (
        f.name, f.description, f.power_value, f.cohesion,
        f.core_interests, json.dumps(f.member_ids),
    ))
    conn.commit()
    fid = cur.lastrowid
    conn.close()
    return fid


def update_faction(f: Faction):
    conn = get_conn()
    conn.execute('''
        UPDATE factions SET
            name=?, description=?, power_value=?, cohesion=?, core_interests=?, member_ids=?
        WHERE id=?
    ''', (
        f.name, f.description, f.power_value, f.cohesion,
        f.core_interests, json.dumps(f.member_ids), f.id,
    ))
    conn.commit()
    conn.close()


def get_faction(fid: int) -> Optional[Faction]:
    conn = get_conn()
    row = conn.execute('SELECT * FROM factions WHERE id=?', (fid,)).fetchone()
    conn.close()
    return _row_to_faction(row) if row else None


def get_all_factions() -> list[Faction]:
    conn = get_conn()
    rows = conn.execute('SELECT * FROM factions ORDER BY id').fetchall()
    conn.close()
    return [_row_to_faction(r) for r in rows]


def get_faction_by_name(name: str) -> Optional[Faction]:
    conn = get_conn()
    row = conn.execute('SELECT * FROM factions WHERE name=?', (name,)).fetchone()
    conn.close()
    return _row_to_faction(row) if row else None


# ── 人物关系 CRUD ────────────────────────────────────────

def insert_relation(r: CharacterRelation) -> int:
    conn = get_conn()
    cur = conn.execute('''
        INSERT INTO character_relations (character_id, target_id, relation_type, strength)
        VALUES (?, ?, ?, ?)
    ''', (r.character_id, r.target_id, r.relation_type, r.strength))
    conn.commit()
    rid = cur.lastrowid
    conn.close()
    return rid


def get_relations_for_character(cid: int) -> list[CharacterRelation]:
    conn = get_conn()
    rows = conn.execute(
        'SELECT * FROM character_relations WHERE character_id=?',
        (cid,)
    ).fetchall()
    conn.close()
    return [CharacterRelation(
        id=r['id'], character_id=r['character_id'],
        target_id=r['target_id'], relation_type=r['relation_type'],
        strength=r['strength']
    ) for r in rows]


def get_all_relations() -> list[CharacterRelation]:
    conn = get_conn()
    rows = conn.execute('SELECT * FROM character_relations').fetchall()
    conn.close()
    return [CharacterRelation(
        id=r['id'], character_id=r['character_id'],
        target_id=r['target_id'], relation_type=r['relation_type'],
        strength=r['strength']
    ) for r in rows]


# ── 国库 CRUD ────────────────────────────────────────────

def insert_treasury(t: Treasury) -> int:
    conn = get_conn()
    cur = conn.execute('''
        INSERT INTO treasury (
            round_number, agriculture_tax, commerce_tax,
            salt_iron_revenue, customs_revenue,
            military_expense, salary_expense,
            palace_expense, infrastructure_expense,
            intelligence_budget
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        t.round_number, t.agriculture_tax, t.commerce_tax,
        t.salt_iron_revenue, t.customs_revenue,
        t.military_expense, t.salary_expense,
        t.palace_expense, t.infrastructure_expense,
        t.intelligence_budget,
    ))
    conn.commit()
    tid = cur.lastrowid
    conn.close()
    return tid


def get_latest_treasury() -> Optional[Treasury]:
    conn = get_conn()
    row = conn.execute('SELECT * FROM treasury ORDER BY round_number DESC LIMIT 1').fetchone()
    conn.close()
    if not row:
        return None
    return Treasury(
        round_number=row['round_number'],
        agriculture_tax=row['agriculture_tax'],
        commerce_tax=row['commerce_tax'],
        salt_iron_revenue=row['salt_iron_revenue'],
        customs_revenue=row['customs_revenue'],
        military_expense=row['military_expense'],
        salary_expense=row['salary_expense'],
        palace_expense=row['palace_expense'],
        infrastructure_expense=row['infrastructure_expense'],
        intelligence_budget=row['intelligence_budget'],
    )


# ── 事件卡 CRUD ──────────────────────────────────────────

def insert_event(e: Event) -> int:
    conn = get_conn()
    cur = conn.execute('''
        INSERT INTO events (
            round_number, phase, event_type, proposer_id,
            description, player_decision, status, consequence,
            urgency, financial_impact
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        e.round_number, e.phase, e.event_type, e.proposer_id,
        e.description, e.player_decision, e.status.value,
        e.consequence, e.urgency, e.financial_impact,
    ))
    conn.commit()
    eid = cur.lastrowid
    conn.close()
    return eid


def update_event(e: Event):
    conn = get_conn()
    conn.execute('''
        UPDATE events SET
            player_decision=?, status=?, consequence=?, financial_impact=?
        WHERE id=?
    ''', (e.player_decision, e.status.value, e.consequence, e.financial_impact, e.id))
    conn.commit()
    conn.close()


def get_events_by_round(round_number: int) -> list[Event]:
    conn = get_conn()
    rows = conn.execute(
        'SELECT * FROM events WHERE round_number=? ORDER BY id',
        (round_number,)
    ).fetchall()
    conn.close()
    return [_row_to_event(r) for r in rows]


def get_pending_events(round_number: int) -> list[Event]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM events WHERE round_number=? AND status='待决' ORDER BY id",
        (round_number,)
    ).fetchall()
    conn.close()
    return [_row_to_event(r) for r in rows]


def _row_to_event(row) -> Event:
    return Event(
        id=row['id'],
        round_number=row['round_number'],
        phase=row['phase'],
        event_type=row['event_type'],
        proposer_id=row['proposer_id'],
        description=row['description'],
        player_decision=row['player_decision'],
        status=EventStatus(row['status']),
        consequence=row['consequence'],
        urgency=row['urgency'],
        financial_impact=row['financial_impact'],
    )


# ── 游戏状态 CRUD ────────────────────────────────────────

def save_game_state(state: GameState):
    conn = get_conn()
    conn.execute('''
        UPDATE game_state SET
            dynasty_name=?, emperor_name=?, era_name=?,
            current_round=?, current_phase=?,
            emperor_energy=?, max_energy=?,
            emperor_influence=?, emperor_prestige=?,
            imperial_guard_loyalty=?,
            treasury_balance=?,
            ambition=?, ambition_counters=?,
            emperor_age=?, heir_id=?,
            abdicated=?, retired_emperor_name=?, generation=?,
            difficulty=?, tutorial_completed=?,
            game_over=?, game_over_reason=?,
            consecutive_deficit_rounds=?,
            rounds_without_incident=?,
            last_milestone_round=?,
            triggered_milestones=?,
            active_milestone=?,
            milestone_phase=?,
            milestone_rounds_active=?,
            milestone_phase_decided=?,
            deferred_events=?,
            current_dining_choice=?,
            current_sleeping_choice=?,
            energy_used_this_study=?,
            achievement_context=?,
            game_over_narrative=?,
            court_session_json=?,
            study_session_json=?,
            round_context=?
        WHERE id=1
    ''', (
        state.dynasty_name, state.emperor_name, state.era_name,
        state.current_round, state.current_phase.value,
        state.emperor_energy, state.max_energy,
        state.emperor_influence, state.emperor_prestige,
        state.imperial_guard_loyalty,
        state.treasury_balance,
        state.ambition, state.ambition_counters,
        state.emperor_age, state.heir_id,
        int(state.abdicated), state.retired_emperor_name, state.generation,
        state.difficulty, int(state.tutorial_completed),
        int(state.game_over), state.game_over_reason,
        state.consecutive_deficit_rounds,
        state.rounds_without_incident,
        state.last_milestone_round,
        json.dumps(state.triggered_milestones, ensure_ascii=False),
        state.active_milestone,
        state.milestone_phase,
        state.milestone_rounds_active,
        int(state.milestone_phase_decided),
        json.dumps(state.deferred_events),
        state.current_dining_choice,
        state.current_sleeping_choice,
        state.energy_used_this_study,
        state.achievement_context,
        state.game_over_narrative,
        state.court_session_json,
        state.study_session_json,
        state.round_context,
    ))
    conn.commit()
    conn.close()


def load_game_state() -> GameState:
    conn = get_conn()
    row = conn.execute('SELECT * FROM game_state WHERE id=1').fetchone()
    conn.close()
    if not row:
        return GameState()
    return GameState(
        dynasty_name=row['dynasty_name'],
        emperor_name=row['emperor_name'],
        era_name=row['era_name'],
        current_round=row['current_round'],
        current_phase=GamePhase(row['current_phase']),
        emperor_energy=row['emperor_energy'],
        max_energy=row['max_energy'],
        emperor_influence=row['emperor_influence'],
        emperor_prestige=row['emperor_prestige'],
        imperial_guard_loyalty=row['imperial_guard_loyalty'],
        treasury_balance=row['treasury_balance'],
        ambition=row['ambition'],
        ambition_counters=row['ambition_counters'] or '',
        emperor_age=row['emperor_age'] or 20,
        heir_id=row['heir_id'],
        abdicated=bool(row['abdicated']),
        retired_emperor_name=row['retired_emperor_name'] or '',
        generation=row['generation'] or 1,
        difficulty=row['difficulty'] or '普通',
        tutorial_completed=bool(row['tutorial_completed']),
        game_over=bool(row['game_over']),
        game_over_reason=row['game_over_reason'],
        consecutive_deficit_rounds=row['consecutive_deficit_rounds'],
        rounds_without_incident=row['rounds_without_incident'],
        last_milestone_round=row['last_milestone_round'],
        triggered_milestones=json.loads(row['triggered_milestones']),
        active_milestone=row['active_milestone'] or '',
        milestone_phase=row['milestone_phase'] or 0,
        milestone_rounds_active=row['milestone_rounds_active'] or 0,
        milestone_phase_decided=bool(row['milestone_phase_decided']),
        deferred_events=json.loads(row['deferred_events']),
        current_dining_choice=row['current_dining_choice'],
        current_sleeping_choice=row['current_sleeping_choice'],
        energy_used_this_study=row['energy_used_this_study'],
        achievement_context=row['achievement_context'] or '{}',
        game_over_narrative=row['game_over_narrative'] or '',
        court_session_json=row['court_session_json'] or '',
        study_session_json=row['study_session_json'] or '',
        round_context=row['round_context'] or '',
    )


def init_game_state_row():
    """在 game_state 表中插入初始空行"""
    conn = get_conn()
    conn.execute('INSERT INTO game_state (id) VALUES (1)')
    conn.commit()
    conn.close()


# ── 全局事实源 ────────────────────────────────────────────

def add_global_fact(fact: GlobalFact) -> int:
    conn = get_conn()
    cur = conn.execute('''
        INSERT INTO global_facts (round_number, description, related_character_ids)
        VALUES (?, ?, ?)
    ''', (fact.round_number, fact.description, json.dumps(fact.related_character_ids)))
    conn.commit()
    fid = cur.lastrowid
    conn.close()
    return fid


def get_global_facts() -> list[GlobalFact]:
    conn = get_conn()
    rows = conn.execute('SELECT * FROM global_facts ORDER BY round_number, id').fetchall()
    conn.close()
    return [GlobalFact(
        id=r['id'], round_number=r['round_number'],
        description=r['description'],
        related_character_ids=json.loads(r['related_character_ids'])
    ) for r in rows]


# ── 回合历史 ──────────────────────────────────────────────

def save_round_summary(round_number: int, summary: str):
    conn = get_conn()
    conn.execute('INSERT INTO round_history (round_number, summary) VALUES (?, ?)',
                 (round_number, summary))
    conn.commit()
    conn.close()


def get_round_history(limit: int = 10) -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        'SELECT * FROM round_history ORDER BY round_number DESC LIMIT ?', (limit,)
    ).fetchall()
    conn.close()
    return [{'round_number': r['round_number'], 'summary': r['summary']} for r in rows]


def ensure_turn_dialogue_log_table():
    """兼容旧存档：如果 turn_dialogue_log 表不存在则创建"""
    conn = get_conn()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS turn_dialogue_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            round_number INTEGER NOT NULL,
            phase TEXT NOT NULL,
            character_id INTEGER,
            character_name TEXT DEFAULT '',
            dialogue_text TEXT NOT NULL,
            speaker_role TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()


# ── 对话日志 ──────────────────────────────────────────────

def insert_dialogue_log(round_number: int, phase: str, character_id: Optional[int],
                        character_name: str, dialogue_text: str, speaker_role: str) -> int:
    conn = get_conn()
    cur = conn.execute('''
        INSERT INTO turn_dialogue_log (round_number, phase, character_id,
                                       character_name, dialogue_text, speaker_role)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (round_number, phase, character_id, character_name, dialogue_text, speaker_role))
    conn.commit()
    lid = cur.lastrowid
    conn.close()
    return lid


def get_dialogue_logs_for_round(round_number: int) -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        'SELECT * FROM turn_dialogue_log WHERE round_number=? ORDER BY id',
        (round_number,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def clear_dialogue_logs_before_round(round_number: int):
    conn = get_conn()
    conn.execute('DELETE FROM turn_dialogue_log WHERE round_number < ?', (round_number,))
    conn.commit()
    conn.close()


# ── 兼容迁移 ──────────────────────────────────────────────

def ensure_character_new_columns():
    """兼容旧存档：为 characters 表添加 2.0 新增列"""
    new_cols = [
        ("rank", "INTEGER DEFAULT 3"),
        ("region", "TEXT DEFAULT ''"),
        ("is_central_official", "INTEGER DEFAULT 1"),
        ("is_favored", "INTEGER DEFAULT 0"),
        ("months_in_palace", "INTEGER DEFAULT 0"),
        ("generated_by_ai", "INTEGER DEFAULT 0"),
        ("turn_created", "INTEGER DEFAULT 0"),
    ]
    conn = get_conn()
    for col, col_type in new_cols:
        try:
            conn.execute(f"ALTER TABLE characters ADD COLUMN {col} {col_type}")
        except sqlite3.OperationalError:
            pass
    conn.commit()
    conn.close()


def ensure_regions_table():
    """兼容旧存档：如果 regions 表不存在则创建"""
    conn = get_conn()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS regions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            governor_id INTEGER DEFAULT 0,
            military_id INTEGER DEFAULT 0,
            tax_contribution REAL DEFAULT 0.0,
            security_level INTEGER DEFAULT 50,
            population INTEGER DEFAULT 100000,
            prosperity INTEGER DEFAULT 50
        )
    ''')
    conn.commit()
    conn.close()


# ── 区域 CRUD ──────────────────────────────────────────────

def _row_to_region(row) -> Region:
    return Region(
        id=row['id'],
        name=row['name'],
        governor_id=row['governor_id'],
        military_id=row['military_id'],
        tax_contribution=row['tax_contribution'],
        security_level=row['security_level'],
        population=row['population'],
        prosperity=row['prosperity'],
    )


def insert_region(r: Region) -> int:
    conn = get_conn()
    cur = conn.execute('''
        INSERT INTO regions (name, governor_id, military_id,
                             tax_contribution, security_level,
                             population, prosperity)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (r.name, r.governor_id, r.military_id,
          r.tax_contribution, r.security_level,
          r.population, r.prosperity))
    conn.commit()
    rid = cur.lastrowid
    conn.close()
    return rid


def get_all_regions() -> list[Region]:
    conn = get_conn()
    rows = conn.execute('SELECT * FROM regions ORDER BY id').fetchall()
    conn.close()
    return [_row_to_region(r) for r in rows]


def get_region(rid: int) -> Optional[Region]:
    conn = get_conn()
    row = conn.execute('SELECT * FROM regions WHERE id=?', (rid,)).fetchone()
    conn.close()
    return _row_to_region(row) if row else None


def update_region(r: Region):
    conn = get_conn()
    conn.execute('''
        UPDATE regions SET
            name=?, governor_id=?, military_id=?,
            tax_contribution=?, security_level=?,
            population=?, prosperity=?
        WHERE id=?
    ''', (r.name, r.governor_id, r.military_id,
          r.tax_contribution, r.security_level,
          r.population, r.prosperity, r.id))
    conn.commit()
    conn.close()


def delete_all_regions():
    """清空区域表（用于新游戏）"""
    conn = get_conn()
    conn.execute('DELETE FROM regions')
    conn.commit()
    conn.close()

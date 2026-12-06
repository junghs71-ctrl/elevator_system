#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
승강기 메뉴얼 · 시운전 관리 시스템 V5

추가된 기능:
1. 설비 등록 화면 항목 수정
2. PLC 제조사/모델 → 제어반 제조사/모델로 표시 변경
3. 인버터 제조사/모델 → 인버터 용량 1개 항목으로 정리
4. 메뉴얼/도면/문서 파일 업로드 기능 유지
5. 기존 시운전 등록/조회 기능 유지

실행:
    cd /data/elevator_system
    python3 app.py

접속:
    http://서버IP:5001
예:
    http://192.168.0.50:5001
"""

from pathlib import Path
import sqlite3
from datetime import datetime
from werkzeug.utils import secure_filename
from flask import Flask, g, render_template_string, request, redirect, url_for, send_from_directory, abort

BASE_DIR = Path(__file__).resolve().parent
DB_DIR = BASE_DIR / "database"
DB_PATH = DB_DIR / "elevator.db"
UPLOAD_BASE_DIR = BASE_DIR / "uploads"

ALLOWED_EXTENSIONS = {
    ".pdf", ".png", ".jpg", ".jpeg", ".gif",
    ".xlsx", ".xls", ".csv",
    ".docx", ".doc",
    ".txt",
    ".dwg", ".dxf",
    ".zip"
}

UPLOAD_DIRS = [
    BASE_DIR / "uploads" / "manuals",
    BASE_DIR / "uploads" / "drawings",
    BASE_DIR / "uploads" / "photos",
    BASE_DIR / "uploads" / "reports",
    BASE_DIR / "backups",
    BASE_DIR / "exports",
]

app = Flask(__name__)


def prepare_folders():
    DB_DIR.mkdir(parents=True, exist_ok=True)
    for folder in UPLOAD_DIRS:
        folder.mkdir(parents=True, exist_ok=True)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def table_columns(cur, table_name):
    cur.execute(f"PRAGMA table_info({table_name})")
    return [row[1] for row in cur.fetchall()]


def add_column_if_missing(cur, table_name, column_name, column_sql):
    cols = table_columns(cur, table_name)
    if column_name not in cols:
        cur.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_sql}")


def seed_checklist_if_empty(cur):
    count = cur.execute("SELECT COUNT(*) FROM checklist_items").fetchone()[0]
    if count > 0:
        return

    cur.executescript("""
    INSERT INTO checklist_items (category, item_name, check_standard, sort_order)
    VALUES
    ('전원체크', '주전원 전압 확인', '정격 전압 정상 확인', 1),
    ('전원체크', '제어전원 24V 확인', 'DC 24V 정상 확인', 2),
    ('전원체크', '접지상태 확인', '접지 연결 상태 확인', 3),

    ('PLC I/O 체크', '입력 신호 확인', '리미트, 버튼, 센서 입력 정상 확인', 10),
    ('PLC I/O 체크', '출력 신호 확인', '밸브, 램프, 브레이크 출력 정상 확인', 11),

    ('안전회로', '비상정지 확인', '비상정지 동작 시 운전 정지', 20),
    ('안전회로', '도어 열림 인터록 확인', '도어 열림 시 운전 금지', 21),
    ('안전회로', '상한 리미트 확인', '상한 동작 시 상승 금지', 22),
    ('안전회로', '하한 리미트 확인', '하한 동작 시 하강 금지', 23),
    ('안전회로', '과부하 확인', '과부하 시 운전 금지', 24),

    ('도어 시운전', '도어 열림 동작 확인', '도어 정상 열림', 30),
    ('도어 시운전', '도어 닫힘 동작 확인', '도어 정상 닫힘', 31),
    ('도어 시운전', '도어 닫힘 리미트 확인', '닫힘 완료 신호 정상', 32),
    ('도어 시운전', '포토센서 확인', '감지 시 재열림 또는 닫힘 정지', 33),
    ('도어 시운전', '자동닫힘 시간 확인', '설정 시간 후 자동닫힘', 34),

    ('상승/하강 시운전', '상승 기동 확인', '상승 운전 정상', 40),
    ('상승/하강 시운전', '하강 기동 확인', '하강 운전 정상', 41),
    ('상승/하강 시운전', '감속 동작 확인', '감속 위치에서 정상 감속', 42),
    ('상승/하강 시운전', '정지 위치 확인', '층 정지 위치 정상', 43),
    ('상승/하강 시운전', '브레이크 동작 확인', '정지 시 브레이크 정상', 44),

    ('인버터', '최고속도 설정 확인', '설정값 기록 및 동작 확인', 50),
    ('인버터', '저속속도 설정 확인', '설정값 기록 및 동작 확인', 51),
    ('인버터', '가속시간 확인', '설정값 기록 및 동작 확인', 52),
    ('인버터', '감속시간 확인', '설정값 기록 및 동작 확인', 53);
    """)


def seed_sample_if_empty(cur):
    company_count = cur.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    if company_count > 0:
        return

    cur.executescript("""
    INSERT INTO companies (company_name, manager_name, phone, address, memo)
    VALUES
    ('가상공장', '김담당', '010-1111-2222', '부산시 ○○구', '시운전 DB 테스트 업체'),
    ('대한산업', '이담당', '010-3333-4444', '창원시 ○○구', '보수 점검 업체'),
    ('오성물류', '박담당', '010-5555-6666', '김해시 ○○구', '수직반송기 운영 업체');

    INSERT INTO elevators
    (company_id, elevator_name, elevator_type, install_location, floor_count, door_type,
     rated_load_kg, plc_maker, plc_model, inverter_maker, inverter_model, install_date, memo)
    VALUES
    (1, '화물리프트 1호기', '화물용 승강기', 'A동 1층~2층', 2, '전후문',
     1000, '자체제작', '화물리프트 제어반 V1', '', '5.5kW', '2026-05-01', '시운전 테스트 설비'),
    (2, '화물리프트 2호기', '화물용 승강기', 'B동 1층~2층', 2, '단문',
     800, '외주제작', '화물리프트 제어반 V2', '', '3.7kW', '2026-04-20', '보수 후 정상'),
    (3, '수직반송기 3호기', '수직반송기', '물류동 1층~3층', 3, '전후문',
     500, '자체제작', '수직반송기 제어반 V1', '', '7.5kW', '2026-04-18', '감속 위치 재점검 필요');

    INSERT INTO manual_docs
    (elevator_id, doc_type, title, maker, model_name, file_path, keywords, memo)
    VALUES
    (1, '인버터자료', 'LS IV5 인버터 메뉴얼', 'LS', 'IV5',
     '/data/elevator_system/uploads/manuals/LS_IV5_manual.pdf',
     'IV5, 인버터, 속도설정, 고장코드', '인버터 설정값 확인용'),
    (1, '전기도면', '화물리프트 제어반 도면', '자체', '-',
     '/data/elevator_system/uploads/drawings/panel_drawing.pdf',
     '전원, I/O, 안전회로', '제어반 도면'),
    (1, 'PLC자료', 'LS XGB I/O 주소표', 'LS', 'XGB',
     '/data/elevator_system/uploads/manuals/xgb_io.xlsx',
     '입력, 출력, 주소', 'PLC 주소표');

    INSERT INTO commissioning_runs
    (elevator_id, run_date, run_type, engineer_name, witness_name, final_result, issue_summary, memo)
    VALUES
    (1, '2026-05-01', '신규', '정희석', '현장담당자', '조건부합격',
     '2층 도어 닫힘 시간이 약간 지연됨', '1차 시운전 기록'),
    (2, '2026-04-28', '보수', '김기사', '현장담당자', '합격',
     '특이사항 없음', '보수 후 시운전'),
    (3, '2026-04-19', '인버터교체', '이기사', '현장담당자', '재점검필요',
     '감속 위치와 포토센서 확인 필요', '인버터 교체 후 시운전');

    INSERT INTO commissioning_results
    (run_id, item_id, result_status, measured_value, memo, action_status)
    VALUES
    (1, 1, 'OK', 'AC 220V', '주전원 정상', '완료'),
    (1, 2, 'OK', 'DC 24.1V', '제어전원 정상', '완료'),
    (1, 6, 'OK', '', '비상정지 정상', '완료'),
    (1, 11, 'OK', '', '도어 열림 정상', '완료'),
    (1, 12, 'NG', '', '2층 도어 닫힘 지연 발생', '미조치'),
    (1, 16, 'OK', '', '상승 운전 정상', '완료'),
    (1, 17, 'OK', '', '하강 운전 정상', '완료'),
    (3, 18, 'NG', '', '감속 위치 편차 발생', '조치중'),
    (3, 14, 'NG', '', '포토센서 간헐적 감지 불량', '완료');

    INSERT INTO plc_io_points
    (elevator_id, io_type, address, signal_name, description)
    VALUES
    (1, '입력', 'X0', '1층 도어 닫힘 LS', '닫힘 확인'),
    (1, '입력', 'X1', '2층 도어 닫힘 LS', '닫힘 확인'),
    (1, '입력', 'X2', '비상정지', '안전회로'),
    (1, '입력', 'X3', '상한 리미트', '상승 금지'),
    (1, '입력', 'X4', '하한 리미트', '하강 금지'),
    (1, '출력', 'Y0', '상승 밸브', '상승 운전'),
    (1, '출력', 'Y1', '하강 밸브', '하강 운전'),
    (1, '출력', 'Y2', '도어 열림', '도어 OPEN'),
    (1, '출력', 'Y3', '도어 닫힘', '도어 CLOSE');

    INSERT INTO inverter_parameters
    (elevator_id, param_name, param_value, unit, memo)
    VALUES
    (1, '최고속도', '60', 'Hz', '고속운전'),
    (1, '저속속도', '15', 'Hz', '감속운전'),
    (1, '가속시간', '3', 'sec', ''),
    (1, '감속시간', '3', 'sec', ''),
    (1, '정지방식', '감속정지', '-', ''),
    (1, '고장출력', '사용', '-', 'PLC 입력 연결');
    """)


def init_db():
    prepare_folders()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS companies (
        company_id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_name TEXT NOT NULL,
        manager_name TEXT,
        phone TEXT,
        address TEXT,
        memo TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS elevators (
        elevator_id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_id INTEGER NOT NULL,
        elevator_name TEXT NOT NULL,
        elevator_type TEXT,
        install_location TEXT,
        floor_count INTEGER,
        door_type TEXT,
        rated_load_kg INTEGER,
        plc_maker TEXT,
        plc_model TEXT,
        inverter_maker TEXT,
        inverter_model TEXT,
        install_date TEXT,
        memo TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (company_id) REFERENCES companies(company_id)
    );

    CREATE TABLE IF NOT EXISTS manual_docs (
        doc_id INTEGER PRIMARY KEY AUTOINCREMENT,
        elevator_id INTEGER NOT NULL,
        doc_type TEXT NOT NULL,
        title TEXT NOT NULL,
        maker TEXT,
        model_name TEXT,
        file_path TEXT NOT NULL,
        keywords TEXT,
        memo TEXT,
        uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (elevator_id) REFERENCES elevators(elevator_id)
    );

    CREATE TABLE IF NOT EXISTS commissioning_runs (
        run_id INTEGER PRIMARY KEY AUTOINCREMENT,
        elevator_id INTEGER NOT NULL,
        run_date TEXT NOT NULL,
        run_type TEXT,
        engineer_name TEXT,
        witness_name TEXT,
        final_result TEXT,
        issue_summary TEXT,
        memo TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (elevator_id) REFERENCES elevators(elevator_id)
    );

    CREATE TABLE IF NOT EXISTS checklist_items (
        item_id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT NOT NULL,
        item_name TEXT NOT NULL,
        check_standard TEXT,
        sort_order INTEGER,
        is_active INTEGER DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS commissioning_results (
        result_id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id INTEGER NOT NULL,
        item_id INTEGER NOT NULL,
        result_status TEXT,
        measured_value TEXT,
        memo TEXT,
        action_status TEXT DEFAULT '미조치',
        checked_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (run_id) REFERENCES commissioning_runs(run_id),
        FOREIGN KEY (item_id) REFERENCES checklist_items(item_id)
    );

    CREATE TABLE IF NOT EXISTS plc_io_points (
        io_id INTEGER PRIMARY KEY AUTOINCREMENT,
        elevator_id INTEGER NOT NULL,
        io_type TEXT NOT NULL,
        address TEXT NOT NULL,
        signal_name TEXT NOT NULL,
        description TEXT,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (elevator_id) REFERENCES elevators(elevator_id)
    );

    CREATE TABLE IF NOT EXISTS inverter_parameters (
        param_id INTEGER PRIMARY KEY AUTOINCREMENT,
        elevator_id INTEGER NOT NULL,
        param_name TEXT NOT NULL,
        param_value TEXT,
        unit TEXT,
        memo TEXT,
        FOREIGN KEY (elevator_id) REFERENCES elevators(elevator_id)
    );
    """)

    add_column_if_missing(cur, "commissioning_results", "action_status", "action_status TEXT DEFAULT '미조치'")

    seed_checklist_if_empty(cur)
    seed_sample_if_empty(cur)

    conn.commit()
    conn.close()


def scalar(sql, params=()):
    return get_db().execute(sql, params).fetchone()[0]


def rows(sql, params=()):
    return get_db().execute(sql, params).fetchall()


def row(sql, params=()):
    return get_db().execute(sql, params).fetchone()


def to_int_or_none(value):
    value = (value or "").strip()
    if value == "":
        return None
    try:
        return int(value)
    except ValueError:
        return None


def is_allowed_file(filename):
    suffix = Path(filename).suffix.lower()
    return suffix in ALLOWED_EXTENSIONS


def make_upload_filename(original_filename):
    safe_name = secure_filename(original_filename)
    if not safe_name:
        safe_name = "upload_file"
    now_text = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{now_text}_{safe_name}"


def normalize_upload_path(file_path):
    """
    DB에는 새 파일의 경우 manuals/파일명 같은 상대 경로를 저장합니다.
    기존 V1~V3 샘플처럼 /data/elevator_system/uploads/... 절대 경로로 저장된 경우도 처리합니다.
    """
    if not file_path:
        return None

    p = Path(file_path)

    if p.is_absolute():
        try:
            rel = p.relative_to(UPLOAD_BASE_DIR)
            return rel
        except ValueError:
            return None

    return Path(file_path)


def get_elevator_choices():
    return rows("""
        SELECT
            e.elevator_id,
            c.company_name,
            e.elevator_name
        FROM elevators e
        JOIN companies c ON e.company_id = c.company_id
        ORDER BY c.company_name, e.elevator_name
    """)


def get_active_check_items():
    return rows("""
        SELECT *
        FROM checklist_items
        WHERE is_active = 1
        ORDER BY sort_order, item_id
    """)


@app.route("/")
def dashboard():
    total_companies = scalar("SELECT COUNT(*) FROM companies")
    total_elevators = scalar("SELECT COUNT(*) FROM elevators")
    total_docs = scalar("SELECT COUNT(*) FROM manual_docs")
    month_runs = scalar("""
        SELECT COUNT(*)
        FROM commissioning_runs
        WHERE substr(run_date, 1, 7) = strftime('%Y-%m', 'now', 'localtime')
    """)
    total_ng = scalar("""
        SELECT COUNT(*)
        FROM commissioning_results
        WHERE result_status = 'NG'
    """)

    recent_runs = rows("""
        SELECT
            r.run_id,
            r.run_date,
            c.company_name,
            e.elevator_name,
            r.run_type,
            r.engineer_name,
            r.final_result,
            r.issue_summary,
            (
                SELECT COUNT(*)
                FROM commissioning_results cr
                WHERE cr.run_id = r.run_id
                  AND cr.result_status = 'NG'
            ) AS ng_count
        FROM commissioning_runs r
        JOIN elevators e ON r.elevator_id = e.elevator_id
        JOIN companies c ON e.company_id = c.company_id
        ORDER BY r.run_date DESC, r.run_id DESC
        LIMIT 10
    """)

    ng_items = rows("""
        SELECT
            cr.result_id,
            r.run_id,
            c.company_name,
            e.elevator_name,
            ci.category,
            ci.item_name,
            cr.memo,
            cr.action_status
        FROM commissioning_results cr
        JOIN commissioning_runs r ON cr.run_id = r.run_id
        JOIN elevators e ON r.elevator_id = e.elevator_id
        JOIN companies c ON e.company_id = c.company_id
        JOIN checklist_items ci ON cr.item_id = ci.item_id
        WHERE cr.result_status = 'NG'
        ORDER BY cr.checked_at DESC
        LIMIT 10
    """)

    checklist_preview = rows("""
        SELECT
            ci.category,
            ci.item_name,
            ci.check_standard,
            cr.result_status,
            cr.measured_value,
            cr.memo
        FROM commissioning_results cr
        JOIN checklist_items ci ON cr.item_id = ci.item_id
        WHERE cr.run_id = 1
        ORDER BY ci.sort_order
    """)

    return render_template_string(TEMPLATE, page="dashboard",
        total_companies=total_companies,
        total_elevators=total_elevators,
        total_docs=total_docs,
        month_runs=month_runs,
        total_ng=total_ng,
        recent_runs=recent_runs,
        ng_items=ng_items,
        checklist_preview=checklist_preview
    )


@app.route("/companies")
def companies():
    q = request.args.get("q", "").strip()
    if q:
        company_list = rows("""
            SELECT *
            FROM companies
            WHERE company_name LIKE ? OR manager_name LIKE ? OR phone LIKE ? OR address LIKE ?
            ORDER BY company_id DESC
        """, (f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%"))
    else:
        company_list = rows("SELECT * FROM companies ORDER BY company_id DESC")

    return render_template_string(TEMPLATE, page="companies", company_list=company_list, q=q)


@app.route("/companies/add", methods=["POST"])
def add_company():
    company_name = request.form.get("company_name", "").strip()
    manager_name = request.form.get("manager_name", "").strip()
    phone = request.form.get("phone", "").strip()
    address = request.form.get("address", "").strip()
    memo = request.form.get("memo", "").strip()

    if company_name:
        db = get_db()
        db.execute("""
            INSERT INTO companies (company_name, manager_name, phone, address, memo)
            VALUES (?, ?, ?, ?, ?)
        """, (company_name, manager_name, phone, address, memo))
        db.commit()

    return redirect(url_for("companies"))


@app.route("/elevators")
def elevators():
    company_id = request.args.get("company_id", "").strip()
    company_list = rows("SELECT company_id, company_name FROM companies ORDER BY company_name")

    if company_id:
        elevator_list = rows("""
            SELECT e.*, c.company_name
            FROM elevators e
            JOIN companies c ON e.company_id = c.company_id
            WHERE e.company_id = ?
            ORDER BY e.elevator_id DESC
        """, (company_id,))
    else:
        elevator_list = rows("""
            SELECT e.*, c.company_name
            FROM elevators e
            JOIN companies c ON e.company_id = c.company_id
            ORDER BY e.elevator_id DESC
        """)

    return render_template_string(TEMPLATE, page="elevators",
                                  elevator_list=elevator_list,
                                  company_list=company_list,
                                  selected_company_id=company_id)


@app.route("/elevators/add", methods=["POST"])
def add_elevator():
    company_id = request.form.get("company_id", "").strip()
    elevator_name = request.form.get("elevator_name", "").strip()

    if company_id and elevator_name:
        db = get_db()
        db.execute("""
            INSERT INTO elevators
            (company_id, elevator_name, elevator_type, install_location, floor_count, door_type,
             rated_load_kg, plc_maker, plc_model, inverter_maker, inverter_model, install_date, memo)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            company_id,
            elevator_name,
            request.form.get("elevator_type", "").strip(),
            request.form.get("install_location", "").strip(),
            to_int_or_none(request.form.get("floor_count")),
            request.form.get("door_type", "").strip(),
            to_int_or_none(request.form.get("rated_load_kg")),
            request.form.get("plc_maker", "").strip(),
            request.form.get("plc_model", "").strip(),
            request.form.get("inverter_maker", "").strip(),
            request.form.get("inverter_model", "").strip(),
            request.form.get("install_date", "").strip(),
            request.form.get("memo", "").strip(),
        ))
        db.commit()

    return redirect(url_for("elevators"))


@app.route("/commissioning")
def commissioning():
    elevator_choices = get_elevator_choices()
    check_items = get_active_check_items()

    run_list = rows("""
        SELECT
            r.run_id,
            r.run_date,
            c.company_name,
            e.elevator_name,
            r.run_type,
            r.engineer_name,
            r.final_result,
            r.issue_summary,
            (
                SELECT COUNT(*)
                FROM commissioning_results cr
                WHERE cr.run_id = r.run_id
                  AND cr.result_status = 'NG'
            ) AS ng_count
        FROM commissioning_runs r
        JOIN elevators e ON r.elevator_id = e.elevator_id
        JOIN companies c ON e.company_id = c.company_id
        ORDER BY r.run_date DESC, r.run_id DESC
        LIMIT 30
    """)

    return render_template_string(TEMPLATE, page="commissioning",
                                  elevator_choices=elevator_choices,
                                  check_items=check_items,
                                  run_list=run_list)


@app.route("/commissioning/add", methods=["POST"])
def add_commissioning():
    elevator_id = request.form.get("elevator_id", "").strip()
    run_date = request.form.get("run_date", "").strip()

    if not elevator_id or not run_date:
        return redirect(url_for("commissioning"))

    run_type = request.form.get("run_type", "").strip()
    engineer_name = request.form.get("engineer_name", "").strip()
    witness_name = request.form.get("witness_name", "").strip()
    final_result = request.form.get("final_result", "").strip()
    issue_summary = request.form.get("issue_summary", "").strip()
    memo = request.form.get("memo", "").strip()

    db = get_db()
    cur = db.execute("""
        INSERT INTO commissioning_runs
        (elevator_id, run_date, run_type, engineer_name, witness_name, final_result, issue_summary, memo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (elevator_id, run_date, run_type, engineer_name, witness_name, final_result, issue_summary, memo))
    run_id = cur.lastrowid

    check_items = get_active_check_items()
    for item in check_items:
        item_id = item["item_id"]
        result_status = request.form.get(f"result_status_{item_id}", "").strip()
        measured_value = request.form.get(f"measured_value_{item_id}", "").strip()
        result_memo = request.form.get(f"result_memo_{item_id}", "").strip()
        action_status = request.form.get(f"action_status_{item_id}", "").strip()

        # 아무것도 선택하지 않은 항목은 저장하지 않습니다.
        if not result_status:
            continue

        if not action_status:
            if result_status == "NG":
                action_status = "미조치"
            else:
                action_status = "완료"

        db.execute("""
            INSERT INTO commissioning_results
            (run_id, item_id, result_status, measured_value, memo, action_status)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (run_id, item_id, result_status, measured_value, result_memo, action_status))

    db.commit()
    return redirect(url_for("commissioning_detail", run_id=run_id))


@app.route("/commissioning/<int:run_id>")
def commissioning_detail(run_id):
    run = row("""
        SELECT
            r.*,
            c.company_name,
            e.elevator_name,
            e.elevator_type,
            e.install_location,
            e.plc_maker,
            e.plc_model,
            e.inverter_maker,
            e.inverter_model
        FROM commissioning_runs r
        JOIN elevators e ON r.elevator_id = e.elevator_id
        JOIN companies c ON e.company_id = c.company_id
        WHERE r.run_id = ?
    """, (run_id,))

    if run is None:
        return redirect(url_for("commissioning"))

    results = rows("""
        SELECT
            ci.category,
            ci.item_name,
            ci.check_standard,
            cr.result_status,
            cr.measured_value,
            cr.memo,
            cr.action_status
        FROM commissioning_results cr
        JOIN checklist_items ci ON cr.item_id = ci.item_id
        WHERE cr.run_id = ?
        ORDER BY ci.sort_order, ci.item_id
    """, (run_id,))

    ng_count = scalar("""
        SELECT COUNT(*)
        FROM commissioning_results
        WHERE run_id = ? AND result_status = 'NG'
    """, (run_id,))

    return render_template_string(TEMPLATE, page="commissioning_detail",
                                  run=run, results=results, ng_count=ng_count)


@app.route("/manuals")
def manuals():
    docs = rows("""
        SELECT
            d.doc_id,
            d.doc_type,
            d.title,
            d.maker,
            d.model_name,
            d.file_path,
            d.keywords,
            d.memo,
            d.uploaded_at,
            c.company_name,
            e.elevator_name
        FROM manual_docs d
        JOIN elevators e ON d.elevator_id = e.elevator_id
        JOIN companies c ON e.company_id = c.company_id
        ORDER BY d.uploaded_at DESC, d.doc_id DESC
    """)

    elevator_choices = get_elevator_choices()

    return render_template_string(TEMPLATE, page="manuals",
                                  docs=docs,
                                  elevator_choices=elevator_choices)


@app.route("/manuals/add", methods=["POST"])
def add_manual():
    elevator_id = request.form.get("elevator_id", "").strip()
    doc_type = request.form.get("doc_type", "").strip()
    title = request.form.get("title", "").strip()
    maker = request.form.get("maker", "").strip()
    model_name = request.form.get("model_name", "").strip()
    keywords = request.form.get("keywords", "").strip()
    memo = request.form.get("memo", "").strip()
    file = request.files.get("file")

    if not elevator_id or not doc_type or not title or file is None or file.filename == "":
        return redirect(url_for("manuals"))

    if not is_allowed_file(file.filename):
        return "허용되지 않는 파일 형식입니다. PDF, 이미지, 엑셀, 워드, TXT, DWG/DXF, ZIP 파일만 업로드하세요.", 400

    if doc_type == "전기도면":
        subdir = "drawings"
    elif doc_type in ["사진", "시운전사진"]:
        subdir = "photos"
    elif doc_type in ["보고서", "시운전보고서"]:
        subdir = "reports"
    else:
        subdir = "manuals"

    save_dir = UPLOAD_BASE_DIR / subdir
    save_dir.mkdir(parents=True, exist_ok=True)

    filename = make_upload_filename(file.filename)
    save_path = save_dir / filename
    file.save(save_path)

    relative_path = f"{subdir}/{filename}"

    db = get_db()
    db.execute("""
        INSERT INTO manual_docs
        (elevator_id, doc_type, title, maker, model_name, file_path, keywords, memo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (elevator_id, doc_type, title, maker, model_name, relative_path, keywords, memo))
    db.commit()

    return redirect(url_for("manuals"))


@app.route("/manuals/<int:doc_id>/file")
def view_manual_file(doc_id):
    doc = row("SELECT file_path FROM manual_docs WHERE doc_id = ?", (doc_id,))
    if doc is None:
        abort(404)

    rel_path = normalize_upload_path(doc["file_path"])
    if rel_path is None:
        return "파일 경로가 uploads 폴더 밖에 있어 열 수 없습니다.", 400

    full_path = UPLOAD_BASE_DIR / rel_path
    if not full_path.exists():
        return f"파일이 서버에 없습니다: {doc['file_path']}", 404

    return send_from_directory(full_path.parent, full_path.name, as_attachment=False)


@app.route("/io")
def io_points():
    ios = rows("""
        SELECT
            c.company_name,
            e.elevator_name,
            p.io_type,
            p.address,
            p.signal_name,
            p.description
        FROM plc_io_points p
        JOIN elevators e ON p.elevator_id = e.elevator_id
        JOIN companies c ON e.company_id = c.company_id
        ORDER BY p.io_type, p.address
    """)
    return render_template_string(TEMPLATE, page="io", ios=ios)


@app.route("/inverter")
def inverter():
    params = rows("""
        SELECT
            c.company_name,
            e.elevator_name,
            p.param_name,
            p.param_value,
            p.unit,
            p.memo
        FROM inverter_parameters p
        JOIN elevators e ON p.elevator_id = e.elevator_id
        JOIN companies c ON e.company_id = c.company_id
        ORDER BY p.param_id
    """)
    return render_template_string(TEMPLATE, page="inverter", params=params)


TEMPLATE = """
<!doctype html>
<html lang="ko">
<head>
    <meta charset="utf-8">
    <title>승강기 메뉴얼 · 시운전 관리 시스템</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        * { box-sizing: border-box; }
        body {
            margin: 0;
            font-family: Arial, "Noto Sans KR", sans-serif;
            background: #f1f5f9;
            color: #0f172a;
        }
        .layout { display: grid; grid-template-columns: 240px 1fr; min-height: 100vh; }
        .sidebar { background: #0f172a; color: white; padding: 20px; }
        .sidebar h2 { font-size: 18px; margin: 0 0 20px; line-height: 1.4; }
        .menu a {
            display: block; padding: 12px 14px; margin-bottom: 8px; border-radius: 12px;
            color: #cbd5e1; text-decoration: none; font-weight: 700; font-size: 14px;
        }
        .menu a.active, .menu a:hover { background: white; color: #0f172a; }
        .main { padding: 24px; }
        .topbar {
            background: white; border-radius: 20px; padding: 22px; margin-bottom: 20px;
            box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06);
        }
        .topbar h1 { margin: 0; font-size: 26px; }
        .topbar p { margin: 8px 0 0; color: #64748b; }
        .cards { display: grid; grid-template-columns: repeat(5, minmax(150px, 1fr)); gap: 14px; margin-bottom: 20px; }
        .card {
            background: white; border-radius: 18px; padding: 20px;
            box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06); margin-bottom: 20px;
        }
        .card-title { color: #64748b; font-size: 14px; font-weight: 700; }
        .card-value { font-size: 32px; font-weight: 900; margin-top: 8px; }
        .grid-2 { display: grid; grid-template-columns: 1.4fr 1fr; gap: 20px; margin-bottom: 20px; }
        .form-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
        .form-grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
        .form-full { grid-column: 1 / -1; }
        label { display: block; font-size: 13px; font-weight: 800; color: #475569; margin-bottom: 6px; }
        input, select, textarea {
            width: 100%; border: 1px solid #cbd5e1; border-radius: 12px;
            padding: 10px 12px; font-size: 14px; background: white;
        }
        textarea { min-height: 72px; resize: vertical; }
        .btn {
            border: none; background: #0f172a; color: white; padding: 11px 16px;
            border-radius: 12px; font-weight: 800; cursor: pointer; text-decoration: none; display: inline-block;
        }
        .btn.secondary { background: #e2e8f0; color: #0f172a; }
        .btn.small { padding: 8px 10px; font-size: 12px; }
        h3 { margin: 0 0 14px; font-size: 18px; }
        table { width: 100%; border-collapse: collapse; overflow: hidden; border-radius: 14px; background: white; }
        th, td {
            padding: 12px 10px; border-bottom: 1px solid #e2e8f0; text-align: left;
            font-size: 14px; vertical-align: top;
        }
        th { background: #f8fafc; color: #475569; font-size: 13px; }
        tr:last-child td { border-bottom: none; }
        .badge {
            display: inline-block; padding: 5px 10px; border-radius: 999px;
            font-size: 12px; font-weight: 800;
        }
        .ok { background: #dcfce7; color: #166534; }
        .warn { background: #fef3c7; color: #92400e; }
        .bad { background: #fee2e2; color: #991b1b; }
        .normal { background: #e2e8f0; color: #334155; }
        .ng-box {
            border: 1px solid #e2e8f0; border-radius: 16px; padding: 14px; margin-bottom: 12px; background: white;
        }
        .ng-title { font-weight: 900; margin-bottom: 4px; }
        .ng-sub { color: #64748b; font-size: 13px; line-height: 1.5; }
        .quick { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }
        .search-row { display: flex; gap: 10px; margin-bottom: 14px; }
        .search-row input { max-width: 360px; }
        .check-table select { min-width: 105px; }
        .detail-grid {
            display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 18px;
        }
        .info-box { background: #f8fafc; padding: 14px; border-radius: 14px; }
        .info-label { font-size: 12px; font-weight: 800; color: #64748b; margin-bottom: 4px; }
        .info-value { font-weight: 900; }
        @media (max-width: 1100px) {
            .layout { grid-template-columns: 1fr; }
            .cards { grid-template-columns: repeat(2, 1fr); }
            .grid-2 { grid-template-columns: 1fr; }
            .form-grid { grid-template-columns: repeat(2, 1fr); }
            .detail-grid { grid-template-columns: repeat(2, 1fr); }
        }
        @media (max-width: 650px) {
            .main { padding: 14px; }
            .cards { grid-template-columns: 1fr; }
            .form-grid, .form-grid-2, .detail-grid { grid-template-columns: 1fr; }
            table { font-size: 12px; }
            th, td { padding: 9px 7px; }
        }
    </style>
</head>
<body>
<div class="layout">
    <aside class="sidebar">
        <h2>승강기<br>시운전 관리</h2>
        <nav class="menu">
            <a href="/" class="{{ 'active' if page == 'dashboard' else '' }}">대시보드</a>
            <a href="/companies" class="{{ 'active' if page == 'companies' else '' }}">업체관리</a>
            <a href="/elevators" class="{{ 'active' if page == 'elevators' else '' }}">설비관리</a>
            <a href="/commissioning" class="{{ 'active' if page in ['commissioning','commissioning_detail'] else '' }}">시운전관리</a>
            <a href="/manuals" class="{{ 'active' if page == 'manuals' else '' }}">메뉴얼/도면</a>
            <a href="/io" class="{{ 'active' if page == 'io' else '' }}">PLC I/O 주소표</a>
            <a href="/inverter" class="{{ 'active' if page == 'inverter' else '' }}">인버터 설정값</a>
        </nav>
    </aside>

    <main class="main">
        <section class="topbar">
            <h1>승강기 메뉴얼 · 시운전 관리 시스템</h1>
            <p>업체, 설비, 메뉴얼, 시운전 결과, NG 재점검 항목을 관리하는 실행 버전입니다.</p>
            <div class="quick">
                <a class="btn" href="/companies">업체 등록</a>
                <a class="btn secondary" href="/elevators">설비 등록</a>
                <a class="btn secondary" href="/commissioning">시운전 등록</a>
            </div>
        </section>

        {% if page == "dashboard" %}
        <section class="cards">
            <div class="card"><div class="card-title">등록 업체</div><div class="card-value">{{ total_companies }}개</div></div>
            <div class="card"><div class="card-title">등록 설비</div><div class="card-value">{{ total_elevators }}대</div></div>
            <div class="card"><div class="card-title">메뉴얼/도면</div><div class="card-value">{{ total_docs }}건</div></div>
            <div class="card"><div class="card-title">이번 달 시운전</div><div class="card-value">{{ month_runs }}건</div></div>
            <div class="card"><div class="card-title">NG/재점검</div><div class="card-value">{{ total_ng }}건</div></div>
        </section>

        <section class="grid-2">
            <div class="card">
                <h3>최근 시운전 기록</h3>
                <table>
                    <thead><tr><th>시운전일</th><th>업체/설비</th><th>구분</th><th>판정</th><th>NG</th><th>상세</th></tr></thead>
                    <tbody>
                    {% for r in recent_runs %}
                    <tr>
                        <td>{{ r.run_date }}</td>
                        <td><b>{{ r.company_name }}</b><br><span style="color:#64748b">{{ r.elevator_name }}</span></td>
                        <td>{{ r.run_type }}</td>
                        <td>
                            {% if r.final_result == "합격" %}<span class="badge ok">{{ r.final_result }}</span>
                            {% elif r.final_result == "조건부합격" %}<span class="badge warn">{{ r.final_result }}</span>
                            {% else %}<span class="badge bad">{{ r.final_result }}</span>{% endif %}
                        </td>
                        <td><b>{{ r.ng_count }}</b></td>
                        <td><a class="btn small secondary" href="/commissioning/{{ r.run_id }}">보기</a></td>
                    </tr>
                    {% endfor %}
                    </tbody>
                </table>
            </div>

            <div class="card">
                <h3>NG / 재점검 필요 항목</h3>
                {% for n in ng_items %}
                <div class="ng-box">
                    <div class="ng-title">{{ n.company_name }} / {{ n.elevator_name }}</div>
                    <div class="ng-sub">{{ n.category }} - {{ n.item_name }}</div>
                    <div class="ng-sub">문제: {{ n.memo }}</div>
                    <div style="margin-top:8px;">
                        {% if n.action_status == "완료" %}<span class="badge ok">{{ n.action_status }}</span>
                        {% elif n.action_status == "조치중" %}<span class="badge warn">{{ n.action_status }}</span>
                        {% else %}<span class="badge bad">{{ n.action_status }}</span>{% endif %}
                        <a class="btn small secondary" href="/commissioning/{{ n.run_id }}" style="margin-left:6px;">상세</a>
                    </div>
                </div>
                {% endfor %}
            </div>
        </section>

        <section class="card">
            <h3>시운전 체크리스트 예시 - 가상공장 / 화물리프트 1호기</h3>
            <table>
                <thead><tr><th>구분</th><th>점검항목</th><th>기준</th><th>결과</th><th>측정값</th><th>비고</th></tr></thead>
                <tbody>
                {% for c in checklist_preview %}
                <tr>
                    <td>{{ c.category }}</td>
                    <td><b>{{ c.item_name }}</b></td>
                    <td>{{ c.check_standard }}</td>
                    <td>
                        {% if c.result_status == "OK" %}<span class="badge ok">OK</span>
                        {% elif c.result_status == "NG" %}<span class="badge bad">NG</span>
                        {% else %}<span class="badge normal">{{ c.result_status }}</span>{% endif %}
                    </td>
                    <td>{{ c.measured_value }}</td>
                    <td>{{ c.memo }}</td>
                </tr>
                {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}

        {% if page == "companies" %}
        <section class="card">
            <h3>업체 등록</h3>
            <form method="post" action="/companies/add">
                <div class="form-grid">
                    <div><label>업체명 *</label><input name="company_name" required placeholder="예: 가상공장"></div>
                    <div><label>담당자</label><input name="manager_name" placeholder="예: 김담당"></div>
                    <div><label>연락처</label><input name="phone" placeholder="예: 010-0000-0000"></div>
                    <div><label>주소</label><input name="address" placeholder="예: 부산시 ○○구"></div>
                    <div class="form-full"><label>비고</label><textarea name="memo" placeholder="업체 특이사항"></textarea></div>
                </div>
                <div style="margin-top:14px;"><button class="btn" type="submit">업체 저장</button></div>
            </form>
        </section>

        <section class="card">
            <h3>업체 목록</h3>
            <form class="search-row" method="get" action="/companies">
                <input name="q" value="{{ q }}" placeholder="업체명, 담당자, 연락처, 주소 검색">
                <button class="btn small" type="submit">검색</button>
                <a class="btn secondary small" href="/companies">전체보기</a>
            </form>
            <table>
                <thead><tr><th>ID</th><th>업체명</th><th>담당자</th><th>연락처</th><th>주소</th><th>비고</th><th>등록일</th></tr></thead>
                <tbody>
                {% for c in company_list %}
                <tr>
                    <td>{{ c.company_id }}</td><td><b>{{ c.company_name }}</b></td><td>{{ c.manager_name }}</td>
                    <td>{{ c.phone }}</td><td>{{ c.address }}</td><td>{{ c.memo }}</td><td>{{ c.created_at }}</td>
                </tr>
                {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}

        {% if page == "elevators" %}
        <section class="card">
            <h3>승강기 / 설비 등록</h3>
            <form method="post" action="/elevators/add">
                <div class="form-grid">
                    <div>
                        <label>업체 선택 *</label>
                        <select name="company_id" required>
                            <option value="">업체 선택</option>
                            {% for c in company_list %}<option value="{{ c.company_id }}">{{ c.company_name }}</option>{% endfor %}
                        </select>
                    </div>
                    <div><label>설비명 *</label><input name="elevator_name" required placeholder="예: 화물리프트 1호기"></div>
                    <div><label>설비구분</label><input name="elevator_type" placeholder="예: 화물용 승강기"></div>
                    <div><label>설치위치</label><input name="install_location" placeholder="예: A동 1층~2층"></div>
                    <div><label>층수</label><input name="floor_count" type="number" placeholder="예: 2"></div>
                    <div><label>도어형식</label><input name="door_type" placeholder="예: 전후문 / 단문"></div>
                    <div><label>정격하중 kg</label><input name="rated_load_kg" type="number" placeholder="예: 1000"></div>
                    <div><label>설치일</label><input name="install_date" type="date"></div>
                    <div><label>제어반 제조사</label><input name="plc_maker" placeholder="예: ○○제어 / 자체제작"></div>
                    <div><label>제어반 모델</label><input name="plc_model" placeholder="예: 화물리프트 제어반 V1"></div>
                    <input type="hidden" name="inverter_maker" value="">
                    <div><label>인버터 용량</label><input name="inverter_model" placeholder="예: 3.7kW / 5.5kW / 7.5kW"></div>
                    <div class="form-full"><label>비고</label><textarea name="memo" placeholder="설비 특이사항"></textarea></div>
                </div>
                <div style="margin-top:14px;"><button class="btn" type="submit">설비 저장</button></div>
            </form>
        </section>

        <section class="card">
            <h3>승강기 / 설비 목록</h3>
            <form class="search-row" method="get" action="/elevators">
                <select name="company_id" style="max-width:360px;">
                    <option value="">전체 업체</option>
                    {% for c in company_list %}
                    <option value="{{ c.company_id }}" {% if selected_company_id == c.company_id|string %}selected{% endif %}>{{ c.company_name }}</option>
                    {% endfor %}
                </select>
                <button class="btn small" type="submit">조회</button>
                <a class="btn secondary small" href="/elevators">전체보기</a>
            </form>
            <table>
                <thead><tr><th>ID</th><th>업체</th><th>설비명</th><th>구분</th><th>위치</th><th>층수</th><th>도어</th><th>하중</th><th>제어반</th><th>인버터 용량</th></tr></thead>
                <tbody>
                {% for e in elevator_list %}
                <tr>
                    <td>{{ e.elevator_id }}</td><td>{{ e.company_name }}</td><td><b>{{ e.elevator_name }}</b></td>
                    <td>{{ e.elevator_type }}</td><td>{{ e.install_location }}</td><td>{{ e.floor_count }}</td><td>{{ e.door_type }}</td>
                    <td>{{ e.rated_load_kg }}</td><td>{{ e.plc_maker }} {{ e.plc_model }}</td><td>{{ e.inverter_model }}</td>
                </tr>
                {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}

        {% if page == "commissioning" %}
        <section class="card">
            <h3>시운전 등록</h3>
            <form method="post" action="/commissioning/add">
                <div class="form-grid">
                    <div class="form-full">
                        <label>설비 선택 *</label>
                        <select name="elevator_id" required>
                            <option value="">업체 / 설비 선택</option>
                            {% for e in elevator_choices %}
                            <option value="{{ e.elevator_id }}">{{ e.company_name }} / {{ e.elevator_name }}</option>
                            {% endfor %}
                        </select>
                    </div>
                    <div><label>시운전일 *</label><input name="run_date" type="date" required></div>
                    <div>
                        <label>시운전 구분</label>
                        <select name="run_type">
                            <option value="신규">신규</option>
                            <option value="보수">보수</option>
                            <option value="개조">개조</option>
                            <option value="PLC수정">PLC수정</option>
                            <option value="인버터교체">인버터교체</option>
                            <option value="정기점검후">정기점검후</option>
                        </select>
                    </div>
                    <div><label>담당자</label><input name="engineer_name" placeholder="예: 정희석"></div>
                    <div><label>입회자</label><input name="witness_name" placeholder="예: 현장담당자"></div>
                    <div>
                        <label>최종판정</label>
                        <select name="final_result">
                            <option value="합격">합격</option>
                            <option value="조건부합격">조건부합격</option>
                            <option value="불합격">불합격</option>
                            <option value="재점검필요">재점검필요</option>
                        </select>
                    </div>
                    <div class="form-full"><label>특이사항 요약</label><input name="issue_summary" placeholder="예: 2층 도어 닫힘 지연"></div>
                    <div class="form-full"><label>전체 메모</label><textarea name="memo" placeholder="시운전 전체 메모"></textarea></div>
                </div>

                <h3 style="margin-top:24px;">체크리스트 입력</h3>
                <table class="check-table">
                    <thead>
                    <tr>
                        <th>구분</th>
                        <th>점검항목</th>
                        <th>기준</th>
                        <th>결과</th>
                        <th>측정값</th>
                        <th>비고</th>
                        <th>조치상태</th>
                    </tr>
                    </thead>
                    <tbody>
                    {% for item in check_items %}
                    <tr>
                        <td>{{ item.category }}</td>
                        <td><b>{{ item.item_name }}</b></td>
                        <td>{{ item.check_standard }}</td>
                        <td>
                            <select name="result_status_{{ item.item_id }}">
                                <option value="">미입력</option>
                                <option value="OK">OK</option>
                                <option value="NG">NG</option>
                                <option value="해당없음">해당없음</option>
                                <option value="보류">보류</option>
                            </select>
                        </td>
                        <td><input name="measured_value_{{ item.item_id }}" placeholder="예: DC 24.1V"></td>
                        <td><input name="result_memo_{{ item.item_id }}" placeholder="비고"></td>
                        <td>
                            <select name="action_status_{{ item.item_id }}">
                                <option value="">자동</option>
                                <option value="완료">완료</option>
                                <option value="조치중">조치중</option>
                                <option value="미조치">미조치</option>
                            </select>
                        </td>
                    </tr>
                    {% endfor %}
                    </tbody>
                </table>

                <div style="margin-top:18px;">
                    <button class="btn" type="submit">시운전 저장</button>
                </div>
            </form>
        </section>

        <section class="card">
            <h3>시운전 목록</h3>
            <table>
                <thead><tr><th>ID</th><th>시운전일</th><th>업체/설비</th><th>구분</th><th>담당자</th><th>판정</th><th>NG</th><th>상세</th></tr></thead>
                <tbody>
                {% for r in run_list %}
                <tr>
                    <td>{{ r.run_id }}</td>
                    <td>{{ r.run_date }}</td>
                    <td><b>{{ r.company_name }}</b><br><span style="color:#64748b">{{ r.elevator_name }}</span></td>
                    <td>{{ r.run_type }}</td>
                    <td>{{ r.engineer_name }}</td>
                    <td>
                        {% if r.final_result == "합격" %}<span class="badge ok">{{ r.final_result }}</span>
                        {% elif r.final_result == "조건부합격" %}<span class="badge warn">{{ r.final_result }}</span>
                        {% else %}<span class="badge bad">{{ r.final_result }}</span>{% endif %}
                    </td>
                    <td><b>{{ r.ng_count }}</b></td>
                    <td><a class="btn small secondary" href="/commissioning/{{ r.run_id }}">상세보기</a></td>
                </tr>
                {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}

        {% if page == "commissioning_detail" %}
        <section class="card">
            <h3>시운전 상세조회</h3>
            <div class="detail-grid">
                <div class="info-box"><div class="info-label">업체명</div><div class="info-value">{{ run.company_name }}</div></div>
                <div class="info-box"><div class="info-label">설비명</div><div class="info-value">{{ run.elevator_name }}</div></div>
                <div class="info-box"><div class="info-label">시운전일</div><div class="info-value">{{ run.run_date }}</div></div>
                <div class="info-box"><div class="info-label">최종판정</div><div class="info-value">{{ run.final_result }} / NG {{ ng_count }}건</div></div>
                <div class="info-box"><div class="info-label">구분</div><div class="info-value">{{ run.run_type }}</div></div>
                <div class="info-box"><div class="info-label">담당자</div><div class="info-value">{{ run.engineer_name }}</div></div>
                <div class="info-box"><div class="info-label">입회자</div><div class="info-value">{{ run.witness_name }}</div></div>
                <div class="info-box"><div class="info-label">설치위치</div><div class="info-value">{{ run.install_location }}</div></div>
                <div class="info-box"><div class="info-label">제어반</div><div class="info-value">{{ run.plc_maker }} {{ run.plc_model }}</div></div>
                <div class="info-box"><div class="info-label">인버터 용량</div><div class="info-value">{{ run.inverter_model }}</div></div>
                <div class="info-box form-full"><div class="info-label">특이사항</div><div class="info-value">{{ run.issue_summary }}</div></div>
            </div>
            <a class="btn secondary" href="/commissioning">시운전 목록으로</a>
        </section>

        <section class="card">
            <h3>체크리스트 결과</h3>
            <table>
                <thead><tr><th>구분</th><th>점검항목</th><th>기준</th><th>결과</th><th>측정값</th><th>비고</th><th>조치상태</th></tr></thead>
                <tbody>
                {% for r in results %}
                <tr>
                    <td>{{ r.category }}</td>
                    <td><b>{{ r.item_name }}</b></td>
                    <td>{{ r.check_standard }}</td>
                    <td>
                        {% if r.result_status == "OK" %}<span class="badge ok">OK</span>
                        {% elif r.result_status == "NG" %}<span class="badge bad">NG</span>
                        {% else %}<span class="badge normal">{{ r.result_status }}</span>{% endif %}
                    </td>
                    <td>{{ r.measured_value }}</td>
                    <td>{{ r.memo }}</td>
                    <td>
                        {% if r.action_status == "완료" %}<span class="badge ok">{{ r.action_status }}</span>
                        {% elif r.action_status == "조치중" %}<span class="badge warn">{{ r.action_status }}</span>
                        {% else %}<span class="badge bad">{{ r.action_status }}</span>{% endif %}
                    </td>
                </tr>
                {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}

        {% if page == "manuals" %}
        <section class="card">
            <h3>메뉴얼 / 도면 / 문서 등록</h3>
            <form method="post" action="/manuals/add" enctype="multipart/form-data">
                <div class="form-grid">
                    <div class="form-full">
                        <label>설비 선택 *</label>
                        <select name="elevator_id" required>
                            <option value="">업체 / 설비 선택</option>
                            {% for e in elevator_choices %}
                            <option value="{{ e.elevator_id }}">{{ e.company_name }} / {{ e.elevator_name }}</option>
                            {% endfor %}
                        </select>
                    </div>
                    <div>
                        <label>문서구분 *</label>
                        <select name="doc_type" required>
                            <option value="메뉴얼">메뉴얼</option>
                            <option value="전기도면">전기도면</option>
                            <option value="PLC자료">PLC자료</option>
                            <option value="인버터자료">인버터자료</option>
                            <option value="시운전표">시운전표</option>
                            <option value="점검표">점검표</option>
                            <option value="사진">사진</option>
                            <option value="보고서">보고서</option>
                            <option value="기타">기타</option>
                        </select>
                    </div>
                    <div>
                        <label>제목 *</label>
                        <input name="title" required placeholder="예: LS IV5 인버터 메뉴얼">
                    </div>
                    <div>
                        <label>제조사</label>
                        <input name="maker" placeholder="예: LS">
                    </div>
                    <div>
                        <label>모델명</label>
                        <input name="model_name" placeholder="예: IV5">
                    </div>
                    <div class="form-full">
                        <label>파일 선택 *</label>
                        <input name="file" type="file" required>
                    </div>
                    <div class="form-full">
                        <label>검색 키워드</label>
                        <input name="keywords" placeholder="예: IV5, 속도설정, 고장코드, 도어 리미트">
                    </div>
                    <div class="form-full">
                        <label>비고</label>
                        <textarea name="memo" placeholder="문서 설명 또는 참고사항"></textarea>
                    </div>
                </div>
                <div style="margin-top:14px;">
                    <button class="btn" type="submit">파일 업로드 저장</button>
                </div>
            </form>
        </section>

        <section class="card">
            <h3>메뉴얼 / 도면 / 문서 목록</h3>
            <table>
                <thead>
                <tr>
                    <th>ID</th>
                    <th>업체</th>
                    <th>설비</th>
                    <th>문서구분</th>
                    <th>제목</th>
                    <th>모델</th>
                    <th>키워드</th>
                    <th>파일</th>
                    <th>등록일</th>
                </tr>
                </thead>
                <tbody>
                {% for d in docs %}
                <tr>
                    <td>{{ d.doc_id }}</td>
                    <td>{{ d.company_name }}</td>
                    <td>{{ d.elevator_name }}</td>
                    <td><span class="badge normal">{{ d.doc_type }}</span></td>
                    <td><b>{{ d.title }}</b><br><span style="color:#64748b">{{ d.memo }}</span></td>
                    <td>{{ d.model_name }}</td>
                    <td>{{ d.keywords }}</td>
                    <td>
                        <a class="btn small secondary" href="/manuals/{{ d.doc_id }}/file" target="_blank">파일보기</a>
                        <br><span style="font-size:12px; color:#64748b;">{{ d.file_path }}</span>
                    </td>
                    <td>{{ d.uploaded_at }}</td>
                </tr>
                {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}

        {% if page == "io" %}
        <section class="card">
            <h3>PLC I/O 주소표</h3>
            <table>
                <thead><tr><th>업체</th><th>설비</th><th>구분</th><th>주소</th><th>명칭</th><th>설명</th></tr></thead>
                <tbody>
                {% for i in ios %}
                <tr><td>{{ i.company_name }}</td><td>{{ i.elevator_name }}</td><td><span class="badge normal">{{ i.io_type }}</span></td><td><b>{{ i.address }}</b></td><td>{{ i.signal_name }}</td><td>{{ i.description }}</td></tr>
                {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}

        {% if page == "inverter" %}
        <section class="card">
            <h3>인버터 설정값</h3>
            <table>
                <thead><tr><th>업체</th><th>설비</th><th>항목</th><th>설정값</th><th>단위</th><th>비고</th></tr></thead>
                <tbody>
                {% for p in params %}
                <tr><td>{{ p.company_name }}</td><td>{{ p.elevator_name }}</td><td><b>{{ p.param_name }}</b></td><td>{{ p.param_value }}</td><td>{{ p.unit }}</td><td>{{ p.memo }}</td></tr>
                {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}
    </main>
</div>
</body>
</html>
"""


if __name__ == "__main__":
    init_db()
    print("승강기 메뉴얼 · 시운전 관리 시스템 V5 실행")
    print("접속 주소: http://0.0.0.0:5001")
    print("같은 네트워크의 PC에서는 http://서버IP:5001 로 접속하세요.")
    app.run(host="0.0.0.0", port=5001, debug=false)

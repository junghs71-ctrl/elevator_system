#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
승강기 메뉴얼 · 시운전 관리 시스템 V1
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
from flask import Flask, g, render_template_string

BASE_DIR = Path(__file__).resolve().parent
DB_DIR = BASE_DIR / "database"
DB_PATH = DB_DIR / "elevator.db"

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

    # 샘플 데이터는 DB가 비어 있을 때만 입력합니다.
    company_count = cur.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    if company_count == 0:
        cur.execute("""
            INSERT INTO companies (company_name, manager_name, phone, address, memo)
            VALUES ('가상공장', '김담당', '010-1111-2222', '부산시 ○○구', '시운전 DB 테스트 업체')
        """)

        cur.execute("""
            INSERT INTO companies (company_name, manager_name, phone, address, memo)
            VALUES ('대한산업', '이담당', '010-3333-4444', '창원시 ○○구', '보수 점검 업체')
        """)

        cur.execute("""
            INSERT INTO companies (company_name, manager_name, phone, address, memo)
            VALUES ('오성물류', '박담당', '010-5555-6666', '김해시 ○○구', '수직반송기 운영 업체')
        """)

        cur.execute("""
            INSERT INTO elevators
            (company_id, elevator_name, elevator_type, install_location, floor_count, door_type,
             rated_load_kg, plc_maker, plc_model, inverter_maker, inverter_model, install_date, memo)
            VALUES
            (1, '화물리프트 1호기', '화물용 승강기', 'A동 1층~2층', 2, '전후문',
             1000, 'LS', 'XGB', 'LS', 'IV5', '2026-05-01', '시운전 테스트 설비')
        """)

        cur.execute("""
            INSERT INTO elevators
            (company_id, elevator_name, elevator_type, install_location, floor_count, door_type,
             rated_load_kg, plc_maker, plc_model, inverter_maker, inverter_model, install_date, memo)
            VALUES
            (2, '화물리프트 2호기', '화물용 승강기', 'B동 1층~2층', 2, '단문',
             800, 'Siemens', 'S7-1200', 'LS', 'IV5', '2026-04-20', '보수 후 정상')
        """)

        cur.execute("""
            INSERT INTO elevators
            (company_id, elevator_name, elevator_type, install_location, floor_count, door_type,
             rated_load_kg, plc_maker, plc_model, inverter_maker, inverter_model, install_date, memo)
            VALUES
            (3, '수직반송기 3호기', '수직반송기', '물류동 1층~3층', 3, '전후문',
             500, 'LS', 'XGK', 'LS', 'IV5', '2026-04-18', '감속 위치 재점검 필요')
        """)

        cur.executescript("""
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
        """)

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
        ('상승/하강 시운전', '상승 기동 확인', '상승 운전 정상', 40),
        ('상승/하강 시운전', '하강 기동 확인', '하강 운전 정상', 41),
        ('상승/하강 시운전', '감속 동작 확인', '감속 위치에서 정상 감속', 42),
        ('상승/하강 시운전', '정지 위치 확인', '층 정지 위치 정상', 43),
        ('상승/하강 시운전', '브레이크 동작 확인', '정지 시 브레이크 정상', 44);
        """)

        cur.executescript("""
        INSERT INTO commissioning_runs
        (elevator_id, run_date, run_type, engineer_name, witness_name, final_result, issue_summary, memo)
        VALUES
        (1, '2026-05-01', '신규', '정희석', '현장담당자', '조건부합격',
         '2층 도어 닫힘 시간이 약간 지연됨', '1차 시운전 기록'),
        (2, '2026-04-28', '보수', '김기사', '현장담당자', '합격',
         '특이사항 없음', '보수 후 시운전'),
        (3, '2026-04-19', '인버터교체', '이기사', '현장담당자', '재점검필요',
         '감속 위치와 포토센서 확인 필요', '인버터 교체 후 시운전');
        """)

        cur.executescript("""
        INSERT INTO commissioning_results
        (run_id, item_id, result_status, measured_value, memo, action_status)
        VALUES
        (1, 1, 'OK', 'AC 220V', '주전원 정상', '완료'),
        (1, 2, 'OK', 'DC 24.1V', '제어전원 정상', '완료'),
        (1, 6, 'OK', '', '비상정지 정상', '완료'),
        (1, 11, 'OK', '', '도어 열림 정상', '완료'),
        (1, 12, 'NG', '', '2층 도어 닫힘 지연 발생', '미조치'),
        (1, 15, 'OK', '', '상승 운전 정상', '완료'),
        (1, 16, 'OK', '', '하강 운전 정상', '완료'),
        (3, 17, 'NG', '', '감속 위치 편차 발생', '조치중'),
        (3, 14, 'NG', '', '포토센서 간헐적 감지 불량', '완료');
        """)

        cur.executescript("""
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
        """)

        cur.executescript("""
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

    conn.commit()
    conn.close()


def scalar(sql, params=()):
    db = get_db()
    return db.execute(sql, params).fetchone()[0]


def rows(sql, params=()):
    db = get_db()
    return db.execute(sql, params).fetchall()


@app.route("/")
def dashboard():
    total_companies = scalar("SELECT COUNT(*) FROM companies")
    total_elevators = scalar("SELECT COUNT(*) FROM elevators")
    total_docs = scalar("SELECT COUNT(*) FROM manual_docs")
    month_runs = scalar("""
        SELECT COUNT(*)
        FROM commissioning_runs
        WHERE substr(run_date, 1, 7) = '2026-05'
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


@app.route("/manuals")
def manuals():
    docs = rows("""
        SELECT
            d.doc_type,
            d.title,
            d.maker,
            d.model_name,
            d.file_path,
            d.keywords,
            c.company_name,
            e.elevator_name
        FROM manual_docs d
        JOIN elevators e ON d.elevator_id = e.elevator_id
        JOIN companies c ON e.company_id = c.company_id
        ORDER BY d.uploaded_at DESC
    """)
    return render_template_string(TEMPLATE, page="manuals", docs=docs)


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
        .layout {
            display: grid;
            grid-template-columns: 240px 1fr;
            min-height: 100vh;
        }
        .sidebar {
            background: #0f172a;
            color: white;
            padding: 20px;
        }
        .sidebar h2 {
            font-size: 18px;
            margin: 0 0 20px;
            line-height: 1.4;
        }
        .menu a {
            display: block;
            padding: 12px 14px;
            margin-bottom: 8px;
            border-radius: 12px;
            color: #cbd5e1;
            text-decoration: none;
            font-weight: 700;
            font-size: 14px;
        }
        .menu a.active,
        .menu a:hover {
            background: white;
            color: #0f172a;
        }
        .main {
            padding: 24px;
        }
        .topbar {
            background: white;
            border-radius: 20px;
            padding: 22px;
            margin-bottom: 20px;
            box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06);
        }
        .topbar h1 {
            margin: 0;
            font-size: 26px;
        }
        .topbar p {
            margin: 8px 0 0;
            color: #64748b;
        }
        .cards {
            display: grid;
            grid-template-columns: repeat(5, minmax(150px, 1fr));
            gap: 14px;
            margin-bottom: 20px;
        }
        .card {
            background: white;
            border-radius: 18px;
            padding: 20px;
            box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06);
        }
        .card-title {
            color: #64748b;
            font-size: 14px;
            font-weight: 700;
        }
        .card-value {
            font-size: 32px;
            font-weight: 900;
            margin-top: 8px;
        }
        .grid-2 {
            display: grid;
            grid-template-columns: 1.4fr 1fr;
            gap: 20px;
            margin-bottom: 20px;
        }
        h3 {
            margin: 0 0 14px;
            font-size: 18px;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            overflow: hidden;
            border-radius: 14px;
            background: white;
        }
        th, td {
            padding: 12px 10px;
            border-bottom: 1px solid #e2e8f0;
            text-align: left;
            font-size: 14px;
        }
        th {
            background: #f8fafc;
            color: #475569;
            font-size: 13px;
        }
        tr:last-child td {
            border-bottom: none;
        }
        .badge {
            display: inline-block;
            padding: 5px 10px;
            border-radius: 999px;
            font-size: 12px;
            font-weight: 800;
        }
        .ok { background: #dcfce7; color: #166534; }
        .warn { background: #fef3c7; color: #92400e; }
        .bad { background: #fee2e2; color: #991b1b; }
        .normal { background: #e2e8f0; color: #334155; }
        .ng-box {
            border: 1px solid #e2e8f0;
            border-radius: 16px;
            padding: 14px;
            margin-bottom: 12px;
            background: white;
        }
        .ng-title {
            font-weight: 900;
            margin-bottom: 4px;
        }
        .ng-sub {
            color: #64748b;
            font-size: 13px;
            line-height: 1.5;
        }
        .quick {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
            margin-top: 14px;
        }
        .quick button {
            border: none;
            background: #0f172a;
            color: white;
            padding: 11px 14px;
            border-radius: 12px;
            font-weight: 800;
            cursor: pointer;
        }
        .quick button.secondary {
            background: #e2e8f0;
            color: #0f172a;
        }
        @media (max-width: 1100px) {
            .layout { grid-template-columns: 1fr; }
            .sidebar { position: static; }
            .cards { grid-template-columns: repeat(2, 1fr); }
            .grid-2 { grid-template-columns: 1fr; }
        }
        @media (max-width: 650px) {
            .main { padding: 14px; }
            .cards { grid-template-columns: 1fr; }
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
            <a href="/manuals" class="{{ 'active' if page == 'manuals' else '' }}">메뉴얼/도면</a>
            <a href="/io" class="{{ 'active' if page == 'io' else '' }}">PLC I/O 주소표</a>
            <a href="/inverter" class="{{ 'active' if page == 'inverter' else '' }}">인버터 설정값</a>
        </nav>
    </aside>

    <main class="main">
        <section class="topbar">
            <h1>승강기 메뉴얼 · 시운전 관리 시스템</h1>
            <p>업체, 설비, 메뉴얼, 시운전 결과, NG 재점검 항목을 관리하는 1차 실행 버전입니다.</p>
            <div class="quick">
                <button>시운전 등록</button>
                <button class="secondary">메뉴얼 첨부</button>
                <button class="secondary">보고서 출력</button>
            </div>
        </section>

        {% if page == "dashboard" %}
        <section class="cards">
            <div class="card">
                <div class="card-title">등록 업체</div>
                <div class="card-value">{{ total_companies }}개</div>
            </div>
            <div class="card">
                <div class="card-title">등록 설비</div>
                <div class="card-value">{{ total_elevators }}대</div>
            </div>
            <div class="card">
                <div class="card-title">메뉴얼/도면</div>
                <div class="card-value">{{ total_docs }}건</div>
            </div>
            <div class="card">
                <div class="card-title">이번 달 시운전</div>
                <div class="card-value">{{ month_runs }}건</div>
            </div>
            <div class="card">
                <div class="card-title">NG/재점검</div>
                <div class="card-value">{{ total_ng }}건</div>
            </div>
        </section>

        <section class="grid-2">
            <div class="card">
                <h3>최근 시운전 기록</h3>
                <table>
                    <thead>
                    <tr>
                        <th>시운전일</th>
                        <th>업체/설비</th>
                        <th>구분</th>
                        <th>판정</th>
                        <th>NG</th>
                        <th>비고</th>
                    </tr>
                    </thead>
                    <tbody>
                    {% for r in recent_runs %}
                    <tr>
                        <td>{{ r.run_date }}</td>
                        <td>
                            <b>{{ r.company_name }}</b><br>
                            <span style="color:#64748b">{{ r.elevator_name }}</span>
                        </td>
                        <td>{{ r.run_type }}</td>
                        <td>
                            {% if r.final_result == "합격" %}
                            <span class="badge ok">{{ r.final_result }}</span>
                            {% elif r.final_result == "조건부합격" %}
                            <span class="badge warn">{{ r.final_result }}</span>
                            {% else %}
                            <span class="badge bad">{{ r.final_result }}</span>
                            {% endif %}
                        </td>
                        <td><b>{{ r.ng_count }}</b></td>
                        <td>{{ r.issue_summary }}</td>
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
                        {% if n.action_status == "완료" %}
                        <span class="badge ok">{{ n.action_status }}</span>
                        {% elif n.action_status == "조치중" %}
                        <span class="badge warn">{{ n.action_status }}</span>
                        {% else %}
                        <span class="badge bad">{{ n.action_status }}</span>
                        {% endif %}
                    </div>
                </div>
                {% endfor %}
            </div>
        </section>

        <section class="card">
            <h3>시운전 체크리스트 예시 - 가상공장 / 화물리프트 1호기</h3>
            <table>
                <thead>
                <tr>
                    <th>구분</th>
                    <th>점검항목</th>
                    <th>기준</th>
                    <th>결과</th>
                    <th>측정값</th>
                    <th>비고</th>
                </tr>
                </thead>
                <tbody>
                {% for c in checklist_preview %}
                <tr>
                    <td>{{ c.category }}</td>
                    <td><b>{{ c.item_name }}</b></td>
                    <td>{{ c.check_standard }}</td>
                    <td>
                        {% if c.result_status == "OK" %}
                        <span class="badge ok">OK</span>
                        {% elif c.result_status == "NG" %}
                        <span class="badge bad">NG</span>
                        {% else %}
                        <span class="badge normal">{{ c.result_status }}</span>
                        {% endif %}
                    </td>
                    <td>{{ c.measured_value }}</td>
                    <td>{{ c.memo }}</td>
                </tr>
                {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}

        {% if page == "manuals" %}
        <section class="card">
            <h3>메뉴얼 / 도면 / 문서 관리</h3>
            <table>
                <thead>
                <tr>
                    <th>업체</th>
                    <th>설비</th>
                    <th>문서구분</th>
                    <th>제목</th>
                    <th>모델</th>
                    <th>키워드</th>
                    <th>파일경로</th>
                </tr>
                </thead>
                <tbody>
                {% for d in docs %}
                <tr>
                    <td>{{ d.company_name }}</td>
                    <td>{{ d.elevator_name }}</td>
                    <td><span class="badge normal">{{ d.doc_type }}</span></td>
                    <td><b>{{ d.title }}</b></td>
                    <td>{{ d.model_name }}</td>
                    <td>{{ d.keywords }}</td>
                    <td>{{ d.file_path }}</td>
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
                <thead>
                <tr>
                    <th>업체</th>
                    <th>설비</th>
                    <th>구분</th>
                    <th>주소</th>
                    <th>명칭</th>
                    <th>설명</th>
                </tr>
                </thead>
                <tbody>
                {% for i in ios %}
                <tr>
                    <td>{{ i.company_name }}</td>
                    <td>{{ i.elevator_name }}</td>
                    <td><span class="badge normal">{{ i.io_type }}</span></td>
                    <td><b>{{ i.address }}</b></td>
                    <td>{{ i.signal_name }}</td>
                    <td>{{ i.description }}</td>
                </tr>
                {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}

        {% if page == "inverter" %}
        <section class="card">
            <h3>인버터 설정값</h3>
            <table>
                <thead>
                <tr>
                    <th>업체</th>
                    <th>설비</th>
                    <th>항목</th>
                    <th>설정값</th>
                    <th>단위</th>
                    <th>비고</th>
                </tr>
                </thead>
                <tbody>
                {% for p in params %}
                <tr>
                    <td>{{ p.company_name }}</td>
                    <td>{{ p.elevator_name }}</td>
                    <td><b>{{ p.param_name }}</b></td>
                    <td>{{ p.param_value }}</td>
                    <td>{{ p.unit }}</td>
                    <td>{{ p.memo }}</td>
                </tr>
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
    print("승강기 메뉴얼 · 시운전 관리 시스템 실행")
    print("접속 주소: http://0.0.0.0:5001")
    print("같은 네트워크의 PC에서는 http://서버IP:5001 로 접속하세요.")
    app.run(host="0.0.0.0", port=5001, debug=True)

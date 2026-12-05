"""SQLite 연결 및 스키마 초기화.

목적: DB 파일 연결을 만들고, 앱 시작 시 schema.sql 로 테이블을 자동 생성한다.
역할: 연결 옵션(외래키 ON, Row 팩토리) 일원화.
사용처: petcare.cli (모든 명령 시작 시), tests (메모리 DB).
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

# schema.sql 은 이 파일과 같은 폴더에 둔다.
SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# 기본 DB 파일 위치: 환경변수 PETCARE_DB 가 있으면 그것, 없으면 ./data/petcare.db
DEFAULT_DB_PATH = os.environ.get("PETCARE_DB", os.path.join("data", "petcare.db"))


# SQLite 연결 구성의 진입점이다. 서비스가 객체를 조립할 때 열 이름을 사용할 수 있도록 행 형식을 여기서 통일한다.
def connect(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """DB에 연결하고 스키마를 보장한다.

    Args:
        db_path: DB 파일 경로. ':memory:' 이면 메모리 DB(테스트용).

    Returns:
        초기화가 끝난 sqlite3.Connection (row_factory=sqlite3.Row).

    Raises:
        sqlite3.Error: 파일을 열 수 없을 때.
    """
    # 파일 DB 인 경우 상위 폴더가 없으면 만들어 준다(처음 실행 시 data/ 가 없을 수 있음).
    if db_path != ":memory:":
        parent = Path(db_path).resolve().parent
        parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    # 컬럼명으로 접근할 수 있게 하여 dataclass 로 변환하기 쉽게 한다.
    conn.row_factory = sqlite3.Row
    # SQLite 는 기본적으로 외래키 검사를 끄고 있으므로 연결마다 켜야 한다.
    conn.execute("PRAGMA foreign_keys = ON")
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """schema.sql 을 실행해 테이블/인덱스/기본 백신 종류를 만든다.

    Args:
        conn: 열려 있는 연결.

    Returns:
        없음. 스크립트의 모든 문장은 IF NOT EXISTS / INSERT OR IGNORE 이므로 반복 실행해도 안전하다.
    """
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(sql)
    conn.commit()

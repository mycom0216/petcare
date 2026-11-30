"""테스트 공용 설정.

목적: tests 폴더의 테스트가 src/ 아래의 petcare 패키지를 import 할 수 있게 하고, 메모리 DB 헬퍼를 제공한다.
역할: sys.path 에 src 추가, new_conn() 제공.
사용처: tests/test_*.py 가 맨 위에서 `import _setup` 한다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from petcare import db  # noqa: E402


def new_conn():
    """스키마가 만들어진 빈 메모리 DB 연결을 돌려준다.

    Returns:
        sqlite3.Connection (테스트마다 새 DB 이므로 서로 영향이 없다).
    """
    return db.connect(":memory:")

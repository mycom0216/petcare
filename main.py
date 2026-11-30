"""프로젝트 루트 실행 스크립트.

목적: 패키지 설치나 PYTHONPATH 설정 없이 `python main.py <명령>` 으로 바로 실행하게 한다.
역할: src 폴더를 import 경로에 추가한 뒤 petcare.cli.main()을 호출한다.
사용처: 터미널에서 `python main.py pet-list` 처럼 실행.
"""

import sys
from pathlib import Path

# 이 파일 옆의 src 폴더를 모듈 검색 경로 맨 앞에 넣어 `import petcare`가 되게 한다.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from petcare.cli import main  # noqa: E402  (경로 설정 후 import 해야 하므로 위치가 아래)

if __name__ == "__main__":
    sys.exit(main())

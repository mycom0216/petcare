"""`python -m petcare` 진입점.

목적: 패키지를 모듈로 실행할 때 CLI를 구동한다.
역할: cli.main()을 호출하고 그 반환값을 프로세스 종료 코드로 전달한다.
사용처: 터미널에서 `PYTHONPATH=src python -m petcare <명령>` 실행 시.
"""

import sys

from petcare.cli import main

if __name__ == "__main__":
    # main()은 정수(0=성공, 1=오류)를 반환하므로 그대로 종료 코드로 쓴다.
    sys.exit(main())

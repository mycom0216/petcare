# petcare - 반려동물 건강 관리 CLI

반려동물 프로필, 체중 기록과 추세, 예방접종 스케줄(다음 접종일 계산, 임박/지연 알림), 병원 진료/투약 기록, 체중 기반(RER 공식) 사료 급여량 계산, 월별 비용 통계를 관리하는 명령줄 프로그램입니다. 파이썬 표준 라이브러리와 SQLite 만 사용합니다(외부 패키지 설치 불필요).

> 급여량과 체중 판정은 참고용이며 수의사 상담을 대체하지 않습니다.

## 설치와 실행

요구사항: Python 3.10 이상

```bash
# 저장소 루트에서
python main.py init                 # DB 생성(첫 실행 시 자동 생성되므로 생략 가능)
python main.py seed                 # 샘플 데이터 입력(빈 DB 에서만)
python main.py pet-list

# 모듈 방식도 가능 (src 를 경로에 지정)
PYTHONPATH=src python -m petcare pet-list          # macOS/Linux
$env:PYTHONPATH="src"; python -m petcare pet-list  # PowerShell
```

- DB 파일 기본 위치: `data/petcare.db` (`--db 경로` 또는 환경변수 `PETCARE_DB` 로 변경, `*.db` 는 git 에서 제외)
- `--today YYYY-MM-DD` 로 기준 날짜를 지정할 수 있습니다(재현/테스트용). 아래 예시 출력은 `--today 2026-11-30` 으로 실행한 것입니다.

## 명령어

| 영역 | 명령 |
|------|------|
| 공통 | `init`, `seed` |
| 프로필 | `pet-add`, `pet-list`, `pet-show`, `pet-delete` |
| 체중 | `weight-add`, `weight-list`, `weight-trend` |
| 접종 | `vaccine-types`, `vaccine-type-add`, `vaccine-add`, `vaccine-schedule`, `vaccine-alerts` |
| 진료/투약 | `visit-add`, `visit-list`, `med-add`, `med-list` |
| 사료 | `food-add`, `food-list`, `feed-calc` |
| 비용 | `expense-add`, `expense-list`, `expense-monthly` |

`python main.py <명령> -h` 로 각 명령의 옵션을 볼 수 있습니다.

## 실행 예시 (실제 출력)

```
$ python main.py --today 2026-11-30 seed
샘플 데이터 입력 완료: pets 2, weights 10, vaccinations 5, visits 3, medications 3, expenses 5, foods 2

$ python main.py --today 2026-11-30 pet-show 1
[1] 콩이 (강아지, 말티즈) 4살 8개월, 중성화 O
  최근 체중: 4.9kg (2026-11-27)
  접종 알림: 광견병 지연(-35일), 종합백신(DHPPL) 임박(5일)
  복용 중인 약: 관절 영양제

$ python main.py --today 2026-11-30 weight-trend 1
[콩이] 체중 추세
  기록 수: 6건
  최초 4.2kg -> 최근 4.9kg (+0.7kg, +16.7%)
  주당 변화: +0.035kg/주
  판정: 증가

$ python main.py --today 2026-11-30 vaccine-schedule 1
[콩이] 접종 스케줄 (기준일 2026-11-30)
  [지연] 광견병  마지막 2025-10-26  다음 2026-10-26 (D+35)
  [임박] 종합백신(DHPPL)  마지막 2025-12-05  다음 2026-12-05 (D-5)
  [여유] 켄넬코프  마지막 2026-08-22  다음 2027-08-22 (D-265)
  [미접종] 코로나장염
  [미접종] 심장사상충 예방

$ python main.py --today 2026-11-30 vaccine-alerts
접종 알림 (기준일 2026-11-30, 임박 기준 14일)
  [지연] 콩이 - 광견병: 2026-10-26 (35일 지연)
  [임박] 콩이 - 종합백신(DHPPL): 2026-12-05 (5일 남음)
  [임박] 나비 - 광견병: 2026-12-10 (10일 남음)

$ python main.py --today 2026-11-30 feed-calc 1 1 --goal lose --meals 3
[콩이] 급여량 계산 - 목표: 감량
  체중 4.9kg / 단계: 중성화 성체-감량
  RER = 70 x 4.9^0.75 = 230.5 kcal
  MER = RER x 1.0 = 230.5 kcal/일
  사료: 로얄캐닌 미니 어덜트
  하루 59.1g (1회 19.7g x 3회)

$ python main.py --today 2026-11-30 visit-list 1
#2 2026-11-10 해피동물병원 | 정기 검진 -> 이상 없음 | 45,000원
#1 2026-09-16 해피동물병원 | 피부 가려움 -> 알레르기성 피부염 | 62,000원

$ python main.py --today 2026-11-30 vaccine-add 1 1 --cost 35000
접종 기록 완료: id=6, 다음 접종일 2027-11-30

$ python main.py --today 2026-11-30 expense-monthly
2025-10  합계 15,000원  (접종 15,000원)
2025-12  합계 50,000원  (접종 50,000원)
2026-05  합계 30,000원  (접종 30,000원)
2026-08  합계 20,000원  (접종 20,000원)
2026-09  합계 62,000원  (진료 62,000원)
2026-10  합계 135,000원  (사료 80,000원, 진료 55,000원)
2026-11  합계 157,000원  (미용 40,000원, 용품 37,000원, 접종 35,000원, 진료 45,000원)
총합 469,000원 / 월평균 67,000원

$ python main.py pet-add 하늘 --species bird --birth 2020-01-01
usage: petcare pet-add [-h] --species {dog,cat} --birth BIRTH ...
petcare pet-add: error: argument --species: invalid choice: 'bird' (choose from 'dog', 'cat')
```

## 테스트

```bash
python -m unittest discover -s tests
```

```
Ran 29 tests in 0.874s

OK
```

## 폴더 구조

```
petcare/
  main.py                   실행 스크립트
  README.md  LICENSE  .gitignore
  src/petcare/
    __init__.py  __main__.py
    cli.py                  명령줄 인터페이스
    db.py  schema.sql       DB 연결, 스키마(테이블 8개)
    models.py  util.py      dataclass, 예외/날짜 유틸
    seed.py                 샘플 데이터 입력
    service/                pets, weights, vaccines, visits, medications, feeding, expenses
  tests/                    unittest 29개
  data/sample_data.json     샘플 데이터(상대 날짜)
  docs/                     설계 문서
```

## 문서

1. [요구사항 분석서](docs/01-요구사항분석서.md)
2. [요구사항 명세서](docs/02-요구사항명세서.md)
3. [데이터 정의서(ERD 포함)](docs/03-데이터정의서.md)
4. [순서도](docs/04-순서도.md)
5. [포트폴리오](docs/05-포트폴리오.md)

## 라이선스

MIT License (LICENSE 파일 참고)

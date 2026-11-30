-- petcare 데이터베이스 스키마
-- 목적: 앱 시작 시 db.init_db()가 이 파일을 읽어 테이블을 자동 생성한다.
-- 모든 CREATE 문은 IF NOT EXISTS 이므로 여러 번 실행해도 안전하다(멱등).
-- 날짜는 SQLite에 DATE 타입이 없으므로 'YYYY-MM-DD' 문자열(TEXT)로 저장한다.
--   (이 형식은 문자열 비교가 곧 날짜 비교가 되어 정렬/범위 조회가 간단하다.)

-- 1) 반려동물 프로필
CREATE TABLE IF NOT EXISTS pets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    species     TEXT    NOT NULL CHECK (species IN ('dog', 'cat')),
    breed       TEXT,
    sex         TEXT    CHECK (sex IN ('M', 'F')),
    birth_date  TEXT    NOT NULL,
    neutered    INTEGER NOT NULL DEFAULT 0 CHECK (neutered IN (0, 1)),
    created_at  TEXT    NOT NULL DEFAULT (date('now'))
);

-- 2) 체중 기록 (같은 날 중복 측정은 허용하지 않는다)
CREATE TABLE IF NOT EXISTS weight_logs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id        INTEGER NOT NULL REFERENCES pets(id) ON DELETE CASCADE,
    measured_date TEXT    NOT NULL,
    weight_kg     REAL    NOT NULL CHECK (weight_kg > 0),
    note          TEXT,
    UNIQUE (pet_id, measured_date)
);
CREATE INDEX IF NOT EXISTS idx_weight_pet_date ON weight_logs (pet_id, measured_date);

-- 3) 백신 종류 마스터 (접종 주기를 일 단위로 보관)
CREATE TABLE IF NOT EXISTS vaccine_types (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL UNIQUE,
    species       TEXT    NOT NULL CHECK (species IN ('dog', 'cat', 'all')),
    interval_days INTEGER NOT NULL CHECK (interval_days > 0),
    description   TEXT
);

-- 4) 접종 기록 (next_due_date = given_date + interval_days 를 저장해 둔다)
CREATE TABLE IF NOT EXISTS vaccinations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id          INTEGER NOT NULL REFERENCES pets(id) ON DELETE CASCADE,
    vaccine_type_id INTEGER NOT NULL REFERENCES vaccine_types(id),
    given_date      TEXT    NOT NULL,
    next_due_date   TEXT    NOT NULL,
    clinic          TEXT,
    note            TEXT
);
CREATE INDEX IF NOT EXISTS idx_vacc_pet_type ON vaccinations (pet_id, vaccine_type_id, given_date);
CREATE INDEX IF NOT EXISTS idx_vacc_due ON vaccinations (next_due_date);

-- 5) 병원 진료 기록
CREATE TABLE IF NOT EXISTS vet_visits (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id     INTEGER NOT NULL REFERENCES pets(id) ON DELETE CASCADE,
    visit_date TEXT    NOT NULL,
    clinic     TEXT,
    reason     TEXT    NOT NULL,
    diagnosis  TEXT,
    cost       INTEGER NOT NULL DEFAULT 0 CHECK (cost >= 0),
    note       TEXT
);
CREATE INDEX IF NOT EXISTS idx_visit_pet_date ON vet_visits (pet_id, visit_date);

-- 6) 투약 기록 (진료와 연결할 수도, 단독으로 기록할 수도 있다)
CREATE TABLE IF NOT EXISTS medications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id     INTEGER NOT NULL REFERENCES pets(id) ON DELETE CASCADE,
    visit_id   INTEGER REFERENCES vet_visits(id) ON DELETE SET NULL,
    name       TEXT    NOT NULL,
    dosage     TEXT,
    frequency  TEXT,
    start_date TEXT    NOT NULL,
    end_date   TEXT,
    note       TEXT,
    CHECK (end_date IS NULL OR end_date >= start_date)
);
CREATE INDEX IF NOT EXISTS idx_med_pet_start ON medications (pet_id, start_date);

-- 7) 사료 제품 (급여량 계산에 쓰는 열량 정보)
CREATE TABLE IF NOT EXISTS foods (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL UNIQUE,
    species        TEXT NOT NULL CHECK (species IN ('dog', 'cat', 'all')),
    kcal_per_100g  REAL NOT NULL CHECK (kcal_per_100g > 0),
    note           TEXT
);

-- 8) 비용 (월별 통계의 원천). 진료/접종에서 생긴 비용은 원본 기록 id를 함께 저장한다.
CREATE TABLE IF NOT EXISTS expenses (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id         INTEGER NOT NULL REFERENCES pets(id) ON DELETE CASCADE,
    expense_date   TEXT    NOT NULL,
    category       TEXT    NOT NULL CHECK (category IN ('진료', '접종', '약', '사료', '용품', '미용', '기타')),
    amount         INTEGER NOT NULL CHECK (amount > 0),
    description    TEXT,
    visit_id       INTEGER REFERENCES vet_visits(id) ON DELETE SET NULL,
    vaccination_id INTEGER REFERENCES vaccinations(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_expense_pet_date ON expenses (pet_id, expense_date);

-- 기본 백신 종류 시드 (이미 있으면 건너뜀)
INSERT OR IGNORE INTO vaccine_types (name, species, interval_days, description) VALUES
    ('종합백신(DHPPL)', 'dog', 365, '강아지 종합백신 연 1회 추가접종'),
    ('코로나장염',      'dog', 365, '강아지 코로나 장염 백신'),
    ('켄넬코프',        'dog', 365, '강아지 기관지염 백신'),
    ('광견병',          'all', 365, '법정 의무 접종, 연 1회'),
    ('종합백신(FVRCP)', 'cat', 365, '고양이 종합백신 연 1회 추가접종'),
    ('심장사상충 예방', 'dog', 30,  '월 1회 투약형 예방(접종 기록으로 관리)');

-- 운영자 검토용 MySQL 8 메타데이터 판정. 업무 행, 계정, 접속 정보는 반환하지 않는다.
-- 승인된 Core 스키마를 선택하고 구조 전체가 보이는지 독립 확인한 뒤 실행한다.
-- NO_VISIBLE_TABLE, HOLD, 실행 오류는 모두 중단이다. 이 결과만으로 생성하지 않는다.
-- 대상 DDL SHA256 00CC0759BB7540F5C177BBA5E98470D90B22F5A6AF04019817744483EF4CE0C6
WITH
-- 이름이 비슷한 다른 스키마와 대소문자 차이를 허용하지 않는다.
target AS (
    SELECT DATABASE() AS db_name, 'screen_translation_usage' AS tbl
),
table_shape AS (
    SELECT COUNT(*) AS n,
           COUNT(CASE WHEN t.table_type = 'BASE TABLE' AND t.engine = 'InnoDB' THEN 1 END) AS ok
    FROM information_schema.tables t
    JOIN target x ON BINARY t.table_schema = BINARY x.db_name AND BINARY t.table_name = BINARY x.tbl
),
-- 사용량 외의 열, 자동 생성값과 다른 자료형을 허용하지 않는다.
column_shape AS (
    SELECT COUNT(*) AS n,
           COUNT(CASE WHEN c.column_default IS NULL AND c.extra = '' AND (
               (c.ordinal_position = 1 AND c.column_name = 'owner_id'
                   AND c.column_type = 'bigint' AND c.is_nullable = 'NO')
               OR (c.ordinal_position = 2 AND c.column_name = 'request_id' AND c.column_type = 'char(36)'
                   AND c.collation_name = 'ascii_bin' AND c.is_nullable = 'NO')
               OR (c.ordinal_position = 3 AND c.column_name = 'started_ms'
                   AND c.column_type = 'bigint' AND c.is_nullable = 'NO')
               OR (c.ordinal_position = 4 AND c.column_name = 'requested_chars'
                   AND c.column_type = 'int' AND c.is_nullable = 'NO')
               OR (c.ordinal_position = 5 AND c.column_name = 'charged_chars'
                   AND c.column_type = 'int' AND c.is_nullable = 'YES')
           ) THEN 1 END) AS ok
    FROM information_schema.columns c
    JOIN target x ON BINARY c.table_schema = BINARY x.db_name AND BINARY c.table_name = BINARY x.tbl
),
-- 기본키 두 열과 보조 인덱스의 세 위치를 순서까지 비교한다.
index_shape AS (
    SELECT COUNT(*) AS n,
           COUNT(CASE WHEN s.sub_part IS NULL AND s.is_visible = 'YES'
               AND s.index_type = 'BTREE' AND s.collation = 'A' AND (
                   (s.index_name = 'PRIMARY' AND s.non_unique = 0
                       AND ((s.seq_in_index = 1 AND s.column_name = 'owner_id')
                         OR (s.seq_in_index = 2 AND s.column_name = 'request_id')))
                   OR (s.index_name = 'ix_screen_usage_owner_started' AND s.non_unique = 1
                       AND ((s.seq_in_index = 1 AND s.column_name = 'owner_id')
                         OR (s.seq_in_index = 2 AND s.column_name = 'started_ms')))
                   OR (s.index_name = 'ix_screen_usage_started' AND s.non_unique = 1
                       AND s.seq_in_index = 1 AND s.column_name = 'started_ms')
               ) THEN 1 END) AS ok
    FROM information_schema.statistics s
    JOIN target x ON BINARY s.table_schema = BINARY x.db_name AND BINARY s.table_name = BINARY x.tbl
),
-- 기존 사용자 표의 행을 조회하지 않고 단일 외래키와 삭제 전파만 확인한다.
fk_shape AS (
    SELECT COUNT(*) AS n,
           COUNT(CASE WHEN k.constraint_name = 'fk_screen_usage_owner' AND k.column_name = 'owner_id'
               AND BINARY k.referenced_table_schema = BINARY x.db_name
               AND BINARY k.referenced_table_name = BINARY 'user' AND k.referenced_column_name = 'id'
               AND r.delete_rule = 'CASCADE' AND r.update_rule IN ('NO ACTION', 'RESTRICT') THEN 1 END) AS ok
    FROM information_schema.key_column_usage k
    JOIN target x ON BINARY k.table_schema = BINARY x.db_name AND BINARY k.table_name = BINARY x.tbl
    JOIN information_schema.referential_constraints r
      ON r.constraint_schema = k.constraint_schema AND r.table_name = k.table_name
     AND r.constraint_name = k.constraint_name
    WHERE k.referenced_table_name IS NOT NULL
),
-- MySQL의 정규화된 두 CHECK 식만 인정한다. 다른 표현은 자동 수용하지 않는다.
checks_found AS (
    SELECT t.constraint_name, t.enforced,
           REGEXP_REPLACE(LOWER(c.check_clause), '[[:space:]`]', '') AS expr
    FROM information_schema.table_constraints t
    JOIN target x ON BINARY t.table_schema = BINARY x.db_name AND BINARY t.table_name = BINARY x.tbl
    JOIN information_schema.check_constraints c
      ON c.constraint_schema = t.constraint_schema AND c.constraint_name = t.constraint_name
    WHERE t.constraint_type = 'CHECK'
),
check_shape AS (
    SELECT COUNT(*) AS n,
           COUNT(CASE WHEN enforced = 'YES' AND (
               (constraint_name = 'ck_screen_usage_requested'
                   AND expr IN ('(requested_charsbetween1and4000)', 'requested_charsbetween1and4000'))
               OR (constraint_name = 'ck_screen_usage_charged'
                   AND expr IN ('((charged_charsisnull)or(charged_charsbetween0andrequested_chars))',
                                '(charged_charsisnullorcharged_charsbetween0andrequested_chars)'))
           ) THEN 1 END) AS ok
    FROM checks_found
)
SELECT CASE
    WHEN DATABASE() IS NULL THEN 'HOLD'
    WHEN t.n = 0 THEN 'NO_VISIBLE_TABLE'
    WHEN t.n = 1 AND t.ok = 1 AND c.n = 5 AND c.ok = 5 AND i.n = 5 AND i.ok = 5
        AND f.n = 1 AND f.ok = 1 AND k.n = 2 AND k.ok = 2 THEN 'VISIBLE_SHAPE_MATCH'
    ELSE 'HOLD'
END AS screen_usage_metadata
FROM table_shape t CROSS JOIN column_shape c CROSS JOIN index_shape i
CROSS JOIN fk_shape f CROSS JOIN check_shape k;

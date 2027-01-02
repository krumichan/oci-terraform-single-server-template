-- 화면 번역의 계정별 호출 기록. 원문, 번역문, 화면과 좌표는 저장하지 않는다.
CREATE TABLE IF NOT EXISTS screen_translation_usage (
    owner_id BIGINT NOT NULL,
    request_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    started_ms BIGINT NOT NULL,
    requested_chars INT NOT NULL,
    charged_chars INT NULL,
    PRIMARY KEY (owner_id, request_id),
    CONSTRAINT fk_screen_usage_owner FOREIGN KEY (owner_id) REFERENCES `user` (id) ON DELETE CASCADE,
    CONSTRAINT ck_screen_usage_requested CHECK (requested_chars BETWEEN 1 AND 4000),
    CONSTRAINT ck_screen_usage_charged CHECK (charged_chars IS NULL OR charged_chars BETWEEN 0 AND requested_chars),
    KEY ix_screen_usage_owner_started (owner_id, started_ms),
    KEY ix_screen_usage_started (started_ms)
);

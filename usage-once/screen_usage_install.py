"""画面翻訳の使用量テーブルだけを、既存の認可済み Core 接続で確認する。"""

from __future__ import annotations

import hashlib
from pathlib import Path


SHAPE = "d5b34a2b3d9ba1fd8f7cfd15175ee98a19ff3fd3410689b86192036a532c7bcf"
SCHEMA = "00cc0759bb7540f5c177bba5e98470d90b22f5a6af04019817744483ef4ce0c6"
LOCK = "translacat.screen_translation_usage.20270102"


def _fixed(path: Path, digest: str) -> str:
    """照合したバイト列だけを使用し、後続のファイル参照を行わない。"""
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("changed")
    return data.decode("utf-8")


def _one(cursor, sql: str):
    """結果が一行に確定しなければ続行しない。"""
    cursor.execute(sql)
    row = cursor.fetchone()
    if row is None or cursor.fetchone() is not None:
        raise ValueError("result")
    return row


def _bound(cursor, name: str, session: int) -> bool:
    """事前指定した DB、同一接続、排他権と暗号化の継続を確認する。"""
    row = _one(cursor, "SELECT DATABASE(), CONNECTION_ID(), IS_USED_LOCK('" + LOCK + "')")
    if row != (name, session, session):
        return False
    cipher = _one(cursor, "SHOW SESSION STATUS LIKE 'Ssl_cipher'")
    return bool(cipher[1])


def _privileges(cursor) -> bool:
    """対象を含む明示的なスキーマ権限を保守的に評価する。権限付与はしない。"""
    # SHOW GRANTS の全出力や他の利用者の情報は取得しない。
    row = _one(cursor, """
        SELECT COUNT(DISTINCT privilege_type)
        FROM information_schema.schema_privileges
        WHERE BINARY table_schema = BINARY DATABASE()
          AND grantee = CONCAT(QUOTE(SUBSTRING_INDEX(CURRENT_USER(), '@', 1)), '@',
                              QUOTE(SUBSTRING_INDEX(CURRENT_USER(), '@', -1)))
          AND privilege_type IN ('SELECT', 'CREATE', 'REFERENCES')
    """)
    return row == (3,)


def inspect_or_install(connection, expected_schema: str, *, create_if_missing: bool) -> str:
    """承認済みの専用 MySQL Connector/Python 8 セッションで一表を確認し、必要時に一度だけ作成する。

    呼出元は接続先・TLS サーバー検証・役割・スキーマを独立に固定し、自動再接続を
    無効化した専用接続を渡す。接続の回収は呼出元が担当する。結果不明時は再発行しない。
    """
    state = "PRECHECK"
    result = "HOLD"
    locked = False
    cursor = None
    try:
        # 変更前に二つの入力と対象接続を照合する。
        root = Path(__file__).resolve(strict=True).parent
        shape = _fixed(root / "operator-shape-review.sql", SHAPE)
        ddl = _fixed(root / "changes/scripts/sql/20270102_screen_translation_usage.sql", SCHEMA)
        if not expected_schema or type(create_if_missing) is not bool:
            return "HOLD_INPUT"
        cursor = connection.cursor()
        database, session, version, auto = _one(
            cursor, "SELECT DATABASE(), CONNECTION_ID(), VERSION(), @@session.autocommit"
        )
        if database != expected_schema or not version.startswith("8.") or auto != 1:
            return "HOLD_SESSION"
        if connection.in_transaction is not False:
            return "HOLD_SESSION"
        if not _one(cursor, "SHOW SESSION STATUS LIKE 'Ssl_cipher'")[1]:
            return "HOLD_TLS"
        if _one(cursor, "SELECT GET_LOCK('" + LOCK + "', 0)") != (1,):
            return "HOLD_LOCK"
        locked = True

        # 不一致時には既存オブジェクトを修正しない。見えない場合を無条件に空とみなさない。
        state = "METADATA"
        if not _bound(cursor, expected_schema, session):
            raise ValueError("session")
        current, = _one(cursor, shape)
        if current == "VISIBLE_SHAPE_MATCH":
            result = "EXISTING_MATCH"
        elif current != "NO_VISIBLE_TABLE":
            result = "HOLD_SHAPE"
        elif not create_if_missing:
            result = "NOT_VISIBLE"
        elif not _privileges(cursor):
            result = "HOLD_AUTHORITY"
        else:
            # 名前の大小違いと並行作成を再確認し、厳密な環境で固定 DDL だけを実行する。
            collision, = _one(cursor, """
                SELECT COUNT(*) FROM information_schema.tables
                WHERE table_schema = DATABASE() AND LOWER(table_name) = 'screen_translation_usage'
            """)
            policy = _one(cursor, """
                SELECT @@session.foreign_key_checks, @@session.default_storage_engine,
                       @@global.read_only, @@session.sql_mode
            """)
            if collision or policy[:3] != (1, "InnoDB", 0) or "NO_ENGINE_SUBSTITUTION" not in policy[3]:
                raise ValueError("policy")
            if not _bound(cursor, expected_schema, session):
                raise ValueError("session")

            state = "DDL_UNCONFIRMED"
            cursor.execute(ddl)
            state = "POSTCHECK"
            warnings, = _one(cursor, "SHOW COUNT(*) WARNINGS")
            after, = _one(cursor, shape)
            if warnings or after != "VISIBLE_SHAPE_MATCH":
                raise ValueError("postcheck")
            result = "CREATED_MATCH"
        if not _bound(cursor, expected_schema, session):
            raise ValueError("session")
    except Exception:
        result = "HOLD_" + state
    finally:
        # 自動コミットされた DDL を戻すための DROP、再作成、権限変更は行わない。
        if locked:
            try:
                if _one(cursor, "SELECT RELEASE_LOCK('" + LOCK + "')") != (1,):
                    result = "HOLD_RELEASE_" + state
            except Exception:
                result = "HOLD_RELEASE_" + state
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                result = "HOLD_CLOSE_" + state
    return result

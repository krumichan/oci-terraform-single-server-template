"""画面翻訳の一表だけを扱う。接続先と公開 CA は保護された呼出元が固定する。"""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import stat

import mysql.connector

from screen_usage_install import inspect_or_install


def _check_ca(path: Path, expected_digest: str) -> None:
    """読み取り専用で供給された一つの公開 CA ファイルの差し替えを検出する。"""
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("path")
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_mode & 0o222:
        raise ValueError("mode")
    if not 0 < before.st_size <= 1024 * 1024:
        raise ValueError("size")

    # 秘密鍵を含む入力と証明書以外のデータは受け付けない。
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_digest:
        raise ValueError("pin")
    pattern = rb"-----BEGIN CERTIFICATE-----\s+[a-zA-Z0-9+/=\s]+-----END CERTIFICATE-----\s*"
    if not re.fullmatch(pattern, data):
        raise ValueError("certificate")
    after = path.lstat()
    if (before.st_dev, before.st_ino, before.st_ctime_ns) != (
        after.st_dev, after.st_ino, after.st_ctime_ns
    ):
        raise ValueError("identity")


def inspect_screen_table(
    *,
    host: str,
    port: int,
    username: str,
    password: str,
    ca_file: Path,
    ca_sha256: str,
    create_if_missing: bool = False,
) -> str:
    """事前確認済みの Core 接続を一度だけ開く。入力や例外の詳細を返さない。

    呼出元は同じホスト内で接続先・役割・信頼された CA と入力一式を固定し、
    使用済みの実行を再開しない。証明書とコードの親ディレクトリも書き換え不可とする。
    """
    connection = None
    result = "HOLD_INPUT"
    try:
        if mysql.connector.__version__ != "8.4.0" or type(create_if_missing) is not bool:
            return result
        if not re.fullmatch(r"[a-zA-Z0-9._-]{1,253}", host) or type(port) is not int:
            return result
        if not 1 <= port <= 65535 or not username or "@" in username or not password:
            return result
        _check_ca(ca_file, ca_sha256)

        # 接続を再試行せず、既存と同じサーバー名で TLS の相手を検証する。
        result = "HOLD_CONNECT"
        connection = mysql.connector.connect(
            host=host,
            port=port,
            database="translacat",
            user=username,
            password=password,
            use_pure=True,
            autocommit=True,
            connection_timeout=5,
            allow_local_infile=False,
            tls_versions=["TLSv1.2", "TLSv1.3"],
            ssl_ca=str(ca_file),
            ssl_verify_cert=True,
            ssl_verify_identity=True,
        )

        # 認証された実効ユーザーの一致だけを照合し、事前検証済みの一表用処理に渡す。
        result = "HOLD_BINDING"
        _check_ca(ca_file, ca_sha256)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT BINARY SUBSTRING_INDEX(CURRENT_USER(), '@', 1) = BINARY %s",
                (username,),
            )
            matches = cursor.fetchone() == (1,) and cursor.fetchone() is None
        if matches:
            result = "HOLD_OUTCOME"
            result = inspect_or_install(
                connection, "translacat", create_if_missing=create_if_missing
            )
    except Exception:
        pass
    finally:
        # DDL の成否と切断の成否を分離し、接続失敗でも別の資格を使用しない。
        if connection is not None:
            try:
                connection.close()
            except Exception:
                result = "HOLD_DISCONNECT_" + result
    return result

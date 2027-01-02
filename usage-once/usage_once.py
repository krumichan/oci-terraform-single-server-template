"""運用担当が固定した接続先で、画面翻訳の使用量一表を一度だけ確認する。"""

import hashlib
import json
import os
import io
from pathlib import Path
import re
import ssl
import stat
import sys
import subprocess

APP = Path("/opt/screen")
INPUT = Path("/run/screen")
PRIVATE = Path("/run/private")


def _unique(pairs: list[tuple[str, object]]) -> dict:
    """重複した項目の上書きを許さない。"""
    if len(dict(pairs)) != len(pairs):
        raise ValueError()
    return dict(pairs)


def _fixed(path: Path, limit: int) -> bytes:
    """保護された専用パス上のファイルだけを上限内で読む。"""
    info = path.lstat()
    if (path.resolve(strict=True) != path or not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1 or info.st_mode & 0o222 or not 0 < info.st_size <= limit):
        raise ValueError()
    return path.read_bytes()


def _receive() -> tuple[dict, dict]:
    """対象と権限は読み取り専用ファイル、秘密は標準入力の非公開パイプに限定する。"""
    if len(sys.argv) != 1 or os.geteuid() == 0 or not stat.S_ISFIFO(os.fstat(0).st_mode):
        raise ValueError()
    if PRIVATE.resolve(strict=True) != PRIVATE or PRIVATE.stat().st_mode & 0o077:
        raise ValueError()
    config = json.loads(_fixed(INPUT / "target.json", 4096), object_pairs_hook=_unique)
    if set(config) != {"host", "port", "username", "action", "trust", "der_sha256"}:
        raise ValueError()
    if config["action"] not in ("inspect", "create-if-missing") or config["trust"] not in ("pem", "store"):
        raise ValueError()
    if (not re.fullmatch("[0-9a-fA-F]{64}", config["der_sha256"])
            or not re.fullmatch(r"[a-zA-Z0-9._-]{1,253}", config["host"])
            or type(config["port"]) is not int or not 1 <= config["port"] <= 65535
            or not re.fullmatch(r"[^@\x00-\x1f]{1,128}", config["username"])):
        raise ValueError()

    # 受け付ける秘密の種類と長さを制限し、空のパスワードを拒否する。
    stream = io.BytesIO(sys.stdin.buffer.read(8201))
    values = {}
    for name in ("db_password", "store_password"):
        head = stream.read(4)
        length = int.from_bytes(head, "big")
        if len(head) != 4 or length > 4096:
            raise ValueError()
        field = stream.read(length)
        if len(field) != length or b"\0" in field:
            raise ValueError()
        values[name] = field.decode("utf-8")
    if stream.read(1) or not values["db_password"]:
        raise ValueError()
    if (config["trust"] == "store") != bool(values["store_password"]):
        raise ValueError()
    return config, values


def run() -> str:
    """明示承認した対象だけを処理する。結果にかかわらず再試行しない。"""
    stage = "HOLD_INPUT"
    try:
        config, values = _receive()
        sys.path.insert(0, str(APP))
        from screen_once import PINNED

        for name, digest in PINNED.items():
            if hashlib.sha256(_fixed(APP / name, 1048576)).hexdigest() != digest:
                return stage

        # 署名の承認指紋、ファイルの指紋、実際の TLS 名を独立に検証する。
        stage = "HOLD_TRUST"
        trust = INPUT / "trust"
        material = _fixed(trust, 16 * 1024 * 1024)
        file_pin = hashlib.sha256(material).hexdigest()
        der_pin = config["der_sha256"].lower()
        args = dict(host=config["host"], port=config["port"], username=config["username"],
                    password=values["db_password"], create_if_missing=config["action"] == "create-if-missing")
        if config["trust"] == "pem":
            from screen_usage_transport_review import inspect_screen_table

            from screen_usage_transport_review import _check_ca

            _check_ca(trust, file_pin)
            encoded = ssl.PEM_cert_to_DER_cert(material.decode("ascii"))
            verified = subprocess.run(
                ["/opt/trust/runtime/bin/java", "-XX:-UsePerfData", "-Xmx96m",
                 "-cp", "/opt/trust/classes", "PemCa"],
                input=encoded, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env={}, timeout=15, check=False,
            )
            if verified.returncode:
                return stage
            if hashlib.sha256(encoded).hexdigest() != der_pin:
                return stage
            stage = "HOLD_OUTCOME"
            return inspect_screen_table(ca_file=trust, ca_sha256=file_pin, **args)

        # ストアのパスワードは子プロセス専用のパイプで渡す。環境や引数には含めない。
        from trust_once import inspect_with_store

        secret = values["store_password"].encode("utf-8")
        if len(secret) > 4096:
            return stage
        incoming, outgoing = os.pipe()
        with os.fdopen(incoming, "rb") as source:
            with os.fdopen(outgoing, "wb") as output:
                output.write(secret)
            stage = "HOLD_OUTCOME"
            return inspect_with_store(store=trust, password_fd=source.fileno(),
                                      public_der_sha256=der_pin, private_tmp=PRIVATE, **args)
    except Exception:
        return stage


if __name__ == "__main__":
    os.umask(0o077)
    result = run()
    if not re.fullmatch(r"[A-Z_]{1,96}", result):
        result = "HOLD_OUTCOME"
    print(result, flush=True)
    sys.exit(0 if result in ("EXISTING_MATCH", "CREATED_MATCH") else 10 if result == "NOT_VISIBLE" else 20)

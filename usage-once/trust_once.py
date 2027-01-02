"""承認済みの実行元が固定した信頼ストアで画面翻訳の使用量一表だけを照合する。"""

import hashlib
from pathlib import Path
import ssl
import subprocess
from tempfile import TemporaryDirectory

from screen_once import PINNED, ROOT

JAVA = "/opt/trust/runtime/bin/java"


def inspect_with_store(
    *,
    store: Path,
    password_fd: int,
    public_der_sha256: str,
    private_tmp: Path,
    host: str,
    port: int,
    username: str,
    password: str,
    create_if_missing: bool = False,
) -> str:
    """入力は保護された呼び出し元で固定する。秘密は引数列・環境・出力に含めない。

    password_fd はストア専用の読み取りパイプで、UTF-8 の値を改行なしで一度供給する。
    CA の識別には事前承認した DER の指紋を使う。全ての保留結果は再送を禁止する。
    """
    outcome = "HOLD_TRUST"
    try:
        if (not store.is_absolute() or not private_tmp.is_absolute()
                or private_tmp.resolve(strict=True) != private_tmp
                or type(create_if_missing) is not bool):
            return "HOLD_INPUT"

        # 検証した実装と SQL 以外はデータベースに接続する前に拒否する。
        for name, digest in PINNED.items():
            file = ROOT / name
            if file.resolve(strict=True) != file or hashlib.sha256(file.read_bytes()).hexdigest() != digest:
                return "HOLD_INPUT"
        from screen_usage_transport_review import inspect_screen_table

        # 個人鍵、別名一覧、ストアの内容を取り出さず、一件の公開証明書だけをパイプで受け取る。
        result = subprocess.run(
            [JAVA, "-XX:-UsePerfData", "-Xmx96m", "-cp", "/opt/trust/classes",
             "PinnedCa", str(store), public_der_sha256],
            stdin=password_fd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={}, check=False, timeout=15,
        )
        if (result.returncode or not 0 < len(result.stdout) <= 1024 * 1024
                or hashlib.sha256(result.stdout).hexdigest() != public_der_sha256.lower()):
            return "HOLD_TRUST"

        # 一時的な非公開 RAM 領域に標準 PEM を作り、既存の名前検証と一回接続に渡す。
        encoded = ssl.DER_cert_to_PEM_cert(result.stdout).encode("ascii")
        with TemporaryDirectory(dir=private_tmp) as location:
            ca = Path(location) / "approved.pem"
            with ca.open("xb") as output:
                output.write(encoded)
            ca.chmod(0o400)
            outcome = "HOLD_OUTCOME"
            outcome = inspect_screen_table(
                host=host, port=port, username=username, password=password,
                ca_file=ca, ca_sha256=hashlib.sha256(encoded).hexdigest(),
                create_if_missing=create_if_missing,
            )
        return outcome
    except Exception:
        if outcome in ("HOLD_TRUST", "HOLD_OUTCOME"):
            return outcome
        return "HOLD_CLEANUP_" + outcome

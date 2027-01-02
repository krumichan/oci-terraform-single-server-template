"""一回実行の対象となる二つの実装と二つの SQL の固定指紋。"""

from pathlib import Path

ROOT = Path(__file__).resolve(strict=True).parent
PINNED = {
    "screen_usage_install.py":
        "ebfdea91b6d458f9d8a8206f0d3241ab8ea3b386888c78e4c39047e2dbada0d3",
    "screen_usage_transport_review.py":
        "41cca4c2ad2dc9b4a5d9f05bfd748f2f2e01526964f8f5afcf9587f1c5a2c262",
    "operator-shape-review.sql":
        "d5b34a2b3d9ba1fd8f7cfd15175ee98a19ff3fd3410689b86192036a532c7bcf",
    "changes/scripts/sql/20270102_screen_translation_usage.sql":
        "00cc0759bb7540f5c177bba5e98470d90b22f5a6af04019817744483ef4ce0c6",
}

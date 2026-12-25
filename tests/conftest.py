"""Session-level guard: transcribe.py 的 interpreter 自動切換（os.execv）絕不可在
pytest 內觸發 — 多 Python + MLX 環境下會把整個 pytest process 換成真實轉錄
（餵測試假檔 → MLX SIGABRT → exit 134）。

_honor_explicit_python 與 _maybe_reexec 兩條 execv 路徑都以 AUDIO_TLDR_REEXECED
為 loop guard，這裡設一次全部擋掉；要測 re-exec 行為的測試自行 monkeypatch.delenv。
"""
import os
import sys
from pathlib import Path

import pytest

# The docs tests import scripts/release.py, which owns the definitions they
# check against. conftest runs before any test module, so one insertion here
# serves all of them.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["AUDIO_TLDR_REEXECED"] = "1"
os.environ.pop("AUDIO_TLDR_PYTHON", None)


@pytest.fixture(autouse=True)
def _no_caption_fetch(request, monkeypatch):
    """Many tests use a YouTube address and stub only the audio download. Without this
    they would reach the network for captions wherever yt-dlp is installed.
    test_captions.py asks for `real_captions` and fakes yt-dlp itself."""
    module = getattr(request.module, "transcribe", None)
    if "real_captions" not in request.fixturenames and hasattr(module, "fetch_captions"):
        monkeypatch.setattr(module, "fetch_captions", lambda *a, **k: (None, None))


@pytest.fixture
def real_captions():
    """Marker: this test runs the real fetch_captions."""

"""The merged steps an agent calls: `correct.py prepare`, `apply --usage`, `finish`.

`prepare` starts other processes and they may switch interpreters, so these tests run
the real scripts as real processes. The bench keeps them away from the host's own
whisper backend: a bare virtualenv has no packages, and the copied transcribe.py takes
its candidate interpreters from TEST_CANDIDATES instead of the fixed list."""
import json
import os
import shutil
import signal
import subprocess
import sys
import textwrap
import time
import venv
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parent.parent / "skills" / "audio-tldr" / "scripts"
TEXT = "歡迎收聽古埃,我是盛夢公。\n今天談正吉坐墊。"
EDITS = [{"wrong": "古埃", "right": "股癌", "before": "收聽", "after": ",我是", "scope": "once"},
         # inside the last 12 characters, so the two tails differ
         {"wrong": "正吉", "right": "正脊", "before": "今天談", "after": "坐墊", "scope": "once"}]
posix_only = pytest.mark.skipif(os.name == "nt", reason="needs shell wrappers as interpreters")

FAKE_BACKEND = '''
import os, time
from types import SimpleNamespace as NS
class WhisperModel:
    def __init__(self, *a, **k): pass
    def transcribe(self, path, **k):
        pid_file = os.environ.get("TEST_PID_FILE")
        if pid_file:
            open(pid_file, "w").write(str(os.getpid()))
        time.sleep(float(os.environ.get("TEST_BACKEND_SLEEP", "0")))
        print("backend noise on stdout")
        if os.environ.get("TEST_DONE_FILE"):
            open(os.environ["TEST_DONE_FILE"], "w").close()
        text = os.environ["TEST_TRANSCRIPT"]
        segs = [NS(start=float(i), end=float(i + 1), text=t) for i, t in enumerate(text.split("\\n"))]
        return iter(segs), NS(language=k.get("language") or "zh")
'''


def tail(text):
    return "".join(text.split())[-12:]


@pytest.fixture(scope="session")
def bare_python(tmp_path_factory):
    """An interpreter with no third-party package at all."""
    root = tmp_path_factory.mktemp("bare")
    venv.create(root, with_pip=False)
    return str(root / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))


class Bench:
    def __init__(self, tmp_path, python):
        self.tmp, self.python = tmp_path, python
        self.scripts = tmp_path / "skill" / "scripts"
        shutil.copytree(SCRIPTS, self.scripts, ignore=shutil.ignore_patterns("__pycache__"))
        self.patch("def _candidate_interpreters():",
                   "def _candidate_interpreters():\n"
                   "    return [p for p in os.environ.get('TEST_CANDIDATES', '').split(os.pathsep) if p]\n\n\n"
                   "def _unused_candidates():")
        self.mods = tmp_path / "mods"
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("AUDIO_TLDR", "PYTHON", "TEST_"))}
        self.env.update(XDG_CACHE_HOME=str(tmp_path / "cache"), XDG_CONFIG_HOME=str(tmp_path / "config"),
                        TEST_TRANSCRIPT=TEXT)
        self.source = tmp_path / '訪談 一 (final).mp3'
        self.source.write_bytes(b"not really audio")

    def patch(self, old, new, script="transcribe.py"):
        path = self.scripts / script
        code = path.read_text(encoding="utf-8")
        assert code.count(old) == 1, old
        path.write_text(code.replace(old, new), encoding="utf-8")

    def modules(self, kind):
        """A folder that makes `kind` importable: a fake backend, or the real checker for
        Chinese (pypinyin, pure Python; the transcripts here need no other)."""
        d = self.mods / kind
        d.mkdir(parents=True, exist_ok=True)
        if kind == "backend":
            (d / "faster_whisper.py").write_text(FAKE_BACKEND, encoding="utf-8")
        else:
            src = Path(pytest.importorskip("pypinyin").__file__).parent
            if not (d / "pypinyin").exists():
                shutil.copytree(src, d / "pypinyin", ignore=shutil.ignore_patterns("__pycache__"))
        return str(d)

    def give(self, *kinds):
        """Make modules importable in every interpreter of this bench."""
        self.env["PYTHONPATH"] = os.pathsep.join(self.modules(k) for k in kinds)
        return self

    def interpreter(self, name, *kinds):
        """Another "installed Python" that has `kinds`."""
        path = self.tmp / name
        paths = os.pathsep.join(self.modules(k) for k in kinds)
        path.write_text(f'#!/bin/sh\nPYTHONPATH="{paths}" exec "{self.python}" "$@"\n', encoding="utf-8")
        path.chmod(0o755)
        return str(path)

    def argv(self, script, *args):
        return [self.python, str(self.scripts / script), *map(str, args)]

    def run(self, script, *args):
        return subprocess.run(self.argv(script, *args), env=self.env, capture_output=True,
                              encoding="utf-8", timeout=120)

    def ok(self, *args):
        r = self.run("correct.py", *args)
        assert r.returncode == 0, r.stderr
        assert len(r.stdout.splitlines()) == 1, r.stdout
        return json.loads(r.stdout)

    def prepare(self, *args):
        return self.ok("prepare", self.source, *args)

    def apply(self, entry, *args, edits=None):
        f = self.tmp / "edits.json"
        f.write_text(json.dumps(EDITS) if edits is None else edits, encoding="utf-8")
        return self.run("correct.py", "apply", entry, "--edits", f, "--model", "sonnet", *args)

    def usage(self, entry):
        f = Path(entry) / "usage.jsonl"
        return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []

    def glossary(self, text="股癌 | 古埃\n"):
        d = self.tmp / "config" / "audio-tldr"
        d.mkdir(parents=True, exist_ok=True)
        (d / "glossary.txt").write_text(text, encoding="utf-8")

    def config(self):
        return self.tmp / "cache" / "audio-tldr" / "config.json"


@pytest.fixture
def bench(tmp_path, bare_python):
    return Bench(tmp_path, bare_python)


# ── prepare ──────────────────────────────────────────────────────────

def test_prepare_pending(bench):
    bench.give("backend", "checkers").glossary()
    out = bench.prepare()
    assert out["cache_hit"] is False and out["retention_notice"]
    assert out["correction"]["status"] == "pending"
    assert out["reference_path"] == out["correction"]["reference_path"]
    assert "股癌" in Path(out["reference_path"]).read_text(encoding="utf-8")
    assert out["digest_tail"] is None
    assert Path(out["entry_dir"]) == Path(out["transcript_path"]).parent


def test_prepare_skip_builds_reference_and_tail(bench):
    bench.give("backend").glossary()
    out = bench.prepare()
    assert out["correction"] == {"status": "skip", "reason": "checker_unavailable"}
    assert "股癌" in Path(out["reference_path"]).read_text(encoding="utf-8")
    assert out["digest_tail"] == tail(TEXT)


def test_prepare_skip_with_nothing_to_reference(bench):
    out = bench.give("backend").prepare()
    assert out["reference_path"] is None and out["digest_tail"] == tail(TEXT)


def test_prepare_cached_rebuilds_the_reference(bench):
    bench.give("backend", "checkers").glossary()
    first = bench.prepare()
    applied = bench.apply(first["entry_dir"])
    corrected = json.loads(applied.stdout)["corrected_path"]
    # source details are what put reference.md inside the entry
    (Path(first["entry_dir"]) / "context.json").write_text(
        json.dumps({"title": "股癌 EP1"}), encoding="utf-8")
    entry_reference = Path(first["entry_dir"]) / "reference.md"
    bench.apply(first["entry_dir"])  # the new context is part of the cache key
    entry_reference.write_text("STALE", encoding="utf-8")
    out = bench.prepare()
    assert out["cache_hit"] is True
    assert out["correction"] == {"status": "cached", "corrected_path": corrected}
    assert Path(out["reference_path"]) == entry_reference.resolve()
    assert "股癌 EP1" in entry_reference.read_text(encoding="utf-8")
    assert out["digest_tail"] == tail(Path(corrected).read_text(encoding="utf-8")) != tail(TEXT)


def test_prepare_format_srt(bench):
    out = bench.give("backend").prepare("--format", "srt")
    assert "-->" in Path(out["srt_path"]).read_text(encoding="utf-8")


def test_prepare_with_captions(bench):
    """The child process takes the caption path; no backend and no correction are involved."""
    bench.patch("def fetch_captions(url: str, language, workdir: Path):",
                "def fetch_captions(url, language, workdir):\n"
                "    segs = [{'start': 0.0, 'end': 50.0, 'text': t} for t in os.environ['TEST_TRANSCRIPT'].split('\\n')]\n"
                "    return {'language': 'zh-TW', 'segments': segs}, {'title': '股癌 EP1', 'duration': 60}\n\n\n"
                "def _unused_fetch_captions(url: str, language, workdir: Path):")
    bench.give("checkers").glossary()
    bench.env["PATH"] = ""
    url = "https://www.youtube.com/watch?v=abcdefghijk"
    for cached in (False, True):
        out = bench.ok("prepare", url)
        assert out["cache_hit"] is cached and out["backend"] == "youtube-captions"
        assert out["correction"] == {"status": "skip", "reason": "captions"}
        assert "captions" in out["reply_note"] and out["digest_tail"] == tail(TEXT)
        assert "股癌" in Path(out["reference_path"]).read_text(encoding="utf-8")
    r = bench.run("correct.py", "prepare", url, "--force", "--no-captions")
    assert r.returncode == 3  # the flag reached the child: no captions, and this bench has no backend


@pytest.mark.parametrize("end,duration,said", [(635, 967, "10:35 of 16:07"), (950, 967, None), (30, 60, None)])
def test_captions_note_says_where_they_end(bench, end, duration, said):
    d = bench.tmp / "e"
    d.mkdir()
    (d / "segments.json").write_text(json.dumps([{"start": 0, "end": end, "text": "x"}]), encoding="utf-8")
    code = f"import correct, pathlib; print(correct._captions_note(pathlib.Path({str(d)!r}), {duration}))"
    r = subprocess.run([bench.python, "-c", code], cwd=bench.scripts, env=bench.env, capture_output=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert (said in r.stdout) if said else ("They end at" not in r.stdout)


def test_prepare_says_nothing_about_captions_otherwise(bench):
    assert "reply_note" not in bench.give("backend").prepare()


def test_prepare_passes_its_flags_on(bench):
    out = bench.give("backend").prepare("--language", "yue", "--model", "small")
    assert (out["language"], out["model"], out["cache_hit"]) == ("yue", "small", False)
    assert bench.prepare()["cache_hit"] is True
    r = bench.run("correct.py", "prepare", bench.source, "--keep-audio")
    assert "--keep-audio ignored on cache hit" in r.stderr
    assert bench.prepare("--force")["cache_hit"] is False


@pytest.mark.parametrize("case,code", [("missing", 2), ("no_backend", 3), ("no_segments", 2)])
def test_prepare_passes_through_transcribe_failures(bench, case, code):
    args = [bench.source]
    if case == "missing":
        args = [bench.tmp / "nope.mp3"]
    elif case == "no_segments":
        bench.give("backend").prepare()
        args += ["--format", "srt"]
    bench.env["PATH"] = ""  # no `whisper` command from the host
    direct = bench.run("transcribe.py", *args)
    r = bench.run("correct.py", "prepare", *args)
    assert (direct.returncode, r.returncode) == (code, code)
    assert r.stdout == "" and r.stderr == direct.stderr


@pytest.mark.parametrize("flag", ["--doctor", "--clear-all", "--cache-info"])
def test_prepare_rejects_other_flags(bench, flag):
    r = bench.run("correct.py", "prepare", bench.source, flag)
    assert r.returncode == 2 and r.stdout == ""


def _split_pythons(bench):
    bench.env["TEST_CANDIDATES"] = os.pathsep.join(
        [bench.interpreter("py-backend", "backend"), bench.interpreter("py-checkers", "checkers")])


@posix_only
@pytest.mark.parametrize("windows_branch", [False, True])
def test_prepare_finds_backend_and_checker_in_different_pythons(bench, windows_branch):
    if windows_branch:
        bench.patch('_IS_WINDOWS = os.name == "nt"', "_IS_WINDOWS = True")
    _split_pythons(bench)
    out = bench.prepare()
    assert out["cache_hit"] is False and out["correction"]["status"] == "pending"


@posix_only
def test_prepare_children_honor_the_pinned_python(bench):
    both = bench.interpreter("py-both", "backend", "checkers")
    bench.env["AUDIO_TLDR_PYTHON"] = both
    assert bench.prepare()["correction"]["status"] == "pending"


@pytest.mark.parametrize("body", ["sys.exit(1)", "print('not json'); sys.exit(0)", "print('[]'); sys.exit(0)"])
def test_prepare_survives_a_broken_check(bench, body):
    bench.give("backend").patch("def cmd_check(args):", f"def cmd_check(args):\n    {body}\n", "correct.py")
    out = bench.prepare()
    assert out["correction"] == {"status": "skip", "reason": "check_failed"}
    assert out["digest_tail"] == tail(TEXT)


@pytest.mark.parametrize("printed", ["", "not json", "[]"])
def test_prepare_reports_a_transcribe_run_without_a_result(bench, printed):
    """Exit 0 with nothing on stdout has happened (Windows execv, see _reexec_into)."""
    bench.patch("def main(argv=None):", f"def main(argv=None):\n    print({printed!r}); return 0\n\n\ndef _main(argv=None):")
    r = bench.run("correct.py", "prepare", bench.source)
    assert r.returncode == 2 and r.stdout == "" and "no usable result" in r.stderr


def test_prepare_progress_is_live(bench):
    bench.give("backend").patch("PROGRESS_INTERVAL = 30", "PROGRESS_INTERVAL = 0.2")
    done = bench.tmp / "done"
    bench.env.update(TEST_BACKEND_SLEEP="3", TEST_DONE_FILE=str(done))
    p = subprocess.Popen(bench.argv("correct.py", "prepare", bench.source), env=bench.env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
    try:
        line = next(l for l in p.stderr if l.startswith("transcribing:"))
        assert "elapsed" in line and not done.exists()  # still transcribing
    finally:
        p.kill()
        p.communicate()


@posix_only
def test_prepare_sigterm_stops_the_transcription(bench):
    """A tool timeout ends `prepare`; the transcription must not go on unseen."""
    pid_file = bench.tmp / "pid"
    bench.give("backend").env.update(TEST_BACKEND_SLEEP="60", TEST_PID_FILE=str(pid_file))
    p = subprocess.Popen(bench.argv("correct.py", "prepare", bench.source), env=bench.env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 30
    while not (pid_file.exists() and pid_file.read_text()) and time.monotonic() < deadline:
        time.sleep(0.05)
    child = int(pid_file.read_text())
    p.send_signal(signal.SIGTERM)
    assert p.wait(timeout=10) == 143
    with pytest.raises(ProcessLookupError):
        for _ in range(100):
            os.kill(child, 0)
            time.sleep(0.05)
        os.kill(child, signal.SIGKILL)


# ── apply --usage / digest_tail ──────────────────────────────────────

USAGE = json.dumps({"path": "subagent", "model": "sonnet", "total": 123, "note": "dropped"})


@pytest.fixture
def entry(bench):
    """A cached transcript, with the checkers available."""
    bench.give("checkers")
    d = bench.tmp / "entry"
    d.mkdir()
    (d / "transcript.txt").write_text(TEXT, encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"language": "zh"}), encoding="utf-8")
    return d


def _outcome(bench, entry, case):
    edits = None
    if case == "no_transcript":
        (entry / "transcript.txt").unlink()
    elif case == "unsupported_language":
        (entry / "meta.json").write_text(json.dumps({"language": "ja"}), encoding="utf-8")
    elif case == "no_edit_list":
        edits = "sorry, nothing"
    elif case == "newer_version_kept":
        (entry / "corrections.json").write_text(
            json.dumps({"key": {"correction_version": 99}}), encoding="utf-8")
    elif case == "edits_unreadable":
        return bench.run("correct.py", "apply", entry, "--edits", bench.tmp / "gone", "--model", "m",
                         "--usage", USAGE)
    return bench.apply(entry, "--usage", USAGE, edits=edits)


@pytest.mark.parametrize("case", ["no_transcript", "unsupported_language", "edits_unreadable",
                                  "no_edit_list", "newer_version_kept", None])
def test_apply_records_usage_and_tail_on_every_outcome(bench, entry, case):
    r = _outcome(bench, entry, case)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out.get("reason") == case
    row, = bench.usage(entry)
    assert (row["phase"], row["path"], row["total"]) == ("correct", "subagent", 123)
    assert "note" not in row
    if case is None:
        text = Path(out["corrected_path"]).read_text(encoding="utf-8")
        assert "股癌" in text and out["digest_tail"] == tail(text) != tail(TEXT)
    else:
        assert out["digest_tail"] == (None if case == "no_transcript" else tail(TEXT))


@pytest.mark.parametrize("bad", ["{bad", "[]", ""])
def test_apply_bad_usage_keeps_the_result(bench, entry, bad):
    r = bench.apply(entry, "--usage", bad)
    assert r.returncode == 0 and json.loads(r.stdout)["accepted"] == len(EDITS)
    assert "usage not recorded" in r.stderr and bench.usage(entry) == []


def test_usage_accepts_backslash_escaped_quotes(bench, entry):
    """Windows PowerShell 5.1 drops bare double quotes from an argument, so there they are
    written \\"; PowerShell 7.3+ passes that spelling through with the backslashes."""
    r = bench.apply(entry, "--usage", USAGE.replace('"', '\\"'))
    assert r.returncode == 0 and "usage not recorded" not in r.stderr
    assert bench.usage(entry)[0]["total"] == 123


def test_apply_without_usage_only_adds_digest_tail(bench, entry):
    out = json.loads(bench.apply(entry).stdout)
    assert set(out) == {"corrected_path", "accepted", "rejected", "shown", "corrections_path", "digest_tail"}
    assert bench.usage(entry) == []


def test_ollama_outputs_carry_digest_tail(bench, entry):
    bench.apply(entry)
    out = bench.ok("ollama", entry, "--model", "m")  # cached: no server needed
    assert out["cached"] is True
    assert out["digest_tail"] == tail((entry / "transcript.corrected.txt").read_text(encoding="utf-8"))
    (entry / "meta.json").write_text(json.dumps({"language": "ja"}), encoding="utf-8")
    assert bench.ok("ollama", entry, "--model", "m")["digest_tail"] == tail(TEXT)


# ── finish ───────────────────────────────────────────────────────────

def test_finish_does_both(bench, entry):
    out = bench.ok("finish", entry, "--usage", USAGE, "--ack-retention-notice")
    assert out == {"usage_recorded": True, "retention_acknowledged": True}
    assert bench.usage(entry)[0]["phase"] == "digest"
    assert json.loads(bench.config().read_text(encoding="utf-8"))["retention_notice_shown"] is True
    # acknowledging twice is fine
    assert bench.ok("finish", entry, "--ack-retention-notice") == {
        "usage_recorded": None, "retention_acknowledged": True}


def test_finish_never_acknowledges_unasked(bench, entry):
    assert bench.ok("finish", entry, "--usage", USAGE)["retention_acknowledged"] is None
    assert not bench.config().exists()


def test_finish_bad_usage_still_acknowledges(bench, entry):
    r = bench.run("correct.py", "finish", entry, "--usage", "{bad", "--ack-retention-notice")
    assert r.returncode == 0 and "usage not recorded" in r.stderr
    assert json.loads(r.stdout) == {"usage_recorded": False, "retention_acknowledged": True}


def test_finish_unreadable_config_still_records_usage(bench, entry):
    bench.config().parent.mkdir(parents=True)
    bench.config().write_text("{broken", encoding="utf-8")
    r = bench.run("correct.py", "finish", entry, "--usage", USAGE, "--ack-retention-notice")
    assert r.returncode == 2 and "unreadable" in r.stderr
    assert json.loads(r.stdout) == {"usage_recorded": True, "retention_acknowledged": False}
    assert len(bench.usage(entry)) == 1 and bench.config().read_text(encoding="utf-8") == "{broken"


@posix_only
@pytest.mark.parametrize("cmd", ["prepare", "finish"])
def test_steps_never_switch_interpreter_themselves(bench, entry, cmd):
    """`prepare` switching first would set the shared loop guard and stop its children
    from finding a backend or a checker of their own."""
    bench.env["PYTHONPATH"] = ""
    bench.env["AUDIO_TLDR_PYTHON"] = bench.interpreter("py-other", "backend")
    bench.patch("def main(argv=None):", textwrap.dedent("""\
        def main(argv=None):
            print("ran-in", os.environ.get("AUDIO_TLDR_REEXECED"), file=sys.stderr)"""), "correct.py")
    args = [bench.source] if cmd == "prepare" else [entry]
    r = bench.run("correct.py", cmd, *args)
    assert r.returncode == 0 and r.stderr.splitlines()[0] == "ran-in None"

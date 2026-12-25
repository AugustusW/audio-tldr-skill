"""YouTube captions written by a person are used instead of speech recognition (offline)."""
import importlib.util
import json
import subprocess
import types
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "skills" / "audio-tldr" / "scripts" / "transcribe.py"
spec = importlib.util.spec_from_file_location("transcribe", SCRIPT)
transcribe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(transcribe)

URL = "https://www.youtube.com/watch?v=abcdefghijk"


def info(tracks=("zh-TW",), language=None, orig=None, duration=100, **more):
    return {"id": "abcdefghijk", "title": "片名", "channel": "頻道", "duration": duration, "language": language,
            "subtitles": {t: [{"ext": "json3"}] for t in tracks},
            "automatic_captions": {f"{orig}-orig": []} if orig else {}, **more}


# ── choosing a track ─────────────────────────────────────────────────

@pytest.mark.parametrize("tracks,language,orig,asked,expected", [
    (["zh-TW"], "zh-Hant", None, None, "zh-TW"),
    (["zh-TW"], None, None, None, "zh-TW"),                      # one track, language unknown
    (["zh-TW", "en"], None, None, None, None),                   # cannot tell which is the original
    (["zh-TW"], "en", None, None, None),                         # a translation
    (["zh-TW"], "zh-Hant", "en", None, "zh-TW"),                 # contradiction = unknown, one track
    (["zh-TW", "en"], "en", "zh", None, None),                   # contradiction = unknown, two tracks
    (["zh-TW", "en"], "en", "en", None, "en"),
    (["zh-TW", "en"], "en", "ja", "zh", "zh-TW"),                # what the user asked for wins
    (["zh-Hans", "zh-Hant"], "zh", None, None, "zh-Hant"),
    (["zh-Hans", "zh-Hant"], "zh-Hans", None, None, "zh-Hans"),  # exact match first
    (["zh-CN"], "zh-TW", None, None, "zh-CN"),
    (["en-GB", "en"], "en-US", None, None, "en"),
    (["en-GB"], "en", None, None, "en-GB"),
    (["en-AbC123xyz", "en"], "en", None, None, "en"),            # a named track (commentary) loses
    (["en-AbC123xyz"], "en", None, None, "en-AbC123xyz"),
    (["en-AbC123xyz", "en-Q9w8e7r6t"], "en", None, None, None),
    (["live_chat"], None, None, None, None),
    (["live_chat", "ja"], None, None, None, "ja"),
    ([], "en", None, None, None),
])
def test_pick_caption_track(tracks, language, orig, asked, expected):
    assert transcribe.pick_caption_track(info(tracks, language, orig), asked) == expected


@pytest.mark.parametrize("bad", [{}, {"subtitles": None}, {"subtitles": []}, None])
def test_pick_caption_track_survives_odd_info(bad):
    assert transcribe.pick_caption_track(bad, None) is None


# ── parsing and the sanity check ─────────────────────────────────────

def event(start, seconds, *texts):
    return {"tStartMs": int(start * 1000), "dDurationMs": int(seconds * 1000), "segs": [{"utf8": t} for t in texts]}


def test_parse_json3():
    data = {"events": [event(0, 2, "哈囉", "大家好"), {"tStartMs": 5, "wWinId": 1}, event(2, 1, "\n"),
                       event(3, 1.5, "第一行\n第二行"), {"segs": [{"utf8": "沒有時間"}]}]}
    assert transcribe.parse_json3(data) == [
        {"start": 0.0, "end": 2.0, "text": "哈囉大家好"},
        {"start": 3.0, "end": 4.5, "text": "第一行 第二行"}]


@pytest.mark.parametrize("bad", [None, [], {}, {"events": None}, {"events": ["x"]}])
def test_parse_json3_odd_input_is_empty(bad):
    assert transcribe.parse_json3(bad) == []


def cues(*spans, text="這是一句十個字的字幕"):
    return [{"start": a, "end": b, "text": text} for a, b in spans]


def every(start, end, step=2):
    return cues(*((t, t + step) for t in range(start, end, step)))


@pytest.mark.parametrize("segments,duration,ok", [
    (every(0, 100), 100, True),
    (every(4, 66)[:29], 100, True),          # 58% covered, ends at 62%: a real video looks like this
    (every(0, 34), 100, False),              # only the first third was captioned
    (every(0, 10) + every(90, 100), 100, False),  # too little of it
    (cues(*[(0, 20)] * 5 + [(60, 62)], text="長" * 60), 100, False),  # overlapping cues are not counted twice
    (cues((0, 100)), 100, False),            # one title over the whole video
    (every(0, 100), None, False),
    (every(0, 100), 0, False),
    ([], 100, False),
])
def test_captions_problem(segments, duration, ok):
    assert (transcribe.captions_problem(segments, duration) is None) is ok


# ── fetching ─────────────────────────────────────────────────────────

GOOD = {"events": [event(t, 2, "這是一句十個字的字幕") for t in range(0, 100, 2)]}


@pytest.fixture
def ytdlp(monkeypatch, real_captions):
    """A stand-in for yt-dlp: records argv, writes the caption file it is told to."""
    st = types.SimpleNamespace(calls=[], info=info(), captions=json.dumps(GOOD), probe_rc=0, caption_rc=0, raises=None)

    def run(cmd, **kw):
        st.calls.append((cmd, kw))
        if "--dump-json" in cmd:
            return subprocess.CompletedProcess(cmd, st.probe_rc, json.dumps(st.info), "HTTP Error 429")
        if "--write-subs" in cmd:
            if st.raises:
                raise st.raises
            if st.captions is not None:
                track = cmd[cmd.index("--sub-langs") + 1]
                out = cmd[cmd.index("-o") + 1].replace("%(ext)s", f"{track}.json3")
                Path(out).write_text(st.captions, encoding="utf-8")
            return subprocess.CompletedProcess(cmd, st.caption_rc, "", "HTTP Error 429")
        Path(cmd[cmd.index("-o") + 1]).write_bytes(b"mp3")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(transcribe, "ytdlp_command", lambda *a: ["yt-dlp"])
    monkeypatch.setattr(transcribe.subprocess, "run", run)
    return st


def test_fetch_captions(ytdlp, tmp_path):
    found, probed = transcribe.fetch_captions(URL, None, tmp_path)
    assert found["language"] == "zh-TW" and len(found["segments"]) == 50
    assert probed["title"] == "片名"
    assert len(ytdlp.calls) == 2
    cmd, kw = ytdlp.calls[1]
    assert cmd[cmd.index("--convert-subs") + 1] == "none"
    assert "--load-info-json" in cmd and URL not in cmd
    assert "--skip-download" in cmd and cmd[cmd.index("--sub-format") + 1] == "json3"
    # captions still work while yt-dlp cannot read the video's formats
    assert all("--ignore-no-formats-error" in c for c, _ in ytdlp.calls)
    assert all(k["timeout"] <= 30 for _, k in ytdlp.calls)


@pytest.mark.parametrize("change", [
    {"captions": None}, {"captions": "{broken"}, {"captions": "{}"}, {"caption_rc": 1, "captions": None},
    {"raises": subprocess.TimeoutExpired("yt-dlp", 30)}, {"raises": OSError("gone")},
])
def test_unusable_captions_say_why_and_keep_the_probe(ytdlp, tmp_path, capsys, change):
    vars(ytdlp).update(change)
    found, probed = transcribe.fetch_captions(URL, None, tmp_path)
    assert found is None and probed["title"] == "片名"
    assert "note: the video's captions were not used" in capsys.readouterr().err


def test_a_named_track_is_stored_under_its_language(ytdlp, tmp_path):
    ytdlp.info = info(tracks=("en-AbC123xyz",))
    assert transcribe.fetch_captions(URL, None, tmp_path)[0]["language"] == "en"


def test_no_captions_is_silent(ytdlp, tmp_path, capsys):
    ytdlp.info = info(tracks=())
    assert transcribe.fetch_captions(URL, None, tmp_path) == (None, ytdlp.info)
    assert len(ytdlp.calls) == 1 and capsys.readouterr().err == ""


def test_failed_probe_leaves_everything_to_the_normal_path(ytdlp, tmp_path):
    ytdlp.probe_rc = 1
    assert transcribe.fetch_captions(URL, None, tmp_path) == (None, None)


def test_download_audio_reuses_the_probe(ytdlp, tmp_path):
    _, title, got = transcribe.download_audio(URL, tmp_path, info())
    assert title == "片名" and got["channel"] == "頻道"
    assert not any("--dump-json" in c for c, _ in ytdlp.calls)


# ── main ─────────────────────────────────────────────────────────────

@pytest.fixture
def run_main(ytdlp, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(transcribe, "detect_backend", lambda: "mlx-whisper")
    whisper = []

    def backend(b, a, l, m=None, want_segments=False):
        whisper.append(m)
        return "from whisper", 98.0, "zh", [{"start": 0.0, "end": 98.0, "text": "from whisper"}]

    monkeypatch.setattr(transcribe, "_run_backend", backend)

    def go(*args, source=URL, code=0):
        assert transcribe.main([source, *args]) == code
        text = capsys.readouterr()
        out = json.loads(text.out) if code == 0 else None
        return types.SimpleNamespace(out=out, err=text.err, whisper=whisper, yt=ytdlp,
                                     entry=Path(out["transcript_path"]).parent if out else None)
    return go


def downloads(st):
    return [c for c, _ in st.calls if "-x" in c]


def test_main_uses_captions(run_main):
    r = run_main()
    assert r.whisper == [] and downloads(r.yt) == []
    text = (r.entry / "transcript.txt").read_text(encoding="utf-8")
    assert text.splitlines() == ["這是一句十個字的字幕"] * 50
    meta = json.loads((r.entry / "meta.json").read_text(encoding="utf-8"))
    assert (meta["backend"], meta["model"], meta["language"], meta["duration"]) == ("youtube-captions", None, "zh-TW", 100)
    assert meta["title"] == "片名" and meta["source"] == URL and meta["cached_date"] and meta["timings"]
    assert json.loads((r.entry / "context.json").read_text(encoding="utf-8"))["channel"] == "頻道"
    assert r.out["cache_hit"] is False and r.out["context_path"] and r.out["retention_notice"]
    assert run_main().out["cache_hit"] is True


def test_captions_need_no_backend(run_main, monkeypatch):
    monkeypatch.setattr(transcribe, "detect_backend", lambda: None)
    assert run_main().out["backend"] == "youtube-captions"


def test_the_interpreter_switch_comes_before_the_captions(run_main, monkeypatch, ytdlp):
    """opencc and yt-dlp may exist only in the interpreter that has the backend."""
    monkeypatch.setattr(transcribe, "detect_backend", lambda: None)
    seen = []
    monkeypatch.setattr(transcribe, "_maybe_reexec", lambda argv: seen.append(len(ytdlp.calls)))
    run_main()
    assert seen == [0]


def test_no_backend_and_no_captions_is_still_exit_3(run_main, monkeypatch, ytdlp):
    monkeypatch.setattr(transcribe, "detect_backend", lambda: None)
    ytdlp.info = info(tracks=())
    assert downloads(run_main(code=3).yt) == []


def test_no_captions_flag(run_main):
    r = run_main("--no-captions")
    assert r.whisper and r.out["backend"] == "mlx-whisper"
    assert not any("--write-subs" in c for c, _ in r.yt.calls)


def test_a_standing_model_preference_does_not_turn_captions_off(run_main):
    assert run_main("--model", "small").out["backend"] == "youtube-captions"


def test_fallback_transcribes_and_probes_once(run_main, ytdlp):
    ytdlp.info = info(tracks=())
    r = run_main("--model", "small")
    assert r.whisper == ["small"] and r.out["title"] == "片名"
    assert sum("--dump-json" in c for c, _ in r.yt.calls) == 1


def test_keep_audio_downloads_the_audio_as_well(run_main):
    r = run_main("--keep-audio")
    assert r.whisper == [] and Path(r.out["audio_path"]).read_bytes() == b"mp3"


def test_keep_audio_failure_only_warns(run_main, monkeypatch):
    def fail(*a, **k):
        raise transcribe.DownloadError("no audio")
    monkeypatch.setattr(transcribe, "download_audio", fail)
    r = run_main("--keep-audio")
    assert r.out["backend"] == "youtube-captions" and "audio_path" not in r.out
    assert r.err.count("could not keep audio") == 1 and "no audio" in r.err


def test_a_model_no_backend_has_does_not_stop_captions(run_main, monkeypatch):
    monkeypatch.setattr(transcribe, "detect_backend", lambda: "openai-whisper")
    assert run_main("--model", "breeze-asr-25").out["backend"] == "youtube-captions"


def test_no_captions_on_a_cached_video_says_to_force(run_main):
    run_main()
    r = run_main("--no-captions")
    assert r.out["cache_hit"] is True and "--no-captions ignored on cache hit" in r.err and "--force" in r.err


def test_a_locked_temp_folder_does_not_stop_the_run(run_main, monkeypatch):
    """Windows: a file yt-dlp still holds cannot be deleted."""
    real = transcribe.tempfile.TemporaryDirectory
    seen = []
    monkeypatch.setattr(transcribe.tempfile, "TemporaryDirectory",
                        lambda *a, **k: seen.append(k.get("ignore_cleanup_errors")) or real(*a, **k))
    run_main()
    assert seen == [True]


def test_subtitle_file_from_captions(run_main):
    assert Path(run_main("--format", "srt").out["srt_path"]).read_text(encoding="utf-8").count("-->") == 50
    assert Path(run_main("--format", "vtt").out["vtt_path"]).exists()  # from the cached cues


@pytest.mark.parametrize("first,second", [(["--no-captions"], []), ([], ["--no-captions"])])
def test_force_leaves_no_subtitles_of_the_old_transcript(run_main, first, second):
    r = run_main("--format", "srt", *first)
    (r.entry / "transcript.vtt").write_text("old", encoding="utf-8")
    r = run_main("--force", *second)
    assert not (r.entry / "transcript.srt").exists() and not (r.entry / "transcript.vtt").exists()
    assert (r.entry / "segments.json").exists() is (second == [])


def test_other_sites_are_not_asked_for_captions(run_main):
    r = run_main(source="https://example.com/episode")
    assert r.whisper and not any("--write-subs" in c for c, _ in r.yt.calls)


def test_simplified_captions_become_traditional_like_a_transcript(run_main, ytdlp, monkeypatch):
    class Converter:
        def convert(self, text):
            return text.replace("龙", "龍")
    monkeypatch.setattr(transcribe, "_get_zh_converter", Converter)
    ytdlp.info = info(tracks=("zh-Hans",))
    ytdlp.captions = json.dumps({"events": [event(t, 2, "这是龙") for t in range(0, 100, 2)]})
    r = run_main("--format", "srt")
    assert "龍" in (r.entry / "transcript.txt").read_text(encoding="utf-8")
    assert "龍" in Path(r.out["srt_path"]).read_text(encoding="utf-8")

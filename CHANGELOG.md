# Changelog

All notable changes to this project are documented here. **Every release bumps `version` in
`.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` (kept identical) and adds an
entry below.**

## [1.3.0] - 2026-12-25

A YouTube video's own captions replace transcription when a person wrote them.

### Added

- **YouTube captions written by a person are used as the transcript.** No audio is downloaded and
  no whisper backend is needed; on two real videos the captions took 3-4 seconds where
  transcription had taken 57 and 81. Automatic captions, captions in another language than the
  one YouTube says is spoken, and captions that cover too little of the video are not used, and
  any failure falls back to transcribing. When YouTube names no language, a single track is
  assumed to be the original.
  `--no-captions` turns it off for a run. Such entries have `backend: "youtube-captions"` and
  `model: null`, always cache their timestamps, and skip transcript correction.
- **Templates can ask for frames**: `frames: on` in a template's frontmatter. The built-in
  templates are unchanged.

### Changed

- Suggested digest models: Codex `GPT-6.1 Terra` (was `GPT-5.6 Terra`); the local example is
  `ollama:gemma4:26b` (was `ollama:llama3.2`).
- A transcription that falls back from captions asks yt-dlp for the video's details once, not twice.

### Fixed

- `--force` left the previous run's `transcript.srt` / `.vtt` / `segments.json` in the cache entry,
  and a later `--format` request returned subtitles that did not match the new transcript.

## [1.2.0] - 2026-12-22

Less for the agent to load and run, and visible progress on long transcriptions.

### Added

- **Progress lines during a long run.** A download or a transcription that takes longer than
  30 seconds prints one line on stderr every 30 seconds: `downloading: 1m00s elapsed`, then
  `transcribing: 2m30s elapsed, audio 96 min, 41% done`, each stage on its own clock. The audio
  length comes from yt-dlp or, for a local file, from `ffprobe` when it is installed; the
  percentage is reported on faster-whisper only (the other backends do not say how far they
  are). The lines come from a timer, so they show that the process is alive, not that it is
  advancing. stdout is unchanged.
- **SKILL.md: run the transcription in the background.** Nothing is cached until the command
  finishes, so a command timeout that stops it partway loses the download and the work. The
  skill now tells the agent to run it in the background (or with the longest timeout the tool
  allows), not to start a second run of the same source, when to report a run that looks
  stuck, and what to do on a platform with no background execution (hand the user the command
  to run in their own terminal).
- **`correct.py prepare`, `correct.py finish`, `apply --usage`.** One call now covers what took
  several: `prepare` transcribes (or hits the cache), checks for a correction, writes the
  name-spelling reference and returns the check string for the digest reader; `apply --usage` also
  records what the correction used and returns that string; `finish` records the digest's usage and
  acknowledges the retention notice. A first summary with a correction runs 3 script commands
  instead of 7.

### Changed

- **SKILL.md is about 40% smaller** (38 KB to 22 KB). What only some requests need moved to
  `references/` (frames, subtitles, local Ollama, cache management, custom templates and
  translation, troubleshooting, feedback); SKILL.md says when to read which. The untrusted-content,
  output-path, install-consent and name-correction rules stay in SKILL.md. If you copy the skill by
  hand, copy the whole folder.
- `correct.py apply` and `correct.py ollama` print one more field, `digest_tail`. Every existing
  subcommand and flag still works, so an agent holding the older SKILL.md is not affected.

## [1.1.0] - 2026-12-15

First-run fixes from an install on a CPU-only Linux VM (Muse).

### Fixed

- **YouTube links share one cache entry.** `youtu.be/<id>`, `watch?v=<id>` (with or without
  `si`, `t`, `list`), `m.`/`music.` hosts, `/shorts/`, `/live/` and `youtube-nocookie.com/embed/`
  of the same video now resolve to one key (`/embed/` on either host; `/embed/videoseries` is a
  playlist and is left alone). `https://www.youtube.com/watch?v=<id>` keeps the key 1.0 gave it.
  Entries 1.0 wrote under another spelling are found where they are and never moved: by their
  1.0 key, then by the link recorded in their `meta.json` (that scan runs only on a miss). A
  frames-only entry under the new key does not hide an older transcript. `--clear` removes every
  entry of the video. After going back to 1.0.x, an entry 1.1 created is found through the
  `https://www.youtube.com/watch?v=<id>` link of the video, not through a short link.
- **faster-whisper with av 19.** faster-whisper 1.2.1 and earlier fail on every file with av 19
  (`TypeError ... 'metadata_errors'`). The README install line pins `av<19`, a new
  `skills/audio-tldr/requirements.txt` lists a working set, and a transcription that hits the
  error exits `3` with the fix instead of `2`.
- **Certificate errors from yt-dlp** (`CERTIFICATE_VERIFY_FAILED`, common behind a proxy) now
  add a hint naming the cause and the yt-dlp config option.

### Added

- **`--doctor` reports `versions`** (faster-whisper, av, huggingface_hub, ctranslate2, yt-dlp),
  **`hardware`** (CUDA devices via ctranslate2, Apple Silicon, CPU count) and **`warnings`**, each
  with its fix: the av 19 pair, a CPU-only machine on the default model (suggests `small`), and a
  `pypinyin`/`jellyfish` missing from every probed interpreter. A CUDA count that cannot be read is treated as unknown, not as
  CPU-only.
- **CPU-only note at transcription.** Without `--model` or `AUDIO_TLDR_MODEL` on a CPU-only
  machine, stderr suggests `--model small`. The model is never switched automatically.
- **SKILL.md:** run `--doctor` once on a new machine and offer `small` when it is CPU-only (the
  old 0.1–0.5× realtime figure is gone: a small VM can be slower than realtime); exit `3` also
  covers a broken dependency version; digests with frames go out as `html` when the viewer opens
  a single file (chat apps, phones), since relative images in `md` break there.
- **README:** a "CPU-only Linux VMs (e.g. Muse)" section; `pypinyin` and `jellyfish` are listed
  as recommended for Chinese.

## [1.0.1] - 2026-12-04

### Fixed

- **`--model` short names on mlx-whisper.** Bare names were turned into
  `mlx-community/whisper-<name>`, but `base`, `small`, `large-v2` and `large-v3` do not exist
  under that name (Hugging Face returns 401). Those four now map to the `-mlx` repos that exist.
  The lookup ignores case, so `Small` or `Large-V3` now resolve too (they used to produce a
  mixed-case repo name). Every other name resolves as before: `tiny`, `medium`, `large-v3-turbo`
  and `large-v3-turbo-q4`, variants such as `small-mlx` or `large-v3-turbo-8bit`, full HF repo
  paths, and every name on the other backends.

## [1.0.0] - 2026-10-11

1.0 is the first release with a compatibility promise: what lives on your disk (the transcript
cache, the glossary, `config.json` and `~/.config/audio-tldr/`) keeps working across every 1.x
release, and going back to 0.9.x still finds cached entries. See
[Compatibility](./README.md#compatibility).

### Added

- **Cache format v1.** `meta.json` gains `schema_version`, `cached_date` (with time zone) and a
  `files` map of names inside the entry folder. Every file is looked up inside its own entry
  folder, so moving or copying the whole cache keeps every entry working. An entry from 0.9.x is
  upgraded the first time 1.x uses it, with an atomic write that keeps its modification time; the
  absolute `*_path` keys are kept and refreshed so 0.9.x can still read it after a downgrade.
  Tested three ways: a frozen cache written by the real v0.9.1, moved and copied caches, and the
  v0.9.1 scripts reading a cache that 1.x upgraded (run by `scripts/release.py` before every
  release).
- **First-use notice about stored transcripts.** Until it has been shown once, `transcribe.py`
  adds `retention_notice` to its output; the skill tells the user once where transcripts are kept,
  that they are kept forever by default, and how `--set-retention` changes that, then runs
  `--ack-retention-notice`.
- **`scripts/asr_eval.py`**, a transcription regression tool (character error rate, name recall,
  hallucinated or repeated lines) with public-domain samples, used to measure every quality change
  in this release. It is a development tool, not part of the skill.
- **Transcript correction (Phase 1.8).** Before each digest of a Chinese or English transcript, a
  model proposes corrections for words that sound like the right ones; the new
  `scripts/correct.py` checks each by sound (`pypinyin` for Chinese, `jellyfish` metaphone for
  English), limits them (24 characters, unique place, a number character only replaced by one with
  the identical reading, tones ignored, 5% of the text or 24 characters in total, whichever is
  larger), rebuilds the text, and verifies it independently before keeping it. The corrected copy
  (`transcript.corrected.txt`, with `corrections.json`) is cached next to the transcript and
  reused; the original transcript is never changed. Subcommands: `check`, `apply`, `subtitle`
  (corrected `.srt`/`.vtt`), `ollama` (local model, errors stop instead of falling back). Both
  packages are optional (`pip install pypinyin jellyfish`); without one, that language is not
  corrected. The derived files are recomputable, so they are not part of the cache-hit promise.
  Measured on two Chinese podcast clips (about 22 minutes, no glossary), with the show author
  included in the reference and the instructions tightened after earlier measurements; numbers are
  from the latest re-run. Pooled CER 6.23% to 5.10-5.18% (mlx-whisper transcript) and 7.35% to
  6.56-6.82% (faster-whisper) with `claude`, 3 runs each; names written correctly 13 to 29-32 and
  21 to 30-32 of 33 (partly because the author names are now in the reference). These two clips
  only; the references were proofread from two models' drafts.
- **Usage log.** Each correction and each digest appends one line to `usage.jsonl` in the cache
  folder (`correct.py usage`; the Ollama paths record their own `prompt_eval_count` /
  `eval_count`, and `digest.py` takes `--usage-entry`). Fields are whitelisted, unreported numbers
  are `null`, and `--force` keeps the file. Correction also accepts a recorded language given as
  a region tag (`zh-TW`) or a name (`Chinese`), as whisper.cpp and openai-whisper store it.

### Fixed

- Windows: text files from older versions written in the system code page (for example cp950)
  are read correctly; new files are written as UTF-8.
- Windows: every script printed its JSON in the console code page (cp950 on Traditional Chinese systems) unless `PYTHONUTF8` was set, so an agent reading it as UTF-8 got garbled titles, paths and `digest.py --tail` text. The scripts now switch stdout and stderr to UTF-8 at startup.
- Windows: the corrected transcript (`transcript.corrected.txt`) and corrected subtitles were written with doubled carriage returns (`\r\r\n`), so their hash never matched and `correct.py check` stayed `pending` — every digest re-ran the correction and subtitles never got the fixes. Both are now written with the source's own line endings; an existing broken copy is recomputed once.
- Windows: switching interpreters (`AUDIO_TLDR_PYTHON`, or finding the backend / sound checkers in another Python) left the caller with empty output and exit 0, because `os.execv` on Windows starts a child and ends the parent. The switch now runs the child and returns its output and exit code.
- **Ollama digest of a long transcript only read the end.** With Ollama 0.33.2 (measured), the default 8192
  context dropped the beginning of anything longer.
- **Subagent digest of a long transcript only read the beginning.** A single-line transcript
  cannot be read in pages.

### Verified before release

On macOS and in Codex the agent used the release candidate as a user would, reading SKILL.md and
deciding how to call the scripts; on Windows, Claude Code ran the same steps from a written
checklist. Fixed list: download a 3-minute video, transcribe, digest, `.srt`; a second
digest with another template from the cache; `.vtt` from the cache.

- **macOS** (Claude Code, mlx-whisper, 2026-10-11): all steps passed. Transcript correction ran
  end to end (3 edits accepted, the original transcript unchanged). The run found that
  `correct.py` did not switch to the Python that has the sound checkers; fixed before release.
- **Windows 11** (faster-whisper on CUDA, 2026-10-11): in Claude Code, all steps passed; in
  Codex, a clean first run (download, transcription, correction, digest, `.srt`) and a second
  digest from the cache passed. Codex, given a 2-hour transcript, noticed its read was truncated
  and re-read from that point; all three markers and the last line were found. The runs found the
  three Windows problems listed under Fixed: the interpreter switch and the corrected-copy line
  endings were re-checked on that machine after the fix; the UTF-8 output fix is covered by the
  Windows CI job.
- **Unattended use** (a nightly job that calls the scripts directly): one episode transcribed,
  corrected (10 edits accepted) and digested from the corrected copy.

### Changed

- **Minimum Python is now 3.10** (was 3.9; 3.9 reached end of life in October 2025). macOS's built-in `python3` is 3.9: use a Homebrew or uv Python for the skill. CI runs the full suite on 3.10 as well as 3.12, so the floor stays tested.
- Ollama digest: the section and merge requests send `think: false` (a thinking model such as gemma4 otherwise spends the reply limit on thinking and the run exits 2); every request's reply limit is the context left after its prompt, at least 4096 tokens.
- `transcript.txt` has one segment per line. A transcript cached by an older version gets line
  breaks inserted the first time it is read (no character changes, ADR-0005); the corrected copy
  from the correction step is therefore recomputed once. Only strict UTF-8 without a BOM is
  upgraded; a BOM or non-UTF-8 cache is left as it is and still reads as one line.
- Ollama digest, subtitle input: bracketed `[MM:SS]` / `[H:MM:SS]` timestamps in the digest
  that do not appear in the subtitle are removed before output (a stderr note gives the count).
  Plain-text input is not filtered; other forms (ranges, parentheses) are not checked.
- `digest.py --whole-text`: a transcript that does not fit in one request stops with an error
  instead of being digested in sections.
- `AUDIO_TLDR_OLLAMA_NUM_CTX` sets the Ollama context size (default 32768 or the model's limit,
  whichever is smaller).
- `digest.py --tail PATH` prints the last 12 non-whitespace characters of a file (across line breaks), used to check
  that a subagent read to the end: its `Last text:` copy, with whitespace removed, must end with it.

## [0.9.1] - 2026-10-06

### Fixed

- **yt-dlp on Windows: the documented Smart App Control workaround never ran.** The scripts
  launched yt-dlp by bare name, and on Windows that makes `CreateProcess` look for
  `yt-dlp.exe` only, so the `yt-dlp.cmd` shim the README recommended was never invoked; with
  the unsigned exe blocked, downloads failed (found in a Windows run of v0.9.0). yt-dlp is now
  resolved once, in `transcribe.ytdlp_command()`, and used by `transcribe.py` and `frames.py`
  alike: on Windows, `python -m yt_dlp` when the module is installed (the signed `python.exe`
  is allowed), else the full path of `yt-dlp.exe`; elsewhere, the executable first, then the
  module. A `.cmd` or `.bat` is never run, because it goes through `cmd.exe`, where an `&` in a
  URL (`…&t=30`) splits the command line and a crafted link could run a second command. With
  neither available, the error says to `pip install yt-dlp` into the same Python, and
  `--doctor` now reports the launcher it resolved (`tools.yt_dlp_launcher`).

### Changed

- **README (Windows):** the shim workaround is replaced by installing yt-dlp into the skill's
  Python, and HTTP 403 from YouTube is explained (yt-dlp needs a JavaScript runtime: Deno, or
  `--js-runtimes node`).

## [0.9.0] - 2026-10-06

### Added

- **Name correction in the digest.** Speech recognition writes what it hears, so a name that
  sounds like another word comes out as that word: on a 26-minute Taiwanese vlog the host 真真
  was transcribed as 珍珍 and the channel 真奈特 as 珍耐特. The source usually spells them right
  somewhere, and now the digest model gets to see where: a reference built from the source's
  own details plus an optional glossary, with a rule to use the reference's spelling for
  same-sounding names, fix other mishearings only when context leaves no doubt, and list every
  change in one line at the end. The transcript file is never edited.

- **`context.json` in each URL cache entry** — title, channel, description, chapters and tags,
  taken from the metadata transcription already fetched (yt-dlp's probe, or the iTunes lookup
  for Apple Podcasts, which carries the show name and episode notes). `transcribe.py` reports it
  as `context_path`. Entries cached before this version fetch it once on their next hit; a
  failed fetch is recorded and not retried for 7 days, and never changes the cache hit's output
  or exit code.

- **A glossary** at `~/.config/audio-tldr/glossary.txt` (`$XDG_CONFIG_HOME` honored,
  `AUDIO_TLDR_GLOSSARY` overrides): one term per line, optionally `| misheard, misheard`.

- **`digest.py --write-reference [--context <context_path>]`** writes the reference to
  `reference.md` and prints its path, so a subagent reads it by path like the transcript;
  **`digest.py … --context <context_path>`** puts the same block into the Ollama user message,
  ahead of the transcript. One function builds it for both. The source details come from
  whoever uploaded the media, so they are a separate, explicitly untrusted section: folded to
  single lines (control and bidi characters removed), fenced by a per-call random marker they
  cannot forge even by nesting fragments, trimmed so the block stays within 6000 characters
  (the glossary itself is not trimmed; it is capped at 300 entries), and allowed to decide
  spellings only.

- **SKILL.md now says where the project lives and where to report problems.** The skill is
  also distributed as a bare zip, where SKILL.md is the only file an agent reads. It names the
  GitHub repository near the top, and a new Feedback section has the agent mention GitHub
  issues once when the user hits a problem or asks for something the skill cannot do — not
  after a digest that went fine, never filing on the user's behalf, and never putting their
  source's content into a suggested report unprompted.

### Changed

- **The `breeze-asr-25` suggestion no longer promises to fix names.** On the same vlog, the
  host's name came out wrong on `large-v3-turbo`, on `large-v3-turbo` with the title and channel
  as the initial prompt, and on `breeze-asr-25` alike; Breeze fixed some misheard words and broke
  a place name the default had right. Breeze is still suggested for accent and zh-en
  code-switching.

### Note

- Acceptance, on that vlog with a `sonnet` digest: in five runs with the reference, all five
  wrote 真真, listed `珍珍 → 真真` and `珍耐特 → 真奈特`, and left the correctly transcribed 五反田
  alone; the transcript's sha256 was unchanged. Without the reference, the digest wrote 珍珍.
  The first wording of the rule failed this test (the model did not treat a name inside the
  title as a name); the shipped wording walks through the names first and has the model check
  its own names before finishing.

- **Known limit: the change list is not always complete for fixes made from context alone.** In
  two of those five runs the model also renamed a river the transcript had misheard (雨天川)
  without listing it — once correctly (隅田川), once wrongly (目黑川). Names backed by the
  reference were listed every time. Treat the list as the corrections the model reports, not a
  guaranteed diff; a mechanical check of digest names against the transcript is a possible
  next step.

## [0.8.0] - 2026-09-04

### Added

- **`scripts/digest.py` accepts a subtitle transcript, so a timeline can carry real times
  instead of estimated ones.** The pieces were already here and simply never met:
  `transcribe.py --format srt` writes `transcript.srt`, `frames.py --at` takes `MM:SS`, and
  the digest read only the timestamp-free `transcript.txt`. A model asked for a timeline had
  nothing to go on but where text sat in the file, which is what the `~` in `~MM:SS` has
  always been admitting. Pass a `.srt` or `.vtt` and it is normalized to `[MM:SS] line` form
  before the model sees it: one unambiguous time per line, and smaller than the source, since
  sequence numbers, end times and blank lines are dropped (39% on a three-cue sample).
  Detection is by suffix; `--transcript-format txt|srt` overrides it, and a plain `.txt` is
  passed through byte-for-byte.

- **`templates/key-summary.md` now distinguishes a quoted time from a guessed one.** When the
  transcript lines carry times, the timeline quotes them as `[MM:SS]`; without them it keeps
  the estimated `~MM:SS`. The marker is the point: a reader can tell which kind of number they
  are looking at, and the model is told never to round or invent a real one.

- **The timestamps a digest emits are the shape `frames.py --at` consumes.** A timeline built
  from a subtitle converts to stills with nothing to reformat by hand.

### Note

A subtitle file with no parseable cues exits `2` and names the fix rather than digesting it as
prose. Dropping every timestamp without saying so is exactly the quiet degradation the rest of
this script already refuses to perform.

Standard library only, in line with the rest of the repo. 15 new offline unit tests (suite:
204). The parser is exercised against `transcribe.py`'s own `format_srt` output, not only
against hand-written samples, so a drift in that format would fail the suite rather than
surface as a silently timestamp-free digest.

## [0.7.3] - 2026-09-01

### Fixed

- **The Status sections were a release behind, again.** Both READMEs claimed v0.7.1 and 149
  unit tests while `plugin.json` was on 0.7.2 and the suite collected 154. The identical
  drift was corrected in v0.7.1 by adding the README numbers to the release checklist, and
  the very next release missed them anyway. That is the useful part of the failure: the
  checklist was already right, and being right was not enough, because nothing turns red
  when a documented step is skipped. The Status section is the one place that states what
  has actually been verified, so a stale version number there costs more credibility than
  it does anywhere else on the page.

### Added

- **`tests/test_docs.py` turns the release checklist into a failing test.** Six assertions,
  all reading the repository rather than a hardcoded expectation: `marketplace.json` carries
  the same version as `plugin.json`; the newest `## [x.y.z]` entry in CHANGELOG.md matches it
  too; each README's Status version matches it; and every test count stated in each README
  matches what pytest actually collects.

  The count comes from `pytest --collect-only` in a subprocess against the whole `tests/`
  directory, so it is the same number whether the full suite or this one file was requested,
  and `--collect-only` executes nothing, so it cannot recurse. The Status version is matched
  through its CHANGELOG link rather than by searching for a version string, which keeps the
  historical mentions in the same section ("Frame extraction (v0.5.0)", "fixed in v0.7.1")
  out of the match, since those must not be updated on release.

## [0.7.2] - 2026-09-01

### Fixed

- **Chinese conversion no longer rewrites transcripts that were already Traditional.**
  `_maybe_to_traditional` ran OpenCC over every Chinese transcript unconditionally. A
  Simplified-to-Traditional converter assumes its input is Simplified, but 干, 里 and 吃
  are valid Traditional characters that also happen to be the Simplified form of 乾, 裏
  and 喫, so the pass rewrote text that was already correct.

  Measured on 22 real transcripts totalling 337,222 characters, all of them already
  Traditional (they had been through one conversion pass before being stored): a second
  `s2twp` pass changed 625 places. 175 of those were 文件 turned into 檔案. Classifying
  all 177 occurrences of 文件 by surrounding context put 119 in document senses (ISO
  audits, requirement and design specs) and 0 in computer-file senses, so the phrase
  table was rewriting the speaker's word every time. `s2tw` changed 4 places in the same
  corpus; `s2t` additionally turns 吃 into 喫. No config is safe to apply unconditionally.

  The conversion is now gated per segment. A character counts as evidence of Simplified
  input only if the converter changes it and it is not in `_ZH_AMBIGUOUS`, a 170-character
  table of forms that are valid in both scripts. Segments with no evidence are passed
  through untouched. Splitting by newline and punctuation keeps the guard useful for the
  case it exists for, which is partial drift: whisper going Simplified partway through a
  long transcript still gets that part converted, without dragging the rest through the
  converter. On the same corpus the gated pass changes 0 places, and Simplified input
  still converts, phrase layer included (这家卤味店 to 這家滷味店, 软件工程师 to 軟體工程師).

  The table is embedded in the source rather than read from the installed package,
  because only `opencc-python-reimplemented` ships plain-text dictionaries while the
  official binding ships binary `.ocd2`. `AUDIO_TLDR_ZH_CONVERT` is unchanged: the gate
  decides whether to run the converter, not which config it uses.

## [0.7.1] - 2026-08-24

### Fixed

- **A timestamp past the end of the video no longer discards the whole batch.** `frames.py
  --at` handed every requested timestamp to ffmpeg and aborted with exit `2` the moment one
  of them failed, so a single out-of-range value cost every frame that had already been
  extracted — the caller received no manifest at all. Measured against ffmpeg 8.1: a seek at
  or past the end exits non-zero and writes no file.

  Two changes. The duration is now probed *before* extraction and timestamps at or past the
  end are dropped up front, named on stderr (`note: skipping ... at or past the 3.0s end of
  the video: 10`). A timestamp that still fails is skipped with a `warn:` line instead of
  ending the run. If ffprobe cannot report a duration nothing is filtered — the fallback is
  to try, not to refuse. If *every* extraction fails the exit code is still `2`, so a broken
  ffmpeg or an unreadable video does not masquerade as an empty result.

## [0.7.0] - 2026-08-15

### Added

- **`breeze-asr-25` model alias** — `--model breeze-asr-25` (or `AUDIO_TLDR_MODEL`,
  case-insensitive) selects MediaTek's Breeze-ASR-25, a Whisper-large-v2 fine-tune for
  Taiwanese Mandarin and Mandarin-English code-switching, resolving to the right community
  conversion per backend: `eoleedi/Breeze-ASR-25-mlx` (mlx-whisper),
  `SoybeanMilk/faster-whisper-Breeze-ASR-25` (faster-whisper). openai-whisper has no known
  conversion — the script exits `2` before downloading anything, naming the backends that
  work. whisper.cpp is unaffected (its model stays the `AUDIO_TLDR_WHISPER_CPP_MODEL` file;
  community GGML conversions exist). The default model is unchanged (`large-v3-turbo`).
  README documents the measured trade-offs from a single-episode A/B run (better Taiwanese
  names/terms, ~3× slower, almost no punctuation, lowercase English).

### Fixed (docs drift — no behavior change)

- README (EN + zh-TW) flag reference caught up with the code: added the missing
  `--language` and `--model` rows to the transcribe flag table, `--quality` to the frames
  flag list, and the `digest.py --ollama-host` per-call override note; SKILL.md now
  documents `digest.py --timeout`. Also documented that the cache is keyed by source, not
  model — switching models on a cached source needs `--force`.

## [0.6.2] - 2026-08-14

### Added

- **`processing_seconds` and a `timings` stage breakdown in transcription output and
  `meta.json`** — `processing_seconds` is the wall-clock of the backend transcription call
  (divide `duration` by it for the realtime factor). `timings` splits the run into
  `download` (URL sources; null for local files), `backend_call` (== `processing_seconds`),
  `postprocess` (repetition collapse + Traditional-Chinese conversion) and `write`
  (cache-file writes, incl. subtitle formatting). Model-load time is not split out — it is
  part of `backend_call` and varies by backend. Entries cached by earlier versions lack
  both fields; cache hits return whatever the original run stored.

## [0.6.1] - 2026-08-11

### Changed (docs only — no code changes)

- `SKILL.md` tightened for agent consumption: script-internal narratives (interpreter
  auto-selection, Apple Podcasts fallback) compressed to "a stderr note explains what happened —
  relay it" with mechanics deferred to the README; the overloaded `digest_model` table cell
  split into its own "Digest model resolution" section; the untrusted-content rule now has one
  named canonical definition (Phase 2) that other sections reference instead of restating.
- No behavior change intended anywhere — same commands, same rules, same guarantees.

## [0.6.0] - 2026-08-11

### Added

- **`--format txt|srt|vtt`** — `scripts/transcribe.py` can now emit standard SRT
  (`HH:MM:SS,mmm -->`) or WebVTT (`WEBVTT` header, `HH:MM:SS.mmm -->`) subtitle files with
  segment-level timestamps, alongside the usual `transcript.txt` (default `txt`, byte-identical
  to pre-0.6.0 behavior — the plain-text path takes no extra work and no extra CLI flags).
  Segment capture is implemented for all four backends: mlx-whisper and faster-whisper expose
  segments directly from their Python API; whisper-cpp (`--output-json`) and openai-whisper
  (`--output_format all`) get them from an additional machine-readable output file, requested
  only when a subtitle format is actually asked for. A backend that genuinely returns no
  segments for a given run fails clearly (exit 2, transcript still cached as text) instead of
  fabricating timestamps.
- **Subtitle caching** — segment data is cached once (`segments.json`) alongside the transcript;
  requesting the *other* subtitle format later (e.g. `vtt` after an earlier `srt` run) reformats
  from the cached segments instantly, no re-transcription. A cache entry with no segment data
  (transcribed before this feature, or last transcribed with `--format txt`) gives a clear
  stderr message naming the fix (`--force --format srt`/`vtt`) instead of silently guessing or
  re-transcribing behind the user's back.
- `SKILL.md` — documents the `--format` flag and both subtitle-request failure modes.
- **`digest_model: ollama:<model>`** — opt-in, fully-local Phase 2 digest. A new
  `scripts/digest.py` relays an agent-assembled instructions block (template/description +
  stated needs + output language + the untrusted-content rule verbatim — the same content the
  subagent-dispatch prompt already carries) plus the transcript to the user's own local
  [Ollama](https://ollama.com) server (`POST /api/chat`, `stream: false`, stdlib `urllib` only,
  no new dependency) and prints back the digest text, so the transcript text never leaves the
  machine either. Server address: `AUDIO_TLDR_OLLAMA_HOST` env var (default
  `http://localhost:11434`), mirroring the `--model`/`AUDIO_TLDR_MODEL` CLI-flag-beats-env-var
  layering already used elsewhere — deliberately the *only* config channel, no parallel
  preferences-file field. An unreachable server or an unpulled model reports a specific error
  and exit 2; it never silently falls back to a subagent or inline digest, since that would
  defeat the reason the mode was chosen. Default behavior (no `digest_model`, or a plain model
  name) is completely unchanged — this is purely additive.
- `SKILL.md` + both READMEs — document the Ollama mode, its honest quality tradeoff (a small
  local model digests worse than the sonnet/GPT-class subagent path), and the privacy rationale
  (the digest phase, not just transcription, becomes zero network egress).
- 44 new offline unit tests (137 total): 25 for subtitle export (as above) + 19 for the Ollama
  bridge — endpoint resolution (CLI/env/default layering), message construction, request/response
  shape against a mocked HTTP endpoint, unreachable-server and model-missing error
  classification, and `main()` wiring (stdin vs. `--instructions-file`, missing-file errors,
  and confirming a failure never prints a fallback digest).

### Fixed

- README.md / README.zh-TW.md `## Status` sections were still frozen at v0.4.0 / 63 tests
  (the v0.5.1 fix only corrected the `## Develop` test count, not `## Status`) — both now read
  v0.6.0 and the current test count.

### Windows notes added (both READMEs)

- Smart App Control can block the unsigned `yt-dlp.exe` shim (CodeIntegrity event 3077, the
  binary silently never runs) — workaround is a `.cmd` shim that calls `python -m yt_dlp` from
  the venv's signed `python.exe`; the `.cmd` file must have **CRLF** line endings or PowerShell
  fails to execute it.
- PowerShell splits an unquoted comma list into separate arguments — `--at` (from `frames.py`)
  needs quotes: `--at "3,10,25"`, not `--at 3,10,25`.

## [0.5.1] - 2026-08-05

### Fixed

- **frames: scene/`--at` mode switching no longer mixes results.** An `--at` request
  is never served from (or merged with) a cached scene-mode manifest: the cache-hit
  check and the incremental-append path now both require a matching `mode`. Previously
  a scene run followed by `--at` returned the scene frames alongside (or instead of)
  the requested timestamps.
- **frames: full rebuilds delete stale JPGs.** Switching modes or using `--force`
  used to leave the previous run's frames on disk unreferenced by `manifest.json`;
  a full rebuild now clears the frames directory first. `--at` partial cache hits
  still only extract the missing timestamps.
- **tests: `pytest` can no longer escape into a real transcription.** On multi-Python
  machines with a whisper backend installed, `transcribe.py`'s interpreter auto-switch
  (`os.execv`) could replace the pytest process and run a real model on a fake test
  file (aborting with exit 134). `tests/conftest.py` now sets the re-exec guard for
  the whole session; re-exec behavior itself stays covered by tests that opt out
  explicitly.
- **Plugin manifests were still `0.4.0` in the v0.5.0 release.** `plugin.json` and
  `marketplace.json` now carry the release version again, per the versioning rule
  above.

### Changed

- README test counts corrected (93 unit tests; the en/zh-TW pages had drifted).

## [0.5.0] - 2026-08-04

### Added

- **`scripts/frames.py`** — opt-in frame extraction for video sources, two modes:
  scene-detection slide capture (`--threshold` / `--min-gap` / `--max-frames` /
  `--quality`) and exact-timestamp stills (`--at 90,12:05`, partial cache hits only
  extract the missing timestamps). Frames + `manifest.json` share the transcript's
  cache entry (same source → same entry); `--force` re-extracts.
- Video lifecycle: URLs are fetched at ≤720p and the video file is deleted right after
  extraction (`--keep-video` keeps it); local files are used in place, never modified.
- `SKILL.md` Phase 1.5 — trigger rules (off by default), digest embedding rules
  (md relative paths / html base64 data URIs), optional vision de-duplication pass,
  untrusted-content rule extended to frame imagery.
- Frames-only cache entries write a minimal `meta.json` so `--cache-info` / `--clear` /
  retention pruning can see them (transcribe.py only lists entries with `meta.json`).
- `tests/test_frames.py` — pure-function and stub-runner coverage (no real
  ffmpeg/yt-dlp in tests).

## [0.4.0] - 2026-07-25

### Added
- **Built-in digest templates** — `meeting-minutes`, `key-summary` (the default digest,
  structure moved from SKILL.md into the template), `analysis-report`; the conversational
  digest prompt now lists the template menu
- **User templates** — drop a markdown file in `~/.config/audio-tldr/templates/`: same name
  overrides a built-in, a new name extends the menu; a format described in conversation can
  be saved as a reusable template
- **Digest via subagent** — on platforms with subagents the Phase 2 digest runs on a cheaper
  model by default (Claude Code: `sonnet`; Codex: `GPT-5.6 Terra`); new `digest_model`
  preference (a model name pins it, `off` = digest inline); falls back to inline digesting
  when dispatch is unavailable
- README (en + zh-TW): Digest templates section, `digest_model` row, update-safety note
- 9 new offline template tests (63 total); `transcribe.py` unchanged

## [0.3.3] - 2026-07-19

### Changed
- **OpenCC default config `s2tw` → `s2twp`** — Chinese transcripts now get Taiwan Traditional
  **with common-phrase localization** (軟件→軟體, 信息→資訊, …), not just character-level
  conversion. Override with `AUDIO_TLDR_ZH_CONVERT` as before (`s2tw` restores the old
  behavior; `off` disables). Test suite: 54 offline unit tests

## [0.3.2] - 2026-07-19

### Added
- **`--model` flag** — pick the whisper model per run (`--model small`). Precedence:
  `--model` > `AUDIO_TLDR_MODEL` env > default. Bare names are mapped per backend (mlx gets
  the `mlx-community/whisper-` prefix automatically; `whisper-`-prefixed names are
  normalized; a full HF repo path is used as-is). whisper-cpp is unaffected (file-based model)
- The cache `meta.json` (and the printed JSON line) now records which `model` produced the
  transcript
- **`model` preference** — set a standing whisper model in
  `~/.config/audio-tldr/preferences.md` (`model: large-v3`); the agent passes it as `--model`.
  An explicit per-request model always wins over the preference

### Changed
- **Default model is `large-v3-turbo` on every backend** — previously faster-whisper and
  openai-whisper defaulted to `small`. On CPU-only machines this favors quality over speed;
  pass `--model small` (or set `AUDIO_TLDR_MODEL=small`) to restore the old behavior
- Test suite grown to 53 offline unit tests (model resolution ×5)

## [0.3.1] - 2026-07-19

### Fixed
- **Apple Podcasts cache identity is now slug- and storefront-independent** — the cache key for
  an Apple episode URL derives from (collection id, episode id) only. Previously the URL path
  slug participated in the key, so the same episode reached via show-page resolution (show-name
  slug) vs a directly copied episode link (episode-title slug) produced two cache entries and
  a duplicate transcription. Existing cache entries keyed under the old scheme are not
  migrated — the first re-run of an Apple source transcribes once into the new key
- **Whisper tail-repetition hallucination collapse** — runs of 3+ consecutive identical phrases
  (the classic decoder loop on trailing silence/music) are collapsed to a single occurrence
  before caching, with a stderr note showing how many characters were removed. Two repeats are
  left untouched (legitimate emphasis). Opt out with `AUDIO_TLDR_DEREPEAT=off`
- **README status corrected** — the Status section claimed Codex end-to-end verification was
  pending; the transcription core was in fact verified inside Codex on 2026-07-19 (real 53-min
  podcast, including the interpreter auto-selection path). The section now states precisely
  what was verified where: digest-layer features remain Claude Code-verified only

### Changed
- Test suite grown to 48 offline unit tests (Apple canonical cache identity ×4, repetition
  collapse ×5)

## [0.3.0] - 2026-07-19

### Added
- **Output folder** — every digest is saved as a file under `./audio-tldr-output/`
  (configurable); transcripts and audio stay in the cache, the output folder holds digests only
- **Conversational digest prompt** — when a request doesn't say how to digest, the agent asks
  in plain text (key takeaways / meeting minutes / detailed summary / action items / Q&A /
  translation / free description). Never a clickable menu — works over plain-text messaging
  channels
- **Translation** — digests in any requested language, plus full-transcript translation as a
  digest style (faithful, chunked for long content, saved to the output folder)
- **Markdown or HTML output** — per-request choice, or the `output_format` preference
  (default `md`); HTML output is a single self-contained file
- **User preferences** — optional `~/.config/audio-tldr/preferences.md` (`output_dir`,
  `timeline`, `auto_delete_audio`, `output_format`), shared across agents; defaults work with
  no setup and the install never asks
- **`--keep-audio`** — keep the downloaded mp3 in the cache entry (default still deletes it
  after transcription); exposed via the `auto_delete_audio` preference
- **Codex support** — portable skill-path wording in SKILL.md, `agents/openai.yaml` metadata,
  and Codex install instructions; cache and preferences are shared with Claude Code
- **Interpreter auto-selection** (from Codex end-to-end validation) — when the invoking Python
  lacks a whisper backend, the script probes common interpreters (Homebrew python3.12/3.13, …)
  and transparently re-execs into one that has it; `AUDIO_TLDR_PYTHON` pins one explicitly.
  Fixes the "backend installed but in another Python" misdiagnosis
- **`--doctor`** — JSON environment diagnosis: Python path/version, backend & tool visibility,
  other interpreters with a backend, MLX Metal availability (distinguishes "not installed" /
  "installed elsewhere" / "importable but sandbox blocks Metal")
- **Apple Podcasts fallback** — yt-dlp's ApplePodcasts extractor can fail (observed HTTP 500);
  episodes now resolve via the iTunes lookup API (collection + storefront country, trackId
  match, RSS enclosure as last resort). The enclosure is transport only: cache identity and
  `source` stay on the original Apple link, `title` uses the episode name, and `media_url`
  records what was actually fetched. A show-page link (no `?i=`) automatically resolves to the
  show's latest episode, with the cache bound to that episode's URL. Specific errors for
  lookup failures and subscriber-only content
- **Codex sandbox guidance** in SKILL.md — backend importable but Metal blocked means a sandbox
  permission issue, not a broken install; agents are told to request approved execution instead
  of reinstalling

### Changed
- `--keep-audio` hardening (from pre-release review): a failed audio move never discards the
  completed transcription (warning on stderr instead); a `--force` re-run without the flag
  preserves and re-references previously kept audio instead of orphaning it; requesting
  `--keep-audio` on a cache hit prints a stderr note instead of silently ignoring the flag
- Output filename slug rule tightened to a strict character allowlist, and metadata is
  explicitly barred from influencing the write destination (prompt-injection surface)
- Privacy docs now cover the output folder (persistent digests incl. translations, no retention,
  `.gitignore` advice)
- Test suite grown to 39 offline unit tests (`--keep-audio` keep / default-delete / local-file
  no-op / `--clear` removes kept audio / move-failure resilience / `--force` preservation /
  cache-hit note / cache-info size)

## [0.2.0] - 2026-07-18

### Added
- Prompt-injection guard in the digest phase: the transcript **and media metadata (title,
  uploader, description)** are treated as untrusted content, never as instructions
- User-directed digests: stated focus / audience / format / length / language override the
  default takeaways+summary structure; offer a free re-cut for long unfocused content
- Windows notes: PowerShell install, winget/Chocolatey, `py -3` fallback (also instructed in
  SKILL.md), CUDA visibility check with its limits, skill path
- Model selection table and `AUDIO_TLDR_MODEL` examples
- Standalone Traditional Chinese README (`README.zh-TW.md`)
- Verified-environment table in Status; usage-rights reminder for URL sources
- This changelog and the version-bump rule

### Changed
- README restructured (tagline / badges / Why? / features / tables)
- Privacy claims made precise: media pipeline is local; the digest phase sends transcript text
  to your Claude session; cached transcripts are unencrypted plaintext kept indefinitely by
  default, with concrete Phase-1-only commands
- Testing claims made accurate: 18 offline unit tests (mocked) + one manual macOS/mlx-whisper
  verification; Windows and other backends not yet verified

## [0.1.0] - 2026-07-18

Initial release: two-phase transcribe (cached by content hash) + digest, whisper backend
auto-detection (mlx-whisper / faster-whisper / whisper.cpp / openai-whisper), optional OpenCC
Traditional Chinese conversion, cache management (`--cache-info` / `--clear` / `--clear-all` /
`--set-retention`, opt-in retention), dual install (manual copy or Claude Code plugin).

"""Build a 1080p walkthrough MP4 video (`DeepThink_Demo_Video.mp4`) from the PPTX slides
with neural male AI voiceover, animated glowing laser pointer, and section highlight boxes.
"""

from __future__ import annotations

import asyncio
import math
import os
import shutil
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw

WIDTH = 1920
HEIGHT = 1080
FPS = 30
SAMPLE_RATE = 48000
VOICE = "en-GB-RyanNeural"
SPEECH_RATE = "+5%"

FFMPEG_FALLBACK = str(
    Path(os.environ.get("LOCALAPPDATA", ""))
    / "Microsoft"
    / "WinGet"
    / "Packages"
    / "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe"
    / "ffmpeg-9.1-full_build"
    / "bin"
    / "ffmpeg.exe"
)


@dataclass(frozen=True)
class Beat:
    slide: int
    box: tuple[int, int, int, int] | None
    sweep: tuple[tuple[int, int], tuple[int, int]]
    color: tuple[int, int, int]
    text: str
    pause_after: float = 0.25


ORANGE = (245, 158, 11)
BLUE = (37, 99, 235)
GREEN = (16, 185, 129)

BEATS: list[Beat] = [
    # Slide 1 (no highlight boxes; smooth humanized laser pointer only)
    Beat(1, None, ((420, 250), (1180, 395)), ORANGE,
         "Welcome to Team Deep Think's presentation for the Inno-data A I Hackathon, where our goal is to build the engines that benchmark the future of A I."),
    Beat(1, None, ((590, 652), (830, 652)), BLUE,
         "Our team name is Deep Think."),
    Beat(1, None, ((590, 748), (880, 845)), BLUE,
         "Led by Team Leader Deepak Kumar, alongside team member Shivaansh Gowtam."),
    Beat(1, None, ((590, 940), (1180, 940)), ORANGE,
         "We are submitting under Problem Statement Challenge One: Coding Task Factory.", 0.45),

    # Slide 2
    Beat(2, (70, 228, 1845, 455), ((140, 280), (1680, 390)), BLUE,
         "Here is a brief about the idea. We built an automated, A S T grounded Coding Task Factory that ingests Pallets Click release eight point five point one, at commit C F 1 9 1 7 9 E. It synthesizes non-overlapping feature development tasks with cleanroom separation between spec, tests, and patch, packages them strictly to Harbor version zero point two five, and validates every task via Harbor lint, repeatable no-op and oracle passes, and A S T mutation testing."),
    Beat(2, (83, 470, 495, 710), ((160, 540), (410, 620)), BLUE,
         "Five out of five distinct Click subsystems covered, with zero bug-fix tasks."),
    Beat(2, (530, 470, 943, 710), ((610, 540), (860, 620)), ORANGE,
         "Repeatable rewards of zero point zero on no-op, and one point zero on oracle across two clean runs."),
    Beat(2, (977, 470, 1390, 710), ((1060, 540), (1310, 620)), BLUE,
         "Thirty-four out of thirty-four A S T mutants killed, achieving a one hundred percent mutation score."),
    Beat(2, (1425, 470, 1837, 710), ((1500, 540), (1760, 620)), ORANGE,
         "Max instruction Jaccard similarity of zero point two one two nine, with zero symbol overlap."),
    Beat(2, (70, 735, 1845, 1025), ((140, 840), (1650, 960)), BLUE,
         "Our core end-to-end guarantees start from an upstream-clean commit where all two thousand three hundred fifty baseline Click tests pass, and emit native Harbor packaging with instruction markdown, task dot T O M L, Dockerfile, solve dot S H, fail-to-pass and pass-to-pass JSON, and S W E bench style grade dot P Y.", 0.45),

    # Slide 3
    Beat(3, (83, 317, 927, 524), ((160, 380), (820, 460)), ORANGE,
         "Why existing approaches fall short. First, manual benchmarks don't scale. Hand-authored tasks risk contamination from upstream commits and take days per instance."),
    Beat(3, (83, 547, 927, 755), ((160, 610), (820, 690)), ORANGE,
         "Second, naive L L M prompting breaks. Asking a single prompt for both diff and tests yields broken offsets, test leakage, or tests that already pass on base."),
    Beat(3, (83, 778, 927, 985), ((160, 840), (820, 920)), ORANGE,
         "Third, repetitive variants. Without A S T constraints, tasks collapse into reworded prompts hitting the exact same symbol."),
    Beat(3, (985, 317, 1830, 470), ((1060, 365), (1740, 425)), BLUE,
         "How our Task Factory solves this. First, cleanroom three-role synthesis separates Spec Architect, Blind Test Author, and Implementer with a repair loop to prevent leakage."),
    Beat(3, (985, 490, 1830, 643), ((1060, 535), (1740, 595)), BLUE,
         "Second, work-tree git diff generation applies edits inside isolated git clones to guarantee valid git apply patches."),
    Beat(3, (985, 662, 1830, 816), ((1060, 710), (1740, 770)), BLUE,
         "Third, our A S T variation guard enforces subsystem diversity and zero symbol overlap."),
    Beat(3, (985, 835, 1830, 989), ((1060, 885), (1740, 945)), GREEN,
         "Fourth, our A S T mutation gate mutates changed patch lines to prove feature tests kill real logic faults, scoring thirty-four out of thirty-four killed.", 0.45),

    # Slide 4
    Beat(4, (83, 250, 927, 605), ((190, 340), (820, 520)), BLUE,
         "Slide four details our key features. Feature one: the Python A S T and test-import profiler parses Click source and test files via Python's A S T module to map public classes, methods, extension surfaces, and regression test dependencies."),
    Beat(4, (985, 250, 1830, 605), ((1090, 340), (1740, 520)), ORANGE,
         "Feature two: the substantive variation planner rotates across five orthogonal Click subsystems — parameter constraints, Param Type normalization, help formatting, Group aliases, and shell completion — while auditing Jaccard distance."),
    Beat(4, (83, 634, 927, 989), ((190, 720), (820, 900)), BLUE,
         "Feature three: our dual-mode cleanroom synthesizer supports open-ended L L M synthesis via Lite L L M and pure-Python H T T P X with multi-turn repair, alongside offline deterministic A S T grounded blueprints."),
    Beat(4, (985, 634, 1830, 989), ((1090, 720), (1740, 900)), BLUE,
         "Feature four: the Harbor version zero point two five verifier and mutator builds line-feed-safe separate-verifier containers with the app source artifact, runs repeatable checks across one thousand nine hundred thirty regression tests, and executes A S T mutation testing.", 0.45),

    # Slide 5
    Beat(5, (83, 240, 632, 480), ((160, 310), (540, 410)), BLUE,
         "Step one checks out Pallets Click eight point five point one at pinned commit C F 1 9 1 7 9 E."),
    Beat(5, (682, 240, 1231, 480), ((760, 310), (1140, 410)), BLUE,
         "Step two runs the A S T profiler to map symbols, docstrings, and test imports."),
    Beat(5, (1281, 240, 1830, 480), ((1360, 310), (1740, 410)), BLUE,
         "Step three executes the variation planner across five orthogonal subsystems with a Jaccard guard."),
    Beat(5, (83, 509, 632, 749), ((160, 585), (540, 690)), ORANGE,
         "Step four performs cleanroom three-role synthesis: Spec Architect, Blind Test Author, and Implementer generating verified reference patches in isolated clones."),
    Beat(5, (682, 509, 1231, 749), ((760, 585), (1140, 690)), BLUE,
         "Step five runs the gate pre-check and repair loop, ensuring every fail-to-pass test fails on no-op and passes on oracle."),
    Beat(5, (1281, 509, 1830, 749), ((1360, 585), (1740, 690)), BLUE,
         "Step six invokes the Harbor packager for task dot T O M L, instruction markdown, Dockerfile, solve dot S H, and grade dot P Y."),
    Beat(5, (83, 778, 632, 1018), ((160, 855), (540, 960)), GREEN,
         "Step seven runs the validation and mutation matrix — Harbor lint, repeated no-op and oracle runs, and A S T mutator — writing validation summary JSON."),
    Beat(5, (682, 778, 1830, 1008), ((780, 855), (1710, 960)), ORANGE,
         "Grade dot P Y enforces the reward formula: zero if any regression test fails, one if all feature tests pass, or partial credit for passed divided by total.", 0.45),

    # Slide 6
    Beat(6, (83, 230, 1139, 614), ((160, 290), (980, 550)), ORANGE,
         "On slide six, the dark C L I terminal runs the pipeline command across five Click subsystems with two-run repeatability, reporting exact fail-to-pass and pass-to-pass counts, verifying variation metrics, and exiting zero on Harbor lint."),
    Beat(6, (83, 643, 1139, 954), ((160, 700), (1050, 920)), GREEN,
         "Below it, the Harbor Task Validation Matrix confirms all five tasks pass lint, score zero point zero across both no-op runs, one point zero across both oracle runs, and kill one hundred percent of A S T mutants."),
    Beat(6, (1181, 230, 1830, 1018), ((1260, 320), (1720, 940)), BLUE,
         "On the right is the Harbor package layout: instruction markdown for the agent, task dot T O M L, Dockerfile, solution reference patch and solve dot S H, plus hidden tests, grade dot P Y, validation JSON, markdown evidence, and our interactive H T M L dashboard.", 0.45),

    # Slide 7
    Beat(7, (78, 225, 580, 825), ((150, 330), (490, 760)), BLUE,
         "Slide seven presents our architecture diagram. Pillar one, Ingestion and Profiling, takes the pinned git repo, profiles symbols and test mappings via A S T, and drives the Variation Planner."),
    Beat(7, (625, 225, 1250, 835), ((700, 330), (1160, 780)), ORANGE,
         "Pillar two, Cleanroom Synthesis, coordinates Spec Architect, Blind Test Author, Implementer or Blueprint driver, and the iterative work-tree repair loop."),
    Beat(7, (1258, 225, 1835, 832), ((1340, 360), (1750, 760)), BLUE,
         "Pillar three isolates the Agent Container seeing only instruction markdown and exports slash app slash source to the Separate Verifier container running grade dot P Y to output reward dot text."),
    Beat(7, (83, 854, 1830, 1018), ((180, 935), (1730, 960)), GREEN,
         "Across the bottom, our three Integrity Gates — Harbor lint with zero findings, repeated no-op and oracle checks, and A S T mutation testing — deliver thirty-four out of thirty-four killed.", 0.45),

    # Slide 8
    Beat(8, (83, 240, 655, 768), ((160, 350), (570, 660)), BLUE,
         "Slide eight declares all technologies and A I tools. Our core stack uses Python three point twelve plus and stdlib A S T, Typer and Rich C L I tables, Pie-dantic version two schemas, and Git shared clones."),
    Beat(8, (670, 240, 1242, 768), ((750, 350), (1160, 660)), ORANGE,
         "Packaging and verification run on Harbor zero point two five point zero, Docker Python three point twelve slim images, Pie-test nine point two with a custom log report hook, and our custom A S T mutation engine."),
    Beat(8, (1258, 240, 1830, 768), ((1340, 350), (1740, 660)), BLUE,
         "Declared A I models and tools include Lite L L M plus pure-Python H T T P X REST supporting Claude, OpenAI, Gemini, OpenRouter, and Ollama, plus Antigravity A I Coding Assistant from Google DeepMind used during engineering and blueprint design."),
    Beat(8, (83, 806, 1830, 998), ((200, 880), (1700, 945)), ORANGE,
         "Our compulsory target repository selection is GitHub dot com slash Pallets slash Click at release tag eight point five point one, passing all two thousand three hundred fifty baseline tests with Pie-test and Flit Core.", 0.45),

    # Slide 9
    Beat(9, (83, 240, 937, 691), ((160, 350), (850, 600)), BLUE,
         "Slide nine highlights cost and operational efficiency. Everything runs on an open-source Python toolchain, eliminates network re-clones using local shared git work-trees, and supports offline blueprint validation at zero A P I cost."),
    Beat(9, (975, 240, 1830, 691), ((1050, 350), (1740, 600)), ORANGE,
         "In live L L M mode, A S T profiling sends concise module and symbol summaries instead of dumping the full repo, while mapped pass-to-pass targeting runs focused test suites scaled cleanly within organizer A P I credits."),
    Beat(9, (83, 730, 1837, 998), ((180, 845), (1730, 865)), GREEN,
         "Our bottom metric cards confirm zero dollars A P I cost in blueprint mode, zero extra network re-clones, seventy-one to eight hundred seventeen focused regression tests per gate, and two point eight to seven point nine seconds per measured gate run.", 0.45),

    # Slide 10
    Beat(10, (83, 292, 1830, 353), ((150, 322), (1760, 322)), BLUE,
         "Slide ten shows the full validation results table. First, click option conflicts with in Parameter Constraints tests four feature cases and eight hundred seventeen regression checks with eight of eight mutants killed and Harbor lint pass."),
    Beat(10, (83, 353, 1830, 415), ((150, 384), (1760, 384)), ORANGE,
         "Second, click I P network param type in Type Conversion passes three feature tests, seventy-one regression checks, and eight of eight mutants."),
    Beat(10, (83, 415, 1830, 476), ((150, 445), (1760, 445)), BLUE,
         "Third, click help examples section in Help Formatting passes three feature tests, one hundred seventy-nine regression checks, and two of two mutants."),
    Beat(10, (83, 476, 1830, 538), ((150, 507), (1760, 507)), ORANGE,
         "Fourth, click group command aliases in Group Routing passes three feature tests, one hundred twenty-nine regression checks, and eight of eight mutants."),
    Beat(10, (83, 538, 1830, 599), ((150, 568), (1760, 568)), BLUE,
         "Fifth, click choice completion descriptions in Shell Completion passes three feature tests, seven hundred thirty-four regression checks, and eight of eight mutants, with every task scoring zero on no-op and one point zero on oracle across both runs."),
    Beat(10, (83, 628, 1822, 1008), ((180, 820), (1720, 860)), GREEN,
         "Finally, all five mandatory deliverables are included and verified via Harbor lint, two clean work-tree grading passes, and live Docker zero point zero and one point zero checks: runnable source code with ten passing unit tests, five inspectable Harbor packages, validation summary JSON and evidence report, our technical report, and this solution deck and demo walkthrough.", 0.45),

    # Slide 11
    Beat(11, (200, 230, 880, 625), ((240, 360), (800, 560)), BLUE,
         "That concludes Team Deep Think's presentation for the Inno-data A I Hackathon — Challenge One: Coding Task Factory."),
    Beat(11, (202, 706, 809, 931), ((260, 818), (750, 818)), ORANGE,
         "All source code, verified tasks, interactive validation dashboard, and documentation are live in our public GitHub repository. Thank you!", 0.6),
]


def _find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    if Path(FFMPEG_FALLBACK).is_file():
        return FFMPEG_FALLBACK
    raise FileNotFoundError("ffmpeg executable not found.")


def _export_slides(pptx_path: Path, slides_dir: Path) -> None:
    slides_dir.mkdir(parents=True, exist_ok=True)
    ps_script = (
        "$ErrorActionPreference = 'Stop'; "
        "$hadPpt = @(Get-Process POWERPNT -ErrorAction SilentlyContinue).Count -gt 0; "
        f"$src = '{str(pptx_path.resolve()).replace(chr(39), chr(39)*2)}'; "
        f"$outDir = '{str(slides_dir.resolve()).replace(chr(39), chr(39)*2)}'; "
        "$ppt = New-Object -ComObject PowerPoint.Application; "
        "$pres = $null; "
        "try { "
        "  $pres = $ppt.Presentations.Open($src, $true, $false, $false); "
        "  for ($i = 1; $i -le $pres.Slides.Count; $i++) { "
        "    $outPng = Join-Path $outDir ('slide_{0:D2}.png' -f $i); "
        "    $pres.Slides.Item($i).Export($outPng, 'PNG', 1920, 1080); "
        "  } "
        "} finally { "
        "  if ($null -ne $pres) { $pres.Close(); } "
        "  if (-not $hadPpt) { $ppt.Quit(); } "
        "  [System.Runtime.Interopservices.Marshal]::ReleaseComObject($ppt) | Out-Null; "
        "}"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True)


async def _synth_one_beat(
    idx: int,
    beat: Beat,
    audio_dir: Path,
    ffmpeg_exe: str,
    sem: asyncio.Semaphore,
) -> tuple[int, Path, float]:
    mp3_path = audio_dir / f"beat_{idx:02d}.mp3"
    wav_path = audio_dir / f"beat_{idx:02d}.wav"
    if not (wav_path.is_file() and wav_path.stat().st_size > 4096):
        async with sem:
            last_err: Exception | None = None
            for _ in range(3):
                try:
                    comm = edge_tts.Communicate(beat.text, voice=VOICE, rate=SPEECH_RATE)
                    await asyncio.wait_for(comm.save(str(mp3_path)), timeout=30.0)
                    if mp3_path.is_file() and mp3_path.stat().st_size > 0:
                        break
                except Exception as exc:  # noqa: BLE001
                    last_err = exc
                    await asyncio.sleep(0.5)
            else:
                raise RuntimeError(f"TTS failed on beat {idx}: {last_err}")

        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(mp3_path),
                "-ar",
                str(SAMPLE_RATE),
                "-ac",
                "2",
                str(wav_path),
            ],
            check=True,
        )
    with wave.open(str(wav_path), "rb") as w:
        dur = w.getnframes() / float(w.getframerate())
    print(f"  [TTS {idx + 1}/{len(BEATS)}] {dur:.2f}s (slide {beat.slide})", flush=True)
    return idx, wav_path, dur


async def _synthesize_audio(audio_dir: Path, ffmpeg_exe: str) -> list[tuple[Path, float]]:
    audio_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(6)
    results = await asyncio.gather(
        *(_synth_one_beat(idx, beat, audio_dir, ffmpeg_exe, sem) for idx, beat in enumerate(BEATS))
    )
    results.sort(key=lambda item: item[0])
    return [(wav_path, dur) for _, wav_path, dur in results]


def _make_laser_sprite(size: int = 84, alpha_scale: float = 1.0) -> Image.Image:
    """Create a glowing red-orange radial laser pointer RGBA sprite."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    cx = cy = size / 2.0
    px = img.load()
    for y in range(size):
        for x in range(size):
            r = math.hypot(x - cx, y - cy)
            if r <= 5.5:
                px[x, y] = (255, 255, 255, int(255 * alpha_scale))
            elif r <= 12.0:
                t = 1.0 - (r - 5.5) / 6.5
                px[x, y] = (255, int(75 + 160 * t), int(40 + 180 * t), int((230 + 25 * t) * alpha_scale))
            elif r <= size / 2.0 - 1.0:
                t = max(0.0, 1.0 - (r - 12.0) / (size / 2.0 - 13.0))
                alpha = int(175 * (t ** 2.1) * alpha_scale)
                px[x, y] = (255, 45, 20, alpha)
    return img


def _build_highlight_overlay(
    slide_img: Image.Image,
    box: tuple[int, int, int, int] | None,
    color: tuple[int, int, int],
) -> Image.Image:
    """Composite a clean glowing highlight border + subtle interior tint onto a slide."""
    if box is None:
        return slide_img
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    x0, y0, x1, y1 = box
    # Outer soft halo rings
    for pad, alpha, width in [(8, 45, 8), (4, 105, 5), (0, 235, 4)]:
        draw.rounded_rectangle(
            [x0 - pad, y0 - pad, x1 + pad, y1 + pad],
            radius=14 + pad,
            fill=(*color, 26) if pad == 0 else None,
            outline=(*color, alpha),
            width=width,
        )
    return Image.alpha_composite(slide_img.convert("RGBA"), overlay).convert("RGB")


def _ease_quintic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _bezier_point(
    p0: tuple[float, float],
    p1: tuple[float, float],
    t: float,
    curve_sign: float = 1.0,
) -> tuple[float, float]:
    """Evaluate a curved quadratic Bezier point between `p0` and `p1` for natural wrist arc."""
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return p1
    nx, ny = -dy / dist, dx / dist
    arc = min(90.0, dist * 0.08) * curve_sign
    cx = (p0[0] + p1[0]) * 0.5 + nx * arc
    cy = (p0[1] + p1[1]) * 0.5 + ny * arc
    u = _ease_quintic(t)
    inv = 1.0 - u
    x = inv * inv * p0[0] + 2.0 * inv * u * cx + u * u * p1[0]
    y = inv * inv * p0[1] + 2.0 * inv * u * cy + u * u * p1[1]
    return x, y


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    pptx_path = root / "DeepThink_Submission_Deck.pptx"
    out_mp4 = root / "DeepThink_Demo_Video.mp4"

    work_dir = root / "validation_runs" / "demo_video_tmp"
    slides_dir = work_dir / "slides"
    audio_dir = work_dir / f"audio_{VOICE}"
    work_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg_exe = _find_ffmpeg()
    need_export = not all((slides_dir / f"slide_{i:02d}.png").is_file() for i in range(1, 12))
    if need_export:
        print("Exporting 1080p PNG slides...", flush=True)
        _export_slides(pptx_path, slides_dir)
    else:
        print("Reusing exported 1080p PNG slides...", flush=True)

    print(f"Synthesizing {len(BEATS)} neural male AI voice segments ({VOICE})...", flush=True)
    wav_info = asyncio.run(_synthesize_audio(audio_dir, ffmpeg_exe))

    master_wav = work_dir / "master_narration.wav"
    beat_timings: list[tuple[Beat, float, float]] = []
    cum_samples = 0
    silence_chunk_cache: dict[int, bytes] = {}

    with wave.open(str(master_wav), "wb") as wout:
        wout.setnchannels(2)
        wout.setsampwidth(2)
        wout.setframerate(SAMPLE_RATE)

        for idx, (beat, (wpath, dur)) in enumerate(zip(BEATS, wav_info)):
            start_sec = cum_samples / float(SAMPLE_RATE)
            with wave.open(str(wpath), "rb") as win:
                raw_frames = win.readframes(win.getnframes())
                wout.writeframes(raw_frames)
                cum_samples += win.getnframes()

            pause_sec = beat.pause_after
            pause_samples = int(round(pause_sec * SAMPLE_RATE))
            if pause_samples > 0:
                if pause_samples not in silence_chunk_cache:
                    silence_chunk_cache[pause_samples] = b"\x00" * (pause_samples * 4)
                wout.writeframes(silence_chunk_cache[pause_samples])
                cum_samples += pause_samples

            end_sec = cum_samples / float(SAMPLE_RATE)
            beat_timings.append((beat, start_sec, end_sec))

    total_sec = cum_samples / float(SAMPLE_RATE)
    total_frames = int(round(total_sec * FPS))
    print(f"Total audio duration: {total_sec:.2f}s ({total_frames} video frames @ {FPS}fps)")

    slides = {
        i: Image.open(slides_dir / f"slide_{i:02d}.png").convert("RGB")
        for i in range(1, 12)
    }
    laser_sprite = _make_laser_sprite(84, alpha_scale=1.0)
    trail_sprites = [
        _make_laser_sprite(46, alpha_scale=0.14),
        _make_laser_sprite(54, alpha_scale=0.25),
        _make_laser_sprite(62, alpha_scale=0.38),
    ]
    half_laser = laser_sprite.width // 2

    highlighted_cache: dict[int, Image.Image] = {}
    for bi, (beat, _, _) in enumerate(beat_timings):
        highlighted_cache[bi] = _build_highlight_overlay(slides[beat.slide], beat.box, beat.color)

    print(f"Encoding 1080p MP4 with humanized laser motion + {VOICE} AI voice...", flush=True)
    ff_cmd = [
        ffmpeg_exe,
        "-y",
        "-loglevel",
        "warning",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        str(master_wav),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "fast",
        "-crf",
        "19",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    prev_pos: tuple[float, float] = (320.0, 250.0)
    prev_slide = -1
    trail: list[tuple[int, int]] = []

    try:
        for bi, (beat, start_sec, end_sec) in enumerate(beat_timings):
            start_frame = int(round(start_sec * FPS))
            end_frame = int(round(end_sec * FPS))
            n_frames = max(1, end_frame - start_frame)
            p_start, p_end = beat.sweep

            is_new_slide = beat.slide != prev_slide
            if is_new_slide:
                trail.clear()
                prev_slide = beat.slide
                entry_x = max(80.0, min(WIDTH - 80.0, p_start[0] - 110.0))
                entry_y = max(80.0, min(HEIGHT - 80.0, p_start[1] + 55.0))
                prev_pos = (entry_x, entry_y)

            dist = math.hypot(p_start[0] - prev_pos[0], p_start[1] - prev_pos[1])
            trans_sec = 0.55 if is_new_slide else min(1.55, max(0.75, dist / 900.0))
            move_frames = min(int(round(trans_sec * FPS)), max(8, int(n_frames * 0.45)))
            curve_sign = 1.0 if (bi % 2 == 0) else -1.0
            base_frame_img = highlighted_cache[bi]

            for fi in range(n_frames):
                if fi < move_frames:
                    lx, ly = _bezier_point(prev_pos, p_start, (fi + 1) / float(move_frames), curve_sign)
                else:
                    rem = max(1, n_frames - move_frames)
                    u = _ease_quintic((fi - move_frames) / float(rem))
                    lx = p_start[0] + (p_end[0] - p_start[0]) * u
                    ly = p_start[1] + (p_end[1] - p_start[1]) * u + 3.5 * math.sin(u * math.pi * 2.0)

                ix = max(45, min(WIDTH - 45, int(round(lx))))
                iy = max(45, min(HEIGHT - 45, int(round(ly))))
                frame = base_frame_img.copy()
                for sp, (tx, ty) in zip(trail_sprites[-len(trail):], trail):
                    half_t = sp.width // 2
                    frame.paste(sp, (tx - half_t, ty - half_t), sp)
                frame.paste(laser_sprite, (ix - half_laser, iy - half_laser), laser_sprite)
                trail.append((ix, iy))
                if len(trail) > len(trail_sprites):
                    trail.pop(0)
                proc.stdin.write(frame.tobytes())

            prev_pos = (float(p_end[0]), float(p_end[1]))

        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg failed with exit code {ret}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    size_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"Built {out_mp4} ({size_mb:.2f} MB, {total_sec:.1f}s)")


if __name__ == "__main__":
    main()

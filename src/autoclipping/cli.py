"""AutoClipping Tool command line interface."""

from __future__ import annotations

import importlib.metadata
import json
import os
import shutil
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from . import __version__
from .config import (
    CONFIG_DIR,
    DATA_DIR,
    FACE_MODEL_PATH,
    FEEDBACK_DIR,
    FONT_PATH,
    JOBS_DIR,
    OUTPUT_DIR,
    ensure_dirs,
    load_config,
)
from .ffmpeg import FFmpegError, binary
from .ffmpeg import run as ffmpeg_run

app = typer.Typer(
    name="autoclipping",
    help="AutoClipping Tool: local, review-first AI clipping pipeline.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"autoclipping {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show version and exit.",
    ),
) -> None:
    """AutoClipping Tool: long video to review-ready vertical clips."""


def _need(name: str) -> tuple[bool, str]:
    path = shutil.which(name)
    return (bool(path), path or "not found")


def _module_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "missing"


def _job_or_exit(job: str):
    from .jobs import load_job

    try:
        return load_job(job)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc


def _display(path) -> str:
    """Show container paths as project-relative host paths."""
    value = str(path)
    return value.replace("/app/", "")


def _campaign_for(job, override: str | None = None):
    from .brief import campaign_for_job, load_campaign

    campaign = load_campaign(override) if override else campaign_for_job(job)
    if override and campaign is None:
        raise typer.BadParameter(f"campaign not found: {override}")
    return campaign


def _config_for(job, campaign, min_duration=None, max_duration=None, target_duration=None):
    from .brief import with_overrides

    return with_overrides(
        load_config(),
        campaign,
        min_duration=min_duration,
        max_duration=max_duration,
        target_duration=target_duration,
    )


@app.command()
def doctor() -> None:
    """Check the container: binaries, dependencies, assets, directories and disk."""
    ensure_dirs()
    rows: list[tuple[str, bool, str]] = []

    for name in ("ffmpeg", "ffprobe"):
        ok, detail = _need(name)
        rows.append((name, ok, detail))

    python_ok = sys.version_info[:2] == (3, 12)
    rows.append(("python", python_ok, sys.version.split()[0]))

    for module in (
        "faster-whisper",
        "opencv-python-headless",
        "numpy",
        "Pillow",
        "typer",
        "rich",
        "pydantic",
        "PyYAML",
    ):
        version = _module_version(module)
        rows.append((module, version != "missing", version))

    rows.append(("font", FONT_PATH.exists(), str(FONT_PATH)))
    rows.append(("face model", FACE_MODEL_PATH.exists(), str(FACE_MODEL_PATH)))

    for label, directory, needs_write in (
        ("data dir", DATA_DIR, True),
        ("jobs dir", JOBS_DIR, True),
        ("output dir", OUTPUT_DIR, True),
        ("config dir", CONFIG_DIR, False),
        ("feedback dir", FEEDBACK_DIR, True),
    ):
        usable = False
        detail = str(directory)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            if needs_write:
                probe = directory / ".write-test"
                probe.write_text("ok", encoding="utf-8")
                probe.unlink()
            else:
                if not directory.is_dir() or not os.access(directory, os.R_OK):
                    raise OSError("not readable")
            usable = True
        except OSError as exc:
            detail = f"{directory} ({exc})"
        rows.append((label, usable, detail))

    try:
        free_gb = shutil.disk_usage(JOBS_DIR).free / (1024**3)
        rows.append(("disk free", free_gb >= load_config().qc.min_disk_gb, f"{free_gb:.1f} GB"))
    except OSError as exc:
        rows.append(("disk free", False, str(exc)))

    try:
        filters = ffmpeg_run([binary("ffmpeg"), "-hide_banner", "-filters"]).stdout or ""
        for filt in ("ass", "ebur128", "blackdetect", "silencedetect", "crop", "scale", "loudnorm"):
            rows.append((f"ffmpeg {filt}", filt in filters, "available" if filt in filters else "missing"))
    except FFmpegError as exc:
        rows.append(("ffmpeg filters", False, str(exc)))

    table = Table(title="AutoClipping Tool doctor")
    table.add_column("Check")
    table.add_column("Status")
    table.add_column("Detail", overflow="fold")
    failed = 0
    for name, ok, detail in rows:
        if not ok:
            failed += 1
        table.add_row(name, "[green]ok[/green]" if ok else "[red]FAIL[/red]", detail)
    console.print(table)

    if failed:
        console.print(f"\n[red]{failed} check(s) failed.[/red]")
        raise typer.Exit(code=1)
    console.print("\n[green]All checks passed.[/green]")


@app.command()
def studio(
    video: str | None = typer.Argument(None, help="Video file or folder; omit to auto-detect in the current directory"),
    workspace: str | None = typer.Option(None, "--workspace", "-w", help="Workspace folder (default: <video>_autoclipping)"),
    model: str | None = typer.Option(None, "--model", help="faster-whisper model (default: small.en)"),
) -> None:
    """Guided, directory-first studio: probe, transcribe, analyze, review, hooks, FableCut."""
    from .studio import run_studio

    try:
        run_studio(video, workspace, model)
    except KeyboardInterrupt:
        console.print("Stopped.")
    except Exception as exc:
        console.print(f"[red]studio failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

@app.command()
def ingest(
    source: str = typer.Option(..., "--source", "-s", help="Path under data/ (e.g. /data/sample.mp4)"),
    campaign: str | None = typer.Option(None, "--campaign", "-c", help="Campaign YAML"),
    hash_source: bool = typer.Option(False, "--hash", help="Compute source SHA-256"),
) -> None:
    """Probe a source, extract audio and create a job."""
    from .ingest import ingest as do_ingest

    try:
        job = do_ingest(source, campaign, hash_source=hash_source)
    except Exception as exc:
        console.print(f"[red]ingest failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]job created:[/green] {job.id}")
    console.print(f"source: {job.data['source']['path']}")
    console.print(f"duration: {job.data['source']['duration']:.1f}s  size: {job.data['source']['width']}x{job.data['source']['height']}")
    console.print(f"next: ./scripts/autoclipping.sh transcribe {job.id}")


@app.command()
def transcribe(
    job: str,
    model: str | None = typer.Option(None, "--model", help="faster-whisper model (default: small.en)"),
    language: str | None = typer.Option(None, "--language", help="Language code (default: en)"),
    force: bool = typer.Option(False, "--force"),
) -> None:
    """Transcribe the job audio with word timestamps."""
    from .transcribe import transcribe as do_transcribe

    loaded = _job_or_exit(job)
    campaign = _campaign_for(loaded)
    cfg = _config_for(loaded, campaign)
    try:
        transcript = do_transcribe(loaded, cfg.transcribe, model_name=model, language=language, force=force)
    except Exception as exc:
        console.print(f"[red]transcribe failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(
        f"[green]transcribed:[/green] {len(transcript.get('segments', []))} segments, "
        f"{len(transcript.get('words', []))} words"
    )


@app.command()
def analyze(
    job: str,
    top: int | None = typer.Option(None, "--top", help="Candidate pool size"),
    min_duration: float | None = typer.Option(None, "--min-duration"),
    max_duration: float | None = typer.Option(None, "--max-duration"),
    target_duration: float | None = typer.Option(None, "--target-duration"),
    campaign: str | None = typer.Option(None, "--campaign", "-c"),
    focus: str = typer.Option(
        "",
        "--focus",
        "--context",
        help="Optional Jev focus, e.g. 'hot takes, personal story'; blank = default",
    ),
    force: bool = typer.Option(False, "--force"),
) -> None:
    """Build and score candidate windows with Jev."""
    from .analyze import analyze as do_analyze

    loaded = _job_or_exit(job)
    camp = _campaign_for(loaded, campaign)
    cfg = _config_for(loaded, camp, min_duration, max_duration, target_duration)
    if top:
        cfg.analyze.top_n = top
    try:
        candidates, path = do_analyze(loaded, cfg, focus=focus, force=force)
    except Exception as exc:
        console.print(f"[red]analyze failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]candidates:[/green] {len(candidates)} -> {path}")
    console.print(f"transcript review: {loaded.path / 'candidates.md'}")
    console.print(f"frame sheet:       {loaded.path / 'candidates_sheet.jpg'}")
    console.print(f"next: ./scripts/autoclipping.sh preview {loaded.id}")


@app.command()
def preview(
    job: str,
    top: int | None = typer.Option(None, "--top", help="How many candidates to preview"),
    force: bool = typer.Option(False, "--force"),
) -> None:
    """Render low-res previews and a static review gallery."""
    from .preview import render_previews

    loaded = _job_or_exit(job)
    cfg = _config_for(loaded, _campaign_for(loaded))
    try:
        gallery = render_previews(loaded, cfg, top_n=top, force=force)
    except Exception as exc:
        console.print(f"[red]preview failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]previews:[/green] {_display(gallery)}")
    console.print(f"open: {_display(gallery)}")


@app.command()
def review(
    job: str,
    mode: str = typer.Option("both", "--mode", help="transcript | preview | both"),
) -> None:
    """Print the candidate list and review artifact paths."""
    loaded = _job_or_exit(job)
    candidates_path = loaded.path / "candidates.json"
    if not candidates_path.exists():
        console.print("[red]no candidates yet; run analyze first[/red]")
        raise typer.Exit(code=1)
    payload = json.loads(candidates_path.read_text(encoding="utf-8"))
    table = Table(title=f"Candidates — {loaded.id}")
    table.add_column("ID")
    table.add_column("Time")
    table.add_column("Dur")
    table.add_column("Score")
    table.add_column("Moment")
    table.add_column("Keep")
    table.add_column("First line", overflow="fold")
    for c in payload.get("candidates", []):
        total = c.get("scores", {}).get("total", 0)
        table.add_row(
            c["id"],
            f"{_tc(c['start'])}–{_tc(c['end'])}",
            f"{c.get('duration', 0):.1f}s",
            f"{total:.2f}",
            c.get("moment", ""),
            f"{float(c.get('keep', 0)):.2f}",
            c.get("first_sentence", "")[:110],
        )
    console.print(table)
    console.print(f"transcript: {_display(loaded.path / 'candidates.md')}")
    if (loaded.path / "candidates_sheet.jpg").exists():
        console.print(f"frame sheet: {_display(loaded.path / 'candidates_sheet.jpg')}")
    if mode in {"preview", "both"}:
        gallery = loaded.path / "previews" / "index.html"
        console.print(f"gallery: {_display(gallery)}" if gallery.exists() else "gallery: not rendered yet (run preview)")
    console.print(f"select: ./scripts/autoclipping.sh select {loaded.id} --ids c001,c004 --rationale \"...\"")


@app.command()
def select(
    job: str,
    ids: str | None = typer.Option(None, "--ids", help="Comma-separated candidate ids"),
    auto: bool = typer.Option(False, "--auto", help="Baseline only: select top candidates without user input"),
    count: int | None = typer.Option(None, "--count", help="How many for --auto"),
    rationale: str = typer.Option("", "--rationale", help="One-line reason for the selection"),
    tags: str = typer.Option("", "--tags", help="Comma-separated tags, e.g. strong_claim,story"),
    reject: str | None = typer.Option(None, "--reject", help="Comma-separated candidate ids to log as rejected"),
) -> None:
    """Record the user's candidate choice (or an explicit --auto baseline)."""
    loaded = _job_or_exit(job)
    candidates_path = loaded.path / "candidates.json"
    if not candidates_path.exists():
        console.print("[red]no candidates yet; run analyze first[/red]")
        raise typer.Exit(code=1)
    payload = json.loads(candidates_path.read_text(encoding="utf-8"))
    candidates = payload.get("candidates", [])
    by_id = {c["id"]: c for c in candidates}
    cfg = load_config()
    if not auto and not ids:
        console.print("[red]pass --ids (user choice) or --auto (baseline only)[/red]")
        raise typer.Exit(code=1)
    if auto:
        selected = candidates[: count or min(5, cfg.selection.recommend_max)]
        selected_by = "agent"
    else:
        selected_ids = [value.strip() for value in str(ids).split(",") if value.strip()]
        selected = [by_id[value] for value in selected_ids if value in by_id]
        missing = [value for value in selected_ids if value not in by_id]
        if missing:
            console.print(f"[red]unknown ids: {', '.join(missing)}[/red]")
            raise typer.Exit(code=1)
        selected_by = "user"
    if not selected:
        console.print("[red]no valid candidate ids[/red]")
        raise typer.Exit(code=1)

    tag_list = [value.strip() for value in tags.split(",") if value.strip()]
    entries = []
    for candidate in selected:
        predicted = round(float(candidate.get("scores", {}).get("total", 0)) * 30, 1)
        entries.append(
            {
                "id": candidate["id"],
                "user_decision": "selected",
                "recommended": float(candidate.get("keep", 0)) >= 0.5,
                "prefilter_score": candidate.get("scores", {}).get("total", 0),
                "viral_rubric": None,
                "rationale": rationale,
                "tags": tag_list,
                "hook_text": str(candidate.get("hook") or ""),
                "hook": {"text": str(candidate.get("hook") or ""), "persist": True},
                "predicted_viral_score": predicted,
            }
        )
    selection = {"job_id": loaded.id, "selected_by": selected_by, "clips": entries}
    selection_path = loaded.path / "selection.json"
    selection_path.write_text(json.dumps(selection, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    loaded.data["artifacts"]["selection"] = "selection.json"
    loaded.save()

    from .feedback import append as append_feedback

    for candidate in selected:
        append_feedback(
            job_id=loaded.id,
            clip_id=candidate["id"],
            decision="selected",
            reason=rationale,
            tags=tag_list,
            predicted=round(float(candidate.get("scores", {}).get("total", 0)) * 30, 1),
        )
    if reject:
        for clip_id in [value.strip() for value in reject.split(",") if value.strip()]:
            if clip_id in by_id:
                append_feedback(
                    job_id=loaded.id,
                    clip_id=clip_id,
                    decision="rejected",
                    reason=rationale or "rejected by user",
                    tags=tag_list,
                )

    _write_review_md(loaded, selected, selection, rationale)
    loaded.stage("review", "done", selected_by=selected_by, selected=len(selected))
    console.print(f"[green]selection written:[/green] {selection_path}")
    for entry in entries:
        console.print(f"  {entry['id']}  {entry.get('hook_text', '')}")
    console.print(f"next: ./scripts/autoclipping.sh render {loaded.id}")


def _write_review_md(job, selected, selection, rationale: str) -> None:
    lines = [
        f"# Review — {job.id}",
        "",
        f"Selected by: **{selection.get('selected_by')}**  ",
        f"Clip count: **{len(selected)}**  ",
        f"Rationale: {rationale or '_no rationale provided_'}",
        "",
        "| ID | Time | Duration | Score | Moment | Keep | Hook | Why |",
        "|---|---|---:|---:|---|---:|---|---|",
    ]
    chosen = {str(item.get("id")): item for item in selection.get("clips", [])}
    for c in selected:
        hook = str(chosen.get(str(c["id"]), {}).get("hook_text") or c.get("hook", ""))
        lines.append(
            f"| {c['id']} | {_tc(c['start'])}–{_tc(c['end'])} | {c.get('duration', 0):.1f}s | "
            f"{c.get('scores', {}).get('total', 0):.2f} | {c.get('moment', '')} | "
            f"{float(c.get('keep', 0)):.2f} | {hook} | {'; '.join(c.get('why', []))} |"
        )
    lines.extend(
        [
            "",
            "## Next",
            "",
            "- Render exactly these IDs.",
            "- Check `qc_summary.md` and the per-clip contact sheets.",
            "- Edit `posting.csv` before posting; nothing is uploaded by AutoClipping Tool.",
            "",
        ]
    )
    (job.path / "review.md").write_text("\n".join(lines), encoding="utf-8")


@app.command()
def render(
    job: str,
    selection: str | None = typer.Option(None, "--selection", help="Path to selection.json"),
    campaign: str | None = typer.Option(None, "--campaign", "-c"),
    force: bool = typer.Option(False, "--force"),
) -> None:
    """Render exactly the selected clips."""
    from .render.compose import render_selected

    loaded = _job_or_exit(job)
    camp = _campaign_for(loaded, campaign)
    cfg = _config_for(loaded, camp)
    selection_path = Path(selection) if selection else loaded.path / "selection.json"
    try:
        outputs = render_selected(loaded, cfg, selection_path, force=force)
    except Exception as exc:
        console.print(f"[red]render failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]rendered {len(outputs)} clips[/green]")
    for output in outputs:
        console.print(_display(output))


@app.command()
def qc(
    job: str,
    campaign: str | None = typer.Option(None, "--campaign", "-c"),
) -> None:
    """Run technical QC on the selected clips."""
    from .qc import qc_job

    loaded = _job_or_exit(job)
    camp = _campaign_for(loaded, campaign)
    cfg = _config_for(loaded, camp)
    try:
        payload = qc_job(loaded, cfg, camp)
    except Exception as exc:
        console.print(f"[red]qc failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    table = Table(title=f"QC — {loaded.id} ({payload['status']})")
    table.add_column("Clip")
    table.add_column("Status")
    table.add_column("Warnings", overflow="fold")
    for result in payload["clips"]:
        table.add_row(result["clip_id"], result["status"], "; ".join(result.get("warnings", [])))
    console.print(table)
    if payload["status"] == "fail":
        raise typer.Exit(code=1)


@app.command()
def post(
    job: str,
    campaign: str | None = typer.Option(None, "--campaign", "-c"),
) -> None:
    """Generate posting.csv for human review. Never uploads."""
    from .posting import generate_posting

    loaded = _job_or_exit(job)
    camp = _campaign_for(loaded, campaign)
    if camp is None:
        console.print("[red]campaign required; pass --campaign config/campaigns/example.yaml[/red]")
        raise typer.Exit(code=1)
    try:
        output = generate_posting(loaded, camp)
    except Exception as exc:
        console.print(f"[red]post failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]posting manifest:[/green] {_display(output)}")
    console.print("status is needs_review; AutoClipping Tool does not upload.")


feedback_app = typer.Typer(help="Selection feedback used to calibrate the viral rubric.")
app.add_typer(feedback_app, name="feedback")


@feedback_app.command("add")
def feedback_add(
    job: str,
    clip: str,
    decision: str = typer.Option(..., "--decision", help="selected | rejected"),
    reason: str = typer.Option("", "--reason"),
    tags: str = typer.Option("", "--tags"),
    predicted: float | None = typer.Option(None, "--predicted"),
    actual_views: int | None = typer.Option(None, "--actual-views"),
    platform: str | None = typer.Option(None, "--platform"),
) -> None:
    """Append a selection/rejection reason to feedback.jsonl."""
    from .feedback import append

    tag_list = [value.strip() for value in tags.split(",") if value.strip()]
    entry = append(
        job_id=job,
        clip_id=clip,
        decision=decision,
        reason=reason,
        tags=tag_list,
        predicted=predicted,
        actual_views=actual_views,
        platform=platform,
    )
    console.print(json.dumps(entry, ensure_ascii=False))


@feedback_app.command("report")
def feedback_report() -> None:
    """Summarize feedback and predicted-vs-actual error."""
    from .feedback import report

    data = report()
    console.print(json.dumps(data, indent=2, ensure_ascii=False))


@app.command()
def run(
    source: str = typer.Option(..., "--source", "-s"),
    campaign: str | None = typer.Option(None, "--campaign", "-c"),
    model: str | None = typer.Option(None, "--model"),
    top: int | None = typer.Option(None, "--top"),
    auto: bool = typer.Option(False, "--auto", help="Baseline only: select top clips and render without user input"),
    count: int | None = typer.Option(None, "--count", help="How many clips for --auto"),
    focus: str = typer.Option(
        "",
        "--focus",
        "--context",
        help="Optional Jev focus, e.g. 'hot takes, personal story'; blank = default",
    ),
) -> None:
    """Ingest, transcribe, analyze and preview; stop for user selection unless --auto."""
    from .analyze import analyze as do_analyze
    from .ingest import ingest as do_ingest
    from .posting import generate_posting
    from .preview import render_previews
    from .qc import qc_job
    from .render.compose import render_selected
    from .transcribe import transcribe as do_transcribe

    try:
        job = do_ingest(source, campaign)
        console.print(f"[green]job:[/green] {job.id}")
        camp = _campaign_for(job)
        cfg = _config_for(job, camp)
        do_transcribe(job, cfg.transcribe, model_name=model)
        if top:
            cfg.analyze.top_n = top
        candidates, _ = do_analyze(job, cfg, focus=focus)
        gallery = render_previews(job, cfg, top_n=cfg.selection.preview_top_n)
        console.print(f"[green]candidates:[/green] {len(candidates)}")
        console.print(f"review: {_display(gallery)}")
        if not auto:
            console.print("\nPick IDs, then:")
            console.print(f"  ./scripts/autoclipping.sh select {job.id} --ids c001,c004 --rationale \"...\"")
            console.print(f"  ./scripts/autoclipping.sh render {job.id}")
            console.print(f"  ./scripts/autoclipping.sh qc {job.id}")
            console.print(f"  ./scripts/autoclipping.sh post {job.id} --campaign config/campaigns/example.yaml")
            return
        selected = candidates[: count or 5]
        selection = {
            "job_id": job.id,
            "selected_by": "agent",
            "clips": [
                {
                    "id": c.id,
                    "user_decision": "selected",
                    "recommended": c.keep >= 0.5,
                    "prefilter_score": c.total,
                    "viral_rubric": None,
                    "rationale": "",
                    "tags": [],
                    "hook_text": c.hook,
                    "hook": {"text": c.hook, "persist": True},
                    "predicted_viral_score": round(c.total * 30, 1),
                }
                for c in selected
            ],
        }
        (job.path / "selection.json").write_text(json.dumps(selection, indent=2) + "\n", encoding="utf-8")
        _write_review_md(job, [c.to_dict() for c in selected], selection, "")
        job.stage("review", "done", selected_by="agent", selected=len(selected))
        render_selected(job, cfg, job.path / "selection.json")
        qc_job(job, cfg, camp)
        generate_posting(job, camp)
    except Exception as exc:
        console.print(f"[red]run failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc


@app.command()
def clean(
    job: str | None = typer.Option(None, "--job"),
    all_jobs: bool = typer.Option(False, "--all"),
    yes: bool = typer.Option(False, "--yes", help="Required for --all"),
) -> None:
    """Remove job intermediates (work/) while keeping output/."""
    from .jobs import list_jobs

    if all_jobs and not yes:
        console.print("[red]--all requires --yes[/red]")
        raise typer.Exit(code=1)
    targets = [job] if job else [j.id for j in list_jobs()] if all_jobs else []
    if not targets:
        console.print("pass --job <id> or --all --yes")
        raise typer.Exit(code=1)
    for job_id in targets:
        loaded = _job_or_exit(job_id)
        if loaded.work_dir.exists():
            shutil.rmtree(loaded.work_dir)
            loaded.work_dir.mkdir()
        console.print(f"cleaned intermediates: {loaded.id}")


@app.command()
def index() -> None:
    """Rebuild output/index.md and job timing reports."""
    from .index import write_index, write_timings
    from .jobs import list_jobs

    for job in list_jobs():
        write_timings(job)
    target = write_index()
    console.print(f"[green]index:[/green] {_display(target)}")


fablecut_app = typer.Typer(help="FableCut finishing bridge: build projects, collect exports.")
app.add_typer(fablecut_app, name="fablecut")


@fablecut_app.command("prepare")
def fablecut_prepare(
    job: str,
    force: bool = typer.Option(False, "--force", help="Rebuild project.json (keeps a backup)"),
    data_dir: str | None = typer.Option(None, "--data-dir", help="Override fablecut-data path"),
) -> None:
    """Build a FableCut project from the selected clip IDs."""
    from .fablecut import prepare

    loaded = _job_or_exit(job)
    cfg = load_config()
    if data_dir:
        cfg.fablecut.data_dir = data_dir
    try:
        prepared = prepare(loaded, cfg, force=force)
    except Exception as exc:
        console.print(f"[red]fablecut prepare failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]project:[/green] {_display(prepared.project_path)}")
    console.print(f"media:   {_display(prepared.media_path)}")
    console.print(f"sequences: {', '.join(prepared.sequences)}")
    console.print(f"blueprints: {_display(prepared.data_dir / 'blueprints')}")
    console.print("next: ./scripts/fablecut.sh   # open http://localhost:7777")


@fablecut_app.command("collect")
def fablecut_collect(
    job: str,
    exports: str | None = typer.Option(None, "--exports", help="Directory containing FableCut exports"),
    mapping: str | None = typer.Option(None, "--map", help="JSON mapping {clip_id: export_path}"),
    campaign: str | None = typer.Option(None, "--campaign", "-c"),
    force: bool = typer.Option(False, "--force", help="Replace existing output clips"),
) -> None:
    """Copy FableCut exports into output/, run QC, and regenerate posting.csv."""
    from .fablecut import collect

    loaded = _job_or_exit(job)
    camp = _campaign_for(loaded, campaign)
    cfg = _config_for(loaded, camp)
    try:
        paths = collect(loaded, cfg, exports=exports, mapping=mapping, force=force, campaign=camp)
    except Exception as exc:
        console.print(f"[red]fablecut collect failed: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]collected {len(paths)} clip(s)[/green]")
    for path in paths:
        console.print(_display(path))
    console.print(f"qc: {_display(loaded.output_dir / 'qc_summary.md')}")
    if camp is not None:
        console.print(f"posting: {_display(loaded.output_dir / 'posting.csv')}")


@app.command()
def batch(manifest: str = typer.Option(..., "--manifest", help="YAML list of {source, campaign}")) -> None:
    """Optional Phase 3 batch runner: sequential, max 2 workers."""
    import yaml

    from .analyze import analyze as do_analyze
    from .ingest import ingest as do_ingest
    from .preview import render_previews
    from .transcribe import transcribe as do_transcribe

    data = yaml.safe_load(Path(manifest).read_text(encoding="utf-8")) or []
    for item in data:
        job = do_ingest(item["source"], item.get("campaign"))
        camp = _campaign_for(job)
        cfg = _config_for(job, camp)
        do_transcribe(job, cfg.transcribe)
        do_analyze(job, cfg, focus=str(item.get("focus") or ""))
        render_previews(job, cfg, top_n=cfg.selection.preview_top_n)
        console.print(f"prepared {job.id}")


@app.command()
def status(job: str) -> None:
    """Print a job's stage status and artifacts."""
    loaded = _job_or_exit(job)
    data = loaded.data
    table = Table(title=f"Job {loaded.id}")
    table.add_column("Field")
    table.add_column("Value", overflow="fold")
    source = data.get("source", {})
    table.add_row("source", str(source.get("path", "")))
    table.add_row("duration", f"{float(source.get('duration') or 0):.1f}s")
    table.add_row("campaign", str(data.get("campaign") or "—"))
    for name, entry in data.get("stages", {}).items():
        table.add_row(f"stage:{name}", f"{entry.get('status')}  {entry.get('at', '')}")
    for name, value in data.get("artifacts", {}).items():
        table.add_row(f"artifact:{name}", str(value))
    console.print(table)


@app.command("list")
def list_command() -> None:
    """List jobs."""
    from .jobs import list_jobs

    jobs = list_jobs()
    if not jobs:
        console.print("No jobs yet.")
        return
    table = Table(title="Jobs")
    table.add_column("ID")
    table.add_column("Source")
    table.add_column("Created")
    for job in jobs:
        table.add_row(job.id, str(job.data.get("source", {}).get("path", "")), job.data.get("created_at", ""))
    console.print(table)


def _tc(seconds: float) -> str:
    total = max(0, int(round(float(seconds))))
    return f"{total // 60}:{total % 60:02d}"


if __name__ == "__main__":
    app()

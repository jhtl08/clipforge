"""Directory-first guided studio workflow.

This is deliberately human-in-the-loop: no video preview during selection, no
automatic choice, and every selected clip gets its own folder with its script
and hook.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from . import ffmpeg
from .analyze.candidates import generate_candidates, render_markdown
from .config import AppConfig, load_config
from .fablecut import collect as fablecut_collect
from .fablecut import prepare as fablecut_prepare
from .jobs import Job, utc_now, write_json
from .transcribe import transcribe_audio

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
console = Console()


class StudioError(RuntimeError):
    pass


def find_video(arg: str | Path | None) -> Path:
    cwd = Path.cwd()
    if arg is not None:
        value = Path(arg).expanduser()
        path = value if value.is_absolute() else cwd / value
        if path.is_dir():
            videos = sorted(p for p in path.iterdir() if p.suffix.lower() in VIDEO_EXTS)
            if len(videos) == 1:
                return videos[0]
            if not videos:
                raise StudioError(f"no video found in {path}")
            raise StudioError(f"multiple videos in {path}; pass one explicitly")
        if path.exists():
            return path
        raise StudioError(f"video not found: {path}")
    videos = sorted(
        p
        for p in cwd.iterdir()
        if p.is_file() and p.suffix.lower() in VIDEO_EXTS and not p.name.startswith(".")
    )
    if len(videos) == 1:
        return videos[0]
    if not videos:
        raise StudioError(f"no video found in {cwd}; pass a path or put one file here")
    table = Table(title="Videos in this folder")
    table.add_column("#")
    table.add_column("File")
    table.add_column("Size")
    for index, path in enumerate(videos, start=1):
        table.add_row(str(index), path.name, f"{path.stat().st_size / 1e6:.1f} MB")
    console.print(table)
    choice = Prompt.ask("Choose a video number", default="1")
    try:
        return videos[int(choice) - 1]
    except (ValueError, IndexError) as exc:
        raise StudioError("invalid video choice") from exc


class Studio:
    def __init__(self, video: Path, workspace: Path, host_workspace: Path | None, config: AppConfig):
        self.video = video.resolve()
        self.workspace = workspace.resolve()
        self.host_workspace = host_workspace or self.workspace
        self.config = config
        self.workspace.mkdir(parents=True, exist_ok=True)
        for directory in ("clips", "fablecut"):
            (self.workspace / directory).mkdir(parents=True, exist_ok=True)
        self.job = self._open_job()

    def _open_job(self) -> Job:
        manifest = self.workspace / "project.json"
        if manifest.exists():
            data = json.loads(manifest.read_text(encoding="utf-8"))
            job = Job(
                id=str(data.get("id", self.video.stem)),
                path=self.workspace,
                data=data,
                output_override=self.workspace,
                manifest_name="project.json",
            )
            # Older studio versions overwrote `selected` with an empty set when
            # the review loop quit. Recover the latest decision per clip.
            if not data.get("selected"):
                latest: dict[str, str] = {}
                for decision in data.get("decisions", []):
                    clip_id = str(decision.get("clip_id", ""))
                    if clip_id:
                        latest[clip_id] = str(decision.get("decision", ""))
                recovered = sorted(clip_id for clip_id, decision in latest.items() if decision == "selected")
                if recovered:
                    data["selected"] = recovered
                    job.save()
                    console.print(f"[yellow]recovered selections:[/yellow] {', '.join(recovered)}")
        else:
            data = {
                "schema": "autoclipping-studio/1",
                "id": self.video.stem,
                "created_at": utc_now(),
                "source": {"path": str(self.video), "name": self.video.name},
                "workspace": str(self.workspace),
                "host_workspace": str(self.host_workspace),
                "stages": {},
                "artifacts": {},
                "selected": [],
                "decisions": [],
            }
            job = Job(
                id=self.video.stem,
                path=self.workspace,
                data=data,
                output_override=self.workspace,
                manifest_name="project.json",
            )
            job.save()
        return job

    # ---------- helpers ----------

    def _transcript(self) -> dict[str, Any]:
        path = self.workspace / self.job.data.get("artifacts", {}).get("transcript", "transcript.json")
        if not path.exists():
            raise StudioError("transcript missing; run transcribe first")
        return json.loads(path.read_text(encoding="utf-8"))

    def _candidates(self) -> list[dict[str, Any]]:
        path = self.workspace / "candidates.json"
        if not path.exists():
            raise StudioError("candidates missing; run analyze first")
        return json.loads(path.read_text(encoding="utf-8")).get("candidates", [])

    def clip_dir(self, clip_id: str) -> Path:
        path = self.workspace / "clips" / clip_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def status_text(self) -> str:
        stages = self.job.data.get("stages", {})
        selected = len(self.job.data.get("selected", []))
        return (
            f"video: {self.video.name}\n"
            f"workspace: {self.workspace}\n"
            f"ingest: {stages.get('ingest', {}).get('status', '—')}  "
            f"transcribe: {stages.get('transcribe', {}).get('status', '—')}  "
            f"analyze: {stages.get('analyze', {}).get('status', '—')}\n"
            f"jev: {self.config.jev.model} @ {self.config.jev.base_url}\n"
            f"selected clips: {selected}"
        )

    def _write_readme(self) -> None:
        selected = self.job.data.get("selected", [])
        text = f"""# {self.video.stem} — AutoClipping Tool studio

Source: `{self.video.name}`  
Workspace: `{self.host_workspace}`  
Selected clips: {len(selected)}

## What is here

```text
project.json          workflow state
audio.wav             extracted audio
transcript.json/md    word-level transcript + readable transcript
candidates.json/md    scored candidate moments
clips/<id>/           one folder per selected clip
  candidate.md/json   script, Jev scores and moment type
  hook.md/json        chosen hook
fablecut/             FableCut project, media and exports
  project.json
  exports/
  START_FABLECUT.*
posting.csv           export manifest (after collect)
qc.json / qc_summary.md
```

## Steps

1. `autoclipping studio <video>` from the folder containing the video (or use the wrapper).
2. Ingest/probe, transcribe, analyze.
3. Review candidates by script, Jev scores and moment type. Select or discard.
4. Choose or write a hook. It stays visible for the whole clip.
5. Build FableCut, then open it with `fablecut/START_FABLECUT.*`. Each sequence
   includes 20 s of source before and after the chosen moment so you can trim.
6. In FableCut, reframe/caption/adjust manually and export each sequence as
   `c001`, `c004`, etc. into `fablecut/exports/`.
7. Return to the studio and collect the exports. QC and `posting.csv` are generated.

Nothing is uploaded.
"""
        (self.workspace / "README.md").write_text(text, encoding="utf-8")

    # ---------- pipeline ----------

    def ingest(self) -> None:
        info = ffmpeg.probe(self.video)
        video = ffmpeg.video_stream(info)
        audio = ffmpeg.audio_stream(info)
        if not video:
            raise StudioError("source has no video stream")
        if not audio:
            raise StudioError("source has no audio stream; speech is required")
        width, height, rotation = ffmpeg.display_size(info)
        duration_s = ffmpeg.duration(info)
        if duration_s < 5:
            raise StudioError("source is too short (need at least 5 seconds)")
        audio_path = self.workspace / "audio.wav"
        ffmpeg.extract_audio(self.video, audio_path)
        poster = self.workspace / "poster.jpg"
        ffmpeg.poster(self.video, poster, at=max(0.0, duration_s * 0.1))
        self.job.data["source"].update(
            {
                "path": str(self.video),
                "name": self.video.name,
                "duration": duration_s,
                "width": width,
                "height": height,
                "rotation": rotation,
                "fps": ffmpeg.fps(info),
                "video_codec": (video or {}).get("codec_name"),
                "audio_codec": (audio or {}).get("codec_name"),
                "audio_channels": (audio or {}).get("channels"),
                "audio_sample_rate": (audio or {}).get("sample_rate"),
                "size": self.video.stat().st_size,
            }
        )
        self.job.data["artifacts"].update({"audio": "audio.wav", "poster": "poster.jpg"})
        self.job.stage("ingest", "done", duration=round(duration_s, 3))
        self._write_readme()
        console.print(f"[green]probed:[/green] {duration_s:.1f}s, {width}x{height}, audio {audio.get('codec_name')}")

    def transcribe(self, model: str | None = None) -> None:
        audio_path = self.workspace / "audio.wav"
        if not audio_path.exists():
            raise StudioError("audio missing; run ingest first")
        payload = transcribe_audio(audio_path, self.config.transcribe, model_name=model)
        payload["duration"] = self.job.data.get("source", {}).get("duration")
        write_json(self.workspace / "transcript.json", payload)
        self._write_transcript_md(payload)
        self.job.data["artifacts"]["transcript"] = "transcript.json"
        self.job.data["artifacts"]["transcript_md"] = "transcript.md"
        self.job.stage(
            "transcribe",
            "done",
            model=payload.get("model"),
            language=payload.get("language"),
            segments=len(payload.get("segments", [])),
            words=len(payload.get("words", [])),
        )
        self._write_readme()
        console.print(
            f"[green]transcribed:[/green] {len(payload.get('segments', []))} segments, "
            f"{len(payload.get('words', []))} words → transcript.md"
        )

    def _write_transcript_md(self, payload: dict[str, Any]) -> None:
        lines = [f"# Transcript — {self.video.stem}", ""]
        for segment in payload.get("segments", []):
            start = float(segment.get("start", 0))
            lines.append(f"**[{_tc(start)}]** {segment.get('text', '').strip()}")
            lines.append("")
        (self.workspace / "transcript.md").write_text("\n".join(lines), encoding="utf-8")

    def analyze(self, focus: str = "") -> None:
        transcript = self._transcript()
        candidates = generate_candidates(transcript, self.config, focus=focus)
        if not candidates:
            raise StudioError("no candidates found; try lowering min_duration")
        payload = {
            "job_id": self.job.id,
            "source": self.job.data.get("source", {}),
            "config": {
                "min_duration": self.config.analyze.min_duration,
                "max_duration": self.config.analyze.max_duration,
                "target_duration": self.config.analyze.target_duration,
                "top_n": self.config.analyze.top_n,
                "jev_model": self.config.jev.model,
                "focus": focus,
            },
            "candidates": [candidate.to_dict() for candidate in candidates],
        }
        write_json(self.workspace / "candidates.json", payload)
        (self.workspace / "candidates.md").write_text(
            render_markdown(self.job, candidates, focus=focus), encoding="utf-8"
        )
        try:
            from .preview import make_frame_sheet

            make_frame_sheet(self.job, candidates)
        except Exception as exc:
            console.print(f"[yellow]frame sheet skipped:[/yellow] {exc}")
        self.job.data["artifacts"].update({"candidates": "candidates.json", "candidates_md": "candidates.md"})
        self.job.stage(
            "analyze",
            "done",
            candidates=len(candidates),
            jev_model=self.config.jev.model,
            focus=focus,
        )
        self._write_readme()
        console.print(f"[green]candidates:[/green] {len(candidates)} → candidates.md")

    # ---------- review ----------

    def review(self) -> None:
        candidates = self._candidates()
        selected = set(self.job.data.get("selected", []))
        table = Table(title="Top candidates", show_lines=True)
        table.add_column("ID")
        table.add_column("Time")
        table.add_column("Dur")
        table.add_column("Score")
        table.add_column("Moment")
        table.add_column("Keep")
        table.add_column("Hook", overflow="fold")
        table.add_column("First line", overflow="fold")
        for candidate in candidates:
            table.add_row(
                candidate["id"],
                f"{_tc(candidate['start'])}–{_tc(candidate['end'])}",
                f"{candidate['duration']:.1f}s",
                f"{candidate['scores'].get('total', 0):.2f}",
                candidate.get("moment", ""),
                f"{float(candidate.get('keep', 0)):.2f}",
                candidate.get("hook", ""),
                candidate.get("first_sentence", "")[:110],
            )
        console.print(table)
        console.print("[dim]Review by ID: select, discard, or quit. Nothing renders yet.[/dim]")

        for candidate in candidates:
            if candidate["id"] in selected:
                continue
            if not self._show_candidate(candidate):
                break

        self.job.save()
        self._write_readme()
        count = len(self.job.data.get("selected", []))
        console.print(f"[green]selected:[/green] {count} clip(s)")

    def _show_candidate(self, candidate: dict[str, Any]) -> bool:
        lines = [
            f"[bold]{candidate['id']}[/bold]  {_tc(candidate['start'])}–{_tc(candidate['end'])}  "
            f"{candidate['duration']:.1f}s  score {candidate['scores'].get('total', 0):.2f}",
            "",
            f"[bold]Hook:[/bold] {candidate.get('hook', '')}",
            f"[bold]Moment:[/bold] {candidate.get('moment', 'none')}  "
            f"[bold]Jev keep:[/bold] {float(candidate.get('keep', 0)):.2f}",
            "",
            f"[bold]Opening:[/bold] {candidate.get('first_sentence', '')}",
            f"[bold]Ending:[/bold] {candidate.get('last_sentence', '')}",
            "",
            f"[bold]Why:[/bold] {'; '.join(candidate.get('why', []))}",
            "",
            f"[dim]{candidate.get('text', '')[:1200]}[/dim]",
        ]
        console.print(Panel(chr(10).join(lines), title=f"Candidate {candidate['id']}", border_style="cyan"))
        while True:
            action = Prompt.ask(
                "Action [s]elect [d]iscard [n]ext [q]uit",
                choices=["s", "d", "n", "q", "select", "discard", "next", "quit"],
                default="n",
            )
            action = {"s": "select", "d": "discard", "n": "next", "q": "quit"}.get(action, action)
            if action == "select":
                self._select(candidate)
                return True
            if action == "discard":
                self._decide(candidate, "rejected", "discarded in studio review")
                return True
            if action == "next":
                return True
            if action == "quit":
                return False

    def _decide(self, candidate: dict[str, Any], decision: str, reason: str) -> None:
        decisions = self.job.data.setdefault("decisions", [])
        decisions.append(
            {
                "clip_id": candidate["id"],
                "decision": decision,
                "reason": reason,
                "at": utc_now(),
            }
        )
        self.job.save()

    def _select(self, candidate: dict[str, Any]) -> None:
        selected = set(self.job.data.get("selected", []))
        selected.add(candidate["id"])
        self.job.data["selected"] = sorted(selected)
        self._decide(candidate, "selected", "selected in studio review")
        self._write_candidate_files(candidate)
        self.job.save()
        console.print(f"[green]selected {candidate['id']}[/green]")

    def _write_candidate_files(self, candidate: dict[str, Any]) -> None:
        target = self.clip_dir(candidate["id"])
        write_json(target / "candidate.json", candidate)
        lines = [
            f"# {candidate['id']} — candidate",
            "",
            f"Time: {_tc(candidate['start'])}–{_tc(candidate['end'])} ({candidate['duration']:.1f}s)",
            f"Score: {candidate['scores'].get('total', 0):.2f}",
            f"Moment: {candidate.get('moment', 'none')}",
            f"Jev keep: {float(candidate.get('keep', 0)):.2f}",
            "",
            "## Hook",
            "",
            candidate.get("hook", ""),
            "",
            "## Script",
            "",
            candidate.get("text", ""),
            "",
            "## Why",
            "",
            "; ".join(candidate.get("why", [])),
            "",
        ]
        (target / "candidate.md").write_text(chr(10).join(lines), encoding="utf-8")

    # ---------- hooks ----------

    def hook_suggestions(self, candidate: dict[str, Any]) -> list[str]:
        value = " ".join(str(candidate.get("hook") or "").split()).strip(" .,!?:;")
        return [value[:80]] if value else []

    def choose_hooks(self) -> None:
        selected = self.job.data.get("selected", [])
        if not selected:
            console.print("[yellow]no selected clips; review candidates first[/yellow]")
            return
        candidates = {c["id"]: c for c in self._candidates()}
        hooks: dict[str, str] = {}
        for clip_id in selected:
            candidate = candidates[clip_id]
            suggestions = self.hook_suggestions(candidate)
            table = Table(title=f"Hook suggestions — {clip_id}")
            table.add_column("#")
            table.add_column("Hook", overflow="fold")
            for index, suggestion in enumerate(suggestions, start=1):
                table.add_row(str(index), suggestion)
            console.print(table)
            choice = Prompt.ask("Choose a number, or type your own hook", default="1")
            hook = suggestions[0] if suggestions else candidate.get("hook", "")
            if choice.isdigit() and 1 <= int(choice) <= len(suggestions):
                hook = suggestions[int(choice) - 1]
            elif choice.strip() and not choice.isdigit():
                hook = choice.strip()
            hook = hook.strip() or candidate.get("hook", clip_id)
            hooks[clip_id] = hook
            target = self.clip_dir(clip_id)
            write_json(
                target / "hook.json",
                {"clip_id": clip_id, "text": hook, "persist": True, "suggestions": suggestions},
            )
            (target / "hook.md").write_text(
                f"# Hook — {clip_id}\n\n**Chosen:** {hook}\n\n## Suggestions\n\n"
                + "\n".join(f"- {item}" for item in suggestions)
                + "\n",
                encoding="utf-8",
            )
        self.job.data["hooks"] = hooks
        self.job.save()
        self._write_selection(candidates, hooks)
        self._write_readme()
        console.print("[green]hooks saved[/green]")

    def _write_selection(self, candidates: dict[str, dict[str, Any]], hooks: dict[str, str]) -> None:
        entries = []
        for clip_id in self.job.data.get("selected", []):
            candidate = candidates[clip_id]
            entries.append(
                {
                    "id": clip_id,
                    "user_decision": "selected",
                    "recommended": float(candidate.get("keep", 0)) >= 0.5,
                    "prefilter_score": candidate.get("scores", {}).get("total", 0),
                    "viral_rubric": None,
                    "rationale": "selected in studio review",
                    "tags": [],
                    "hook_text": hooks.get(clip_id, candidate.get("hook", "")),
                    "hook": {"text": hooks.get(clip_id, ""), "persist": True},
                    "predicted_viral_score": round(candidate.get("scores", {}).get("total", 0) * 30, 1),
                }
            )
        selection = {"job_id": self.job.id, "selected_by": "user", "clips": entries}
        write_json(self.workspace / "selection.json", selection)
        self.job.data["artifacts"]["selection"] = "selection.json"
        self.job.stage("review", "done", selected=len(entries))

    # ---------- FableCut ----------

    def build_fablecut(self) -> None:
        if not (self.workspace / "selection.json").exists():
            raise StudioError("selection.json missing; choose hooks first")
        config = load_config()
        config.fablecut.data_dir = str(self.workspace / "fablecut")
        force = False
        project = self.workspace / "fablecut" / "project.json"
        if project.exists():
            force = Confirm.ask("FableCut project already exists. Rebuild it?", default=False)
            if not force:
                console.print("[yellow]keeping existing FableCut project[/yellow]")
                self._write_fablecut_launchers()
                return
        prepared = fablecut_prepare(self.job, config, force=force)
        self._write_fablecut_launchers()
        self._write_readme()
        console.print(f"[green]FableCut project:[/green] {prepared.project_path}")
        console.print(f"sequences: {', '.join(prepared.sequences)}")
        console.print(
            "open: run fablecut/START_FABLECUT.ps1 (or .sh), edit/export each sequence "
            "as c001, c004, ...; then choose Step 7 to collect."
        )

    def _write_fablecut_launchers(self) -> None:
        target = self.workspace / "fablecut"
        target.mkdir(parents=True, exist_ok=True)
        host_data = self.host_workspace / "fablecut"
        ps1 = (
            f'$env:FABLECUT_DATA_DIR = "{host_data}"\n'
            "Write-Host \"FableCut data: $env:FABLECUT_DATA_DIR\"\n"
            "npx -y fablecut\n"
        )
        (target / "START_FABLECUT.ps1").write_text(ps1, encoding="utf-8")
        sh = (
            "#!/usr/bin/env bash\n"
            f'export FABLECUT_DATA_DIR="{host_data}"\n'
            'echo "FableCut data: $FABLECUT_DATA_DIR"\n'
            "npx -y fablecut\n"
        )
        path = target / "START_FABLECUT.sh"
        path.write_text(sh, encoding="utf-8")
        path.chmod(0o755)
        console.print(f"[green]launcher:[/green] {target / 'START_FABLECUT.ps1'}")

    def collect_exports(self) -> None:
        config = load_config()
        config.fablecut.data_dir = str(self.workspace / "fablecut")
        exports = self.workspace / "fablecut" / "exports"
        if not exports.exists() or not list(exports.glob("*.mp4")):
            console.print(f"[yellow]no exports yet:[/yellow] {exports}")
            console.print("In FableCut, export each sequence with the clip id as the filename (c001, c004, ...).")
            return
        paths = fablecut_collect(self.job, config, exports=exports, force=True, campaign=None)
        lines = ["clip_id,file,hook,status"]
        for path in paths:
            clip_id = path.stem
            hook_path = self.clip_dir(clip_id) / "hook.json"
            hook = ""
            if hook_path.exists():
                hook = json.loads(hook_path.read_text(encoding="utf-8")).get("text", "")
            lines.append(f'{clip_id},{path.relative_to(self.workspace).as_posix()},"{hook.replace(chr(34), chr(34)*2)}",needs_review')
        (self.workspace / "posting.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        console.print(f"[green]collected {len(paths)} clip(s)[/green]")
        console.print(f"qc: {self.workspace / 'qc_summary.md'}")
        console.print(f"posting: {self.workspace / 'posting.csv'}")


def _tc(seconds: float) -> str:
    total = max(0, int(round(float(seconds))))
    return f"{total // 60}:{total % 60:02d}"


def run_studio(video_arg: str | None, workspace_arg: str | None, model: str | None) -> None:
    video = find_video(video_arg)
    if workspace_arg:
        workspace = Path(workspace_arg).expanduser()
    else:
        workspace = video.parent / f"{video.stem}_autoclipping"
    if not workspace.is_absolute():
        workspace = Path.cwd() / workspace
    host_root = os.environ.get("STUDIO_HOST_DIR")
    host_workspace = (Path(host_root) / workspace.name) if host_root else workspace
    studio = Studio(video, workspace, host_workspace, load_config())
    console.print(
        Panel(
            f"[bold]{video.name}[/bold]\nworkspace: {workspace}\nhost: {host_workspace}\n\n"
            "Guided, human-in-the-loop. Nothing renders until you choose clips.",
            title="AutoClipping Tool studio",
            border_style="green",
        )
    )
    if not studio.workspace.joinpath("audio.wav").exists():
        if not Confirm.ask("Probe the video and extract audio now?", default=True):
            return
        try:
            studio.ingest()
        except Exception as exc:
            console.print(f"[red]ingest failed:[/red] {exc}")
            return
    else:
        studio.job.save()

    while True:
        console.print(Panel(studio.status_text(), title="Status", border_style="blue"))
        choice = Prompt.ask(
            "Step",
            choices=["1", "2", "3", "4", "5", "6", "7", "8", "q"],
            default="1",
        )
        try:
            if choice == "1":
                studio.ingest()
            elif choice == "2":
                studio.transcribe(model)
            elif choice == "3":
                focus = Prompt.ask(
                    "Optional Jev focus (e.g. hot takes, personal story; blank = default)",
                    default="",
                )
                studio.analyze(focus)
            elif choice == "4":
                studio.review()
            elif choice == "5":
                studio.choose_hooks()
            elif choice == "6":
                studio.build_fablecut()
            elif choice == "7":
                studio.collect_exports()
            elif choice == "8":
                studio._write_readme()
                console.print(f"readme: {studio.workspace / 'README.md'}")
            else:
                break
        except StudioError as exc:
            console.print(f"[red]{exc}[/red]")
        except KeyboardInterrupt:
            console.print("\nStopped.")
            break
        except Exception as exc:
            console.print(f"[red]step failed:[/red] {exc}")

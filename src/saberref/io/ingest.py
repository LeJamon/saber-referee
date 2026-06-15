"""Clip ingestion: download a video URL (e.g. YouTube) to a local mp4.

Thin wrapper over yt-dlp (the `ingest` extra). Reports clip metadata so the
caller can warn when the frame rate is too low for blade tracking (SPEC.md §4).
"""

from __future__ import annotations

FPS_RECOMMENDED = 100.0  # below this, blade tracking is unreliable (saber tip blurs)


def download_clip(url: str, out: str = "clip.mp4") -> dict:
    import yt_dlp  # needs the 'ingest' extra: uv sync --extra ingest

    opts = {
        "outtmpl": out,
        "format": "bestvideo[ext=mp4]/best[ext=mp4]/best",
        "format_sort": ["fps", "res"],  # prefer higher frame rate, then resolution
        "quiet": True,
        "no_warnings": True,
        "overwrites": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = ydl.prepare_filename(info)
    return {
        "path": path,
        "title": info.get("title"),
        "fps": info.get("fps"),
        "width": info.get("width"),
        "height": info.get("height"),
        "duration": info.get("duration"),
    }

from .box import BoxSignal, load_box_signal

__all__ = ["BoxSignal", "load_box_signal"]


def __getattr__(name: str):
    # Lazy: importing ingest pulls yt-dlp (the optional `ingest` extra).
    if name == "download_clip":
        from .ingest import download_clip

        return download_clip
    raise AttributeError(name)

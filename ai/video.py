"""Video reading and writing through ffmpeg (bundled with imageio-ffmpeg, or ffmpeg on PATH).

Frames go through a Python function one by one, so video works with every image tool:
  - Remove background: writes WebM with an alpha channel (VP9), so the background stays transparent.
  - Upscale: writes MP4 (H.264) at the new size. Audio is copied from the source.
Audio is kept when the source has it. Nothing is written to the source file.
"""
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpg", ".mpeg", ".wmv", ".flv", ".3gp")


class VideoError(Exception):
    pass


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        found = shutil.which("ffmpeg")
        if not found:
            raise VideoError("ffmpeg was not found. Install the 'imageio-ffmpeg' package.")
        return found


@dataclass
class VideoInfo:
    width: int
    height: int
    fps: float
    duration: float
    has_audio: bool

    @property
    def frame_count(self):
        return max(1, int(round(self.fps * self.duration)))


def probe(path):
    proc = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    text = proc.stderr
    video = re.search(r"Stream #\d+:\d+[^\n]*Video:[^\n]*?, (\d{2,5})x(\d{2,5})", text)
    if not video:
        raise VideoError("This file has no video stream.")
    fps_m = re.search(r"(\d+(?:\.\d+)?) fps", text) or re.search(r"(\d+(?:\.\d+)?) tbr", text)
    dur_m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    duration = 0.0
    if dur_m:
        duration = int(dur_m.group(1)) * 3600 + int(dur_m.group(2)) * 60 + float(dur_m.group(3))
    return VideoInfo(int(video.group(1)), int(video.group(2)), float(fps_m.group(1)) if fps_m else 25.0,
                     duration, bool(re.search(r"Stream #\d+:\d+[^\n]*Audio:", text)))


def read_frames(path, info):
    """Yields RGB PIL frames in order."""
    size = info.width * info.height * 3
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i", str(path),
           "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield Image.frombytes("RGB", (info.width, info.height), buf)
    finally:
        if proc.poll() is None:          # the caller stopped early (for example, after the first frame)
            proc.kill()
        proc.stdout.close()
        proc.wait()


# Export choices. Label -> (container, codec). Transparent output needs an alpha codec.
VIDEO_EXPORTS = {
    "H.264 · MP4": ("mp4", "h264"),
    "H.264 · MOV": ("mov", "h264"),
    "H.265 · MP4": ("mp4", "h265"),
    "H.265 · MOV": ("mov", "h265"),
}
ALPHA_EXPORTS = {
    "VP9 · WebM (transparent)": ("webm", "vp9"),
    "ProRes 4444 · MOV (transparent)": ("mov", "prores"),
}


def codec_args(container, codec, rgba):
    """ffmpeg arguments for a container and codec. Raises VideoError for an impossible combination."""
    if rgba:
        if codec == "vp9" and container == "webm":
            return ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "32"], "libopus"
        if codec == "prores" and container == "mov":
            return ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"], "pcm_s16le"
        raise VideoError("Transparent video is WebM (VP9) or MOV (ProRes 4444) only. MP4 cannot hold transparency.")
    if codec == "h264":
        args = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18"]
    elif codec == "h265":
        args = ["-c:v", "libx265", "-pix_fmt", "yuv420p", "-crf", "22", "-tag:v", "hvc1",
                "-x265-params", "log-level=error"]
    else:
        raise VideoError(f"Unknown codec: {codec}")
    if container not in ("mp4", "mov"):
        raise VideoError(f"Unknown container: {container}")
    return args, "aac"


def process(src, dst, frame_fn, out_size_fn=None, rgba=False, progress=lambda p, m: None,
            cancelled=lambda: False, container=None, codec=None):
    """Runs frame_fn on every frame of `src` and writes `dst`.

    frame_fn(PIL RGB frame) -> PIL image (RGB, or RGBA when rgba=True). out_size_fn(width, height) gives the
    output size (default: same size). Returns the destination path, or None when cancelled.
    The output format follows the extension: .webm (VP9, alpha when rgba) or .mp4 (H.264)."""
    src, dst = Path(src), Path(dst)
    info = probe(src)
    out_w, out_h = out_size_fn(info.width, info.height) if out_size_fn else (info.width, info.height)
    out_w, out_h = out_w + out_w % 2, out_h + out_h % 2          # encoders need even sizes
    total = info.frame_count
    pix = "rgba" if rgba else "rgb24"
    ffmpeg = ffmpeg_exe()
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="nk_video_"))
    video_only = tmp_dir / ("video" + dst.suffix)
    container = container or dst.suffix.lower().lstrip(".")
    codec = codec or ("vp9" if rgba and container == "webm" else "prores" if rgba else "h264")
    enc_args, audio_codec = codec_args(container, codec, rgba)
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", pix,
           "-s", f"{out_w}x{out_h}", "-r", f"{info.fps:.6f}", "-i", "-", *enc_args, str(video_only)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    done = 0
    try:
        for frame in read_frames(src, info):
            if cancelled():
                proc.stdin.close()
                proc.kill()
                return None
            out = frame_fn(frame)
            out = out.convert("RGBA" if rgba else "RGB")
            if out.size != (out_w, out_h):
                out = out.resize((out_w, out_h), Image.LANCZOS)
            proc.stdin.write(out.tobytes())
            done += 1
            progress(min(0.98, done / total), f"Frame {done} / {total}")
        proc.stdin.close()
        if proc.wait() != 0:
            raise VideoError("The video encoder failed.")
        progress(0.99, "Adding audio")
        _mux_audio(ffmpeg, video_only, src, dst, info.has_audio, audio_codec)
        progress(1.0, "Done")
        return dst
    finally:
        if proc.poll() is None:
            proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _mux_audio(ffmpeg, video_only, src, dst, has_audio, audio_codec):
    if not has_audio:
        shutil.move(str(video_only), str(dst))
        return
    audio = ["-c:a", audio_codec]
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(video_only), "-i", str(src),
           "-map", "0:v:0", "-map", "1:a:0?", "-c:v", "copy", *audio, "-shortest", str(dst)]
    if subprocess.run(cmd).returncode != 0:
        shutil.move(str(video_only), str(dst))

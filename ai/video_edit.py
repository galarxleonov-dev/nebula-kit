"""Basic video editing with ffmpeg: trim (start and end), rotate, and speed. Audio follows the speed.
Colour correction is applied per frame by the video tools (see ui/tools.py), not here."""
import subprocess

from ai.video import VideoError, ffmpeg_exe, probe

ROTATIONS = (0, 90, 180, 270)


def atempo_chain(speed):
    """ffmpeg's atempo only takes 0.5 to 2.0 per filter, so larger changes are chained."""
    if speed <= 0:
        raise VideoError("Speed must be above zero.")
    parts = []
    while speed > 2.0:
        parts.append("atempo=2.0")
        speed /= 2.0
    while speed < 0.5:
        parts.append("atempo=0.5")
        speed /= 0.5
    if abs(speed - 1.0) > 1e-6:
        parts.append(f"atempo={speed:.6f}")
    return ",".join(parts)


def edit(src, dst, start=0.0, end=None, rotate=0, speed=1.0, codec="h264"):
    """Writes the edited video to dst (MP4 or MOV; H.264 or H.265; AAC audio). start/end are seconds of the source; end None = to the end."""
    if rotate not in ROTATIONS:
        raise VideoError("Rotation must be 0, 90, 180 or 270 degrees.")
    info = probe(src)
    if end is not None and end <= start:
        raise VideoError("The end must be after the start.")
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(src)]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    if end is not None:
        cmd += ["-t", f"{end - start:.3f}"]
    video = []
    if rotate == 90:
        video.append("transpose=1")
    elif rotate == 270:
        video.append("transpose=2")
    elif rotate == 180:
        video.append("transpose=1,transpose=1")
    if speed != 1.0:
        video.append(f"setpts=PTS/{speed:.6f}")
    if video:
        cmd += ["-vf", ",".join(video)]
    cmd += ["-map", "0:v:0"]
    if info.has_audio:
        cmd += ["-map", "0:a:0"]
        af = atempo_chain(speed)
        if af:
            cmd += ["-af", af]
        cmd += ["-c:a", "aac"]
    if speed != 1.0:
        # keep the new timing: without passthrough ffmpeg fills the old frame rate and the speed is lost
        cmd += ["-fps_mode", "passthrough"]
    if codec == "h265":
        cmd += ["-c:v", "libx265", "-pix_fmt", "yuv420p", "-crf", "22", "-tag:v", "hvc1", "-x265-params", "log-level=error"]
    else:
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18"]
    cmd += [str(dst)]
    if subprocess.run(cmd).returncode != 0:
        raise VideoError("The video could not be edited.")
    return dst

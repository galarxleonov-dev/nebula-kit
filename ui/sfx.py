"""Sound effects (assets/sfx): the welcome sound on the very first launch, and the sound for the
"Not available in this version!" popup. Silent, and never an error, when Qt Multimedia is missing,
a file is missing, or sound effects are turned off in Settings."""
from PySide6.QtCore import QUrl

from core import ASSETS, log

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
except ImportError:                      # the app still runs, just without sound
    QAudioOutput = QMediaPlayer = None

SFX = ASSETS / "sfx"
FILES = {"welcome": "first_launch.mp3", "unavailable": "not_available.mp3", "notify": "notify.wav"}
VOLUME = 0.8
_players = {}                            # name -> (player, audio output); both must stay referenced while playing
_enabled = True


def set_enabled(on):
    global _enabled
    _enabled = bool(on)


def is_enabled():
    return _enabled


def play(name):
    """Play a sound from the start (a repeat restarts it). Players are created on first use, after QApplication exists."""
    if not _enabled or QMediaPlayer is None or name not in FILES:
        return
    try:
        if name not in _players:
            path = SFX / FILES[name]
            if not path.exists():
                log.warning("Sound file missing: %s", path)
                return
            out = QAudioOutput()
            out.setVolume(VOLUME)
            player = QMediaPlayer()
            player.setAudioOutput(out)
            player.errorOccurred.connect(lambda err, msg, n=name: log.warning("Sound '%s' failed: %s", n, msg))
            player.setSource(QUrl.fromLocalFile(str(path)))
            _players[name] = (player, out)
        player = _players[name][0]
        player.stop()
        player.setPosition(0)
        player.play()
    except Exception:                    # a sound must never break the app
        log.exception("Could not play sound '%s'", name)

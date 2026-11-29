"""Playlist: music list on the right (hideable), now-playing carousel in the centre. Covers, trimming, notifications."""
import hashlib
import shutil
import uuid
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSlider, QSystemTrayIcon,
                               QTextEdit, QVBoxLayout, QWidget)

from core import Track, format_ms, parse_time
from ui.controls import ask, icon_btn, make_root, notice, tagged, warn
from ui.i18n import t
from ui.icons import icon
from ui.widgets import thumbnail

AUDIO_FILTER = "Audio (*.mp3 *.wav *.flac *.ogg *.m4a *.aac)"
IMAGE_FILTER = "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
PALETTE = ["#6B5CE0", "#3B82F6", "#14B8A6", "#E1559C", "#F97316", "#8B5CF6", "#10B981", "#EF4444"]


def cover_pixmap(track, size):
    """The track's cover, or a flat generated tile with the first letter when it has none."""
    size2 = size * 2
    if track is not None and track.cover:
        pm = thumbnail(track.cover, size2, size2)
        if pm:
            return pm.scaled(size2, size2, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                             Qt.TransformationMode.SmoothTransformation)
    pm = QPixmap(size2, size2)
    seed = hashlib.md5((track.title if track else "x").encode()).digest()[0]
    pm.fill(QColor(PALETTE[seed % len(PALETTE)]))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QColor(255, 255, 255, 230))
    f = QFont("Century Gothic")
    f.setBold(True)
    f.setPixelSize(int(size2 * 0.42))
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, (track.title[:1] if track else "♪").upper())
    p.end()
    return pm


class CoverWidget(QWidget):
    clicked = Signal()

    def __init__(self, size):
        super().__init__()
        self.track = None
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_track(self, track):
        self.track = track
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 8, 8)
        p.setClipPath(path)
        if self.track is None:
            p.fillRect(self.rect(), QColor("#25252B"))
            p.drawPixmap((self.width() - 48) // 2, (self.height() - 48) // 2, icon("music", "#8E8E9A", 96, hover=False).pixmap(48, 48))
        else:
            p.drawPixmap(self.rect(), cover_pixmap(self.track, self.width()))
        p.end()

    def mousePressEvent(self, e):
        self.clicked.emit()


class TrackDialog(QDialog):
    """Upload (track is None) or edit music. Author and music name are required; everything else is optional."""

    def __init__(self, parent, track=None):
        super().__init__(parent)
        self.track, self.file_path, self.cover_path = track, "", ""
        self.setWindowTitle(t("edit_music") if track else t("add_music"))
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        top.setSpacing(14)
        self.cover = CoverWidget(110)
        self.cover.set_track(track)
        self.cover.clicked.connect(self._pick_cover)
        top.addWidget(self.cover)
        side = QVBoxLayout()
        if track is None:
            self.file_label = tagged(QLabel(t("no_file")), "muted")
            b = QPushButton(t("choose_audio"))
            b.setIcon(icon("headphones"))
            b.clicked.connect(self._browse)
            side.addWidget(self.file_label)
            side.addWidget(b)
        cb = QPushButton(t("upload_cover"))
        cb.setIcon(icon("image"))
        cb.clicked.connect(self._pick_cover)
        side.addWidget(cb)
        if track and track.cover:
            rm = QPushButton(t("remove_cover"))
            rm.clicked.connect(self._remove_cover)
            side.addWidget(rm)
        side.addStretch(1)
        top.addLayout(side, 1)
        v.addLayout(top)

        form = QFormLayout()
        form.setSpacing(8)
        g = lambda a: getattr(track, a) if track else ""   # noqa: E731
        self.artist, self.title = QLineEdit(g("artist")), QLineEdit(g("title"))
        self.time_code = QLineEdit(g("time_code"))
        self.time_code.setPlaceholderText("00:12")
        self.year, self.album = QLineEdit(g("year")), QLineEdit(g("album"))
        self.track_no, self.producers = QLineEdit(g("track_no")), QLineEdit(g("producers"))
        self.lyrics = QTextEdit(g("lyrics"))
        self.lyrics.setFixedHeight(80)
        for label, w in ((t("author_name") + " *", self.artist), (t("music_name") + " *", self.title),
                         (t("main_part"), self.time_code), (t("year"), self.year), (t("album"), self.album),
                         (t("track_number"), self.track_no), (t("producers"), self.producers), (t("lyrics"), self.lyrics)):
            form.addRow(label, w)
        if track:
            form.addRow(t("full_length"), QLabel(format_ms(track.duration_ms) if track.duration_ms else "-"))
            self.start = QLineEdit(format_ms(track.trim_start_ms))
            self.end = QLineEdit(format_ms(track.trim_end_ms) if track.trim_end_ms else "")
            self.end.setPlaceholderText(t("end_of_file"))
            form.addRow(t("play_from"), self.start)
            form.addRow(t("play_until"), self.end)
        v.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Save).setText(t("save"))
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(t("cancel"))
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, t("choose_audio"), "", AUDIO_FILTER)
        if path:
            self.file_path = path
            self.file_label.setText(Path(path).name)

    def _pick_cover(self):
        path, _ = QFileDialog.getOpenFileName(self, t("upload_cover"), "", IMAGE_FILTER)
        if path:
            self.cover_path = path
            tmp = Track(title=self.title.text() or "x", artist="", path="", cover=path)
            self.cover.set_track(tmp)

    def _remove_cover(self):
        self.cover_path = "-"
        self.cover.set_track(Track(title=self.title.text() or "x", artist="", path=""))

    def _save(self):
        if not self.artist.text().strip() or not self.title.text().strip():
            warn(self, t("author_title_required"))
            return
        if self.track is None and not self.file_path:
            warn(self, t("choose_audio_first"))
            return
        if self.track is not None:
            a, b = parse_time(self.start.text()), parse_time(self.end.text())
            if a is None or b is None:
                warn(self, t("time_format"))
                return
            if b and b <= a:
                warn(self, t("until_after_from"))
                return
            if self.track.duration_ms and (a > self.track.duration_ms or b > self.track.duration_ms):
                warn(self, t("within_length"))
                return
            self._trim = (a, b)
        self.accept()

    def apply(self, tr, library):
        tr.artist, tr.title = self.artist.text().strip(), self.title.text().strip()
        tr.time_code, tr.year = self.time_code.text().strip(), self.year.text().strip()
        tr.album, tr.track_no = self.album.text().strip(), self.track_no.text().strip()
        tr.producers, tr.lyrics = self.producers.text().strip(), self.lyrics.toPlainText()
        if self.track is not None:
            tr.trim_start_ms, tr.trim_end_ms = self._trim
        if self.cover_path == "-":
            library._remove_file(tr.cover)
            tr.cover = ""
        elif self.cover_path:
            library._remove_file(tr.cover)
            tr.cover = library.import_file(self.cover_path)
        return tr


class PlaylistPage(QWidget):
    def __init__(self, library, app_icon=None):
        super().__init__()
        make_root(self)
        self.library = library
        self.query = ""
        self.queue, self.index, self._shown = [], -1, []
        self._pending_seek = None
        self._seeking = False
        self.app_icon = app_icon

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.8)
        self.player.setAudioOutput(self.audio)
        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.mediaStatusChanged.connect(self._on_status)
        self.player.playbackStateChanged.connect(self._on_state)
        self.tray = QSystemTrayIcon(app_icon, self) if app_icon is not None and QSystemTrayIcon.isSystemTrayAvailable() else None
        if self.tray:
            self.tray.show()

        h = QHBoxLayout(self)
        h.setContentsMargins(20, 8, 20, 12)
        h.setSpacing(14)
        h.addWidget(self._center(), 1)
        self.side = self._side()
        h.addWidget(self.side)
        self.refresh_tracks()
        self.refresh_now()

    # ---------------------------------------------------------------- layout
    def _center(self):
        f = tagged(QFrame(), "panel")
        v = QVBoxLayout(f)
        v.setContentsMargins(24, 14, 24, 18)
        v.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(tagged(QLabel(t("playlist").upper()), "section"))
        head.addStretch(1)
        self.show_btn = QPushButton(t("show_list"))
        self.show_btn.hide()
        self.show_btn.clicked.connect(self.toggle_list)
        head.addWidget(self.show_btn)
        v.addLayout(head)
        v.addStretch(1)

        stage = QHBoxLayout()
        stage.setSpacing(22)
        stage.addStretch(1)
        self.prev_cover, self.cur_cover, self.next_cover = CoverWidget(150), CoverWidget(300), CoverWidget(150)
        self.prev_cover.clicked.connect(self.prev_track)
        self.next_cover.clicked.connect(self.next_track)
        stage.addWidget(self.prev_cover, 0, Qt.AlignmentFlag.AlignVCenter)
        stage.addWidget(self.cur_cover)
        stage.addWidget(self.next_cover, 0, Qt.AlignmentFlag.AlignVCenter)
        stage.addStretch(1)
        v.addLayout(stage)

        self.now_title = tagged(QLabel(t("nothing_playing")), "title")
        self.now_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.now_title.setWordWrap(True)
        self.now_sub = tagged(QLabel(""), "muted")
        self.now_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addSpacing(6)
        v.addWidget(self.now_title)
        v.addWidget(self.now_sub)
        v.addStretch(1)

        bar = QHBoxLayout()
        self.elapsed = tagged(QLabel("00:00"), "muted")
        self.remaining = tagged(QLabel("00:00"), "muted")
        self.progress = QSlider(Qt.Orientation.Horizontal)
        self.progress.setRange(0, 0)
        self.progress.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.progress.sliderReleased.connect(self._seek_done)
        bar.addWidget(self.elapsed)
        bar.addWidget(self.progress, 1)
        bar.addWidget(self.remaining)
        v.addLayout(bar)

        controls = QHBoxLayout()
        controls.setSpacing(18)
        controls.addStretch(1)
        self.btn_prev = icon_btn("skip-back", t("previous"), 44)
        self.btn_play = icon_btn("play", t("play_pause"), 56)
        self.btn_next = icon_btn("skip-forward", t("next"), 44)
        for b, fn in ((self.btn_prev, self.prev_track), (self.btn_play, self.toggle_play), (self.btn_next, self.next_track)):
            b.setIconSize(QSize(26, 26))
            b.clicked.connect(fn)
            controls.addWidget(b)
        controls.addStretch(1)
        v.addLayout(controls)

        vol = QHBoxLayout()
        vol.addStretch(1)
        lab = QLabel()
        lab.setPixmap(icon("volume", "#8E8E9A", hover=False).pixmap(18, 18))
        vol.addWidget(lab)
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(0, 100)
        s.setValue(80)
        s.setFixedWidth(140)
        s.valueChanged.connect(lambda val: self.audio.setVolume(val / 100))
        vol.addWidget(s)
        vol.addStretch(1)
        v.addLayout(vol)
        return f

    def _side(self):
        f = tagged(QFrame(), "panel")
        f.setFixedWidth(360)
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(8)
        head = QHBoxLayout()
        self.list_title = tagged(QLabel(t("music").upper()), "section")
        head.addWidget(self.list_title, 1)
        hide = QPushButton(t("hide_list"))
        hide.clicked.connect(self.toggle_list)
        head.addWidget(hide)
        v.addLayout(head)
        add = tagged(QPushButton(t("add_music")), "primary")
        add.setIcon(icon("upload", "#FFFFFF"))
        add.clicked.connect(self.upload_music)
        v.addWidget(add)
        self.tracks = QListWidget()
        self.tracks.setIconSize(QSize(40, 40))
        self.tracks.itemDoubleClicked.connect(self._play_selected)
        v.addWidget(self.tracks, 1)
        self.empty = tagged(QLabel(""), "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        v.addWidget(self.empty)
        tools = QHBoxLayout()
        tools.addStretch(1)
        for name, tip, fn in (("edit", t("edit_music"), self.edit_track), ("trash", t("delete"), self.delete_track)):
            b = icon_btn(name, tip)
            b.clicked.connect(fn)
            tools.addWidget(b)
        v.addLayout(tools)
        return f

    def toggle_list(self):
        show = not self.side.isVisible()
        self.side.setVisible(show)
        self.show_btn.setVisible(not show)

    # ---------------------------------------------------------------- list
    def set_query(self, text):
        self.query = text.strip().lower()
        self.refresh_tracks()

    def refresh_tracks(self):
        self.tracks.clear()
        self._shown = [x for x in self.library.tracks if not self.query or self.query in x.search_blob()]
        for tr in self._shown:
            span = tr.play_length() or tr.duration_ms
            it = QListWidgetItem(QIcon(cover_pixmap(tr, 40)),
                                 f"{tr.title}\n{tr.artist}   ·   {format_ms(span) if span else '--:--'}")
            it.setSizeHint(QSize(0, 56))
            self.tracks.addItem(it)
        self.empty.setVisible(not self._shown)
        self.empty.setText(t("no_music_match") if self.query else t("no_music"))
        self._highlight()

    def _highlight(self):
        cur = self.queue[self.index].id if 0 <= self.index < len(self.queue) else None
        for i, tr in enumerate(self._shown):
            if tr.id == cur:
                self.tracks.setCurrentRow(i)

    def _selected(self):
        r = self.tracks.currentRow()
        return self._shown[r] if 0 <= r < len(self._shown) else None

    # ---------------------------------------------------------------- library actions
    def upload_music(self):
        dlg = TrackDialog(self.window())
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        tr = dlg.apply(Track(title="", artist="", path=self.library.import_file(dlg.file_path)), self.library)
        self.library.add_track(tr)
        self.refresh_tracks()

    def edit_track(self):
        tr = self._selected()
        if tr is None:
            notice(self, t("select_music_first"))
            return
        dlg = TrackDialog(self.window(), tr)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            dlg.apply(tr, self.library)
            self.library.save()
            self.refresh_tracks()
            self.refresh_now()

    def delete_track(self):
        tr = self._selected()
        if tr is None or not ask(self, t("delete_music", name=tr.title), destructive=True):
            return
        if self._current() is not None and self._current().id == tr.id:
            self.stop_track()
            self.queue, self.index = [], -1
        self.library.delete_track(tr)
        self.refresh_tracks()
        self.refresh_now()

    # ---------------------------------------------------------------- playback
    def _play_selected(self, _item=None):
        r = self.tracks.currentRow()
        if r >= 0:
            self.queue = list(self._shown)
            self._play_index(r)

    def _play_index(self, i):
        if not (0 <= i < len(self.queue)):
            return
        self.index = i
        tr = self.queue[i]
        self._pending_seek = tr.trim_start_ms
        self.player.setSource(QUrl.fromLocalFile(tr.path))
        self.player.play()
        self.refresh_now()
        self._highlight()
        if self.tray:
            self.tray.showMessage(t("now_playing"), f"{tr.title} - {tr.artist}", QIcon(cover_pixmap(tr, 64)), 4000)

    def _current(self):
        return self.queue[self.index] if 0 <= self.index < len(self.queue) else None

    def refresh_now(self):
        tr = self._current()
        self.cur_cover.set_track(tr)
        self.prev_cover.set_track(self.queue[self.index - 1] if tr and self.index > 0 else None)
        self.next_cover.set_track(self.queue[self.index + 1] if tr and self.index < len(self.queue) - 1 else None)
        if tr is None:
            self.now_title.setText(t("nothing_playing"))
            self.now_sub.setText(t("play_hint"))
            self.progress.setRange(0, 0)
            self.elapsed.setText("00:00")
            self.remaining.setText("00:00")
            return
        self.now_title.setText(tr.title)
        self.now_sub.setText(tr.artist + (f" · {tr.album}" if tr.album else ""))
        self.progress.setRange(0, max(0, tr.play_length()))
        self._update_time(0)

    def _update_time(self, rel):
        tr = self._current()
        total = tr.play_length() if tr else 0
        self.elapsed.setText(format_ms(rel))
        self.remaining.setText("-" + format_ms(max(0, total - rel)))

    def _on_position(self, pos):
        tr = self._current()
        if tr is None:
            return
        if tr.trim_end_ms and pos >= tr.trim_end_ms:
            self.next_track()
            return
        rel = max(0, pos - tr.trim_start_ms)
        if not self._seeking:
            self.progress.blockSignals(True)
            self.progress.setValue(min(rel, self.progress.maximum()))
            self.progress.blockSignals(False)
        self._update_time(rel)

    def _on_duration(self, dur):
        tr = self._current()
        if tr is not None and dur and tr.duration_ms != dur:
            tr.duration_ms = dur
            self.library.save()
            self.refresh_now()
            self.refresh_tracks()

    def _on_status(self, status):
        if status == QMediaPlayer.MediaStatus.LoadedMedia and self._pending_seek is not None:
            self.player.setPosition(self._pending_seek)
            self._pending_seek = None
        if status == QMediaPlayer.MediaStatus.EndOfMedia and self._current() is not None:
            self.next_track()

    def _on_state(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.btn_play.setIcon(icon("pause" if playing else "play"))

    def _seek_done(self):
        tr = self._current()
        if tr is not None:
            self.player.setPosition(tr.trim_start_ms + self.progress.value())
        self._seeking = False

    def toggle_play(self):
        st = self.player.playbackState()
        if st == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        elif st == QMediaPlayer.PlaybackState.PausedState:
            self.player.play()
        elif self._current() is not None:
            self._play_index(self.index)
        elif self._shown:
            self.queue = list(self._shown)
            self._play_index(max(0, self.tracks.currentRow()))

    def next_track(self):
        if self.index + 1 < len(self.queue):
            self._play_index(self.index + 1)
        else:
            self.stop_track()

    def prev_track(self):
        tr = self._current()
        if tr is None:
            return
        if self.player.position() - tr.trim_start_ms > 3000 or self.index == 0:
            self.player.setPosition(tr.trim_start_ms)
        else:
            self._play_index(self.index - 1)

    def stop_track(self):
        self.player.stop()
        self._pending_seek = None
        self.progress.setValue(0)
        self._update_time(0)


def _unused():
    return (shutil, uuid)

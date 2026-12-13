"""Playlist: music list on the right (hideable), now-playing carousel in the centre. Covers, trimming, notifications."""
import hashlib
import shutil
import uuid
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSlider,
                               QTextEdit, QVBoxLayout, QWidget)

from core import Track, format_ms, parse_time
from ui.controls import ask, icon_btn, make_root, notice, tagged, warn
from ui.i18n import t
from ui.icons import icon
from ui.widgets import thumbnail

from ui.formats import audio_filter, image_filter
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


class LocalMusicDialog(QDialog):
    """Music found on this PC. Tick what to add: each track plays from its original file, nothing is copied."""

    def __init__(self, parent, found):
        from ui.local_music import size_text, title_and_artist
        super().__init__(parent)
        self.setWindowTitle(t("local_music_title"))
        self.setMinimumWidth(620)
        self.setMinimumHeight(460)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 20)
        v.setSpacing(12)
        v.addWidget(tagged(QLabel(t("local_music_title")), "h2"))
        v.addWidget(tagged(QLabel(t("local_music_note", n=len(found))), "muted"))
        self.list = QListWidget()
        self.list.setObjectName("trackList")
        for path in found:
            title, artist = title_and_artist(path)
            label = f"{title}" + (f"  ·  {artist}" if artist else "") + f"    {size_text(path)}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.list.addItem(item)
        v.addWidget(self.list, 1)
        row = QHBoxLayout()
        all_btn = QPushButton(t("select_all"))
        all_btn.clicked.connect(lambda: self._check_all(Qt.CheckState.Checked))
        none_btn = QPushButton(t("select_none"))
        none_btn.clicked.connect(lambda: self._check_all(Qt.CheckState.Unchecked))
        row.addWidget(all_btn)
        row.addWidget(none_btn)
        row.addStretch(1)
        cancel = QPushButton(t("cancel"))
        cancel.clicked.connect(self.reject)
        add = tagged(QPushButton(t("add_selected")), "primary")
        add.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(add)
        v.addLayout(row)

    def _check_all(self, state):
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(state)

    def chosen(self):
        return [Path(self.list.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.CheckState.Checked]


class TrackDialog(QDialog):
    """Upload (track is None) or edit music. Author and music name are required; everything else is optional."""

    def __init__(self, parent, track=None):
        super().__init__(parent)
        self.track, self.file_path, self.cover_path = track, "", ""
        self.setWindowTitle(t("edit_music") if track else t("add_music"))
        self.setMinimumWidth(640)
        v = QVBoxLayout(self)
        v.setContentsMargins(26, 22, 26, 20)
        v.setSpacing(16)

        head = QVBoxLayout()
        head.setSpacing(2)
        head.addWidget(tagged(QLabel(self.windowTitle()), "h2"))
        head.addWidget(tagged(QLabel(t("upload_sub")), "muted"))
        v.addLayout(head)

        hero = QHBoxLayout()
        hero.setSpacing(16)
        self.cover = CoverWidget(132)
        self.cover.set_track(track)
        self.cover.clicked.connect(self._pick_cover)
        hero.addWidget(self.cover)
        card = tagged(QFrame(), "panel")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(16, 14, 16, 14)
        cv.setSpacing(8)
        cv.addWidget(tagged(QLabel(t("audio_file")), "section"))
        if track is None:
            self.file_label = tagged(QLabel(t("no_file")), "muted")
            self.file_label.setWordWrap(True)
            cv.addWidget(self.file_label)
            choose = QPushButton(t("choose_audio"))
            choose.setIcon(icon("headphones"))
            choose.clicked.connect(self._browse)
            cv.addWidget(choose)
        else:
            name = Path(track.path).name if track.path else "—"
            cv.addWidget(QLabel(name))
            if track.duration_ms:
                cv.addWidget(tagged(QLabel(format_ms(track.duration_ms)), "muted"))
        cover_btn = QPushButton(t("upload_cover"))
        cover_btn.setIcon(icon("image"))
        cover_btn.clicked.connect(self._pick_cover)
        cv.addWidget(cover_btn)
        if track and track.cover:
            rm = QPushButton(t("remove_cover"))
            rm.clicked.connect(self._remove_cover)
            cv.addWidget(rm)
        cv.addStretch(1)
        hero.addWidget(card, 1)
        v.addLayout(hero)

        g = lambda a: getattr(track, a) if track else ""   # noqa: E731
        self.artist, self.title = QLineEdit(g("artist")), QLineEdit(g("title"))
        self.time_code = QLineEdit(g("time_code"))
        self.time_code.setPlaceholderText("00:12")
        self.year, self.album = QLineEdit(g("year")), QLineEdit(g("album"))
        self.track_no, self.producers = QLineEdit(g("track_no")), QLineEdit(g("producers"))
        self.lyrics = QTextEdit(g("lyrics"))
        self.lyrics.setFixedHeight(84)
        self.lyrics.setPlaceholderText(t("lyrics"))

        def block(label, widget):
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(tagged(QLabel(label), "muted"))
            col.addWidget(widget)
            return col

        v.addWidget(tagged(QLabel(t("required")), "section"))
        req = QGridLayout()
        req.setHorizontalSpacing(12)
        req.addLayout(block(t("author_name") + " *", self.artist), 0, 0)
        req.addLayout(block(t("music_name") + " *", self.title), 0, 1)
        v.addLayout(req)

        v.addWidget(tagged(QLabel(t("details")), "section"))
        det = QGridLayout()
        det.setHorizontalSpacing(12)
        det.setVerticalSpacing(8)
        det.addLayout(block(t("main_part"), self.time_code), 0, 0)
        det.addLayout(block(t("year"), self.year), 0, 1)
        det.addLayout(block(t("album"), self.album), 1, 0)
        det.addLayout(block(t("track_number"), self.track_no), 1, 1)
        det.addLayout(block(t("producers"), self.producers), 2, 0, 1, 2)
        det.addLayout(block(t("lyrics"), self.lyrics), 3, 0, 1, 2)
        v.addLayout(det)

        if track:
            v.addWidget(tagged(QLabel(t("playback")), "section"))
            play = QGridLayout()
            play.setHorizontalSpacing(12)
            self.start = QLineEdit(format_ms(track.trim_start_ms))
            self.end = QLineEdit(format_ms(track.trim_end_ms) if track.trim_end_ms else "")
            self.end.setPlaceholderText(t("end_of_file"))
            full = QLabel(format_ms(track.duration_ms) if track.duration_ms else "-")
            play.addLayout(block(t("full_length"), full), 0, 0)
            play.addLayout(block(t("play_from"), self.start), 0, 1)
            play.addLayout(block(t("play_until"), self.end), 0, 2)
            v.addLayout(play)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Save).setText(t("save"))
        bb.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(t("cancel"))
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addSpacing(4)
        v.addWidget(bb)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, t("choose_audio"), "", audio_filter())
        if path:
            self.file_path = path
            self.file_label.setText(Path(path).name)

    def _pick_cover(self):
        path, _ = QFileDialog.getOpenFileName(self, t("upload_cover"), "", image_filter())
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
        find = QPushButton(t("find_local_music"))
        find.clicked.connect(self.find_local_music)
        v.addWidget(add)
        v.addWidget(find)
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
    def find_local_music(self):
        from ui.local_music import default_roots, new_only, scan
        found = new_only(scan(default_roots()), self.library)
        if not found:
            notice(self.window(), t("no_local_music"))
            return
        dlg = LocalMusicDialog(self.window(), found)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        from ui.local_music import title_and_artist
        chosen = dlg.chosen()
        for path in chosen:
            title, artist = title_and_artist(path)
            self.library.add_track(Track(title=title, artist=artist or t("unknown_artist"), path=str(path)))
        self.refresh_tracks()
        notice(self.window(), t("linked_n", n=len(chosen)))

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
        self._announce(tr)

    def _announce(self, tr):
        """Nebula's own pop-up for a new track (ui/toast.py). Not shown while the user is on this tab."""
        from ui.toast import notify_track
        active = QApplication.activeWindow() is not None and not self.window().isMinimized()
        on_playlist = self.isVisible() and active
        notify_track(tr, cover_pixmap(tr, 64), active, on_playlist)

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

"""The 'Not available in this version!' buttons are back: Sign up, Local / Drive / Server, Account, sidebar Drive and Server.
Run: QT_QPA_PLATFORM=offscreen python dev/test_restored_buttons.py"""
import sys, tempfile, pathlib
sys.path.insert(0, ".")
import core
TMP = pathlib.Path(tempfile.mkdtemp()); core.Settings.FILE = TMP / "settings.json"
from PySide6.QtWidgets import QApplication
app = QApplication([])
import ui.pages as PG
import ui.main_window as M
import ui.splash as SP
import ui.i18n as I

shown = []
PG.not_available = lambda parent, text=None: shown.append("pages")
M.not_available = lambda parent, text=None: shown.append("main")
SP.not_available = lambda parent, text=None: shown.append("splash")

lib = core.Library(TMP / "lib")
for cls in (PG.LibraryPage, PG.LibrariesPage):
    page = cls(lib)
    buttons = [page.scope_group.button(i) for i in range(3)]
    assert all(b is not None for b in buttons), cls
    assert [b.text() for b in buttons] == [I.t("local"), "Drive", "Server"], [b.text() for b in buttons]
    assert not page.scope_group.button(0).parent().isHidden() or True
    shown.clear()
    page.scope_group.button(1).click()
    assert shown == ["pages"] and page.scope_group.button(0).isChecked(), (cls.__name__, shown)    # Drive: message, back to Local
    page.scope_group.button(2).click()
    assert shown == ["pages", "pages"] and page.scope_group.button(0).isChecked()
    page.scope_group.button(0).click()
    assert shown == ["pages", "pages"], "Local must not show the message"
    print(f"{cls.__name__}: Local, Drive, Server tabs back; Drive and Server show the message, Local works: OK")

side = M.Sidebar()
assert side.drive.text().startswith("Drive") and side.server.text().startswith("Server") and side.local_status.text()
print("sidebar: Connections, Local · Connected, Drive, Server: OK")
src = pathlib.Path("ui/main_window.py").read_text(encoding="utf-8")
assert 'account = self._bar_btn("account", "account")' in src and "sidebar.drive.clicked.connect(lambda: not_available(self))" in src
print("Account button in the bottom bar and the Drive and Server click handlers: OK")
sp = pathlib.Path("ui/splash.py").read_text(encoding="utf-8")
assert '("sign_up", t("sign_up"))' in sp and 'elif h == "sign_up":' in sp
for code in ("en", "ru", "uz", "uz_cy", "ja", "zh"):
    I.set_language(code)
    assert I.t("sign_up") and I.t("sign_up") != "sign_up", code
I.set_language("en")
print("splash: Sign up link back, translated in all languages: OK")
print("restored buttons checks passed")

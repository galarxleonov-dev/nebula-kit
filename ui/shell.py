"""Windows Explorer right-click entries (Move to Hangar, Upscale img, Img resize) in HKCU, so no admin rights are needed."""
import sys
from pathlib import Path

from core import ASSETS, SHELL_ITEMS, log
from ui.i18n import t

ACTIONS = {"Move to Hangar": ("hangar", "shell_hangar"), "Upscale img": ("upscale", "shell_upscale"),
           "Img resize": ("resize", "shell_resize")}
ROOT = r"Software\Classes\*\shell"


def supported():
    return sys.platform == "win32"


def _command(action):
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):
        return f'"{exe}" --action {action} "%1"'
    pyw = exe.with_name("pythonw.exe")
    main = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{pyw if pyw.exists() else exe}" "{main}" --action {action} "%1"'


def install(enabled):
    """enabled: {entry name: bool}. Creates the checked entries and removes the others. Returns the number installed."""
    if not supported():
        return 0
    import winreg
    count = 0
    for name in SHELL_ITEMS:
        action, label_key = ACTIONS[name]
        path = rf"{ROOT}\NebulaKit.{action}"
        if enabled.get(name, True):
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path) as k:
                winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, t(label_key))
                winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, str(ASSETS / "NebulaKit.ico"))
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path + r"\command") as k:
                winreg.SetValueEx(k, "", 0, winreg.REG_SZ, _command(action))
            count += 1
        else:
            _delete(winreg, path)
    log.info("Shell integration installed: %d entries", count)
    return count


def _delete(winreg, path):
    for sub in (path + r"\command", path):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
        except OSError:
            pass


def uninstall():
    if not supported():
        return
    import winreg
    for action, _ in ACTIONS.values():
        _delete(winreg, rf"{ROOT}\NebulaKit.{action}")
    log.info("Shell integration removed")

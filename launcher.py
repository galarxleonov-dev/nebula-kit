import ctypes
import os
import subprocess
import sys

APP_TITLE = "Nebula Kit"


def base_dir():
    # Works both as a .py file and as the built .exe, as long as the exe sits in the project folder.
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def message(text, error=False):
    ctypes.windll.user32.MessageBoxW(0, text, APP_TITLE, 0x10 if error else 0x40)


def main():
    root = base_dir()
    main_py = os.path.join(root, "main.py")
    pythonw = os.path.join(root, ".venv", "Scripts", "pythonw.exe")

    if not os.path.isfile(main_py):
        message("main.py was not found. Put NebulaKit.exe in the Nebula Kit project folder, "
                "next to main.py.", error=True)
        return 1
    if not os.path.isfile(pythonw):
        message("The app environment (.venv) is missing. Run start.bat once from the project "
                "folder to set it up, then open Nebula Kit again.", error=True)
        return 1

    subprocess.Popen([pythonw, main_py], cwd=root,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
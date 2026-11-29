"""One running Nebula Kit at a time. A second launch (for example from the right-click menu) hands its request to the first."""
import json

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

NAME = "NebulaKit-single-instance"


def send(payload, timeout=700):
    sock = QLocalSocket()
    sock.connectToServer(NAME)
    if not sock.waitForConnected(timeout):
        return False
    sock.write((json.dumps(payload) + "\n").encode("utf-8"))
    sock.flush()
    ok = sock.waitForBytesWritten(timeout)
    sock.disconnectFromServer()
    return ok


class Server(QObject):
    message = Signal(dict)

    def __init__(self):
        super().__init__()
        QLocalServer.removeServer(NAME)
        self.server = QLocalServer(self)
        self.server.listen(NAME)
        self.server.newConnection.connect(self._accept)

    def _accept(self):
        while self.server.hasPendingConnections():
            conn = self.server.nextPendingConnection()
            conn.waitForReadyRead(500)
            for line in bytes(conn.readAll()).decode("utf-8", "replace").splitlines():
                try:
                    self.message.emit(json.loads(line))
                except ValueError:
                    pass
            conn.disconnectFromServer()

"""Offline harness: prohibit Python socket connect/DNS and launching child executables."""
import sys
def deny(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "subprocess.Popen", "os.system", "os.exec"}:
        raise RuntimeError("Offline audit guard: "+event)
sys.addaudithook(deny)
import pytest
raise SystemExit(pytest.main(sys.argv[1:]))

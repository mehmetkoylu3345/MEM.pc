"""Derlemeden önce çalışan hızlı kontroller: biri bozulursa EXE yayımlanmaz."""
import glob
import py_compile
import unittest

import remote


class FakeApp:
    cfg = {"apps": {"not defteri": "notepad.exe"}, "memory": []}

    def find_app(self, name):
        return None


class MemTests(unittest.TestCase):
    def test_syntax(self):
        for path in glob.glob("*.py"):
            py_compile.compile(path, doraise=True)

    def test_encryption(self):
        key = remote.derive("ABCD2345EFGH6789JKLM")["key"]
        sealed = remote.seal(key, {"cmd": "ping"}, remote.AAD_CMD)
        self.assertEqual(remote.unseal(key, sealed, remote.AAD_CMD)["cmd"], "ping")
        other = remote.derive("ZZZZ2345EFGH6789JKLM")["key"]
        with self.assertRaises(Exception):
            remote.unseal(other, sealed, remote.AAD_CMD)

    def test_blocked_commands(self):
        for cmd, args in [("shutdown", {}), ("open_app", {"name": "yok"}),
                          ("open_url", {"url": "file:///c:/x"}), ("olmayan", {})]:
            ok, _ = remote.execute(FakeApp(), cmd, args)
            self.assertFalse(ok, cmd)


if __name__ == "__main__":
    unittest.main()

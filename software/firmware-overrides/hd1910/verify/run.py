"""Offline regression entry point. No SSH or live hardware."""
import contextlib
import io
from pathlib import Path
import sys
import unittest

if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here.parent/'fixes'))
    for source in here.parent.glob('*/*.py'):
        compile(source.read_bytes(), str(source), 'exec')
    tests = unittest.defaultTestLoader.discover(str(here))
    with contextlib.redirect_stdout(io.StringIO()):
        result = unittest.TextTestRunner(verbosity=1).run(tests)
    sys.exit(not result.wasSuccessful())

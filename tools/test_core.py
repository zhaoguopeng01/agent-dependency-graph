"""Run only the archived G6.0 core checks on artificial records."""
import sys
import unittest
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"logic/04_方法与代码/G6.0"))
    unittest.main(module=None, argv=["test_core", "tests.test_g60"])

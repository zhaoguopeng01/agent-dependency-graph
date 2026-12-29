"""Point all original G5 (rc14) test imports to G5.1 in this isolated interpreter."""
import unittest
from unittest.mock import patch
from g51 import *
import network14
from subject11 import tr

def deny(*a,**kw):
    raise AssertionError("Model calls disabled")

def run():
    with patch.object(network14,'Network14',G51),patch.object(tr.bridge.gpt_api,'complete',deny),patch.object(tr.bridge.gpt_api.core,'invoke',deny):
        suite=unittest.defaultTestLoader.discover(str(HERE51.parent/'G4_rc14_v1'),pattern='test_*14.py')
        import test_guard14,test_work14,real14
        assert test_guard14.Network14 is test_work14.Network14 is real14.Network14 is G51
        r=unittest.TextTestRunner().run(suite)
        assert r.wasSuccessful() and not r.skipped and r.testsRun==43
if __name__=='__main__':run()

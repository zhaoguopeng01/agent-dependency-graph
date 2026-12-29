"""G5 public research entry point. Byte-identical implementation and wire format."""
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1] / "G4_rc14_v1"
sys.path.insert(0, str(BASE))
from network14 import Network14 as G5
VERSION = "G5"
WIRE_VERSION = "G4-rc14"

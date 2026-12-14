"""Tests of the mirror; none of them touches the network."""

import sys
from pathlib import Path

# The package lives in src/, which is also where the Docker image runs it.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

"""Build the self-contained PD82 experiment with PD81 reader firmware."""

import argparse
from pathlib import Path
from unittest.mock import patch
from .pack_device import package
from .race_first import device, wiring

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    with patch.object(device, "DeviceOutput", wiring("cold", True)):
        package(args.build, args.dest, lanes=True)

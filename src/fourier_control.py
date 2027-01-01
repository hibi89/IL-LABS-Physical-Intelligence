"""PD88. Same rolling median and DC rejection, no harmonic projection."""

from unittest.mock import patch
from . import fourier_trial as ft


def centered(x, k):
    if k != 3 or x.ndim != 2:
        raise ValueError("rolling control only")
    return x - x.mean(axis=-1, keepdims=True)


def study():
    with patch.object(ft, "METHODS", ("rolling",)), patch.object(
        ft, "READERS", ("cpuA0",)
    ), patch.object(ft, "project", centered):
        data, times = ft.study()
    return [
        {k.replace("/rolling/", "/median/"): v for k, v in d.items()}
        for d in (data, times)
    ]


if __name__ == "__main__":
    p = ft.argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=ft.Path)
    g.add_argument("--replay", type=ft.Path)
    args = p.parse_args()
    data, times = study()
    if args.out:
        ft.save(args.out, data, times)
    elif data != ft.json.loads((args.replay / "run.json").read_text()):
        raise ValueError("PD88 replay mismatch")

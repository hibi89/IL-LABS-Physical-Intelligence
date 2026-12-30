"""PD64: spend 4 KiB of recorder RAM on fixed-size frames."""

from .paired_queue import main, study as paired
from .phase_queue import study as phases


def study(build):
    sweep, _ = phases(build, wide=True)
    runs, t = paired(build, sliced=True, wide=True)
    return dict(sweep=sweep, paired=runs), t


if __name__ == "__main__":
    main(study)

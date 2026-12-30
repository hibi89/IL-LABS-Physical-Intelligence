"""PD62. Single-frame preparation with priority for sensor pushes."""

from .paired_queue import study, main

if __name__ == "__main__":
    main(lambda build: study(build, True))

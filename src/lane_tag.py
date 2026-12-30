"""PD81. Attach fixed lane IDs at the modeled digitizer boundary."""

from .race_first import study, main

if __name__ == "__main__":
    main(lambda build: study(build, tags=True))

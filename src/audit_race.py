"""PD80. Audit each newly observed lane and every sixteenth valid winner."""

from .race_first import study, main

if __name__ == "__main__":
    main(lambda build: study(build, audit=True))

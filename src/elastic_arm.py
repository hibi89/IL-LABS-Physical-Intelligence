"""PD52. Delay frame interrupts until their recorded group is available."""

from .spool_arm import main, study

if __name__ == "__main__":
    main(lambda build: study(build, adaptive=True))

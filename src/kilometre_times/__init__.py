"""Harness racing times from different racecourses, distances, starts and days, on one scale."""

from ._version import __version__
from .scale import Run, Scale, check, clock, seconds

__all__ = ["Run", "Scale", "check", "clock", "seconds", "__version__"]

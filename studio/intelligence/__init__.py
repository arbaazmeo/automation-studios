"""The YouTube Intelligence engine: research channels, find outliers, suggest topics.

It is independent of the Video Production Engine (scripts, pictures, voice, render, publish).
The only things it shares with the rest of the app are:
  * `studio.contracts`  - the data shapes both engines agree on (e.g. TopicBrief)
  * `studio.config`     - settings
  * `studio.youtube`    - the signed-in YouTube connection (read through `api_get` only)
tests/test_boundaries.py enforces this."""

from studio.intelligence.errors import IntelligenceError, SourceError
from studio.intelligence.service import Intelligence

__all__ = ["Intelligence", "IntelligenceError", "SourceError"]

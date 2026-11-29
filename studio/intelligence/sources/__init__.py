"""Where research data comes from. Each source returns plain dicts and raises SourceError."""

from typing import Protocol


class Source(Protocol):
    """What the engine needs from a data source (YouTube today; others can follow)."""

    def connected(self) -> bool: ...

    def lookup(self, ref: str) -> dict:
        """{id, title, handle, uploads, subscribers} for a channel link, @handle or id."""
        ...

    def recent_videos(self, uploads: str) -> list[dict]:
        """The channel's latest public videos: id, title, published, views, likes, comments,
        seconds, short."""
        ...

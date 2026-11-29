"""Data shapes shared by the Intelligence engine and the Video Production engine.

Both sides may import from here; neither may import the other's internals."""

from studio.contracts.topic_brief import Evidence, TopicBrief

__all__ = ["Evidence", "TopicBrief"]

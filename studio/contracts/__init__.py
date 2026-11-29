"""Data shapes shared by the Intelligence engine and the Video Production engine.

Both sides may import from here; neither may import the other's internals."""

from studio.contracts.topic_brief import Evidence, TopicBrief
from studio.contracts.writer_fields import FitError, WriterFields, research_text, to_writer_fields

__all__ = [
    "Evidence",
    "FitError",
    "TopicBrief",
    "WriterFields",
    "research_text",
    "to_writer_fields",
]

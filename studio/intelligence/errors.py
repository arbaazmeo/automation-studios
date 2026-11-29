"""Errors the engine raises. Messages are written for the person using the app."""


class IntelligenceError(Exception):
    """Something to tell the user in plain words."""


class SourceError(IntelligenceError):
    """A data source (YouTube) couldn't answer."""

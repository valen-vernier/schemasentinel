"""Analyzer plugins; importing this package registers every built-in rule."""

from app.analyzers import design, indexes, pii, quality

__all__ = ["design", "indexes", "pii", "quality"]

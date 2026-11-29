"""Analyzer plugins; importing this package registers every built-in rule."""

from app.analyzers import design, indexes

__all__ = ["design", "indexes"]

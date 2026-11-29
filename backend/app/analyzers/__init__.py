"""Analyzer plugins; importing this package registers every built-in rule."""

from app.analyzers import design, indexes, maintenance, performance, pii, quality

__all__ = ["design", "indexes", "maintenance", "performance", "pii", "quality"]

"""Expose models and source processing for dynamic annotations."""

from .comment_annotation import CommentAnnotationRuleExtractor
from .comment_markers import CommentMarkerDiscovery, CommentMarkerRouter, CommentMarkerRoutes
from .matcher import AnnotationMatcher
from .models import (
    AnnotationDirective,
    AnnotationFindRule,
    AnnotationFoundResult,
    DetectedMarker,
    FoundMatch,
)

__all__ = [
    "AnnotationDirective",
    "AnnotationFindRule",
    "AnnotationFoundResult",
    "CommentAnnotationRuleExtractor",
    "CommentMarkerDiscovery",
    "CommentMarkerRouter",
    "CommentMarkerRoutes",
    "DetectedMarker",
    "FoundMatch",
    "AnnotationMatcher",
]
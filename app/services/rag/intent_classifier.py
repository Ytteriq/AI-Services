"""
app/services/rag/intent_classifier.py – Fast query intent and adaptive response length classifier.

Categorizes user inquiries to dynamically calibrate response depth and formatting:
1. SHORT: Direct factual questions, yes/no queries, specific single details, simple follow-ups.
2. DETAILED: Why choose/visit, benefits/advantages, comprehensive facility/amenity overviews,
   cross-topic summaries, comparisons, and recommendations.
3. BALANCED: Standard informative inquiries.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class ResponseMode(str, Enum):
    SHORT = "short"
    DETAILED = "detailed"
    BALANCED = "balanced"


@dataclass
class QueryIntent:
    mode: ResponseMode
    is_yes_no: bool = False
    is_comparative: bool = False
    is_overview: bool = False
    is_direct_detail: bool = False
    detected_triggers: List[str] = field(default_factory=list)
    recommended_max_tokens: int = 768


# ---------------------------------------------------------------------------
# Regex patterns for Short Response triggers
# ---------------------------------------------------------------------------
_YES_NO_RE = re.compile(
    r"^(is|are|can|do|does|will|should|would|has|have|could|may)\b",
    re.IGNORECASE,
)

_DIRECT_FACTUAL_RE = re.compile(
    r"\b(what\s+time|when\s+is|where\s+is|how\s+much\b|how\s+far\b|what\s+is\s+the\b.*?\b(?:price|cost|fee|charge|rate|phone|email|address|password|wifi|wi-fi|check-?in|checkout|deposit))\b",
    re.IGNORECASE,
)

_SPECIFIC_ATTRIBUTE_RE = re.compile(
    r"\b(check-?in\s+time|checkout\s+time|wi-?fi\s+password|pet\s+fee|parking\s+fee|cancellation\s+deadline|cancellation\s+fee|room\s+rate|deposit\s+amount)\b",
    re.IGNORECASE,
)

_SIMPLE_FOLLOW_UP_RE = re.compile(
    r"^(and\s+|what\s+about\s+|how\s+about\s+|is\s+that\s+|does\s+it\s+|any\s+fee\s+for\s+that)",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Regex patterns for Detailed Response triggers
# ---------------------------------------------------------------------------
_WHY_CHOOSE_RE = re.compile(
    r"\b(why\s+(?:should\s+i\s+|would\s+i\s+|to\s+)?(?:choose|visit|stay|book|come)\b|reasons?\s+to\s+(?:choose|visit|stay)|what\s+makes\b.*?\b(?:unique|special|great|better))\b",
    re.IGNORECASE,
)

_BENEFITS_RE = re.compile(
    r"\b(benefits?|advantages?|perks?|highlights?|features?\s+and\s+benefits?|why\s+is\s+it\s+worth)\b",
    re.IGNORECASE,
)

_EXPLAIN_ALL_RE = re.compile(
    r"\b(explain\s+all|list\s+all|tell\s+me\s+about\s+all|all\s+(?:available\s+)?(?:facilities|amenities|services|features|options|offerings)|what\s+(?:facilities|amenities|services)\s+(?:do\s+you\s+have|are\s+available|do\s+you\s+offer)|overview\s+of|everything\s+included|comprehensive\s+guide)\b",
    re.IGNORECASE,
)

_COMPARATIVE_RE = re.compile(
    r"\b(compare|difference\s+between|how\s+does\s+.*\s+differ\s+from|which\s+.*?\bis\s+(?:better|best|preferred)|pros\s+and\s+cons|versus|vs\.?)\b",
    re.IGNORECASE,
)

_RECOMMENDATION_RE = re.compile(
    r"\b(recommend|recommendations?|what\s+(?:do\s+you|would\s+you)\s+suggest|best\s+option\s+for|what\s+should\s+i\s+(?:choose|pick|book))\b",
    re.IGNORECASE,
)

_SUMMARIZE_RE = re.compile(
    r"\b(summarize|summary\s+of|breakdown\s+of|roundup\s+of|give\s+me\s+a\s+summary)\b",
    re.IGNORECASE,
)


def classify_query_intent(query: str, context_chunks_count: int = 1) -> QueryIntent:
    """
    Classify the user question into an adaptive response length category.
    Runs in < 0.1 ms with zero external model calls.
    """
    cleaned = query.strip()
    words = cleaned.split()
    word_count = len(words)
    triggers: List[str] = []

    # 1. Check Detailed Response Triggers (Higher precedence if explicitly asked)
    is_why_choose = bool(_WHY_CHOOSE_RE.search(cleaned))
    if is_why_choose:
        triggers.append("why_choose_or_visit")

    is_benefits = bool(_BENEFITS_RE.search(cleaned))
    if is_benefits:
        triggers.append("benefits_or_advantages")

    is_overview = bool(_EXPLAIN_ALL_RE.search(cleaned))
    if is_overview:
        triggers.append("explain_all_facilities")

    is_comparative = bool(_COMPARATIVE_RE.search(cleaned))
    if is_comparative:
        triggers.append("compare_options")

    is_recommendation = bool(_RECOMMENDATION_RE.search(cleaned))
    if is_recommendation:
        triggers.append("give_recommendations")

    is_summarize = bool(_SUMMARIZE_RE.search(cleaned))
    if is_summarize:
        triggers.append("summarize_topics")

    if is_why_choose or is_benefits or is_overview or is_comparative or is_recommendation or is_summarize:
        return QueryIntent(
            mode=ResponseMode.DETAILED,
            is_comparative=is_comparative,
            is_overview=is_overview or is_why_choose,
            detected_triggers=triggers,
            recommended_max_tokens=1024,
        )

    # 2. Check Short Response Triggers
    is_yes_no = bool(_YES_NO_RE.match(cleaned)) and word_count <= 14
    if is_yes_no:
        triggers.append("yes_no_question")

    is_direct_factual = bool(_DIRECT_FACTUAL_RE.search(cleaned))
    if is_direct_factual:
        triggers.append("direct_factual_detail")

    is_specific_attribute = bool(_SPECIFIC_ATTRIBUTE_RE.search(cleaned)) and word_count <= 10
    if is_specific_attribute:
        triggers.append("specific_attribute_query")

    is_simple_followup = bool(_SIMPLE_FOLLOW_UP_RE.match(cleaned)) and word_count <= 8
    if is_simple_followup:
        triggers.append("simple_follow_up")

    if is_yes_no or is_direct_factual or is_specific_attribute or is_simple_followup:
        return QueryIntent(
            mode=ResponseMode.SHORT,
            is_yes_no=is_yes_no,
            is_direct_detail=is_direct_factual or is_specific_attribute,
            detected_triggers=triggers,
            recommended_max_tokens=384,
        )

    # 3. Default Balanced Response
    return QueryIntent(
        mode=ResponseMode.BALANCED,
        detected_triggers=["standard_query"],
        recommended_max_tokens=768,
    )

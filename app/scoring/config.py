"""
Scoring configuration constants.

Defines weights, thresholds, and multipliers for the 7-factor complexity scoring model.
"""

from typing import Dict, Tuple

# ==================== Factor Weights ====================

FACTOR_WEIGHTS: Dict[str, float] = {
    "data_model": 0.20,        # 20% - Data Model Complexity
    "business_logic": 0.25,     # 25% - Business Logic & Metrics
    "report_complexity": 0.15,  # 15% - Report/Dashboard Complexity
    "security": 0.15,           # 15% - Security & Compliance
    "integration": 0.10,        # 10% - Integration & Dependencies
    "data_quality": 0.10,       # 10% - Data Quality & Governance
    "scale": 0.05,              # 5% - Enterprise Scale Factors
}

# Verify weights sum to 1.0
assert abs(sum(FACTOR_WEIGHTS.values()) - 1.0) < 0.001, "Factor weights must sum to 1.0"


# ==================== Factor Max Points ====================

FACTOR_MAX_POINTS: Dict[str, int] = {
    "data_model": 20,
    "business_logic": 25,
    "report_complexity": 15,
    "security": 15,
    "integration": 10,
    "data_quality": 10,
    "scale": 5,
}


# ==================== Sub-Factor Points ====================

# Factor 1: Data Model Complexity (20 pts)
DATA_MODEL_SUB_FACTORS = {
    "query_subject_count": (0, 4),
    "relationship_complexity": (0, 4),
    "calculated_columns": (0, 4),
    "data_source_diversity": (0, 4),
    "olap_dependencies": (0, 4),
}

# Factor 2: Business Logic (25 pts)
BUSINESS_LOGIC_SUB_FACTORS = {
    "expression_complexity": (0, 6),
    "kpi_metrics": (0, 5),
    "filter_complexity": (0, 4),
    "prompt_logic": (0, 5),
    "custom_scripts": (0, 5),
}

# Factor 3: Report Complexity (15 pts)
REPORT_SUB_FACTORS = {
    "visualization_count": (0, 3),
    "layout_depth": (0, 3),
    "drill_operations": (0, 3),
    "conditional_formatting": (0, 3),
    "bursting_rules": (0, 3),
}

# Factor 4: Security (15 pts)
SECURITY_SUB_FACTORS = {
    "row_level_security": (0, 5),
    "object_security": (0, 4),
    "auth_complexity": (0, 3),
    "compliance_requirements": (0, 3),
}

# Factor 5: Integration (10 pts)
INTEGRATION_SUB_FACTORS = {
    "data_source_types": (0, 3),
    "external_dependencies": (0, 3),
    "inter_report_dependencies": (0, 4),
}

# Factor 6: Data Quality (10 pts)
DATA_QUALITY_SUB_FACTORS = {
    "metadata_completeness": (0, 3),
    "documentation": (0, 3),
    "naming_conventions": (0, 2),
    "data_lineage": (0, 2),
}

# Factor 7: Scale (5 pts)
SCALE_SUB_FACTORS = {
    "asset_volume": (0, 2),
    "active_users": (0, 2),
    "execution_frequency": (0, 1),
}


# ==================== Complexity Levels ====================

# (min_score, max_score, level_name, emoji)
COMPLEXITY_LEVELS: list[Tuple[int, int, str, str]] = [
    (1, 25, "low", "🟢"),
    (26, 50, "medium", "🟡"),
    (51, 75, "high", "🟠"),
    (76, 100, "critical", "🔴"),
]


# ==================== Effort Multipliers ====================

# Base effort per asset type (hours)
BASE_EFFORT_HOURS = {
    "model": 8.0,          # Framework Manager model
    "report": 4.0,         # Simple report
    "dashboard": 6.0,       # Dashboard
    "data_source": 2.0,    # Data source connection
}

# Multipliers based on complexity level
EFFORT_MULTIPLIERS: Dict[str, Tuple[float, float]] = {
    "low": (1.0, 1.5),          # 1x baseline
    "medium": (2.0, 3.0),        # 2-3x
    "high": (4.0, 6.0),          # 4-6x
    "critical": (7.0, 10.0),     # 7-10x+
}


# ==================== Scoring Thresholds ====================

# Thresholds for categorizing metrics

# Query subject count thresholds
QUERY_SUBJECT_THRESHOLDS = {
    "simple": (0, 10),
    "moderate": (11, 30),
    "complex": (31, 100),
    "very_complex": (101, float('inf')),
}

# Relationship count thresholds
RELATIONSHIP_THRESHOLDS = {
    "simple": (0, 5),
    "moderate": (6, 15),
    "complex": (16, 50),
    "very_complex": (51, float('inf')),
}

# Expression complexity thresholds (nesting depth)
EXPRESSION_DEPTH_THRESHOLDS = {
    "simple": (0, 2),
    "moderate": (3, 5),
    "complex": (6, 10),
    "very_complex": (11, float('inf')),
}


# ==================== Recommendation Templates ====================

RECOMMENDATIONS = {
    "low_complexity": [
        "Suitable for automated migration with minimal manual intervention",
        "Standard LookML patterns can be applied",
        "Estimated migration time: {effort_hours} hours",
    ],
    "medium_complexity": [
        "Semi-automated migration recommended with manual review",
        "Some expressions may need refactoring for Looker",
        "Plan for testing and validation phase",
        "Estimated migration time: {effort_hours} hours",
    ],
    "high_complexity": [
        "Manual rebuild recommended for optimal Looker design",
        "Complex calculations should be reviewed by BI developer",
        "Consider breaking into smaller components",
        "Extensive testing required",
        "Estimated migration time: {effort_hours} hours",
    ],
    "critical_complexity": [
        "Complete redesign required - do not attempt direct migration",
        "CRITICAL: Contains features with no direct Looker equivalent",
        "Engage Looker specialist for architecture review",
        "Plan for significant development and testing effort",
        "May require custom solutions or workarounds",
        "Estimated migration time: {effort_hours}+ hours",
    ],
}

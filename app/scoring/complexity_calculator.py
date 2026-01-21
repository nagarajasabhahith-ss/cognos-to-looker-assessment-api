"""
Complexity Calculator - Main orchestrator for 7-factor complexity scoring.

Calculates migration complexity based on parsed Cognos models and reports.
"""

from typing import Dict, List, Any, Tuple
from datetime import datetime

# Import cognos parser models
import sys
from pathlib import Path

cognos_parser_path = Path("/cognos-parser")
if str(cognos_parser_path) not in sys.path:
    sys.path.insert(0, str(cognos_parser_path))

import models

from app.scoring.config import (
    FACTOR_WEIGHTS, FACTOR_MAX_POINTS, COMPLEXITY_LEVELS,
    EFFORT_MULTIPLIERS, BASE_EFFORT_HOURS, RECOMMENDATIONS,
    DATA_MODEL_SUB_FACTORS, BUSINESS_LOGIC_SUB_FACTORS,
    REPORT_SUB_FACTORS, SECURITY_SUB_FACTORS,
    INTEGRATION_SUB_FACTORS, DATA_QUALITY_SUB_FACTORS, SCALE_SUB_FACTORS,
    QUERY_SUBJECT_THRESHOLDS, RELATIONSHIP_THRESHOLDS, EXPRESSION_DEPTH_THRESHOLDS,
)


class ComplexityCalculator:
    """
    Main complexity calculator implementing the 7-factor scoring model.
    """
    
    def __init__(self):
        """Initialize the calculator."""
        pass
    
    def calculate_model_complexity(
        self,
        model: models.CognosModel,
        total_assets: int = 0,
        total_users: int = 0,
    ) -> Dict[str, Any]:
        """
        Calculate complexity score for a Framework Manager model.
        
        Args:
            model: Parsed CognosModel
            total_assets: Total number of assets in assessment (for scale factor)
            total_users: Total active users (for scale factor)
            
        Returns:
            Dictionary with total score, breakdown, level, and recommendations
        """
        # Calculate all 7 factors
        factor_scores = {}
        
        factor_scores["data_model"] = self._score_data_model(model)
        factor_scores["business_logic"] = self._score_business_logic_model(model)
        factor_scores["security"] = self._score_security(model)
        factor_scores["integration"] = self._score_integration_model(model)
        factor_scores["data_quality"] = self._score_data_quality_model(model)
        factor_scores["scale"] = self._score_scale(total_assets, total_users)
        factor_scores["report_complexity"] = {"score": 0, "sub_factors": {}}  # N/A for models
        
        # Calculate total weighted score
        total_score = self._calculate_total_score(factor_scores)
        
        # Determine complexity level
        complexity_level = self._get_complexity_level(total_score)
        
        # Generate recommendations
        recommendations = self._generate_recommendations(complexity_level, factor_scores, "model")
        
        # Calculate effort estimate
        effort_hours = self._calculate_effort("model", complexity_level)
        
        return {
            "total_score": total_score,
            "complexity_level": complexity_level,
            "factor_scores": factor_scores,
            "recommendations": recommendations,
            "estimated_effort_hours": effort_hours,
            "calculated_at": datetime.utcnow().isoformat(),
        }
    
    def calculate_report_complexity(
        self,
        report: models.CognosReport,
        total_assets: int = 0,
        total_users: int = 0,
    ) -> Dict[str, Any]:
        """
        Calculate complexity score for a Cognos report.
        
        Args:
            report: Parsed CognosReport
            total_assets: Total number of assets
            total_users: Total active users
            
        Returns:
            Dictionary with total score, breakdown, level, and recommendations
        """
        # Calculate all 7 factors
        factor_scores = {}
        
        factor_scores["report_complexity"] = self._score_report(report)
        factor_scores["business_logic"] = self._score_business_logic_report(report)
        factor_scores["security"] = {"score": 0, "sub_factors": {}}  # RLS typically in FM model
        factor_scores["integration"] = self._score_integration_report(report)
        factor_scores["data_quality"] = self._score_data_quality_report(report)
        factor_scores["scale"] = self._score_scale(total_assets, total_users)
        factor_scores["data_model"] = {"score": 0, "sub_factors": {}}  # N/A for reports
        
        # Calculate total weighted score
        total_score = self._calculate_total_score(factor_scores)
        
        # Determine complexity level
        complexity_level = self._get_complexity_level(total_score)
        
        # Generate recommendations
        recommendations = self._generate_recommendations(complexity_level, factor_scores, "report")
        
        # Calculate effort estimate
        effort_hours = self._calculate_effort("report", complexity_level)
        
        return {
            "total_score": total_score,
            "complexity_level": complexity_level,
            "factor_scores": factor_scores,
            "recommendations": recommendations,
            "estimated_effort_hours": effort_hours,
            "calculated_at": datetime.utcnow().isoformat(),
        }
    
    # ==================== Factor 1: Data Model Complexity (20 pts) ====================
    
    def _score_data_model(self, model: models.CognosModel) -> Dict[str, Any]:
        """Score data model complexity."""
        sub_factors = {}
        
        # Sub-factor 1: Query Subject Count (0-4pts)
        qs_count = len(model.query_subjects)
        sub_factors["query_subject_count"] = self._categorize_count(
            qs_count, QUERY_SUBJECT_THRESHOLDS, 4
        )
        
        # Sub-factor 2: Relationship Complexity (0-4pts)
        rel_count = len(model.relationships)
        sub_factors["relationship_complexity"] = self._categorize_count(
            rel_count, RELATIONSHIP_THRESHOLDS, 4
        )
        
        # Sub-factor 3: Calculated Columns (0-4pts)
        calc_count = sum(
            1 for qs in model.query_subjects
            for item in qs.query_items
            if item.is_calculated
        )
        sub_factors["calculated_columns"] = min(4, (calc_count // 5))  # 1pt per 5 calcs
        
        # Sub-factor 4: Data Source Diversity (0-4pts)
        ds_count = len(model.data_sources)
        sub_factors["data_source_diversity"] = min(4, ds_count - 1) if ds_count > 0 else 0
        
        # Sub-factor 5: OLAP Dependencies (0-4pts)
        olap_count = sum(1 for ds in model.data_sources if ds.source_type in ['olap', 'cube'])
        sub_factors["olap_dependencies"] = min(4, olap_count * 2)  # 2pts per OLAP source
        
        total = sum(sub_factors.values())
        
        return {"score": total, "sub_factors": sub_factors}
    
    # ==================== Factor 2: Business Logic (25 pts) ====================
    
    def _score_business_logic_model(self, model: models.CognosModel) -> Dict[str, Any]:
        """Score business logic for Framework Manager model."""
        sub_factors = {}
        
        # Collect all expressions
        expressions = []
        for qs in model.query_subjects:
            for item in qs.query_items:
                if item.expression:
                    expressions.append(item.expression)
            expressions.extend(qs.filters)
        
        # Sub-factor 1: Expression Complexity (0-6pts)
        avg_complexity = sum(e.complexity_score for e in expressions) / len(expressions) if expressions else 0
        sub_factors["expression_complexity"] = min(6, int(avg_complexity / 15))  # Scale 0-100 to 0-6
        
        # Sub-factor 2: KPI/Metric Definitions (0-5pts)
        kpi_count = sum(1 for e in expressions if any(p in e.detected_patterns for p in ['ratio', 'percentage', 'variance']))
        sub_factors["kpi_metrics"] = min(5, kpi_count // 2)
        
        # Sub-factor 3: Filter Complexity (0-4pts)
        filter_count = sum(len(qs.filters) for qs in model.query_subjects)
        sub_factors["filter_complexity"] = min(4, filter_count // 3)
        
        # Sub-factor 4: Prompt Logic (0-5pts)
        macro_count = len(model.macros)
        sub_factors["prompt_logic"] = min(5, macro_count // 2)
        
        # Sub-factor 5: Custom Scripts (0-5pts) - N/A for FM models
        sub_factors["custom_scripts"] = 0
        
        total = sum(sub_factors.values())
        
        return {"score": total, "sub_factors": sub_factors}
    
    def _score_business_logic_report(self, report: models.CognosReport) -> Dict[str, Any]:
        """Score business logic for report."""
        sub_factors = {}
        
        # Collect expressions from conditional formatting
        expressions = [cf.condition for cf in report.conditional_formats]
        
        # Expression complexity
        avg_complexity = sum(e.complexity_score for e in expressions) / len(expressions) if expressions else 0
        sub_factors["expression_complexity"] = min(6, int(avg_complexity / 15))
        
        # KPIs - check visualizations
        sub_factors["kpi_metrics"] = min(5, sum(1 for v in report.visualizations if v.viz_type == 'gauge'))
        
        # Filter complexity - N/A for reports typically
        sub_factors["filter_complexity"] = 0
        
        # Prompt logic
        prompt_score = len(report.prompts) // 2
        cascading_bonus = sum(1 for p in report.prompts if p.is_cascading)
        sub_factors["prompt_logic"] = min(5, prompt_score + cascading_bonus)
        
        # Custom scripts
        sub_factors["custom_scripts"] = 5 if report.contains_javascript else 0
        
        total = sum(sub_factors.values())
        
        return {"score": total, "sub_factors": sub_factors}
    
    # ==================== Factor 3: Report Complexity (15 pts) ====================
    
    def _score_report(self, report: models.CognosReport) -> Dict[str, Any]:
        """Score report/dashboard complexity."""
        sub_factors = {}
        
        # Visualization count
        viz_count = len(report.visualizations)
        sub_factors["visualization_count"] = min(3, viz_count // 3)
        
        # Layout depth
        sub_factors["layout_depth"] = min(3, report.layout_depth)
        
        # Drill operations
        drill_count = len(report.drill_throughs)
        sub_factors["drill_operations"] = min(3, drill_count)
        
        # Conditional formatting
        cf_count = len(report.conditional_formats)
        sub_factors["conditional_formatting"] = min(3, cf_count // 2)
        
        # Bursting
        sub_factors["bursting_rules"] = 3 if report.has_bursting else 0
        
        # Bonus for Active Reports
        if report.is_active_report:
            sub_factors["visualization_count"] = min(3, sub_factors["visualization_count"] + 1)
        
        total = sum(sub_factors.values())
        
        return {"score": total, "sub_factors": sub_factors}
    
    # ==================== Factor 4: Security (15 pts) ====================
    
    def _score_security(self, model: models.CognosModel) -> Dict[str, Any]:
        """Score security complexity."""
        sub_factors = {}
        
        # Row-level security
        rls_count = len(model.security_filters)
        cam_filters = sum(1 for sf in model.security_filters if sf.contains_cam_macros)
        sub_factors["row_level_security"] = min(5, rls_count + cam_filters)
        
        # Object security - approximate based on namespaces
        namespace_count = len(set(qs.namespace for qs in model.query_subjects if qs.namespace))
        sub_factors["object_security"] = min(4, namespace_count)
        
        # Auth complexity - based on parameters
        auth_params = sum(1 for key in model.parameters if 'auth' in key.lower() or 'user' in key.lower())
        sub_factors["auth_complexity"] = min(3, auth_params)
        
        # Compliance - manual flag (would need external input)
        sub_factors["compliance_requirements"] = 0  # Placeholder
        
        total = sum(sub_factors.values())
        
        return {"score": total, "sub_factors": sub_factors}
    
    # ==================== Factor 5: Integration (10 pts) ====================
    
    def _score_integration_model(self, model: models.CognosModel) -> Dict[str, Any]:
        """Score integration complexity for model."""
        sub_factors = {}
        
        # Data source types
        unique_ds_types = len(set(ds.source_type for ds in model.data_sources))
        sub_factors["data_source_types"] = min(3, unique_ds_types)
        
        # External dependencies (OLAP, SAP BW, etc.)
        external_ds = sum(1 for ds in model.data_sources if ds.source_type in ['olap', 'sap_bw', 'rest'])
        sub_factors["external_dependencies"] = min(3, external_ds)
        
        # Inter-report dependencies - N/A for models
        sub_factors["inter_report_dependencies"] = 0
        
        total = sum(sub_factors.values())
        
        return {"score": total, "sub_factors": sub_factors}
    
    def _score_integration_report(self, report: models.CognosReport) -> Dict[str, Any]:
        """Score integration complexity for report."""
        sub_factors = {}
        
        # Data source types - based on package ref
        sub_factors["data_source_types"] = 1 if report.package_reference else 0
        
        # External dependencies
        sub_factors["external_dependencies"] = 0  # Would need deeper analysis
        
        # Inter-report dependencies (drill-throughs)
        sub_factors["inter_report_dependencies"] = min(4, len(report.drill_throughs))
        
        total = sum(sub_factors.values())
        
        return {"score": total, "sub_factors": sub_factors}
    
    # ==================== Factor 6: Data Quality (10 pts) ====================
    
    def _score_data_quality_model(self, model: models.CognosModel) -> Dict[str, Any]:
        """Score data quality for model."""
        sub_factors = {}
        
        # Metadata completeness (descriptions)
        total_items = len(model.query_subjects)
        items_with_desc = sum(1 for qs in model.query_subjects if qs.description)
        completeness_pct = (items_with_desc / total_items * 100) if total_items > 0 else 0
        sub_factors["metadata_completeness"] = 3 if completeness_pct > 75 else 2 if completeness_pct > 50 else 1 if completeness_pct > 25 else 0
        
        # Documentation - reverse score (less is worse)
        sub_factors["documentation"] = sub_factors["metadata_completeness"]  # Same metric
        
        # Naming conventions - check for consistent naming
        names = [qs.name for qs in model.query_subjects]
        sub_factors["naming_conventions"] = self._check_naming_conventions(names)
        
        # Data lineage - can we trace calculations
        has_lineage = sum(1 for qs in model.query_subjects if qs.subject_type == 'model')
        sub_factors["data_lineage"] = min(2, has_lineage // 5)
        
        total = sum(sub_factors.values())
        
        return {"score": total, "sub_factors": sub_factors}
    
    def _score_data_quality_report(self, report: models.CognosReport) -> Dict[str, Any]:
        """Score data quality for report."""
        sub_factors = {}
        
        # Metadata completeness
        sub_factors["metadata_completeness"] = 3 if report.description else 0
        
        # Documentation
        sub_factors["documentation"] = sub_factors["metadata_completeness"]
        
        # Naming conventions
        viz_names = [v.name for v in report.visualizations if v.name]
        sub_factors["naming_conventions"] = self._check_naming_conventions(viz_names) if viz_names else 0
        
        # Data lineage
        sub_factors["data_lineage"] = 0
        
        total = sum(sub_factors.values())
        
        return {"score": total, "sub_factors": sub_factors}
    
    # ==================== Factor 7: Scale (5 pts) ====================
    
    def _score_scale(self, total_assets: int, total_users: int) -> Dict[str, Any]:
        """Score enterprise scale factors."""
        sub_factors = {}
        
        # Asset volume
        if total_assets > 1000:
            sub_factors["asset_volume"] = 2
        elif total_assets > 100:
            sub_factors["asset_volume"] = 1
        else:
            sub_factors["asset_volume"] = 0
        
        # Active users
        if total_users > 500:
            sub_factors["active_users"] = 2
        elif total_users > 100:
            sub_factors["active_users"] = 1
        else:
            sub_factors["active_users"] = 0
        
        # Execution frequency - placeholder
        sub_factors["execution_frequency"] = 0
        
        total = sum(sub_factors.values())
        
        return {"score": total, "sub_factors": sub_factors}
    
    # ==================== Helper Methods ====================
    
    def _categorize_count(self, count: int, thresholds: Dict, max_points: int) -> int:
        """Categorize a count into score based on thresholds."""
        if count <= thresholds["simple"][1]:
            return 0
        elif count <= thresholds["moderate"][1]:
            return max_points // 3
        elif count <= thresholds["complex"][1]:
            return (max_points * 2) // 3
        else:
            return max_points
    
    def _check_naming_conventions(self, names: List[str]) -> int:
        """Check naming convention consistency (0-2 pts)."""
        if not names:
            return 0
        
        # Check for consistent casing
        has_camel = sum(1 for n in names if any(c.isupper() for c in n[1:]))
        has_snake = sum(1 for n in names if '_' in n)
        has_space = sum(1 for n in names if ' ' in n)
        
        # If mostly one convention, good
        total = len(names)
        max_convention = max(has_camel, has_snake, has_space)
        
        if max_convention / total > 0.8:
            return 2  # Consistent
        elif max_convention / total > 0.5:
            return 1  # Mostly consistent
        else:
            return 0  # Inconsistent
    
    def _calculate_total_score(self, factor_scores: Dict[str, Dict]) -> int:
        """Calculate weighted total score from factor scores."""
        total = 0
        
        for factor_name, factor_data in factor_scores.items():
            score = factor_data["score"]
            weight = FACTOR_WEIGHTS[factor_name]
            max_points = FACTOR_MAX_POINTS[factor_name]
            
            # Normalize to 0-100 scale and apply weight
            normalized = (score / max_points) * 100 if max_points > 0 else 0
            weighted = normalized * weight
            total += weighted
        
        return int(total)
    
    def _get_complexity_level(self, total_score: int) -> str:
        """Determine complexity level from total score."""
        for min_score, max_score, level, emoji in COMPLEXITY_LEVELS:
            if min_score <= total_score <= max_score:
                return level
        
        return "medium"  # Default
    
    def _calculate_effort(self, asset_type: str, complexity_level: str) -> float:
        """Calculate effort estimate in hours."""
        base_effort = BASE_EFFORT_HOURS.get(asset_type, 4.0)
        multiplier_range = EFFORT_MULTIPLIERS[complexity_level]
        
        # Use average of range
        avg_multiplier = (multiplier_range[0] + multiplier_range[1]) / 2.0
        
        return base_effort * avg_multiplier
    
    def _generate_recommendations(
        self,
        complexity_level: str,
        factor_scores: Dict[str, Dict],
        asset_type: str
    ) -> List[str]:
        """Generate specific recommendations based on scores."""
        recommendations = []
        
        # Get base recommendations for complexity level
        base_recs = RECOMMENDATIONS[f"{complexity_level}_complexity"]
        effort = self._calculate_effort(asset_type, complexity_level)
        
        for rec in base_recs:
            recommendations.append(rec.format(effort_hours=f"{effort:.1f}"))
        
        # Add specific recommendations based on high sub-factor scores
        for factor_name, factor_data in factor_scores.items():
            if factor_data["score"] > FACTOR_MAX_POINTS[factor_name] * 0.7:  # >70% of max
                if factor_name == "security":
                    recommendations.append("SECURITY: Review row-level security migration to Looker access_filters")
                elif factor_name == "business_logic" and factor_data["sub_factors"].get("custom_scripts", 0) > 0:
                    recommendations.append("SCRIPTS: Custom JavaScript will need manual conversion")
                elif factor_name == "integration" and factor_data["sub_factors"].get("external_dependencies", 0) > 0:
                    recommendations.append("INTEGRATION: OLAP/external data sources require careful migration planning")
        
        return recommendations

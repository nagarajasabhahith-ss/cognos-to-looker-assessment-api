"""
Scoring Service - Orchestrates complexity scoring workflow.

Handles:
- Running complexity calculations
- Persisting scores to database
- Generating recommendations
- Calculating aggregate statistics
"""

import sys
import logging
from typing import Dict, List, Any, Optional
from pathlib import Path
from uuid import UUID
from datetime import datetime

# Add cognos-parser to path
cognos_parser_path = Path("/cognos-parser")
if str(cognos_parser_path) not in sys.path:
    sys.path.insert(0, str(cognos_parser_path))

import models
from xml_parser.framework_manager_parser import FrameworkManagerParser
from xml_parser.report_parser import ReportParser

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.database import Asset, ComplexityScore, AssessmentRun
from app.scoring.complexity_calculator import ComplexityCalculator

logger = logging.getLogger(__name__)


class ScoringService:
    """Service for calculating complexity scores."""
    
    def __init__(self):
        """Initialize the service."""
        self.calculator = ComplexityCalculator()
        self.fm_parser = FrameworkManagerParser()
        self.report_parser = ReportParser()
    
    async def score_asset(
        self,
        asset_id: UUID,
        file_path: Optional[str],
        db: AsyncSession,
    ) -> ComplexityScore:
        """
        Calculate complexity score for an asset.
        
        Args:
            asset_id: Asset ID
            file_path: Path to original file (if available)
            db: Database session
            
        Returns:
            Created ComplexityScore record
        """
        # Get asset
        result = await db.execute(
            select(Asset).where(Asset.id == asset_id)
        )
        asset = result.scalars().first()
        
        if not asset:
            raise ValueError(f"Asset {asset_id} not found")
        
        logger.info(f"Scoring asset: {asset.name} (type: {asset.asset_type})")
        
        try:
            # Get total counts for scale factor
            result = await db.execute(
                select(Asset).where(Asset.assessment_id == asset.assessment_id)
            )
            all_assets = result.scalars().all()
            total_assets = len(all_assets)
            
            # Calculate based on asset type
            if asset.asset_type in ["model", "query_subject"]:
                score_result = await self._score_model_asset(
                    asset, file_path, total_assets, db
                )
            else:  # report
                score_result = await self._score_report_asset(
                    asset, file_path, total_assets, db
                )
            
            # Create ComplexityScore record
            complexity_score = ComplexityScore(
                asset_id=asset.id,
                run_id=asset.run_id,
                total_score=score_result["total_score"],
                complexity_level=score_result["complexity_level"],
                factor_scores=score_result["factor_scores"],
                sub_factor_scores=self._extract_sub_factors(score_result["factor_scores"]),
                recommendations=score_result["recommendations"],
            )
            
            db.add(complexity_score)
            await db.commit()
            await db.refresh(complexity_score)
            
            logger.info(
                f"Scored asset {asset.name}: {score_result['total_score']} "
                f"({score_result['complexity_level']})"
            )
            
            return complexity_score
            
        except Exception as e:
            logger.error(f"Error scoring asset {asset.name}: {e}", exc_info=True)
            raise
    
    async def score_all_assets_in_run(
        self,
        run_id: UUID,
        db: AsyncSession,
    ) -> List[ComplexityScore]:
        """
        Score all assets in an assessment run.
        
        Args:
            run_id: Assessment run ID
            db: Database session
            
        Returns:
            List of created ComplexityScore records
        """
        logger.info(f"Scoring all assets in run {run_id}")
        
        # Get all assets in run
        result = await db.execute(
            select(Asset).where(Asset.run_id == run_id)
        )
        assets = result.scalars().all()
        
        scores = []
        for asset in assets:
            try:
                score = await self.score_asset(asset.id, None, db)
                scores.append(score)
            except Exception as e:
                logger.warning(f"Failed to score asset {asset.id}: {e}")
                continue
        
        logger.info(f"Scored {len(scores)}/{len(assets)} assets in run {run_id}")
        return scores
    
    async def get_assessment_summary(
        self,
        assessment_id: UUID,
        db: AsyncSession,
    ) -> Dict[str, Any]:
        """
        Calculate aggregate summary for assessment.
        
        Args:
            assessment_id: Assessment ID
            db: Database session
            
        Returns:
            Summary statistics
        """
        # Get all assets and scores
        result = await db.execute(
            select(Asset, ComplexityScore)
            .join(ComplexityScore, Asset.id == ComplexityScore.asset_id, isouter=True)
            .where(Asset.assessment_id == assessment_id)
        )
        rows = result.all()
        
        assets = [row[0] for row in rows]
        scores = [row[1] for row in rows if row[1]]
        
        # Calculate statistics
        total_assets = len(assets)
        scored_assets = len(scores)
        
        # Complexity distribution
        complexity_dist = {
            "low": sum(1 for s in scores if s.complexity_level == "low"),
            "medium": sum(1 for s in scores if s.complexity_level == "medium"),
            "high": sum(1 for s in scores if s.complexity_level == "high"),
            "critical": sum(1 for s in scores if s.complexity_level == "critical"),
        }
        
        # Average scores
        avg_total_score = sum(s.total_score for s in scores) / scored_assets if scored_assets > 0 else 0
        
        # Estimated effort
        from app.scoring.config import EFFORT_MULTIPLIERS, BASE_EFFORT_HOURS
        
        total_effort = 0.0
        for score in scores:
            asset = next((a for a in assets if a.id == score.asset_id), None)
            if asset:
                base = BASE_EFFORT_HOURS.get(asset.asset_type, 4.0)
                multiplier_range = EFFORT_MULTIPLIERS[score.complexity_level]
                avg_mult = (multiplier_range[0] + multiplier_range[1]) / 2.0
                total_effort += base * avg_mult
        
        # High-risk items (critical + high)
        risk_count = complexity_dist["high"] + complexity_dist["critical"]
        
        return {
            "total_assets": total_assets,
            "scored_assets": scored_assets,
            "complexity_distribution": complexity_dist,
            "average_score": round(avg_total_score, 1),
            "estimated_effort_hours": round(total_effort, 1),
            "risk_count": risk_count,
            "assessment_status": "completed" if scored_assets == total_assets else "in_progress",
        }
    
    async def _score_model_asset(
        self,
        asset: Asset,
        file_path: Optional[str],
        total_assets: int,
        db: AsyncSession,
    ) -> Dict[str, Any]:
        """Score a model asset."""
        # If we don't have the file, create a minimal model from metadata
        if not file_path or not Path(file_path).exists():
            # Use metadata from asset
            model = self._create_model_from_metadata(asset)
        else:
            # Re-parse the file
            model = self.fm_parser.parse_model_file(file_path)
        
        # Calculate complexity
        return self.calculator.calculate_model_complexity(
            model=model,
            total_assets=total_assets,
            total_users=0,  # TODO: Get from assessment config
        )
    
    async def _score_report_asset(
        self,
        asset: Asset,
        file_path: Optional[str],
        total_assets: int,
        db: AsyncSession,
    ) -> Dict[str, Any]:
        """Score a report asset."""
        # If we don't have the file, create a minimal report from metadata
        if not file_path or not Path(file_path).exists():
            # Use metadata from asset
            report = self._create_report_from_metadata(asset)
        else:
            # Re-parse the file
            report = self.report_parser.parse_report_file(file_path)
        
        # Calculate complexity
        return self.calculator.calculate_report_complexity(
            report=report,
            total_assets=total_assets,
            total_users=0,  # TODO: Get from assessment config
        )
    
    def _create_model_from_metadata(self, asset: Asset) -> models.CognosModel:
        """Create a minimal CognosModel from asset metadata."""
        meta = asset.meta or {}
        
        # Create minimal model with counts from metadata
        model = models.CognosModel(
            name=asset.name,
            namespace=meta.get("namespace"),
            query_subjects=[
                models.QuerySubject(
                    name=f"QS_{i}",
                    subject_type="data_source",
                    query_items=[],
                )
                for i in range(meta.get("query_subject_count", 0))
            ],
            relationships=[
                models.Relationship(
                    source_subject=f"QS_{i}",
                    target_subject=f"QS_{i+1}",
                    cardinality="1:n",
                    join_type="inner",
                )
                for i in range(min(meta.get("relationship_count", 0), 10))
            ],
            security_filters=[],
            data_sources=[],
        )
        
        return model
    
    def _create_report_from_metadata(self, asset: Asset) -> models.CognosReport:
        """Create a minimal CognosReport from asset metadata."""
        meta = asset.meta or {}
        
        # Create minimal report with counts from metadata
        report = models.CognosReport(
            name=asset.name,
            description=meta.get("description"),
            package_reference=meta.get("package_reference"),
            visualizations=[
                models.Visualization(
                    viz_type=vtype,
                    name=f"Viz_{i}",
                    data_items=[],
                )
                for i, vtype in enumerate(meta.get("visualization_types", []))
            ],
            prompts=[],
            drill_throughs=[],
            conditional_formats=[],
            layout_depth=meta.get("layout_depth", 0),
            contains_javascript=meta.get("contains_javascript", False),
            is_active_report=meta.get("is_active_report", False),
            has_bursting=meta.get("has_bursting", False),
        )
        
        return report
    
    def _extract_sub_factors(self, factor_scores: Dict[str, Dict]) -> Dict[str, Any]:
        """Extract sub-factors from factor scores."""
        sub_factors = {}
        
        for factor_name, factor_data in factor_scores.items():
            if "sub_factors" in factor_data:
                sub_factors[factor_name] = factor_data["sub_factors"]
        
        return sub_factors

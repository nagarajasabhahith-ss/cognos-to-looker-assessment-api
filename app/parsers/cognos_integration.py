"""
Cognos Parser Integration - Connects cognos-parser package to assessment API.

Handles:
- File upload and parsing
- Conversion of parser models to database models
- Database persistence
- Progress tracking
"""

import sys
import logging
from typing import Dict, List, Any, Optional
from pathlib import Path
from uuid import UUID

# Add cognos-parser to Python path
cognos_parser_path = Path("/cognos-parser")
if str(cognos_parser_path) not in sys.path:
    sys.path.insert(0, str(cognos_parser_path))

# Import from cognos-parser package
import models
import utils
from xml_parser.framework_manager_parser import FrameworkManagerParser
from xml_parser.report_parser import ReportParser

from app.models.database import Asset, ComplexityScore, AssessmentRun
from app.models.schemas import AssetResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

logger = logging.getLogger(__name__)


class CognosIntegration:
    """Integration layer between cognos-parser and assessment API."""
    
    def __init__(self):
        """Initialize the integration."""
        self.fm_parser = FrameworkManagerParser()
        self.report_parser = ReportParser()
    
    async def parse_and_persist_model(
        self,
        file_path: str,
        assessment_id: UUID,
        run_id: UUID,
        db: AsyncSession,
    ) -> List[Asset]:
        """
        Parse a Framework Manager model file and persist to database.
        
        Args:
            file_path: Path to model XML file
            assessment_id: Assessment ID
            run_id: Assessment run ID
            db: Database session
            
        Returns:
            List of created Asset records
        """
        logger.info(f"Parsing Framework Manager model: {file_path}")
        
        try:
            # Parse using cognos-parser
            model: models.CognosModel = self.fm_parser.parse_model_file(file_path)
            
            # Convert to database assets
            assets = await self._convert_model_to_assets(
                model, assessment_id, run_id, db
            )
            
            logger.info(f"Created {len(assets)} assets from model: {model.name}")
            return assets
            
        except Exception as e:
            logger.error(f"Error parsing model: {e}", exc_info=True)
            raise
    
    async def parse_and_persist_report(
        self,
        file_path: str,
        assessment_id: UUID,
        run_id: UUID,
        db: AsyncSession,
    ) -> Asset:
        """
        Parse a Cognos report file and persist to database.
        
        Args:
            file_path: Path to report XML file
            assessment_id: Assessment ID
            run_id: Assessment run ID
            db: Database session
            
        Returns:
            Created Asset record
        """
        logger.info(f"Parsing Cognos report: {file_path}")
        
        try:
            # Parse using cognos-parser
            report: models.CognosReport = self.report_parser.parse_report_file(file_path)
            
            # Convert to database asset
            asset = await self._convert_report_to_asset(
                report, assessment_id, run_id, db
            )
            
            logger.info(f"Created asset for report: {report.name}")
            return asset
            
        except Exception as e:
            logger.error(f"Error parsing report: {e}", exc_info=True)
            raise
    
    
    async def _convert_model_to_assets(
        self,
        model: models.CognosModel,
        assessment_id: UUID,
        run_id: UUID,
        db: AsyncSession,
    ) -> List[Asset]:
        """Convert CognosModel to database Asset records."""
        assets = []
        
        # Create main model asset
        model_asset = Asset(
            assessment_id=assessment_id,
            run_id=run_id,
            asset_type="model",
            name=model.name,
            path=model.namespace or "/",
            cognos_id=None,
            meta={
                "namespace": model.namespace,
                "query_subject_count": len(model.query_subjects),
                "relationship_count": len(model.relationships),
                "security_filter_count": len(model.security_filters),
                "data_source_count": len(model.data_sources),
                "parameter_count": len(model.parameters),
                "macro_count": len(model.macros),
            }
        )
        
        db.add(model_asset)
        await db.flush()  # Get the ID
        assets.append(model_asset)
        
        # Create assets for query subjects (as separate assets for granular tracking)
        for qs in model.query_subjects:
            qs_asset = Asset(
                assessment_id=assessment_id,
                run_id=run_id,
                asset_type="query_subject",
                name=qs.name,
                path=f"{model.namespace}/{qs.name}" if model.namespace else qs.name,
                cognos_id=None,
                meta={
                    "subject_type": qs.subject_type.value,
                    "query_item_count": len(qs.query_items),
                    "has_sql": qs.sql_definition is not None,
                    "filter_count": len(qs.filters),
                    "calculated_item_count": sum(1 for item in qs.query_items if item.is_calculated),
                }
            )
            
            db.add(qs_asset)
            await db.flush()
            assets.append(qs_asset)
        
        await db.commit()
        return assets
    
    async def _convert_report_to_asset(
        self,
        report: models.CognosReport,
        assessment_id: UUID,
        run_id: UUID,
        db: AsyncSession,
    ) -> Asset:
        """Convert CognosReport to database Asset record."""
        asset = Asset(
            assessment_id=assessment_id,
            run_id=run_id,
            asset_type="report",
            name=report.name,
            path=report.package_reference or "/",
            cognos_id=None,
            meta={
                "description": report.description,
                "package_reference": report.package_reference,
                "visualization_count": len(report.visualizations),
                "prompt_count": len(report.prompts),
                "drill_through_count": len(report.drill_throughs),
                "conditional_format_count": len(report.conditional_formats),
                "layout_depth": report.layout_depth,
                "contains_javascript": report.contains_javascript,
                "is_active_report": report.is_active_report,
                "has_bursting": report.has_bursting,
                "visualization_types": [v.viz_type.value for v in report.visualizations],
            }
        )
        
        db.add(asset)
        await db.commit()
        
        return asset
    
    def detect_file_type(self, file_path: str) -> str:
        """
        Detect whether file is a Framework Manager model or report.
        
        Args:
            file_path: Path to XML file
            
        Returns:
            "model" or "report"
        """
        # Simple heuristic: check file extension and content
        path = Path(file_path)
        
        if path.suffix == '.cpf':
            return "model"
        
        # Read first few lines to detect
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content_start = f.read(1000)
                
                if '<report' in content_start.lower() or 'reportspecification' in content_start.lower():
                    return "report"
                elif '<model' in content_start.lower() or 'querysubject' in content_start.lower():
                    return "model"
                else:
                    # Default to report
                    return "report"
        except:
            return "report"

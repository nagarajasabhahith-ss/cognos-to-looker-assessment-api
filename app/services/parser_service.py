"""
Parser Service - Orchestrates parsing workflow.

Handles:
- File upload processing
- Parsing coordination
- Progress tracking
- Error handling
"""

import logging
import aiofiles
from typing import Dict, List, Any, Optional
from pathlib import Path
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.parsers.cognos_integration import CognosIntegration
from app.models.database import Assessment, AssessmentRun, Asset
from app.core.config import settings

# Import API Client
import sys
cognos_parser_path = Path("/cognos-parser")
if str(cognos_parser_path) not in sys.path:
    sys.path.insert(0, str(cognos_parser_path))
from api_client.client import CognosApiClient

logger = logging.getLogger(__name__)


class ParserService:
    """Service for parsing Cognos files."""
    
    def __init__(self):
        """Initialize the service."""
        self.integration = CognosIntegration()
        self.upload_dir = Path("/tmp/cognos_uploads")  # TODO: Make configurable
        self.upload_dir.mkdir(parents=True, exist_ok=True)
    
    async def upload_and_parse_file(
        self,
        file_content: bytes,
        filename: str,
        assessment_id: UUID,
        run_id: UUID,
        db: AsyncSession,
    ) -> Dict[str, Any]:
        """
        Upload and parse a Cognos XML file.
        
        Args:
            file_content: File bytes
            filename: Original filename
            assessment_id: Assessment ID
            run_id: Assessment run ID
            db: Database session
            
        Returns:
            Dictionary with parsing results
        """
        logger.info(f"Processing upload: {filename} for run {run_id}")
        
        try:
            # Save file temporarily
            file_path = await self._save_upload(file_content, filename, run_id)
            
            # Detect file type
            file_type = self.integration.detect_file_type(str(file_path))
            logger.info(f"Detected file type: {file_type}")
            
            # Parse based on type
            if file_type == "model":
                assets = await self.integration.parse_and_persist_model(
                    str(file_path), assessment_id, run_id, db
                )
                
                return {
                    "success": True,
                    "file_type": "model",
                    "assets_created": len(assets),
                    "asset_ids": [str(a.id) for a in assets],
                }
            
            else:  # report
                asset = await self.integration.parse_and_persist_report(
                    str(file_path), assessment_id, run_id, db
                )
                
                return {
                    "success": True,
                    "file_type": "report",
                    "assets_created": 1,
                    "asset_ids": [str(asset.id)],
                }
        
        except Exception as e:
            logger.error(f"Error processing file {filename}: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "file_type": "unknown",
                "assets_created": 0,
            }

    async def crawl_and_parse_live(
        self,
        config: Dict[str, Any],
        assessment_id: UUID,
        run_id: UUID,
        db: AsyncSession,
        mock_mode: bool = True
    ) -> Dict[str, Any]:
        """
        Crawl a live Cognos server and parse contents.
        
        Args:
            config: Connection config (url, user, pass, etc)
            assessment_id: Assessment ID
            run_id: Assessment run ID
            db: Database session
            mock_mode: Whether to use mock client
            
        Returns:
            Crawl results summary
        """
        logger.info(f"Starting live crawl for run {run_id}")
        
        try:
            # Initialize Client
            client = CognosApiClient(
                base_url=config.get("url"),
                namespace=config.get("namespace"),
                username=config.get("username"),
                password=config.get("password"),
                verify_ssl=False,
                mock_mode=mock_mode
            )
            
            # Login
            if not client.login():
                raise ValueError("Failed to authenticate with Cognos server")
                
            # Get Public Folders
            items = client.get_public_folders()
            logger.info(f"Found {len(items)} items in public folders")
            
            assets_created = 0
            
            # Process items
            for item in items:
                # Fetch XML Spec
                try:
                    spec_xml = client.get_object_specification(item.id)
                    if not spec_xml:
                        continue
                        
                    # Save to temp file to reuse existing parsing logic
                    # In a real scenario we might parse string directly, but existing methods expect file path
                    mock_filename = f"{item.id}.xml"
                    file_path = await self._save_upload(
                        spec_xml.encode('utf-8'), 
                        mock_filename, 
                        run_id
                    )
                    
                    # Determine type and parse
                    if item.type == "model" or "modelPath" in spec_xml: # Heuristic
                        await self.integration.parse_and_persist_model(
                            str(file_path), assessment_id, run_id, db
                        )
                    else:
                        await self.integration.parse_and_persist_report(
                            str(file_path), assessment_id, run_id, db
                        )
                    
                    assets_created += 1
                    
                except Exception as e:
                    logger.warning(f"Failed to process item {item.default_name}: {e}")
                    continue
            
            return {
                "success": True,
                "assets_created": assets_created,
                "crawled_items": len(items)
            }
            
        except Exception as e:
            logger.error(f"Live crawl failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "assets_created": 0
            }
    
    async def start_assessment_run(
        self,
        assessment_id: UUID,
        db: AsyncSession,
    ) -> AssessmentRun:
        """
        Start a new assessment run.
        
        Args:
            assessment_id: Assessment ID
            db: Database session
            
        Returns:
            Created AssessmentRun
        """
        # Get current run number
        result = await db.execute(
            select(AssessmentRun)
            .where(AssessmentRun.assessment_id == assessment_id)
            .order_by(AssessmentRun.run_number.desc())
        )
        last_run = result.scalars().first()
        next_run_number = (last_run.run_number + 1) if last_run else 1
        
        # Create new run
        run = AssessmentRun(
            assessment_id=assessment_id,
            run_number=next_run_number,
            status="running",
            summary={},
        )
        
        db.add(run)
        await db.commit()
        await db.refresh(run)
        
        logger.info(f"Started assessment run {run.id} (#{run.run_number})")
        return run
    
    async def update_run_status(
        self,
        run_id: UUID,
        status: str,
        summary: Optional[Dict[str, Any]],
        db: AsyncSession,
    ):
        """
        Update assessment run status.
        
        Args:
            run_id: Run ID
            status: New status
            summary: Summary data
            db: Database session
        """
        await db.execute(
            update(AssessmentRun)
            .where(AssessmentRun.id == run_id)
            .values(
                status=status,
                summary=summary or {},
                completed_at=datetime.utcnow() if status == "completed" else None,
            )
        )
        await db.commit()
        
        logger.info(f"Updated run {run_id} status to: {status}")
    
    async def get_run_progress(
        self,
        run_id: UUID,
        db: AsyncSession,
    ) -> Dict[str, Any]:
        """
        Get parsing progress for a run.
        
        Args:
            run_id: Run ID
            db: Database session
            
        Returns:
            Progress information
        """
        # Get run
        result = await db.execute(
            select(AssessmentRun).where(AssessmentRun.id == run_id)
        )
        run = result.scalars().first()
        
        if not run:
            return {"error": "Run not found"}
        
        # Count assets
        result = await db.execute(
            select(Asset).where(Asset.run_id == run_id)
        )
        assets = result.scalars().all()
        
        # Count by type
        asset_counts = {}
        for asset in assets:
            asset_counts[asset.asset_type] = asset_counts.get(asset.asset_type, 0) + 1
        
        return {
            "run_id": str(run.id),
            "status": run.status,
            "run_number": run.run_number,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "total_assets": len(assets),
            "asset_counts_by_type": asset_counts,
            "summary": run.summary,
        }
    
    async def _save_upload(
        self,
        content: bytes,
        filename: str,
        run_id: UUID,
    ) -> Path:
        """Save uploaded file to temporary location."""
        # Create run-specific directory
        run_dir = self.upload_dir / str(run_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        
        # Save file
        file_path = run_dir / filename
        async with aiofiles.open(file_path, 'wb') as f:
            await f.write(content)
        
        logger.info(f"Saved upload to: {file_path}")
        return file_path

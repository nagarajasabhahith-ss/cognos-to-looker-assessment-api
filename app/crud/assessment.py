"""
Assessment CRUD operations.
"""
from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.base import CRUDBase
from app.models.database import Assessment, AssessmentRun
from app.models.schemas import AssessmentCreate, AssessmentResponse


class CRUDAssessment(CRUDBase[Assessment, AssessmentCreate, AssessmentResponse]):
    """CRUD operations for Assessment model."""

    async def get_by_organization(
        self,
        db: AsyncSession,
        *,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 100,
    ) -> list[Assessment]:
        """Get all assessments for an organization."""
        result = await db.execute(
            select(Assessment)
            .where(Assessment.organization_id == organization_id)
            .order_by(Assessment.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def create_for_organization(
        self,
        db: AsyncSession,
        *,
        obj_in: AssessmentCreate,
        organization_id: UUID,
        user_id: UUID,
    ) -> Assessment:
        """Create assessment for an organization."""
        assessment_data = obj_in.model_dump()
        assessment = Assessment(
            **assessment_data,
            organization_id=organization_id,
            created_by=user_id,
        )
        db.add(assessment)
        await db.flush()
        await db.refresh(assessment)
        return assessment

    async def start_run(
        self,
        db: AsyncSession,
        *,
        assessment_id: UUID,
    ) -> AssessmentRun:
        """Start a new assessment run."""
        # Get the next run number
        result = await db.execute(
            select(func.max(AssessmentRun.run_number))
            .where(AssessmentRun.assessment_id == assessment_id)
        )
        max_run = result.scalar()
        next_run_number = (max_run or 0) + 1
        
        # Create new run
        run = AssessmentRun(
            assessment_id=assessment_id,
            run_number=next_run_number,
            status="running",
        )
        db.add(run)
        await db.flush()
        await db.refresh(run)
        
        # Update assessment status
        assessment = await self.get(db, assessment_id)
        if assessment:
            assessment.status = "running"
            db.add(assessment)
        
        return run

    async def get_runs(
        self,
        db: AsyncSession,
        *,
        assessment_id: UUID,
    ) -> list[AssessmentRun]:
        """Get all runs for an assessment."""
        result = await db.execute(
            select(AssessmentRun)
            .where(AssessmentRun.assessment_id == assessment_id)
            .order_by(AssessmentRun.run_number.desc())
        )
        return result.scalars().all()

    async def complete_run(
        self,
        db: AsyncSession,
        *,
        run_id: UUID,
        summary: dict,
    ) -> Optional[AssessmentRun]:
        """Mark a run as completed."""
        result = await db.execute(
            select(AssessmentRun).where(AssessmentRun.id == run_id)
        )
        run = result.scalar_one_or_none()
        
        if run:
            run.status = "completed"
            run.completed_at = datetime.utcnow()
            run.summary = summary
            db.add(run)
            await db.flush()
            await db.refresh(run)
        
        return run


assessment = CRUDAssessment(Assessment)

"""
Asset CRUD operations.
"""
from typing import Optional
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.crud.base import CRUDBase
from app.models.database import Asset, ComplexityScore, AssetDependency
from app.models.schemas import AssetResponse


class CRUDAsset(CRUDBase[Asset, dict, dict]):
    """CRUD operations for Asset model."""

    async def get_by_assessment(
        self,
        db: AsyncSession,
        *,
        assessment_id: UUID,
        asset_type: Optional[str] = None,
        complexity_level: Optional[str] = None,
        search: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[Asset]:
        """Get assets by assessment with filtering."""
        query = select(Asset).where(Asset.assessment_id == assessment_id)
        
        if asset_type:
            query = query.where(Asset.asset_type == asset_type)
        
        if search:
            query = query.where(Asset.name.ilike(f"%{search}%"))
        
        # Join with complexity scores for level filtering
        if complexity_level:
            query = (
                query.join(ComplexityScore, Asset.id == ComplexityScore.asset_id)
                .where(ComplexityScore.complexity_level == complexity_level)
            )
        
        query = query.order_by(Asset.name).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_with_score(
        self,
        db: AsyncSession,
        *,
        asset_id: UUID,
    ) -> Optional[tuple[Asset, Optional[ComplexityScore]]]:
        """Get asset with its latest complexity score."""
        # Get asset
        asset_result = await db.execute(
            select(Asset).where(Asset.id == asset_id)
        )
        asset = asset_result.scalar_one_or_none()
        
        if not asset:
            return None
        
        # Get latest complexity score
        score_result = await db.execute(
            select(ComplexityScore)
            .where(ComplexityScore.asset_id == asset_id)
            .order_by(ComplexityScore.calculated_at.desc())
            .limit(1)
        )
        score = score_result.scalar_one_or_none()
        
        return (asset, score)

    async def get_dependencies(
        self,
        db: AsyncSession,
        *,
        asset_id: UUID,
    ) -> dict:
        """Get asset dependencies (upstream and downstream)."""
        # Get assets this one depends on (upstream)
        depends_on_result = await db.execute(
            select(Asset)
            .join(AssetDependency, Asset.id == AssetDependency.target_asset_id)
            .where(AssetDependency.source_asset_id == asset_id)
        )
        depends_on = depends_on_result.scalars().all()
        
        # Get assets that depend on this one (downstream)
        used_by_result = await db.execute(
            select(Asset)
            .join(AssetDependency, Asset.id == AssetDependency.source_asset_id)
            .where(AssetDependency.target_asset_id == asset_id)
        )
        used_by = used_by_result.scalars().all()
        
        return {
            "depends_on": depends_on,
            "used_by": used_by,
        }

    async def get_complexity_distribution(
        self,
        db: AsyncSession,
        *,
        assessment_id: UUID,
    ) -> dict:
        """Get complexity level distribution for an assessment."""
        result = await db.execute(
            select(
                ComplexityScore.complexity_level,
                func.count(ComplexityScore.id).label("count")
            )
            .join(Asset, Asset.id == ComplexityScore.asset_id)
            .where(Asset.assessment_id == assessment_id)
            .group_by(ComplexityScore.complexity_level)
        )
        
        distribution = {row.complexity_level: row.count for row in result}
        return distribution

    async def get_asset_type_breakdown(
        self,
        db: AsyncSession,
        *,
        assessment_id: UUID,
    ) -> dict:
        """Get asset count by type for an assessment."""
        result = await db.execute(
            select(
                Asset.asset_type,
                func.count(Asset.id).label("count")
            )
            .where(Asset.assessment_id == assessment_id)
            .group_by(Asset.asset_type)
        )
        
        breakdown = {row.asset_type: row.count for row in result}
        return breakdown


asset = CRUDAsset(Asset)

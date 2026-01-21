"""
Asset endpoints.
"""
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, check_organization_access
from app.crud import asset as crud_asset, assessment as crud_assessment
from app.models.schemas import AssetResponse, ComplexityScoreResponse, FactorScore

router = APIRouter()


@router.get("", response_model=List[AssetResponse])
async def list_assets(
    assessment_id: Optional[UUID] = Query(None),
    asset_type: Optional[str] = Query(None),
    complexity_level: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(50, le=100),
    offset: int = Query(0),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List assets with filtering and pagination."""
    if not assessment_id:
        return []
    
    # Get assessment and verify access
    assessment = await crud_assessment.get(db, id=assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    # Get assets with filters
    assets = await crud_asset.get_by_assessment(
        db,
        assessment_id=assessment_id,
        asset_type=asset_type,
        complexity_level=complexity_level,
        search=search,
        skip=offset,
        limit=limit,
    )
    
    return [
        AssetResponse(
            id=a.id,
            assessment_id=a.assessment_id,
            asset_type=a.asset_type,
            name=a.name,
            path=a.path,
            cognos_id=a.cognos_id,
            metadata=a.meta,  # Note: using 'meta' property
            created_at=a.created_at,
        )
        for a in assets
    ]


@router.get("/{asset_id}", response_model=AssetResponse)
async def get_asset(
    asset_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get asset by ID."""
    result = await crud_asset.get_with_score(db, asset_id=asset_id)
    
    if not result:
        raise HTTPException(status_code=404, detail="Asset not found")
    
    asset, score = result
    
    # Get assessment to check access
    assessment = await crud_assessment.get(db, id=asset.assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this asset",
        )
    
    return AssetResponse(
        id=asset.id,
        assessment_id=asset.assessment_id,
        asset_type=asset.asset_type,
        name=asset.name,
        path=asset.path,
        cognos_id=asset.cognos_id,
        metadata=asset.meta,
        created_at=asset.created_at,
    )


@router.get("/{asset_id}/score", response_model=ComplexityScoreResponse)
async def get_asset_score(
    asset_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get complexity score for an asset."""
    result = await crud_asset.get_with_score(db, asset_id=asset_id)
    
    if not result:
        raise HTTPException(status_code=404, detail="Asset not found")
    
    asset, score = result
    
    # Get assessment to check access
    assessment = await crud_assessment.get(db, id=asset.assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this asset",
        )
    
    if not score:
        # Return mock score if none exists yet
        return ComplexityScoreResponse(
            id=UUID("00000000-0000-0000-0000-000000000000"),
            asset_id=asset_id,
            total_score=0,
            complexity_level="low",
            factor_scores=[],
            recommendations=[],
            calculated_at=asset.created_at,
        )
    
    # Parse factor scores from JSONB
    factor_scores_list = []
    if isinstance(score.factor_scores, list):
        factor_scores_list = [
            FactorScore(**fs) if isinstance(fs, dict) else fs
            for fs in score.factor_scores
        ]
    
    return ComplexityScoreResponse(
        id=score.id,
        asset_id=score.asset_id,
        total_score=score.total_score,
        complexity_level=score.complexity_level,
        factor_scores=factor_scores_list,
        recommendations=score.recommendations if isinstance(score.recommendations, list) else [],
        calculated_at=score.calculated_at,
    )


@router.get("/{asset_id}/dependencies")
async def get_asset_dependencies(
    asset_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get dependencies for an asset."""
    # Get asset to check access
    result = await crud_asset.get_with_score(db, asset_id=asset_id)
    
    if not result:
        raise HTTPException(status_code=404, detail="Asset not found")
    
    asset, _ = result
    
    # Get assessment to check access
    assessment = await crud_assessment.get(db, id=asset.assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this asset",
        )
    
    # Get dependencies
    dependencies = await crud_asset.get_dependencies(db, asset_id=asset_id)
    
    return {
        "asset_id": str(asset_id),
        "depends_on": [
            {
                "id": str(a.id),
                "name": a.name,
                "type": a.asset_type,
                "path": a.path,
            }
            for a in dependencies["depends_on"]
        ],
        "used_by": [
            {
                "id": str(a.id),
                "name": a.name,
                "type": a.asset_type,
                "path": a.path,
            }
            for a in dependencies["used_by"]
        ],
    }

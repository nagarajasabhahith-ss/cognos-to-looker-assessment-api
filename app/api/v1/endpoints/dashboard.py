"""
Dashboard endpoints for executive summary and visualizations.
"""
from uuid import UUID
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.security import get_current_user, check_organization_access
from app.crud import assessment as crud_assessment, asset as crud_asset
from app.models.schemas import DashboardSummary
from app.models.database import Asset, ComplexityScore

router = APIRouter()


@router.get("/summary", response_model=DashboardSummary)
async def get_dashboard_summary(
    assessment_id: UUID = Query(...),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get executive dashboard summary."""
    # Get assessment and verify access
    assessment = await crud_assessment.get(db, id=assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    # Use ScoringService for accurate summary
    from app.services.scoring_service import ScoringService
    scoring_service = ScoringService()
    
    summary = await scoring_service.get_assessment_summary(assessment_id, db)
    
    return DashboardSummary(**summary)


@router.get("/complexity-chart")
async def get_complexity_chart(
    assessment_id: UUID = Query(...),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get data for complexity distribution chart."""
    # Get assessment and verify access
    assessment = await crud_assessment.get(db, id=assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    # Get complexity distribution
    distribution = await crud_asset.get_complexity_distribution(
        db, assessment_id=assessment_id
    )
    
    return {
        "labels": ["Low", "Medium", "High", "Critical"],
        "data": [
            distribution.get("low", 0),
            distribution.get("medium", 0),
            distribution.get("high", 0),
            distribution.get("critical", 0),
        ],
        "colors": ["#22c55e", "#eab308", "#f97316", "#ef4444"],
    }


@router.get("/asset-type-breakdown")
async def get_asset_type_breakdown(
    assessment_id: UUID = Query(...),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get asset count by type."""
    # Get assessment and verify access
    assessment = await crud_assessment.get(db, id=assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    # Get asset type breakdown
    breakdown = await crud_asset.get_asset_type_breakdown(
        db, assessment_id=assessment_id
    )
    
    # Format for chart (capitalize labels)
    labels = [k.capitalize() + "s" for k in breakdown.keys()]
    data = list(breakdown.values())
    
    return {
        "labels": labels if labels else ["Reports", "Dashboards", "Models", "Data Sources"],
        "data": data if data else [0, 0, 0, 0],
    }


@router.get("/effort-by-complexity")
async def get_effort_by_complexity(
    assessment_id: UUID = Query(...),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get estimated effort by complexity level."""
    # Get assessment and verify access
    assessment = await crud_assessment.get(db, id=assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    # Get complexity distribution
    distribution = await crud_asset.get_complexity_distribution(
        db, assessment_id=assessment_id
    )
    
    # Calculate effort estimates
    effort_map = {"low": 2, "medium": 8, "high": 20, "critical": 40}
    
    result = {}
    for level, hours_each in effort_map.items():
        count = distribution.get(level, 0)
        result[level] = {
            "count": count,
            "hours_each": hours_each,
            "total_hours": count * hours_each,
        }
    
    return result


@router.get("/roadmap")
async def get_migration_roadmap(
    assessment_id: UUID = Query(...),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get migration roadmap with waves."""
    # Get assessment and verify access
    assessment = await crud_assessment.get(db, id=assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    # Get complexity distribution
    distribution = await crud_asset.get_complexity_distribution(
        db, assessment_id=assessment_id
    )
    
    # Generate roadmap waves based on complexity
    waves = []
    total_weeks = 0
    
    # Wave 1: Low complexity (quick wins)
    low_count = distribution.get("low", 0)
    if low_count > 0:
        low_weeks = max(1, low_count // 40)  # ~40 assets per week
        waves.append({
            "name": "Wave 1 - Quick Wins",
            "assets": low_count,
            "complexity": "low",
            "estimated_weeks": low_weeks,
            "start_date": "TBD",  # Would calculate based on project start
        })
        total_weeks += low_weeks
    
    # Wave 2: Medium complexity
    medium_count = distribution.get("medium", 0)
    if medium_count > 0:
        medium_weeks = max(2, medium_count // 10)  # ~10 assets per week
        waves.append({
            "name": "Wave 2 - Core Reports",
            "assets": medium_count,
            "complexity": "medium",
            "estimated_weeks": medium_weeks,
            "start_date": "TBD",
        })
        total_weeks += medium_weeks
    
    # Wave 3: High complexity
    high_count = distribution.get("high", 0)
    if high_count > 0:
        high_weeks = max(3, high_count // 5)  # ~5 assets per week
        waves.append({
            "name": "Wave 3 - Complex Assets",
            "assets": high_count,
            "complexity": "high",
            "estimated_weeks": high_weeks,
            "start_date": "TBD",
        })
        total_weeks += high_weeks
    
    # Wave 4: Critical complexity
    critical_count = distribution.get("critical", 0)
    if critical_count > 0:
        critical_weeks = max(2, critical_count // 2)  # ~2 assets per week
        waves.append({
            "name": "Wave 4 - Critical Redesign",
            "assets": critical_count,
            "complexity": "critical",
            "estimated_weeks": critical_weeks,
            "start_date": "TBD",
        })
        total_weeks += critical_weeks
    
    return {
        "waves": waves,
        "total_weeks": total_weeks,
        "completion_date": "TBD",
    }

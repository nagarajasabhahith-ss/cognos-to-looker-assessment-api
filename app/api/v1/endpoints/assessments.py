"""
Assessment endpoints.
"""
from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, check_organization_access
from app.crud import assessment as crud_assessment
from app.models.schemas import AssessmentCreate, AssessmentResponse
from app.services.parser_service import ParserService
from app.services.scoring_service import ScoringService

router = APIRouter()


@router.get("", response_model=List[AssessmentResponse])
async def list_assessments(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all assessments for current organization."""
    org_id = current_user.get("org_id")
    
    if not org_id:
        # User has no organization yet
        return []
    
    # Verify user has access to this organization
    if not await check_organization_access(UUID(org_id), current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to organization",
        )
    
    # Get assessments for organization
    assessments = await crud_assessment.get_by_organization(
        db, organization_id=UUID(org_id)
    )
    
    return [
        AssessmentResponse(
            id=a.id,
            organization_id=a.organization_id,
            name=a.name,
            description=a.description,
            source_type=a.source_type,
            source_version=a.source_version,
            status=a.status,
            config=a.config,
            created_by=a.created_by,
            created_at=a.created_at,
            updated_at=a.updated_at,
        )
        for a in assessments
    ]


@router.post("", response_model=AssessmentResponse, status_code=status.HTTP_201_CREATED)
async def create_assessment(
    assessment: AssessmentCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new assessment."""
    org_id = current_user.get("org_id")
    
    if not org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User must belong to an organization to create assessments",
        )
    
    # Verify user has access to this organization
    if not await check_organization_access(UUID(org_id), current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to organization",
        )
    
    # Create assessment
    new_assessment = await crud_assessment.create_for_organization(
        db,
        obj_in=assessment,
        organization_id=UUID(org_id),
        user_id=UUID(current_user["id"]),
    )
    
    return AssessmentResponse(
        id=new_assessment.id,
        organization_id=new_assessment.organization_id,
        name=new_assessment.name,
        description=new_assessment.description,
        source_type=new_assessment.source_type,
        source_version=new_assessment.source_version,
        status=new_assessment.status,
        config=new_assessment.config,
        created_by=new_assessment.created_by,
        created_at=new_assessment.created_at,
        updated_at=new_assessment.updated_at,
    )


@router.get("/{assessment_id}", response_model=AssessmentResponse)
async def get_assessment(
    assessment_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get assessment by ID."""
    assessment = await crud_assessment.get(db, id=assessment_id)
    
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    # Verify user has access to this assessment's organization
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    return AssessmentResponse(
        id=assessment.id,
        organization_id=assessment.organization_id,
        name=assessment.name,
        description=assessment.description,
        source_type=assessment.source_type,
        source_version=assessment.source_version,
        status=assessment.status,
        config=assessment.config,
        created_by=assessment.created_by,
        created_at=assessment.created_at,
        updated_at=assessment.updated_at,
    )


@router.post("/{assessment_id}/upload")
async def upload_cognos_file(
    assessment_id: UUID,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload and parse a Cognos XML file."""
    # Get assessment and verify access
    assessment = await crud_assessment.get(db, id=assessment_id)
    
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    # Validate file type
    if not file.filename.endswith(('.xml', '.cpf')):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only XML and CPF files are supported",
        )
    
    # Start new run if needed
    parser_service = ParserService()
    run = await parser_service.start_assessment_run(assessment_id, db)
    
    # Read file content
    file_content = await file.read()
    
    # Parse and persist
    result = await parser_service.upload_and_parse_file(
        file_content=file_content,
        filename=file.filename,
        assessment_id=assessment_id,
        run_id=run.id,
        db=db,
    )
    
    # If parsing successful, trigger scoring
    if result["success"] and result["assets_created"] > 0:
        scoring_service = ScoringService()
        await scoring_service.score_all_assets_in_run(run.id, db)
        
        # Update run status
        await parser_service.update_run_status(
            run.id, "completed", {"parsed_files": 1}, db
        )
    
    return {
        "message": "File uploaded and parsed successfully",
        "assessment_id": str(assessment_id),
        "run_id": str(run.id),
        "file_name": file.filename,
        "result": result,
    }


@router.post("/{assessment_id}/run")
async def run_assessment(
    assessment_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Start assessment run."""
    # Get assessment and verify access
    assessment = await crud_assessment.get(db, id=assessment_id)
    
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    # Start new run
    parser_service = ParserService()
    run = await parser_service.start_assessment_run(assessment_id, db)
    
    return {
        "message": "Assessment run started. Upload Cognos files to begin parsing.",
        "assessment_id": str(assessment_id),
        "run_id": str(run.id),
        "run_number": run.run_number,
        "status": run.status,
        "started_at": run.started_at.isoformat(),
    }


@router.get("/{assessment_id}/runs/{run_id}/progress")
async def get_run_progress(
    assessment_id: UUID,
    run_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get parsing/scoring progress for a run."""
    # Get assessment and verify access
    assessment = await crud_assessment.get(db, id=assessment_id)
    
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    # Get progress
    parser_service = ParserService()
    progress = await parser_service.get_run_progress(run_id, db)
    
    return progress


@router.delete("/{assessment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_assessment(
    assessment_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete an assessment."""
    # Get assessment and verify access
    assessment = await crud_assessment.get(db, id=assessment_id)
    
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    
    if not await check_organization_access(assessment.organization_id, current_user, db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this assessment",
        )
    
    # Delete assessment (cascade will delete related records)
    await crud_assessment.delete(db, id=assessment_id)
    
    return None

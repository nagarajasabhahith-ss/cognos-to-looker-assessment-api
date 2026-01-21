"""
Organization endpoints.
"""
from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.crud import organization as crud_organization, user as crud_user
from app.models.schemas import OrganizationCreate, OrganizationResponse, UserResponse

router = APIRouter()


@router.get("", response_model=List[OrganizationResponse])
async def list_organizations(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all organizations the current user belongs to."""
    user_id = UUID(current_user["id"])
    
    organizations = await crud_organization.get_user_organizations(
        db, user_id=user_id
    )
    
    return [
        OrganizationResponse(
            id=org.id,
            name=org.name,
            slug=org.slug,
            settings=org.settings,
            created_at=org.created_at,
        )
        for org in organizations
    ]


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
async def create_organization(
    organization: OrganizationCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new organization with current user as admin."""
    # Check if slug already exists
    existing = await crud_organization.get_by_slug(
        db, slug=organization.slug
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Organization with this slug already exists",
        )
    
    # Create organization with current user as admin
    new_org = await crud_organization.create_with_admin(
        db,
        obj_in=organization,
        user_id=UUID(current_user["id"]),
    )
    
    return OrganizationResponse(
        id=new_org.id,
        name=new_org.name,
        slug=new_org.slug,
        settings=new_org.settings,
        created_at=new_org.created_at,
    )


@router.get("/{organization_id}", response_model=OrganizationResponse)
async def get_organization(
    organization_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get organization details."""
    # Check if user is a member
    is_member = await crud_organization.is_member(
        db, organization_id=organization_id, user_id=UUID(current_user["id"])
    )
    
    if not is_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this organization",
        )
    
    org = await crud_organization.get(db, id=organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    
    return OrganizationResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        settings=org.settings,
        created_at=org.created_at,
    )


@router.get("/{organization_id}/members", response_model=List[UserResponse])
async def list_organization_members(
    organization_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all members of an organization."""
    # Check if user is a member
    is_member = await crud_organization.is_member(
        db, organization_id=organization_id, user_id=UUID(current_user["id"])
    )
    
    if not is_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this organization",
        )
    
    members = await crud_organization.get_members(
        db, organization_id=organization_id
    )
    
    return [
        UserResponse(
            id=user.id,
            email=user.email,
            name=user.name,
            avatar_url=user.avatar_url,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at,
        )
        for user in members
    ]


@router.post("/{organization_id}/members")
async def add_organization_member(
    organization_id: UUID,
    user_email: str,
    role: str = "viewer",
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a member to an organization."""
    # Check if current user is a member (and ideally has admin role, but we'll simplify for now)
    is_member = await crud_organization.is_member(
        db, organization_id=organization_id, user_id=UUID(current_user["id"])
    )
    
    if not is_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this organization",
        )
    
    # Find user by email
    user = await crud_user.get_by_email(db, email=user_email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    
    # Check if already a member
    already_member = await crud_organization.is_member(
        db, organization_id=organization_id, user_id=user.id
    )
    if already_member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is already a member of this organization",
        )
    
    # Add member
    membership = await crud_organization.add_member(
        db,
        organization_id=organization_id,
        user_id=user.id,
        role=role,
    )
    
    return {
        "message": "Member added successfully",
        "user_id": str(user.id),
        "organization_id": str(organization_id),
        "role": role,
    }

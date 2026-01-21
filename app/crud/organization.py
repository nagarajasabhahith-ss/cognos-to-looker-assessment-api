"""
Organization CRUD operations.
"""
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.base import CRUDBase
from app.models.database import Organization, OrganizationMember, User
from app.models.schemas import OrganizationCreate, OrganizationResponse


class CRUDOrganization(CRUDBase[Organization, OrganizationCreate, OrganizationResponse]):
    """CRUD operations for Organization model."""

    async def get_by_slug(self, db: AsyncSession, *, slug: str) -> Optional[Organization]:
        """Get organization by slug."""
        result = await db.execute(select(Organization).where(Organization.slug == slug))
        return result.scalar_one_or_none()

    async def get_user_organizations(self, db: AsyncSession, *, user_id: UUID) -> list[Organization]:
        """Get all organizations a user belongs to."""
        result = await db.execute(
            select(Organization)
            .join(OrganizationMember)
            .where(OrganizationMember.user_id == user_id)
        )
        return result.scalars().all()

    async def create_with_admin(
        self,
        db: AsyncSession,
        *,
        obj_in: OrganizationCreate,
        user_id: UUID,
    ) -> Organization:
        """Create organization and add user as admin."""
        # Create organization
        org = Organization(**obj_in.model_dump())
        db.add(org)
        await db.flush()
        await db.refresh(org)
        
        # Add user as admin member
        membership = OrganizationMember(
            organization_id=org.id,
            user_id=user_id,
            role="admin",
        )
        db.add(membership)
        await db.flush()
        
        return org

    async def add_member(
        self,
        db: AsyncSession,
        *,
        organization_id: UUID,
        user_id: UUID,
        role: str = "viewer",
    ) -> OrganizationMember:
        """Add a user to an organization."""
        membership = OrganizationMember(
            organization_id=organization_id,
            user_id=user_id,
            role=role,
        )
        db.add(membership)
        await db.flush()
        await db.refresh(membership)
        return membership

    async def get_members(self, db: AsyncSession, *, organization_id: UUID) -> list[User]:
        """Get all members of an organization."""
        result = await db.execute(
            select(User)
            .join(OrganizationMember)
            .where(OrganizationMember.organization_id == organization_id)
        )
        return result.scalars().all()

    async def is_member(self, db: AsyncSession, *, organization_id: UUID, user_id: UUID) -> bool:
        """Check if user is a member of an organization."""
        result = await db.execute(
            select(OrganizationMember)
            .where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == user_id,
            )
        )
        return result.scalar_one_or_none() is not None


organization = CRUDOrganization(Organization)

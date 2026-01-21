"""
User CRUD operations.
"""
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.base import CRUDBase
from app.models.database import User, OrganizationMember
from app.models.schemas import UserCreate, UserResponse


class CRUDUser(CRUDBase[User, UserCreate, UserResponse]):
    """CRUD operations for User model."""

    async def get_by_email(self, db: AsyncSession, *, email: str) -> Optional[User]:
        """Get user by email address."""
        result = await db.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def get_by_google_id(self, db: AsyncSession, *, google_id: str) -> Optional[User]:
        """Get user by Google ID."""
        result = await db.execute(select(User).where(User.google_id == google_id))
        return result.scalar_one_or_none()

    async def create_or_update_from_google(
        self,
        db: AsyncSession,
        *,
        google_user: dict,
    ) -> User:
        """Create or update user from Google OAuth data."""
        email = google_user.get("email")
        google_id = google_user.get("id")
        
        # Try to find existing user
        user = await self.get_by_google_id(db, google_id=google_id)
        
        if not user:
            user = await self.get_by_email(db, email=email)
        
        user_data = {
            "email": email,
            "name": google_user.get("name"),
            "avatar_url": google_user.get("picture"),
            "google_id": google_id,
        }
        
        if user:
            # Update existing user
            for key, value in user_data.items():
                setattr(user, key, value)
            db.add(user)
        else:
            # Create new user
            user = User(**user_data)
            db.add(user)
        
        await db.flush()
        await db.refresh(user)
        return user

    async def get_organizations(self, db: AsyncSession, *, user_id: UUID) -> list:
        """Get all organizations a user belongs to."""
        result = await db.execute(
            select(OrganizationMember)
            .where(OrganizationMember.user_id == user_id)
        )
        memberships = result.scalars().all()
        return [m.organization for m in memberships]


user = CRUDUser(User)

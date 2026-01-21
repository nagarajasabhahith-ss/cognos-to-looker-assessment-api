"""
Authentication endpoints - Google OAuth.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
import httpx
from uuid import uuid4

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, get_current_user
from app.crud import user as crud_user
from app.models.schemas import GoogleAuthRequest, TokenResponse, UserResponse

router = APIRouter()


@router.get("/google/url")
async def get_google_auth_url():
    """Get Google OAuth authorization URL."""
    google_auth_url = (
        "https://accounts.google.com/o/oauth2/v2/auth"
        f"?client_id={settings.GOOGLE_CLIENT_ID}"
        "&response_type=code"
        f"&redirect_uri={settings.GOOGLE_REDIRECT_URI}"
        "&scope=openid%20email%20profile"
        "&access_type=offline"
    )
    return {"url": google_auth_url}


@router.post("/google/callback", response_model=TokenResponse)
async def google_callback(
    request: GoogleAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    """Exchange Google auth code for JWT token."""
    # Exchange code for Google tokens
    async with httpx.AsyncClient() as client:
        token_response = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": request.code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": request.redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        
        if token_response.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Failed to exchange code for token",
            )
        
        tokens = token_response.json()
        
        # Get user info from Google
        user_response = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        
        if user_response.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Failed to get user info",
            )
        
        google_user = user_response.json()
    
    # Create or update user in database
    user = await crud_user.create_or_update_from_google(db, google_user=google_user)
    
    # Get user's organizations (if any)
    user_orgs = await crud_user.get_organizations(db, user_id=user.id)
    default_org_id = str(user_orgs[0].id) if user_orgs else None
    
    # Create JWT token
    access_token = create_access_token(
        data={
            "sub": str(user.id),
            "email": user.email,
            "name": user.name,
            "org_id": default_org_id,
        }
    )
    
    # Convert to response model
    user_response = UserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        avatar_url=user.avatar_url,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )
    
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.JWT_EXPIRATION_HOURS * 3600,
        user=user_response,
    )


@router.post("/anonymous", response_model=TokenResponse)
async def anonymous_login(
    db: AsyncSession = Depends(get_db),
):
    """Create a guest session."""
    from app.crud import organization as crud_org
    from app.models.schemas import OrganizationCreate
    
    # Generate unique guest identity
    guest_uuid = str(uuid4())
    guest_email = f"guest_{guest_uuid}@anonymous.com"
    guest_id = f"guest_{guest_uuid}"
    
    # Create guest user structure mimicking Google user
    guest_user_data = {
        "id": guest_id,
        "email": guest_email,
        "name": "Guest User",
        "picture": None,
    }
    
    # Create user in database
    user = await crud_user.create_or_update_from_google(db, google_user=guest_user_data)
    
    # Create a default organization for the guest user
    org_data = OrganizationCreate(
        name=f"Guest User Workspace",
        slug=f"guest-{guest_uuid[:8]}",
    )
    organization = await crud_org.create_with_admin(
        db,
        obj_in=org_data,
        user_id=user.id,
    )
    await db.commit()
    
    # Create JWT token with org_id
    access_token = create_access_token(
        data={
            "sub": str(user.id),
            "email": user.email,
            "name": user.name,
            "org_id": str(organization.id),
        }
    )
    
    # Convert to response model
    user_response = UserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        avatar_url=user.avatar_url,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )
    
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.JWT_EXPIRATION_HOURS * 3600,
        user=user_response,
    )

@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current authenticated user info."""
    from uuid import UUID
    
    user = await crud_user.get(db, id=UUID(current_user["id"]))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return UserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        avatar_url=user.avatar_url,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


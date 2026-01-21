"""
Pydantic models for API requests and responses.
"""
from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field


# ==================== User Models ====================

class UserBase(BaseModel):
    """Base user schema."""
    email: EmailStr
    name: Optional[str] = None


class UserCreate(UserBase):
    """Schema for creating a user."""
    google_id: str


class UserResponse(UserBase):
    """Schema for user response."""
    id: UUID
    avatar_url: Optional[str] = None
    role: str = "viewer"
    is_active: bool = True
    created_at: datetime

    class Config:
        from_attributes = True


# ==================== Organization Models ====================

class OrganizationBase(BaseModel):
    """Base organization schema."""
    name: str
    slug: str


class OrganizationCreate(OrganizationBase):
    """Schema for creating an organization."""
    pass


class OrganizationResponse(OrganizationBase):
    """Schema for organization response."""
    id: UUID
    settings: Dict[str, Any] = {}
    created_at: datetime

    class Config:
        from_attributes = True


# ==================== Assessment Models ====================

class AssessmentBase(BaseModel):
    """Base assessment schema."""
    name: str
    description: Optional[str] = None
    source_type: str = "cognos"
    source_version: Optional[str] = None


class AssessmentCreate(AssessmentBase):
    """Schema for creating an assessment."""
    config: Dict[str, Any] = {}


class AssessmentResponse(AssessmentBase):
    """Schema for assessment response."""
    id: UUID
    organization_id: UUID
    status: str = "pending"
    config: Dict[str, Any] = {}
    created_by: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ==================== Asset Models ====================

class AssetBase(BaseModel):
    """Base asset schema."""
    asset_type: str
    name: str
    path: Optional[str] = None
    cognos_id: Optional[str] = None


class AssetResponse(AssetBase):
    """Schema for asset response."""
    id: UUID
    assessment_id: UUID
    metadata: Dict[str, Any] = {}
    created_at: datetime

    class Config:
        from_attributes = True


# ==================== Complexity Score Models ====================

class FactorScore(BaseModel):
    """Individual factor score."""
    name: str
    weight: float
    score: int
    max_score: int
    sub_factors: Dict[str, int] = {}


class ComplexityScoreResponse(BaseModel):
    """Schema for complexity score response."""
    id: UUID
    asset_id: UUID
    total_score: int = Field(..., ge=0, le=100)
    complexity_level: str  # low, medium, high, critical
    factor_scores: List[FactorScore]
    recommendations: List[str] = []
    calculated_at: datetime

    class Config:
        from_attributes = True


# ==================== Dashboard Models ====================

class DashboardSummary(BaseModel):
    """Executive dashboard summary."""
    total_assets: int
    scored_assets: int
    complexity_distribution: Dict[str, int]  # low, medium, high, critical counts
    average_score: float
    estimated_effort_hours: float
    risk_count: int
    assessment_status: str


class AssetInventoryItem(BaseModel):
    """Asset item for inventory view."""
    id: UUID
    name: str
    asset_type: str
    path: Optional[str]
    complexity_level: str
    total_score: int
    status: str = "pending"


# ==================== Auth Models ====================

class GoogleAuthRequest(BaseModel):
    """Google OAuth code exchange request."""
    code: str
    redirect_uri: str


class TokenResponse(BaseModel):
    """JWT token response."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse

"""
SQLAlchemy ORM models for database tables.
"""
from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """Base class for all models."""
    pass


class Organization(Base):
    """Multi-tenant organizations."""
    __tablename__ = "organizations"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    settings = Column(JSONB, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    members = relationship("OrganizationMember", back_populates="organization", cascade="all, delete-orphan")
    assessments = relationship("Assessment", back_populates="organization", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Organization(id={self.id}, name={self.name}, slug={self.slug})>"


class User(Base):
    """User accounts."""
    __tablename__ = "users"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(255))
    avatar_url = Column(Text)
    google_id = Column(String(255), unique=True, index=True)
    role = Column(String(50), default="viewer")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    organization_memberships = relationship("OrganizationMember", back_populates="user", cascade="all, delete-orphan")
    created_assessments = relationship("Assessment", back_populates="creator", foreign_keys="Assessment.created_by")

    def __repr__(self):
        return f"<User(id={self.id}, email={self.email}, name={self.name})>"


class OrganizationMember(Base):
    """User-Organization membership (multi-tenant)."""
    __tablename__ = "organization_members"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id = Column(PG_UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(50), default="viewer")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="members")
    user = relationship("User", back_populates="organization_memberships")

    def __repr__(self):
        return f"<OrganizationMember(org_id={self.organization_id}, user_id={self.user_id}, role={self.role})>"


class Assessment(Base):
    """Assessment configurations."""
    __tablename__ = "assessments"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id = Column(PG_UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    source_type = Column(String(50), default="cognos")
    source_version = Column(String(50))
    status = Column(String(50), default="pending")
    config = Column(JSONB, default=dict)
    created_by = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    organization = relationship("Organization", back_populates="assessments")
    creator = relationship("User", back_populates="created_assessments", foreign_keys=[created_by])
    runs = relationship("AssessmentRun", back_populates="assessment", cascade="all, delete-orphan")
    assets = relationship("Asset", back_populates="assessment", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Assessment(id={self.id}, name={self.name}, status={self.status})>"


class AssessmentRun(Base):
    """Assessment runs (for incremental/delta)."""
    __tablename__ = "assessment_runs"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    assessment_id = Column(PG_UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False)
    run_number = Column(Integer, nullable=False)
    status = Column(String(50), default="running")
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True))
    summary = Column(JSONB, default=dict)

    # Relationships
    assessment = relationship("Assessment", back_populates="runs")
    assets = relationship("Asset", back_populates="run")
    complexity_scores = relationship("ComplexityScore", back_populates="run", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<AssessmentRun(id={self.id}, assessment_id={self.assessment_id}, run_number={self.run_number}, status={self.status})>"


class Asset(Base):
    """Assets (reports, models, data sources)."""
    __tablename__ = "assets"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    assessment_id = Column(PG_UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False)
    run_id = Column(PG_UUID(as_uuid=True), ForeignKey("assessment_runs.id", ondelete="SET NULL"))
    asset_type = Column(String(50), nullable=False, index=True)
    name = Column(String(500), nullable=False)
    path = Column(Text)
    cognos_id = Column(String(255))
    meta = Column("metadata", JSONB, default=dict)  # Renamed from metadata to avoid SQLAlchemy conflict
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    assessment = relationship("Assessment", back_populates="assets")
    run = relationship("AssessmentRun", back_populates="assets")
    complexity_scores = relationship("ComplexityScore", back_populates="asset", cascade="all, delete-orphan")
    source_dependencies = relationship(
        "AssetDependency",
        foreign_keys="AssetDependency.source_asset_id",
        back_populates="source_asset",
        cascade="all, delete-orphan"
    )
    target_dependencies = relationship(
        "AssetDependency",
        foreign_keys="AssetDependency.target_asset_id",
        back_populates="target_asset",
        cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Asset(id={self.id}, type={self.asset_type}, name={self.name})>"


class ComplexityScore(Base):
    """Complexity scores for assets."""
    __tablename__ = "complexity_scores"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    asset_id = Column(PG_UUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    run_id = Column(PG_UUID(as_uuid=True), ForeignKey("assessment_runs.id", ondelete="CASCADE"), nullable=False)
    total_score = Column(Integer, nullable=False)
    complexity_level = Column(String(20), nullable=False, index=True)
    factor_scores = Column(JSONB, nullable=False)
    sub_factor_scores = Column(JSONB, default=dict)
    recommendations = Column(JSONB, default=list)
    calculated_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    asset = relationship("Asset", back_populates="complexity_scores")
    run = relationship("AssessmentRun", back_populates="complexity_scores")

    def __repr__(self):
        return f"<ComplexityScore(id={self.id}, asset_id={self.asset_id}, total_score={self.total_score}, level={self.complexity_level})>"


class AssetDependency(Base):
    """Dependencies between assets."""
    __tablename__ = "asset_dependencies"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    source_asset_id = Column(PG_UUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    target_asset_id = Column(PG_UUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    dependency_type = Column(String(50), nullable=False)
    meta = Column("metadata", JSONB, default=dict)

    # Relationships
    source_asset = relationship("Asset", foreign_keys=[source_asset_id], back_populates="source_dependencies")
    target_asset = relationship("Asset", foreign_keys=[target_asset_id], back_populates="target_dependencies")

    def __repr__(self):
        return f"<AssetDependency(source={self.source_asset_id}, target={self.target_asset_id}, type={self.dependency_type})>"


class AuditLog(Base):
    """Audit logs for activity tracking."""
    __tablename__ = "audit_logs"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id = Column(PG_UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="SET NULL"))
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    action = Column(String(100), nullable=False)
    resource_type = Column(String(100))
    resource_id = Column(PG_UUID(as_uuid=True))
    details = Column("metadata", JSONB, default=dict)  # Renamed from metadata
    ip_address = Column(INET)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    def __repr__(self):
        return f"<AuditLog(id={self.id}, action={self.action}, resource={self.resource_type})>"

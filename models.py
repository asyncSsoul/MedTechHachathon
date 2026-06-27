"""
SQLAlchemy ORM models for MedPartners backend.
Includes all tables, relationships, indexes, and JSONB fields.
"""

from datetime import datetime
from typing import Optional, List

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Boolean, ForeignKey,
    JSONB, Index, Text, Enum, func
)
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import text
import enum

Base = declarative_base()


class Partner(Base):
    """Medical facility/clinic providing services."""
    __tablename__ = "partners"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False, index=True)
    code = Column(String(50), unique=True, nullable=False, index=True)
    category = Column(String(100), nullable=True, index=True)
    
    # Contact & Location
    address = Column(String(500), nullable=True)
    city = Column(String(100), nullable=True, index=True)
    phone = Column(String(20), nullable=True)
    email = Column(String(255), nullable=True)
    
    # Full-text search support
    search_vector = Column(Text, nullable=True)  # Will be populated by triggers
    
    # Metadata
    synonyms = Column(JSONB, default={}, nullable=True)  # e.g., {"aliases": [...]}
    metadata = Column(JSONB, default={}, nullable=True)  # Flexible metadata storage
    
    # Audit
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    # Relationships
    price_items = relationship("PriceItem", back_populates="partner")
    price_documents = relationship("PriceDocument", back_populates="partner")

    # Indexes
    __table_args__ = (
        Index("idx_partner_name_tsvector", "name"),
        Index("idx_partner_city_active", "city", "is_active"),
        Index("idx_partner_category", "category"),
    )

    def __repr__(self):
        return f"<Partner {self.code}: {self.name}>"


class Service(Base):
    """Medical service offered by partners."""
    __tablename__ = "services"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False, index=True)
    code = Column(String(50), unique=True, nullable=False, index=True)
    category = Column(String(100), nullable=True, index=True)
    description = Column(Text, nullable=True)
    
    # Full-text search support
    search_vector = Column(Text, nullable=True)
    
    # Metadata
    synonyms = Column(JSONB, default={}, nullable=True)  # e.g., {"aliases": ["service_alt1", ...]}
    metadata = Column(JSONB, default={}, nullable=True)
    
    # Audit
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    # Relationships
    price_items = relationship("PriceItem", back_populates="service")

    # Indexes
    __table_args__ = (
        Index("idx_service_name", "name"),
        Index("idx_service_category", "category"),
        Index("idx_service_code", "code"),
    )

    def __repr__(self):
        return f"<Service {self.code}: {self.name}>"


class PriceDocumentStatus(str, enum.Enum):
    """Status of price document processing."""
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"  # Some items parsed successfully, some failed


class PriceDocument(Base):
    """Raw price document uploaded by user."""
    __tablename__ = "price_documents"

    id = Column(Integer, primary_key=True)
    
    # Upload info
    filename = Column(String(500), nullable=False)
    file_path = Column(String(1000), nullable=False)  # S3 or local path
    file_type = Column(String(20), nullable=False)  # pdf, docx, xlsx, txt, etc.
    file_size_bytes = Column(Integer, nullable=False)
    
    # Partner association
    partner_id = Column(Integer, ForeignKey("partners.id"), nullable=True, index=True)
    partner = relationship("Partner", back_populates="price_documents")
    
    # Processing metadata
    status = Column(Enum(PriceDocumentStatus), default=PriceDocumentStatus.PENDING, nullable=False, index=True)
    celery_task_id = Column(String(255), nullable=True, index=True)
    
    # Processing results
    raw_content = Column(JSONB, nullable=True)  # Raw extracted text/data
    parse_log = Column(JSONB, default={}, nullable=True)  # Detailed parsing logs for debugging
    error_message = Column(Text, nullable=True)
    
    # Statistics
    items_found = Column(Integer, default=0)
    items_matched = Column(Integer, default=0)
    items_unmatched = Column(Integer, default=0)
    
    # Metadata
    metadata = Column(JSONB, default={}, nullable=True)
    
    # Audit
    created_at = Column(DateTime, server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    processed_at = Column(DateTime, nullable=True)

    # Relationships
    price_items = relationship("PriceItem", back_populates="document")

    # Indexes
    __table_args__ = (
        Index("idx_document_status", "status"),
        Index("idx_document_partner", "partner_id"),
        Index("idx_document_created", "created_at"),
        Index("idx_document_task_id", "celery_task_id"),
    )

    def __repr__(self):
        return f"<PriceDocument {self.id}: {self.filename}>"


class PriceItem(Base):
    """Individual price entry extracted from documents."""
    __tablename__ = "price_items"

    id = Column(Integer, primary_key=True)
    
    # Raw data
    service_name_raw = Column(String(500), nullable=False)
    service_id = Column(Integer, ForeignKey("services.id"), nullable=True, index=True)
    service = relationship("Service", back_populates="price_items")
    
    # Pricing
    price_resident = Column(Float, nullable=True)
    price_non_resident = Column(Float, nullable=True)
    currency = Column(String(3), default="KZT", nullable=False)
    
    # Dates
    effective_date = Column(DateTime, nullable=False, index=True)
    expiry_date = Column(DateTime, nullable=True)
    
    # Matching info
    matching_confidence = Column(Float, nullable=True)  # 0-1 similarity score
    needs_review = Column(Boolean, default=False, index=True)  # Flag for manual review
    
    # Document reference
    document_id = Column(Integer, ForeignKey("price_documents.id"), nullable=False, index=True)
    document = relationship("PriceDocument", back_populates="price_items")
    
    partner_id = Column(Integer, ForeignKey("partners.id"), nullable=False, index=True)
    partner = relationship("Partner", back_populates="price_items")
    
    # Version control
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    parent_item_id = Column(Integer, ForeignKey("price_items.id"), nullable=True)
    
    # Validation
    validation_errors = Column(JSONB, default={}, nullable=True)  # e.g., {"price_delta": 50, ...}
    
    # Metadata
    metadata = Column(JSONB, default={}, nullable=True)
    
    # Audit
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    children = relationship("PriceItem", remote_side=[parent_item_id])

    # Indexes for performance
    __table_args__ = (
        Index("idx_price_service", "service_id"),
        Index("idx_price_partner", "partner_id"),
        Index("idx_price_effective_date", "effective_date"),
        Index("idx_price_is_active", "is_active"),
        Index("idx_price_needs_review", "needs_review"),
        Index("idx_price_document", "document_id"),
        Index("idx_price_service_partner_active", "service_id", "partner_id", "is_active"),
    )

    def __repr__(self):
        return f"<PriceItem {self.id}: {self.service_name_raw} @ {self.partner_id}>"


class ServiceMapping(Base):
    """Manual service mappings for unmatched items."""
    __tablename__ = "service_mappings"

    id = Column(Integer, primary_key=True)
    
    # The unmatched raw service name
    service_name_raw = Column(String(500), nullable=False, unique=True, index=True)
    
    # The mapped service
    service_id = Column(Integer, ForeignKey("services.id"), nullable=False, index=True)
    service = relationship("Service")
    
    # Confidence & action
    confidence_score = Column(Float, nullable=True)  # Initial fuzzy match score
    action = Column(String(50), nullable=False)  # "auto", "manual", "rejected"
    
    # Audit
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    mapped_by = Column(String(255), nullable=True)  # User who performed manual mapping

    # Indexes
    __table_args__ = (
        Index("idx_mapping_raw_name", "service_name_raw"),
        Index("idx_mapping_service", "service_id"),
    )

    def __repr__(self):
        return f"<ServiceMapping '{self.service_name_raw}' -> {self.service_id}>"


class SearchLog(Base):
    """Log of all search queries for analytics."""
    __tablename__ = "search_logs"

    id = Column(Integer, primary_key=True)
    query = Column(String(500), nullable=False, index=True)
    search_type = Column(String(50), nullable=False)  # "fuzzy", "semantic", "text"
    results_count = Column(Integer, default=0)
    execution_ms = Column(Float, nullable=True)
    
    created_at = Column(DateTime, server_default=func.now(), nullable=False, index=True)

    __table_args__ = (
        Index("idx_search_query", "query"),
        Index("idx_search_type", "search_type"),
        Index("idx_search_created", "created_at"),
    )


class AdminAction(Base):
    """Log of administrative actions for audit trail."""
    __tablename__ = "admin_actions"

    id = Column(Integer, primary_key=True)
    action_type = Column(String(100), nullable=False)  # "resolve_mapping", "reject_mapping", etc.
    resource_type = Column(String(50), nullable=False)  # "price_item", "service", "partner"
    resource_id = Column(Integer, nullable=False, index=True)
    
    details = Column(JSONB, default={}, nullable=True)
    admin_user = Column(String(255), nullable=True)
    
    created_at = Column(DateTime, server_default=func.now(), nullable=False, index=True)

    __table_args__ = (
        Index("idx_action_resource", "resource_type", "resource_id"),
        Index("idx_action_type", "action_type"),
        Index("idx_action_created", "created_at"),
    )
"""
Pydantic schemas for request/response validation.
Ensures type safety and automatic documentation.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any

from pydantic import BaseModel, Field, validator


# =====================
# Service Schemas
# =====================

class ServiceBase(BaseModel):
    """Base schema for Service."""
    name: str = Field(..., min_length=1, max_length=255)
    code: str = Field(..., min_length=1, max_length=50)
    category: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    synonyms: Optional[Dict[str, List[str]]] = Field(default_factory=dict)
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)


class ServiceCreate(ServiceBase):
    """Schema for creating a new service."""
    pass


class ServiceUpdate(BaseModel):
    """Schema for updating a service."""
    name: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    synonyms: Optional[Dict[str, List[str]]] = None
    metadata: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class ServiceResponse(ServiceBase):
    """Schema for service response."""
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# =====================
# Partner Schemas
# =====================

class PartnerBase(BaseModel):
    """Base schema for Partner."""
    name: str = Field(..., min_length=1, max_length=255)
    code: str = Field(..., min_length=1, max_length=50)
    category: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    synonyms: Optional[Dict[str, List[str]]] = Field(default_factory=dict)
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)


class PartnerCreate(PartnerBase):
    """Schema for creating a new partner."""
    pass


class PartnerUpdate(BaseModel):
    """Schema for updating a partner."""
    name: Optional[str] = None
    category: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    synonyms: Optional[Dict[str, List[str]]] = None
    metadata: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class PartnerResponse(PartnerBase):
    """Schema for partner response."""
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# =====================
# Price Item Schemas
# =====================

class PriceItemBase(BaseModel):
    """Base schema for PriceItem."""
    service_name_raw: str = Field(..., min_length=1, max_length=500)
    price_resident: Optional[float] = None
    price_non_resident: Optional[float] = None
    currency: str = Field(default="KZT", max_length=3)
    effective_date: datetime
    expiry_date: Optional[datetime] = None

    @validator("price_resident", "price_non_resident", pre=True)
    def validate_prices(cls, v):
        if v is not None and v < 0:
            raise ValueError("Price cannot be negative")
        return v


class PriceItemCreate(PriceItemBase):
    """Schema for creating a price item."""
    pass


class PriceItemResponse(PriceItemBase):
    """Schema for price item response."""
    id: int
    service_id: Optional[int] = None
    partner_id: int
    document_id: int
    matching_confidence: Optional[float] = None
    needs_review: bool
    is_active: bool
    validation_errors: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class PriceItemWithServiceResponse(PriceItemResponse):
    """Price item response with service details."""
    service: Optional[ServiceResponse] = None
    partner: Optional[PartnerResponse] = None


# =====================
# Price Document Schemas
# =====================

class PriceDocumentStatus(str):
    """Status options for price documents."""
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"


class PriceDocumentResponse(BaseModel):
    """Schema for price document response."""
    id: int
    filename: str
    file_type: str
    file_size_bytes: int
    status: str
    partner_id: Optional[int] = None
    items_found: int
    items_matched: int
    items_unmatched: int
    error_message: Optional[str] = None
    celery_task_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    processed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# =====================
# Upload Schemas
# =====================

class FileUploadResponse(BaseModel):
    """Response for file upload."""
    document_id: int
    celery_task_id: str
    filename: str
    status: str
    message: str


class TaskStatusResponse(BaseModel):
    """Response for task status check."""
    task_id: str
    status: str  # "pending", "progress", "success", "failure"
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# =====================
# Search Schemas
# =====================

class SearchQuery(BaseModel):
    """Schema for search queries."""
    q: str = Field(..., min_length=1, max_length=500)
    search_type: Optional[str] = Field("combined", regex="^(fuzzy|semantic|text|combined)$")
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class SearchResult(BaseModel):
    """Single search result."""
    id: int
    name: str
    code: str
    type: str  # "service" or "partner"
    similarity_score: float
    category: Optional[str] = None


class SearchResultsResponse(BaseModel):
    """Response for search results."""
    query: str
    total_results: int
    limit: int
    offset: int
    results: List[SearchResult]
    execution_ms: float


# =====================
# Admin Schemas
# =====================

class ResolveMapping(BaseModel):
    """Schema for resolving service mappings."""
    item_id: int
    service_id: int
    action: str = Field(..., regex="^(auto|manual|reject)$")
    notes: Optional[str] = None


class ResolveMappingResponse(BaseModel):
    """Response for resolved mapping."""
    item_id: int
    service_id: int
    action: str
    success: bool
    message: str


class UnmatchedItem(BaseModel):
    """Schema for unmatched items in admin interface."""
    id: int
    service_name_raw: str
    partner_id: int
    partner_name: Optional[str] = None
    price_resident: Optional[float] = None
    price_non_resident: Optional[float] = None
    effective_date: datetime
    needs_review: bool
    validation_errors: Optional[Dict[str, Any]] = None


class UnmatchedItemsResponse(BaseModel):
    """Response for unmatched items list."""
    total: int
    limit: int
    offset: int
    items: List[UnmatchedItem]


# =====================
# Statistics/Dashboard Schemas
# =====================

class DashboardStats(BaseModel):
    """Dashboard statistics response."""
    total_documents: int
    successfully_processed: int
    failed_documents: int
    documents_pending: int
    total_services: int
    total_partners: int
    total_price_items: int
    unmatched_items: int
    items_needing_review: int
    average_processing_time_seconds: Optional[float] = None
    success_rate: float  # 0-1
    last_processed_at: Optional[datetime] = None


class ProcessingMetrics(BaseModel):
    """Processing metrics for monitoring."""
    metric_name: str
    value: float
    unit: str
    timestamp: datetime
    tags: Optional[Dict[str, str]] = None


# =====================
# Partner Services Schemas
# =====================

class PartnerServicePrice(BaseModel):
    """Price of a service offered by a partner."""
    service_id: int
    service_name: str
    price_resident: Optional[float] = None
    price_non_resident: Optional[float] = None
    currency: str
    effective_date: datetime
    expiry_date: Optional[datetime] = None
    is_active: bool


class PartnerWithServices(PartnerResponse):
    """Partner with list of services and prices."""
    services: List[PartnerServicePrice] = []


class ServicePartnerPrice(BaseModel):
    """Partner offering a service with price."""
    partner_id: int
    partner_name: str
    partner_code: str
    price_resident: Optional[float] = None
    price_non_resident: Optional[float] = None
    currency: str
    effective_date: datetime
    expiry_date: Optional[datetime] = None
    is_active: bool


class ServiceWithPartners(ServiceResponse):
    """Service with list of partners offering it."""
    partners: List[ServicePartnerPrice] = []


# =====================
# Error Schemas
# =====================

class ErrorResponse(BaseModel):
    """Standard error response."""
    error: str
    detail: str
    error_code: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ValidationErrorResponse(BaseModel):
    """Validation error response."""
    error: str = "Validation Error"
    details: List[Dict[str, Any]]
    timestamp: datetime = Field(default_factory=datetime.utcnow)
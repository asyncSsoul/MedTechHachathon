"""
Main FastAPI application for MedPartners backend.
Includes all endpoints for uploads, search, admin operations, and monitoring.
"""

import logging
import os
from datetime import datetime
from typing import Optional

from fastapi import (
    FastAPI, UploadFile, File, Depends, HTTPException, BackgroundTasks, Query
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, or_

from config import get_settings, setup_logging
from database import init_database, get_db_manager
from models import (
    Partner, Service, PriceDocument, PriceItem, ServiceMapping,
    PriceDocumentStatus, AdminAction, SearchLog
)
from schemas import (
    ServiceCreate, ServiceUpdate, ServiceResponse,
    PartnerCreate, PartnerUpdate, PartnerResponse,
    FileUploadResponse, TaskStatusResponse,
    SearchQuery, SearchResultsResponse,
    UnmatchedItemsResponse, UnmatchedItem,
    ResolveMapping, ResolveMappingResponse,
    DashboardStats, ErrorResponse,
    PriceItemResponse, PriceItemWithServiceResponse
)
from matching_engine import ServiceMatcher, NormalizationPipeline
from tasks_parsing import parse_pdf, parse_xlsx, parse_docx, parse_with_ocr
from celery_app import celery_app

# Setup
settings = get_settings()
logger = setup_logging(settings)

# Initialize FastAPI
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =====================
# Startup/Shutdown Events
# =====================

@app.on_event("startup")
async def startup_event():
    """Initialize database and load models on startup."""
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    init_database(settings)
    logger.info("Database initialized")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    logger.info("Shutting down application")
    db_manager = get_db_manager()
    db_manager.close()


# =====================
# Health Check
# =====================

@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "timestamp": datetime.utcnow().isoformat(),
    }


# =====================
# Service Endpoints
# =====================

@app.get(f"{settings.API_PREFIX}/services", response_model=list[ServiceResponse], tags=["Services"])
async def list_services(
    category: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db_manager().get_db),
):
    """List all services with optional filtering."""
    query = db.query(Service).filter(Service.is_active)
    
    if category:
        query = query.filter(Service.category == category)
    
    services = query.offset(skip).limit(limit).all()
    return services


@app.get(f"{settings.API_PREFIX}/services/{{service_id}}", response_model=ServiceResponse, tags=["Services"])
async def get_service(
    service_id: int,
    db: Session = Depends(get_db_manager().get_db),
):
    """Get a single service by ID."""
    service = db.query(Service).filter(Service.id == service_id, Service.is_active).first()
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    return service


@app.post(f"{settings.API_PREFIX}/services", response_model=ServiceResponse, tags=["Services"], status_code=201)
async def create_service(
    service: ServiceCreate,
    db: Session = Depends(get_db_manager().get_db),
):
    """Create a new service."""
    # Check if code already exists
    existing = db.query(Service).filter(Service.code == service.code).first()
    if existing:
        raise HTTPException(status_code=409, detail="Service code already exists")
    
    db_service = Service(**service.dict())
    db.add(db_service)
    db.commit()
    db.refresh(db_service)
    return db_service


@app.put(f"{settings.API_PREFIX}/services/{{service_id}}", response_model=ServiceResponse, tags=["Services"])
async def update_service(
    service_id: int,
    update: ServiceUpdate,
    db: Session = Depends(get_db_manager().get_db),
):
    """Update a service."""
    service = db.query(Service).filter(Service.id == service_id).first()
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    
    update_data = update.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(service, field, value)
    
    db.add(service)
    db.commit()
    db.refresh(service)
    return service


# =====================
# Partner Endpoints
# =====================

@app.get(f"{settings.API_PREFIX}/partners", response_model=list[PartnerResponse], tags=["Partners"])
async def list_partners(
    city: Optional[str] = None,
    category: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db_manager().get_db),
):
    """List all partners with optional filtering."""
    query = db.query(Partner).filter(Partner.is_active)
    
    if city:
        query = query.filter(Partner.city == city)
    if category:
        query = query.filter(Partner.category == category)
    
    partners = query.offset(skip).limit(limit).all()
    return partners


@app.get(f"{settings.API_PREFIX}/partners/{{partner_id}}", response_model=PartnerResponse, tags=["Partners"])
async def get_partner(
    partner_id: int,
    db: Session = Depends(get_db_manager().get_db),
):
    """Get a single partner by ID."""
    partner = db.query(Partner).filter(Partner.id == partner_id, Partner.is_active).first()
    if not partner:
        raise HTTPException(status_code=404, detail="Partner not found")
    return partner


@app.post(f"{settings.API_PREFIX}/partners", response_model=PartnerResponse, tags=["Partners"], status_code=201)
async def create_partner(
    partner: PartnerCreate,
    db: Session = Depends(get_db_manager().get_db),
):
    """Create a new partner."""
    existing = db.query(Partner).filter(Partner.code == partner.code).first()
    if existing:
        raise HTTPException(status_code=409, detail="Partner code already exists")
    
    db_partner = Partner(**partner.dict())
    db.add(db_partner)
    db.commit()
    db.refresh(db_partner)
    return db_partner


# =====================
# File Upload Endpoints
# =====================

@app.post(f"{settings.API_PREFIX}/uploads", response_model=FileUploadResponse, tags=["Uploads"], status_code=202)
async def upload_file(
    file: UploadFile = File(...),
    partner_id: Optional[int] = None,
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db_manager().get_db),
):
    """
    Upload a price file (PDF, XLSX, DOCX, or image).
    Returns task_id for async processing.
    """
    # Validate file size
    file_size = len(await file.read())
    if file_size > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"File size exceeds {settings.MAX_UPLOAD_SIZE_MB}MB limit"
        )
    
    await file.seek(0)  # Reset file pointer
    
    # Determine file type
    file_ext = file.filename.split(".")[-1].lower()
    if file_ext not in ["pdf", "xlsx", "xls", "docx", "doc", "png", "jpg", "jpeg", "tiff"]:
        raise HTTPException(status_code=400, detail="Unsupported file type")
    
    # Save file
    os.makedirs(settings.LOCAL_STORAGE_PATH, exist_ok=True)
    file_path = os.path.join(settings.LOCAL_STORAGE_PATH, file.filename)
    
    with open(file_path, "wb") as f:
        content = await file.read()
        f.write(content)
    
    # Create document record
    document = PriceDocument(
        filename=file.filename,
        file_path=file_path,
        file_type=file_ext,
        file_size_bytes=file_size,
        partner_id=partner_id,
        status=PriceDocumentStatus.PENDING,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    
    # Queue parsing task
    if file_ext == "pdf":
        task = parse_pdf.delay(document.id, file_path)
    elif file_ext in ["xlsx", "xls"]:
        task = parse_xlsx.delay(document.id, file_path)
    elif file_ext in ["docx", "doc"]:
        task = parse_docx.delay(document.id, file_path)
    elif file_ext in ["png", "jpg", "jpeg", "tiff"]:
        task = parse_with_ocr.delay(document.id, file_path)
    else:
        raise HTTPException(status_code=400, detail="Unsupported file type")
    
    # Update with task ID
    document.celery_task_id = task.id
    db.commit()
    
    logger.info(f"File uploaded: {file.filename} (Doc ID: {document.id}, Task ID: {task.id})")
    
    return FileUploadResponse(
        document_id=document.id,
        celery_task_id=task.id,
        filename=file.filename,
        status="accepted",
        message="File accepted for processing",
    )


@app.get(f"{settings.API_PREFIX}/task-status/{{task_id}}", response_model=TaskStatusResponse, tags=["Uploads"])
async def get_task_status(task_id: str):
    """Get the status of an async task."""
    task = celery_app.AsyncResult(task_id)
    
    if task.state == "PENDING":
        status = "pending"
    elif task.state == "PROGRESS":
        status = "progress"
    elif task.state == "SUCCESS":
        status = "success"
    elif task.state == "FAILURE":
        status = "failure"
    else:
        status = task.state.lower()
    
    return TaskStatusResponse(
        task_id=task_id,
        status=status,
        result=task.result if task.state == "SUCCESS" else None,
        error=str(task.info) if task.state == "FAILURE" else None,
    )


# =====================
# Search Endpoints
# =====================

@app.get(f"{settings.API_PREFIX}/search", response_model=SearchResultsResponse, tags=["Search"])
async def search(
    q: str = Query(..., min_length=1, max_length=500),
    search_type: str = Query("combined", regex="^(fuzzy|semantic|text|combined)$"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db_manager().get_db),
):
    """
    Search for services and partners.
    
    Search types:
    - fuzzy: RapidFuzz string matching
    - semantic: Embedding-based similarity
    - text: PostgreSQL full-text search
    - combined: All of the above (default)
    """
    start_time = datetime.utcnow()
    results = []
    
    # Fuzzy search on services
    if search_type in ["fuzzy", "combined"]:
        from rapidfuzz import fuzz, process
        services = db.query(Service).filter(Service.is_active).all()
        service_names = [(s.id, s.name, s.code, "service", s.category) for s in services]
        
        if service_names:
            matches = process.extract(
                q,
                [name[1] for name in service_names],
                scorer=fuzz.token_set_ratio,
                limit=limit,
            )
            for match_text, score in matches:
                for s_id, s_name, s_code, s_type, s_category in service_names:
                    if s_name == match_text:
                        results.append({
                            "id": s_id,
                            "name": s_name,
                            "code": s_code,
                            "type": s_type,
                            "similarity_score": score / 100.0,
                            "category": s_category,
                        })
                        break
    
    # Search partners
    if search_type in ["fuzzy", "combined"]:
        from rapidfuzz import fuzz, process
        partners = db.query(Partner).filter(Partner.is_active).all()
        partner_names = [(p.id, p.name, p.code, "partner", p.category) for p in partners]
        
        if partner_names:
            matches = process.extract(
                q,
                [name[1] for name in partner_names],
                scorer=fuzz.token_set_ratio,
                limit=limit,
            )
            for match_text, score in matches:
                for p_id, p_name, p_code, p_type, p_category in partner_names:
                    if p_name == match_text:
                        results.append({
                            "id": p_id,
                            "name": p_name,
                            "code": p_code,
                            "type": p_type,
                            "similarity_score": score / 100.0,
                            "category": p_category,
                        })
                        break
    
    # Sort by similarity score
    results = sorted(results, key=lambda x: x["similarity_score"], reverse=True)
    
    # Log search
    execution_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
    search_log = SearchLog(
        query=q,
        search_type=search_type,
        results_count=len(results),
        execution_ms=execution_ms,
    )
    db.add(search_log)
    db.commit()
    
    return SearchResultsResponse(
        query=q,
        total_results=len(results),
        limit=limit,
        offset=offset,
        results=results[offset:offset+limit],
        execution_ms=execution_ms,
    )


# =====================
# Price Item Endpoints
# =====================

@app.get(f"{settings.API_PREFIX}/services/{{service_id}}/partners", response_model=list[dict], tags=["Pricing"])
async def get_service_partners(
    service_id: int,
    db: Session = Depends(get_db_manager().get_db),
):
    """Get all partners providing a specific service with current prices."""
    service = db.query(Service).filter(Service.id == service_id).first()
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    
    # Get active price items for this service
    prices = db.query(PriceItem).filter(
        and_(
            PriceItem.service_id == service_id,
            PriceItem.is_active == True,
        )
    ).all()
    
    # Group by partner
    partners_data = {}
    for price in prices:
        if price.partner_id not in partners_data:
            partners_data[price.partner_id] = {
                "partner_id": price.partner_id,
                "partner_name": price.partner.name,
                "partner_code": price.partner.code,
                "prices": [],
            }
        
        partners_data[price.partner_id]["prices"].append({
            "price_resident": price.price_resident,
            "price_non_resident": price.price_non_resident,
            "currency": price.currency,
            "effective_date": price.effective_date,
            "expiry_date": price.expiry_date,
        })
    
    return list(partners_data.values())


# =====================
# Admin Endpoints
# =====================

@app.get(f"{settings.API_PREFIX}/unmatched", response_model=UnmatchedItemsResponse, tags=["Admin"])
async def get_unmatched_items(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db_manager().get_db),
):
    """Get all unmatched or review-pending price items."""
    query = db.query(PriceItem).filter(
        or_(
            PriceItem.service_id == None,
            PriceItem.needs_review == True,
        )
    )
    
    total = query.count()
    items = query.offset(skip).limit(limit).all()
    
    return UnmatchedItemsResponse(
        total=total,
        limit=limit,
        offset=skip,
        items=[
            UnmatchedItem(
                id=item.id,
                service_name_raw=item.service_name_raw,
                partner_id=item.partner_id,
                partner_name=item.partner.name,
                price_resident=item.price_resident,
                price_non_resident=item.price_non_resident,
                effective_date=item.effective_date,
                needs_review=item.needs_review,
                validation_errors=item.validation_errors,
            )
            for item in items
        ],
    )


@app.post(f"{settings.API_PREFIX}/match", response_model=ResolveMappingResponse, tags=["Admin"])
async def resolve_mapping(
    resolve: ResolveMapping,
    db: Session = Depends(get_db_manager().get_db),
):
    """Resolve a service mapping for an unmatched item."""
    item = db.query(PriceItem).filter(PriceItem.id == resolve.item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Price item not found")
    
    if resolve.action == "reject":
        item.needs_review = True
        item.service_id = None
        action_type = "reject_mapping"
    else:
        service = db.query(Service).filter(Service.id == resolve.service_id).first()
        if not service:
            raise HTTPException(status_code=404, detail="Service not found")
        
        item.service_id = resolve.service_id
        item.needs_review = False
        action_type = "resolve_mapping"
    
    db.add(item)
    
    # Log action
    admin_action = AdminAction(
        action_type=action_type,
        resource_type="price_item",
        resource_id=item.id,
        details={
            "service_id": resolve.service_id,
            "action": resolve.action,
            "notes": resolve.notes,
        },
    )
    db.add(admin_action)
    db.commit()
    
    return ResolveMappingResponse(
        item_id=resolve.item_id,
        service_id=resolve.service_id,
        action=resolve.action,
        success=True,
        message="Mapping resolved successfully",
    )


# =====================
# Dashboard & Statistics
# =====================

@app.get(f"{settings.API_PREFIX}/dashboard/stats", response_model=DashboardStats, tags=["Dashboard"])
async def get_dashboard_stats(db: Session = Depends(get_db_manager().get_db)):
    """Get dashboard statistics."""
    total_docs = db.query(func.count(PriceDocument.id)).scalar()
    successful = db.query(func.count(PriceDocument.id)).filter(
        PriceDocument.status == PriceDocumentStatus.SUCCESS
    ).scalar()
    failed = db.query(func.count(PriceDocument.id)).filter(
        PriceDocument.status == PriceDocumentStatus.FAILED
    ).scalar()
    pending = db.query(func.count(PriceDocument.id)).filter(
        PriceDocument.status == PriceDocumentStatus.PENDING
    ).scalar()
    
    total_services = db.query(func.count(Service.id)).filter(Service.is_active).scalar()
    total_partners = db.query(func.count(Partner.id)).filter(Partner.is_active).scalar()
    total_items = db.query(func.count(PriceItem.id)).scalar()
    unmatched = db.query(func.count(PriceItem.id)).filter(PriceItem.service_id == None).scalar()
    needs_review = db.query(func.count(PriceItem.id)).filter(PriceItem.needs_review == True).scalar()
    
    success_rate = successful / total_docs if total_docs > 0 else 0
    
    last_doc = db.query(PriceDocument).order_by(PriceDocument.processed_at.desc()).first()
    
    return DashboardStats(
        total_documents=total_docs,
        successfully_processed=successful,
        failed_documents=failed,
        documents_pending=pending,
        total_services=total_services,
        total_partners=total_partners,
        total_price_items=total_items,
        unmatched_items=unmatched,
        items_needing_review=needs_review,
        success_rate=success_rate,
        last_processed_at=last_doc.processed_at if last_doc else None,
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
    )
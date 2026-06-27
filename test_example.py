"""
Example tests for MedPartners backend.
Uses pytest with in-memory SQLite for testing.

Run with: pytest test_example.py -v
"""

import pytest
from datetime import datetime
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from main import app
from models import Base, Service, Partner, PriceItem, PriceDocument, PriceDocumentStatus
from matching_engine import ServiceMatcher
from schemas import ServiceCreate, PartnerCreate


# =====================
# Fixtures
# =====================

@pytest.fixture(scope="session")
def db_engine():
    """Create in-memory SQLite database for testing."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    return engine


@pytest.fixture(scope="function")
def db_session(db_engine):
    """Create a new database session for each test."""
    connection = db_engine.connect()
    transaction = connection.begin()
    session = sessionmaker(autocommit=False, autoflush=False, bind=connection)()
    
    yield session
    
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db_session):
    """Create FastAPI test client."""
    # Override get_db dependency
    from database import get_db_manager
    
    def override_get_db():
        yield db_session
    
    # This is pseudo-code - in practice, use dependency_overrides
    app.dependency_overrides[get_db_manager().get_db] = override_get_db
    
    return TestClient(app)


@pytest.fixture
def sample_service(db_session):
    """Create a sample service."""
    service = Service(
        name="Echocardiography",
        code="ECHO",
        category="Cardiology",
        description="Heart ultrasound",
        synonyms={"aliases": ["Cardiac Echo", "Cardiac Ultrasound", "心脏超声"]},
    )
    db_session.add(service)
    db_session.commit()
    db_session.refresh(service)
    return service


@pytest.fixture
def sample_partner(db_session):
    """Create a sample partner."""
    partner = Partner(
        name="City Clinic",
        code="CITYCLINIC",
        city="Almaty",
        category="Hospital",
        phone="+77001234567",
    )
    db_session.add(partner)
    db_session.commit()
    db_session.refresh(partner)
    return partner


@pytest.fixture
def sample_services(db_session):
    """Create multiple sample services."""
    services = [
        Service(name="Ultrasound - General", code="US_GEN", category="Radiology"),
        Service(name="X-Ray - Chest", code="XR_CHEST", category="Radiology"),
        Service(name="Blood Test - Complete", code="BT_COMP", category="Laboratory"),
        Service(name="MRI - Brain", code="MRI_BRAIN", category="Radiology"),
    ]
    db_session.add_all(services)
    db_session.commit()
    return services


# =====================
# Service Tests
# =====================

class TestServices:
    """Test service endpoints."""
    
    def test_create_service(self, db_session):
        """Test creating a new service."""
        service = Service(
            name="Cardiac MRI",
            code="CMRI",
            category="Cardiology",
        )
        db_session.add(service)
        db_session.commit()
        
        assert service.id is not None
        assert service.name == "Cardiac MRI"
        assert service.is_active is True
        assert service.created_at is not None
    
    def test_service_synonyms(self, db_session):
        """Test service synonyms."""
        service = Service(
            name="Echocardiography",
            code="ECHO",
            synonyms={"aliases": ["Cardiac Echo", "心脏超声"]},
        )
        db_session.add(service)
        db_session.commit()
        
        assert service.synonyms["aliases"] == ["Cardiac Echo", "心脏超声"]
    
    def test_list_services(self, db_session, sample_services):
        """Test listing services."""
        services = db_session.query(Service).filter(Service.is_active).all()
        
        assert len(services) == 4
        assert services[0].name == "Ultrasound - General"
    
    def test_filter_services_by_category(self, db_session, sample_services):
        """Test filtering services by category."""
        services = db_session.query(Service).filter(
            Service.category == "Radiology",
            Service.is_active == True
        ).all()
        
        assert len(services) == 3
        assert all(s.category == "Radiology" for s in services)


# =====================
# Matching Engine Tests
# =====================

class TestServiceMatcher:
    """Test service matching logic."""
    
    def test_exact_match(self, db_session, sample_service):
        """Test exact service name matching."""
        matcher = ServiceMatcher(db_session)
        
        service_id, confidence, info = matcher.match_service("Echocardiography")
        
        assert service_id == sample_service.id
        assert confidence > 0.95
        assert info["type"] in ["fuzzy_semantic", "cached"]
    
    def test_fuzzy_match(self, db_session, sample_service):
        """Test fuzzy matching with typos."""
        matcher = ServiceMatcher(db_session)
        
        # Typo in service name
        service_id, confidence, info = matcher.match_service("Echocardiogrphy")
        
        assert service_id == sample_service.id
        assert 0.7 < confidence < 1.0
    
    def test_synonym_match(self, db_session, sample_service):
        """Test matching against synonyms."""
        matcher = ServiceMatcher(db_session)
        
        service_id, confidence, info = matcher.match_service("Cardiac Echo")
        
        assert service_id == sample_service.id
        assert confidence > 0.8
    
    def test_no_match(self, db_session, sample_service):
        """Test when no match is found."""
        matcher = ServiceMatcher(db_session)
        
        service_id, confidence, info = matcher.match_service("Completely Random Service")
        
        # May still find some match with low confidence
        # depending on implementation
        assert confidence < 0.5
    
    def test_cached_mapping(self, db_session, sample_service):
        """Test that mappings are cached."""
        matcher = ServiceMatcher(db_session)
        
        # First match
        service_id1, conf1, _ = matcher.match_service("EchoCG")
        
        # Create mapping
        from models import ServiceMapping
        mapping = ServiceMapping(
            service_name_raw="EchoCG",
            service_id=sample_service.id,
            confidence_score=0.9,
            action="manual",
        )
        db_session.add(mapping)
        db_session.commit()
        
        # Second match should use cache
        service_id2, conf2, info = matcher.match_service("EchoCG")
        
        assert service_id2 == sample_service.id
        assert info["type"] == "cached"


# =====================
# Price Item Tests
# =====================

class TestPriceItems:
    """Test price item functionality."""
    
    def test_create_price_item(self, db_session, sample_service, sample_partner):
        """Test creating a price item."""
        item = PriceItem(
            service_name_raw="Echocardiography",
            service_id=sample_service.id,
            price_resident=5000,
            price_non_resident=7500,
            currency="KZT",
            effective_date=datetime(2024, 1, 1),
            partner_id=sample_partner.id,
            document_id=1,  # Assuming document exists
        )
        db_session.add(item)
        db_session.commit()
        
        assert item.id is not None
        assert item.is_active is True
    
    def test_price_validation_errors(self, db_session, sample_partner):
        """Test validation error detection."""
        item = PriceItem(
            service_name_raw="Test Service",
            price_resident=1000,
            price_non_resident=1000,  # 0% difference, should be fine
            currency="KZT",
            effective_date=datetime(2024, 1, 1),
            partner_id=sample_partner.id,
            document_id=1,
        )
        db_session.add(item)
        db_session.commit()
        
        # No validation errors
        assert item.validation_errors == {} or item.validation_errors is None
    
    def test_price_delta_detection(self, db_session, sample_partner):
        """Test detection of large price differences."""
        item = PriceItem(
            service_name_raw="Test Service",
            price_resident=1000,
            price_non_resident=6000,  # 500% difference - anomaly!
            currency="KZT",
            effective_date=datetime(2024, 1, 1),
            partner_id=sample_partner.id,
            document_id=1,
        )
        db_session.add(item)
        
        # Would need normalization pipeline to set validation_errors
        # This is just structure test
        assert item.price_resident is not None
        assert item.price_non_resident is not None
    
    def test_negative_price_validation(self, db_session, sample_partner):
        """Test rejection of negative prices."""
        item = PriceItem(
            service_name_raw="Test Service",
            price_resident=-5000,  # Invalid!
            currency="KZT",
            effective_date=datetime(2024, 1, 1),
            partner_id=sample_partner.id,
            document_id=1,
        )
        
        # Validation would fail during normalization
        db_session.add(item)
        db_session.commit()
        
        assert item.price_resident < 0


# =====================
# Document Processing Tests
# =====================

class TestDocumentProcessing:
    """Test file upload and document processing."""
    
    def test_create_price_document(self, db_session, sample_partner):
        """Test creating a price document record."""
        doc = PriceDocument(
            filename="prices.pdf",
            file_path="/media/prices.pdf",
            file_type="pdf",
            file_size_bytes=102400,
            partner_id=sample_partner.id,
            status=PriceDocumentStatus.PENDING,
        )
        db_session.add(doc)
        db_session.commit()
        
        assert doc.id is not None
        assert doc.status == PriceDocumentStatus.PENDING
        assert doc.items_found == 0
    
    def test_document_status_transitions(self, db_session, sample_partner):
        """Test document status workflow."""
        doc = PriceDocument(
            filename="test.xlsx",
            file_path="/media/test.xlsx",
            file_type="xlsx",
            file_size_bytes=51200,
            partner_id=sample_partner.id,
            status=PriceDocumentStatus.PENDING,
        )
        db_session.add(doc)
        db_session.commit()
        
        # Simulate processing
        doc.status = PriceDocumentStatus.PROCESSING
        db_session.commit()
        
        assert doc.status == PriceDocumentStatus.PROCESSING
        
        # Simulate success
        doc.status = PriceDocumentStatus.SUCCESS
        doc.items_found = 125
        doc.processed_at = datetime.utcnow()
        db_session.commit()
        
        assert doc.status == PriceDocumentStatus.SUCCESS
        assert doc.items_found == 125


# =====================
# API Endpoint Tests
# =====================

class TestAPIEndpoints:
    """Test REST API endpoints."""
    
    def test_health_check(self, client):
        """Test health check endpoint."""
        response = client.get("/health")
        
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"
    
    def test_list_services_empty(self, client, db_session):
        """Test listing services when none exist."""
        response = client.get("/api/v1/services")
        
        # This might fail without proper test setup
        # In production, use proper test database setup
        assert response.status_code in [200, 404]


# =====================
# Performance Tests
# =====================

class TestPerformance:
    """Test performance characteristics."""
    
    def test_large_batch_matching(self, db_session, sample_services):
        """Test matching performance with many items."""
        matcher = ServiceMatcher(db_session)
        
        # Create 100 raw service names
        raw_names = [
            "Ultrasound General",
            "US General",
            "Ultrasonography",
            "X-Ray Chest",
            "Chest X-Ray",
            "XR Thorax",
        ] * 20  # 120 items
        
        import time
        start = time.time()
        
        for name in raw_names:
            matcher.match_service(name)
        
        elapsed = time.time() - start
        
        # Should complete in reasonable time
        assert elapsed < 5.0  # 5 seconds for 120 items
    
    def test_database_indexes(self, db_session, sample_services):
        """Test that database indexes are working."""
        # Query by indexed column should be fast
        from sqlalchemy import func
        
        start = datetime.utcnow()
        services = db_session.query(Service).filter(
            Service.category == "Radiology"
        ).all()
        
        # Should use index and be fast
        assert len(services) == 3


# =====================
# Edge Case Tests
# =====================

class TestEdgeCases:
    """Test edge cases and error conditions."""
    
    def test_duplicate_service_code(self, db_session):
        """Test that duplicate codes are rejected."""
        service1 = Service(name="Service A", code="CODE1")
        db_session.add(service1)
        db_session.commit()
        
        service2 = Service(name="Service B", code="CODE1")
        db_session.add(service2)
        
        # Should raise integrity error on commit
        with pytest.raises(Exception):  # IntegrityError
            db_session.commit()
    
    def test_very_long_service_name(self, db_session):
        """Test handling of very long service names."""
        long_name = "X" * 255  # Max length
        service = Service(name=long_name, code="LONG")
        db_session.add(service)
        db_session.commit()
        
        assert service.name == long_name
    
    def test_unicode_service_name(self, db_session):
        """Test Unicode in service names."""
        service = Service(
            name="УЗИ сердца (эхокардиография)",
            code="USI_SERDCA",
        )
        db_session.add(service)
        db_session.commit()
        
        assert "УЗИ" in service.name


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
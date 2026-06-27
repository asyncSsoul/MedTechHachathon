# MedPartners Backend - Developer Quick Reference

Quick reference guide for common development tasks.

---

## 🚀 Quick Start Commands

### First Time Setup
```bash
# Clone repo
git clone <repo> && cd medpartners

# Copy environment template
cp .env.example .env

# Option 1: Docker (easiest)
docker-compose up -d

# Option 2: Local
python -m venv venv
source venv/bin/activate  # or: venv\Scripts\activate (Windows)
pip install -r requirements.txt
export DATABASE_URL="postgresql://medpartners:medpartners_dev@localhost:5432/medpartners"
export REDIS_URL="redis://localhost:6379/0"

# Start services (3 terminals for local):
# Terminal 1:
uvicorn main:app --reload

# Terminal 2:
celery -A celery_app worker --loglevel=info

# Terminal 3:
celery -A celery_app beat --loglevel=info
```

### Verify Setup
```bash
# Health check
curl http://localhost:8000/health

# API docs
open http://localhost:8000/docs

# Celery monitoring
open http://localhost:5555
```

---

## 📝 Common Development Tasks

### Add a New Endpoint
1. Define Pydantic schema in `schemas.py`
2. Add route in `main.py`:
```python
@app.get(f"{settings.API_PREFIX}/new-endpoint")
async def new_endpoint(db: Session = Depends(get_db_manager().get_db)):
    """Endpoint description."""
    return {"result": "value"}
```
3. Test via docs or CLI

### Add a New File Parser
1. Create parser class in `tasks_parsing.py`:
```python
class MyFormatParser:
    @staticmethod
    def parse(file_path: str) -> List[Dict]:
        # Your parsing logic
        return items
```
2. Create Celery task:
```python
@shared_task(bind=True, max_retries=3)
def parse_myformat(self, document_id: int, file_path: str) -> Dict:
    # Task implementation
```
3. Register in `main.py` upload handler:
```python
elif file_ext == "myformat":
    task = parse_myformat.delay(document_id, file_path)
```

### Add a Celery Task
```python
# In celery_app.py or tasks_*.py
from celery import shared_task

@shared_task(bind=True, max_retries=3)
def my_task(self, param1: str, param2: int) -> Dict:
    """Task description."""
    try:
        # Task logic
        result = do_something(param1, param2)
        return {"status": "success", "result": result}
    except Exception as e:
        logger.error(f"Task failed: {e}")
        # Retry with exponential backoff
        raise self.retry(exc=e, countdown=2 ** self.request.retries)

# Queue/trigger the task:
my_task.delay("arg1", 123)  # Async
my_task.apply_async(args=("arg1", 123), countdown=60)  # With delay
```

### Add Database Migration
```bash
# Auto-generate migration from model changes
alembic revision --autogenerate -m "Add new field"

# Review generated migration in alembic/versions/

# Apply migration
alembic upgrade head
```

### Add Unit Test
```python
# In test_example.py

def test_my_feature(db_session):
    """Test description."""
    # Arrange
    item = MyModel(field="value")
    db_session.add(item)
    db_session.commit()
    
    # Act
    result = do_something(item)
    
    # Assert
    assert result.status == "success"
```

Run tests:
```bash
pytest test_example.py::test_my_feature -v
pytest --cov  # With coverage
```

---

## 🔧 Debugging

### View Logs
```bash
# Docker
docker-compose logs -f app
docker-compose logs -f celery_worker
docker-compose logs -f celery_beat

# Local
# Check terminal output (uvicorn, celery are already printing)
```

### Database Debugging
```bash
# Connect to PostgreSQL
psql -U medpartners -d medpartners

# List tables
\dt

# View table structure
\d price_items

# Query data
SELECT * FROM price_items LIMIT 10;
SELECT COUNT(*) FROM price_items WHERE service_id IS NULL;

# View indexes
\di

# Analyze query performance
EXPLAIN ANALYZE SELECT * FROM price_items WHERE service_id = 1;
```

### Redis Debugging
```bash
# Connect to Redis
redis-cli

# Check connection
ping

# View all keys
KEYS *

# View specific key
GET key_name

# View database stats
INFO

# Clear database (dev only!)
FLUSHDB

# Monitor real-time commands
MONITOR
```

### Celery Debugging
```bash
# View active tasks
celery -A celery_app inspect active

# View worker stats
celery -A celery_app inspect stats

# View registered tasks
celery -A celery_app inspect registered

# View revoked tasks
celery -A celery_app inspect revoked

# Purge queue (dev only!)
celery -A celery_app purge

# Connect to Flower UI
open http://localhost:5555
```

### Enable Debug Logging
```python
# In config.py
LOG_LEVEL = "DEBUG"
DATABASE_ECHO = True  # Log all SQL

# Or via environment
export LOG_LEVEL=DEBUG
```

### Test Endpoint Quickly
```bash
# Create service
curl -X POST http://localhost:8000/api/v1/services \
  -H "Content-Type: application/json" \
  -d '{"name":"Test","code":"TEST","category":"Test"}'

# List services
curl http://localhost:8000/api/v1/services

# Search
curl http://localhost:8000/api/v1/search?q=test

# Get dashboard stats
curl http://localhost:8000/api/v1/dashboard/stats

# Check Swagger docs
open http://localhost:8000/docs
```

---

## 📊 Database Schema Quick Lookup

### Service Table
```python
Service(
    id: int,              # PK
    name: str,            # Unique service name
    code: str,            # Unique code (e.g., "ECHO")
    category: str,        # Category (e.g., "Cardiology")
    description: str,     # Full description
    synonyms: JSONB,      # {"aliases": [...]}
    is_active: bool,      # Status
    created_at: datetime,
    updated_at: datetime,
)
```

### Partner Table
```python
Partner(
    id: int,              # PK
    name: str,            # Clinic name
    code: str,            # Unique code
    category: str,        # Type
    address: str,
    city: str,
    phone: str,
    email: str,
    synonyms: JSONB,      # {"aliases": [...]}
    is_active: bool,
    created_at: datetime,
    updated_at: datetime,
)
```

### PriceItem Table (Most Important)
```python
PriceItem(
    id: int,                    # PK
    service_name_raw: str,      # Raw name from document
    service_id: int,            # FK to Service (null if unmatched)
    price_resident: float,      # Price for residents
    price_non_resident: float,  # Price for non-residents
    currency: str,              # "KZT", etc.
    effective_date: datetime,   # When price starts
    expiry_date: datetime,      # When price ends
    matching_confidence: float, # 0-1 confidence score
    needs_review: bool,         # Flag for manual review
    document_id: int,           # FK to PriceDocument
    partner_id: int,            # FK to Partner
    is_active: bool,            # Version control
    validation_errors: JSONB,   # {"price_delta": {...}}
    created_at: datetime,
    updated_at: datetime,
)
```

### PriceDocument Table
```python
PriceDocument(
    id: int,
    filename: str,
    file_path: str,             # Local or S3 path
    file_type: str,             # "pdf", "xlsx", "docx"
    file_size_bytes: int,
    status: enum,               # PENDING, PROCESSING, SUCCESS, FAILED
    celery_task_id: str,        # Task ID for monitoring
    partner_id: int,            # Associated partner
    raw_content: JSONB,         # Extracted data
    parse_log: JSONB,           # Debug info
    items_found: int,
    items_matched: int,
    items_unmatched: int,
    error_message: str,
    created_at: datetime,
    processed_at: datetime,
)
```

---

## 🔍 Query Examples

### Find Unmatched Items
```python
from sqlalchemy import and_

unmatched = db.query(PriceItem).filter(
    (PriceItem.service_id == None) | (PriceItem.needs_review == True)
).limit(20).all()
```

### Get Service Partners
```python
prices = db.query(PriceItem).filter(
    and_(
        PriceItem.service_id == 1,
        PriceItem.is_active == True,
    )
).all()
```

### Count by Status
```python
from sqlalchemy import func

counts = db.query(
    PriceDocumentStatus,
    func.count(PriceDocument.id).label('count')
).group_by(PriceDocument.status).all()
```

### Find Recent Documents
```python
from datetime import datetime, timedelta

recent = db.query(PriceDocument).filter(
    PriceDocument.created_at > datetime.utcnow() - timedelta(days=7)
).order_by(PriceDocument.created_at.desc()).all()
```

---

## 🧪 Testing Quick Reference

### Run Tests
```bash
# All tests
pytest test_example.py -v

# Specific test
pytest test_example.py::TestServices::test_create_service -v

# With coverage
pytest --cov=. --cov-report=html

# Stop on first failure
pytest -x

# Show print statements
pytest -s

# Run with specific markers
pytest -m "slow"
```

### Common Assertions
```python
assert item.id is not None
assert item.name == "expected"
assert len(items) == 5
assert item in results
assert item.is_active is True
assert 0.8 < confidence < 1.0
```

### Fixture Usage
```python
def test_something(db_session, sample_service, sample_partner):
    """Test with fixtures."""
    item = PriceItem(
        service_id=sample_service.id,
        partner_id=sample_partner.id,
        # ...
    )
```

---

## 📈 Performance Monitoring

### Key Metrics to Track
```python
# Response time
import time
start = time.time()
result = some_function()
elapsed = time.time() - start
logger.info(f"Took {elapsed:.2f}s")

# Database query performance
from sqlalchemy import event
@event.listens_for(Engine, "before_cursor_execute")
def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    conn.info.setdefault('query_start_time', []).append(time.time())

# Celery task monitoring
@app.task(bind=True)
def my_task(self):
    logger.info(f"Task {self.request.id} started")
    # ... do work ...
    logger.info(f"Task {self.request.id} completed")
```

### Check System Performance
```bash
# Docker container stats
docker stats

# Database connections
SELECT count(*) FROM pg_stat_activity;

# Redis memory usage
redis-cli INFO memory

# Disk usage
du -sh media/

# CPU/Memory (local)
top  # macOS/Linux
tasklist  # Windows
```

---

## 🐛 Common Issues & Solutions

### Issue: Database connection refused
```bash
# Check PostgreSQL is running
docker-compose ps postgres

# View logs
docker-compose logs postgres

# Verify DATABASE_URL in .env
echo $DATABASE_URL
```

### Issue: Celery tasks not running
```bash
# Check Redis connection
redis-cli ping  # Should return "PONG"

# Check Celery worker is running
celery -A celery_app inspect active

# Check task is registered
celery -A celery_app inspect registered

# View worker logs
docker-compose logs celery_worker
```

### Issue: Matching not working
```python
# Debug matching
from matching_engine import ServiceMatcher
matcher = ServiceMatcher(db)
service_id, confidence, info = matcher.match_service("Test Service")
print(f"Match: {service_id}, Confidence: {confidence}, Info: {info}")

# Check services loaded
services = db.query(Service).filter(Service.is_active).all()
print(f"Total active services: {len(services)}")
```

### Issue: OCR not working
```bash
# Verify Tesseract installation
tesseract --version

# Check if pytesseract can find it
python -c "import pytesseract; print(pytesseract.pytesseract.pytesseract_cmd)"

# Update environment variable if needed
export PYTESSERACT_PATH="/path/to/tesseract"
```

### Issue: Memory usage growing
```bash
# Check database connections
SELECT count(*) FROM pg_stat_activity;
-- Kill idle connections if needed
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle' AND query_start < NOW() - interval '10 minutes';

# Check Redis memory
redis-cli INFO memory

# Check Celery task queue
celery -A celery_app inspect active_queues

# Restart services if needed
docker-compose restart app celery_worker
```

---

## 📚 Code Style & Best Practices

### Code Format
```bash
# Format code
black . --line-length=100

# Sort imports
isort .

# Lint
flake8 .

# Type checking
mypy .
```

### Naming Conventions
```python
# Classes: PascalCase
class ServiceMatcher:
    pass

# Functions: snake_case
def match_service(raw_name: str):
    pass

# Constants: UPPER_CASE
MAX_RETRIES = 3

# Private: _leading_underscore
def _helper_function():
    pass

# Database models: singular PascalCase
class Service(Base):  # not Services
    pass
```

### Type Hints
```python
# Always use type hints
def process_items(items: List[PriceItem]) -> Dict[str, int]:
    """Process price items and return stats."""
    return {"processed": len(items)}

# Optional fields
def get_user(user_id: int) -> Optional[User]:
    """Get user or None if not found."""
    pass
```

### Docstrings
```python
def match_service(raw_name: str) -> Tuple[Optional[int], float, Dict]:
    """
    Match a raw service name to standardized service.
    
    Args:
        raw_name: Raw service name from document
        
    Returns:
        Tuple of (service_id, confidence_score, match_info)
        
    Example:
        >>> service_id, conf, info = match_service("cardiac echo")
        >>> print(service_id, conf)
        1, 0.95
    """
```

---

## 🚢 Deployment Checklist (Quick)

```bash
# Pre-deployment
pytest --cov              # All tests pass
black . --check          # Code formatted
flake8 .                 # No linting errors
mypy .                   # No type errors

# Build Docker image
docker build -t medpartners:latest .

# Push to registry
docker push medpartners:latest

# Pull and run
docker pull medpartners:latest
docker run -d \
  -e DATABASE_URL=... \
  -e REDIS_URL=... \
  -p 8000:8000 \
  medpartners:latest

# Verify
curl http://localhost:8000/health
```

---

## 📞 Getting Help

1. **Check Logs**: `docker-compose logs -f`
2. **Check Tests**: `pytest -v`
3. **Check Docs**: http://localhost:8000/docs
4. **Check Code**: Read docstrings and comments
5. **Run Debugger**: Add `import pdb; pdb.set_trace()` in code

---

**Last Updated**: January 2024
**Version**: 1.0
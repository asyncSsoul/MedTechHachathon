# MedPartners Backend - Technical Implementation

A robust, asynchronous Python-based backend for ingesting, parsing, normalizing, and exposing medical price data from various file formats.

## 📋 Table of Contents

- [Architecture Overview](#architecture-overview)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [API Documentation](#api-documentation)
- [Database Schema](#database-schema)
- [Celery Tasks](#celery-tasks)
- [Deployment](#deployment)
- [Development Guide](#development-guide)

## 🏗️ Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                      FastAPI Application                     │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ API Endpoints (Upload, Search, Admin, Dashboard)    │  │
│  └─────────────────────┬────────────────────────────────┘  │
│                        │                                     │
│        ┌───────────────┼───────────────┐                   │
│        │               │               │                   │
│   ┌────▼───┐  ┌───────▼────┐  ┌──────▼──────┐            │
│   │Database │  │   Redis    │  │ S3/Storage  │            │
│   │(PostgreSQL)│(Cache/Queue)│  │             │            │
│   └────────┘  └────────────┘  └─────────────┘            │
│                                                              │
└─────────────────────────────────────────────────────────────┘
         │                                        │
         │         ┌──────────────────┐          │
         └────────▶│ Celery Workers   │◀─────────┘
                   │  - Parse PDF     │
                   │  - Parse XLSX    │
                   │  - Parse DOCX    │
                   │  - OCR Scanner   │
                   │  - Normalization │
                   └──────────────────┘
```

### Processing Pipeline

1. **Ingestion**: Files uploaded → Stored in S3/Local → PriceDocument created
2. **Dispatch**: File type identified → Task queued to Celery
3. **Parsing**: Worker extracts structured data (tables, text)
4. **Normalization**: Raw service names matched to standardized services using RapidFuzz + embeddings
5. **Validation**: Prices checked for anomalies, dates validated
6. **Exposure**: Data available via REST API with search/filtering

## 🔧 Tech Stack

| Component | Technology |
|-----------|-----------|
| API Framework | FastAPI |
| Web Server | Uvicorn |
| Database | PostgreSQL + SQLAlchemy |
| Task Queue | Celery + Redis |
| File Parsing | pdfplumber, python-docx, pandas |
| OCR | Tesseract, pytesseract |
| NLP/Matching | RapidFuzz, sentence-transformers |
| Search | PostgreSQL Full-Text + Semantic |
| Containerization | Docker + Docker Compose |

## 📁 Project Structure

```
medpartners/
├── main.py                      # FastAPI application + endpoints
├── models.py                    # SQLAlchemy ORM models
├── schemas.py                   # Pydantic request/response schemas
├── config.py                    # Configuration management
├── database.py                  # Database initialization & session management
├── celery_app.py               # Celery configuration
├── matching_engine.py          # Service matching & normalization logic
├── tasks_parsing.py            # Celery tasks for file parsing
├── tasks_maintenance.py        # Celery maintenance tasks
├── requirements.txt            # Python dependencies
├── Dockerfile                  # Docker image
├── docker-compose.yml          # Multi-container setup
├── .env.example               # Environment variables template
└── README.md                  # This file
```

## 🚀 Quick Start

### Prerequisites

- Docker & Docker Compose
- Python 3.11+ (for local development)
- PostgreSQL 15+ (if not using Docker)
- Redis 7+ (if not using Docker)

### Option 1: Docker Compose (Recommended)

```bash
# Clone repository
git clone https://github.com/medpartners/backend.git
cd backend

# Copy environment file
cp .env.example .env

# Start all services
docker-compose up -d

# Check services are running
docker-compose ps

# View logs
docker-compose logs -f app

# API will be available at http://localhost:8000
# Documentation: http://localhost:8000/docs
# Flower (Celery monitoring): http://localhost:5555
```

### Option 2: Local Development

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install Tesseract (required for OCR)
# Ubuntu: sudo apt-get install tesseract-ocr
# macOS: brew install tesseract
# Windows: Download from https://github.com/UB-Mannheim/tesseract/wiki

# Start PostgreSQL
docker run -d \
  --name postgres \
  -e POSTGRES_USER=medpartners \
  -e POSTGRES_PASSWORD=medpartners_dev \
  -e POSTGRES_DB=medpartners \
  -p 5432:5432 \
  postgres:15-alpine

# Start Redis
docker run -d \
  --name redis \
  -p 6379:6379 \
  redis:7-alpine

# Set environment
export DATABASE_URL="postgresql://medpartners:medpartners_dev@localhost:5432/medpartners"
export REDIS_URL="redis://localhost:6379/0"

# Run migrations (if using Alembic)
alembic upgrade head

# Start FastAPI
uvicorn main:app --reload

# In another terminal, start Celery worker
celery -A celery_app worker --loglevel=info

# In another terminal, start Celery Beat (scheduler)
celery -A celery_app beat --loglevel=info
```

## ⚙️ Configuration

### Environment Variables

Copy `.env.example` to `.env` and update values:

```env
# Database
DATABASE_URL=postgresql://user:password@localhost:5432/medpartners

# Redis
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/1

# Matching thresholds
FUZZY_MATCH_THRESHOLD=0.85  # 0-1, confidence for auto-mapping
SEMANTIC_SIMILARITY_THRESHOLD=0.75

# Storage
STORAGE_TYPE=local  # or 's3'
LOCAL_STORAGE_PATH=./media
MAX_UPLOAD_SIZE_MB=500

# Logging
LOG_LEVEL=INFO
LOG_FORMAT=json  # or 'text'
```

### Database Setup

Tables are automatically created on startup. For production migrations:

```bash
# Create migration
alembic revision --autogenerate -m "Initial schema"

# Apply migrations
alembic upgrade head
```

## 📡 API Documentation

### Interactive Documentation

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Key Endpoints

#### File Upload
```bash
POST /api/v1/uploads
Content-Type: multipart/form-data

# Upload a file
curl -X POST \
  -F "file=@price_list.pdf" \
  -F "partner_id=1" \
  http://localhost:8000/api/v1/uploads
```

Response:
```json
{
  "document_id": 123,
  "celery_task_id": "abc-123-def",
  "filename": "price_list.pdf",
  "status": "accepted",
  "message": "File accepted for processing"
}
```

#### Check Task Status
```bash
GET /api/v1/task-status/{task_id}
```

#### Search Services
```bash
GET /api/v1/search?q=ultrasound&search_type=combined&limit=20
```

#### Get Service Prices by Partner
```bash
GET /api/v1/services/1/partners
```

Response:
```json
[
  {
    "partner_id": 5,
    "partner_name": "City Clinic",
    "prices": [
      {
        "price_resident": 5000,
        "price_non_resident": 7500,
        "currency": "KZT",
        "effective_date": "2024-01-01T00:00:00",
        "expiry_date": null,
        "is_active": true
      }
    ]
  }
]
```

#### List Unmatched Items (Admin)
```bash
GET /api/v1/unmatched?limit=20&offset=0
```

#### Resolve Service Mapping (Admin)
```bash
POST /api/v1/match
Content-Type: application/json

{
  "item_id": 456,
  "service_id": 10,
  "action": "manual",
  "notes": "Confirmed during review"
}
```

#### Dashboard Statistics
```bash
GET /api/v1/dashboard/stats
```

Response:
```json
{
  "total_documents": 150,
  "successfully_processed": 145,
  "failed_documents": 3,
  "documents_pending": 2,
  "total_services": 250,
  "total_partners": 80,
  "total_price_items": 5420,
  "unmatched_items": 234,
  "items_needing_review": 156,
  "success_rate": 0.967,
  "last_processed_at": "2024-01-15T14:30:00"
}
```

## 🗄️ Database Schema

### Core Tables

#### `services`
Standardized medical services.
- `id` (PK), `name`, `code` (unique), `category`
- `synonyms` (JSONB) - e.g., `{"aliases": ["ultrasound", "sono"]}`
- `is_active`, `created_at`, `updated_at`

#### `partners`
Medical facilities/clinics.
- `id` (PK), `name`, `code` (unique), `category`
- `address`, `city`, `phone`, `email`
- `synonyms` (JSONB), `metadata` (JSONB)
- `is_active`, `created_at`, `updated_at`

#### `price_documents`
Uploaded price documents.
- `id` (PK), `filename`, `file_type` (pdf/xlsx/docx)
- `status` (pending/processing/success/failed)
- `celery_task_id`, `partner_id` (FK)
- `raw_content` (JSONB), `parse_log` (JSONB)
- `items_found`, `items_matched`, `items_unmatched`
- `processed_at`, `created_at`, `updated_at`

#### `price_items`
Individual price entries.
- `id` (PK), `service_name_raw`, `service_id` (FK)
- `price_resident`, `price_non_resident`, `currency`
- `effective_date`, `expiry_date`
- `matching_confidence`, `needs_review`
- `document_id` (FK), `partner_id` (FK)
- `is_active` (version control), `parent_item_id`
- `validation_errors` (JSONB)
- `created_at`, `updated_at`

#### `service_mappings`
Manual/auto service mappings for unmatched names.
- `service_name_raw`, `service_id`, `action`, `confidence_score`

### Indexes

All tables include strategic B-tree indexes on:
- Foreign keys (`service_id`, `partner_id`, `document_id`)
- Search columns (`name`, `code`, `city`)
- Date columns (`effective_date`, `created_at`)
- Status columns (`is_active`, `needs_review`)

Full-text search indexes:
- `services`: On `name` and `description`
- `partners`: On `name` and `city`

## 🔄 Celery Tasks

### Parsing Tasks

#### `parse_pdf(document_id, file_path)`
- Extracts tables using pdfplumber
- Handles multi-page documents
- Returns extracted price items

#### `parse_xlsx(document_id, file_path)`
- Parses all sheets with pandas
- Memory-efficient for large files (uses iterators)
- Auto-detects price columns

#### `parse_docx(document_id, file_path)`
- Extracts tables from Word documents
- Handles multiple tables per document

#### `parse_with_ocr(document_id, file_path)`
- Tesseract OCR for image-based documents
- Supports Russian + English
- Flags for manual review

### Normalization Task

#### `normalize_prices(document_id)`
- Runs NormalizationPipeline on extracted items
- RapidFuzz matching to services (threshold: 0.85)
- Semantic similarity as secondary scorer
- Validation: prices, dates, anomalies
- Updates `service_id`, `confidence`, `needs_review`

### Maintenance Tasks

**Scheduled daily via Celery Beat:**
- `cleanup_old_documents()` - 2 AM
- `recalculate_search_vectors()` - 3 AM

**On-demand:**
- `normalize_unmatched_batch()` - Retry unmatched items
- `process_pending_documents()` - Recover stuck items
- `archive_old_inactive_items()` - Move old data

## 🎯 Normalization & Matching

### Algorithm

1. **Fuzzy Matching** (RapidFuzz)
   - `token_set_ratio` scorer (handles word order)
   - Compares raw name against all service names + synonyms
   - Score: 0-1

2. **Semantic Matching** (SentenceTransformers)
   - Embedding-based similarity
   - Uses lightweight model: `all-MiniLM-L6-v2`
   - Score: 0-1

3. **Combined Score**
   - `0.6 * fuzzy_score + 0.4 * semantic_score`
   - Auto-map if ≥ 0.85 (configurable)
   - Flag for review if 0.75-0.85
   - Reject if < 0.75

### Example

```python
# Raw service name from document
raw_name = "УЗИ сердца (эхокардиография)"

# Matches:
# "Echocardiography (Cardiac Ultrasound)"  -> fuzzy: 0.65, semantic: 0.88 -> combined: 0.73
# "Ultrasound - Heart"                      -> fuzzy: 0.71, semantic: 0.81 -> combined: 0.77
# "Cardiac Echo"                            -> fuzzy: 0.42, semantic: 0.92 -> combined: 0.59

# Best match: "Ultrasound - Heart" at 0.77 -> Flag for review
```

## 🚢 Deployment

### Production Checklist

- [ ] Set `DEBUG=false` and `ENV=production`
- [ ] Use strong database passwords
- [ ] Configure Redis with authentication
- [ ] Use S3 for file storage (not local)
- [ ] Set up log aggregation (e.g., ELK stack)
- [ ] Configure Celery with multiple workers
- [ ] Use gunicorn/uvicorn with multiple workers
- [ ] Enable HTTPS
- [ ] Set up monitoring (Prometheus, Datadog)
- [ ] Configure backups for PostgreSQL
- [ ] Set up alerting for failed tasks

### Scaling Tips

1. **Multiple Celery Workers**: Run workers in separate containers with queue specialization
   ```bash
   # Parsing queue
   celery -A celery_app worker -Q parsing,ocr --concurrency=8

   # Normalization queue
   celery -A celery_app worker -Q normalization --concurrency=4
   ```

2. **Database Optimization**:
   - Connection pooling (already configured)
   - Read replicas for searches
   - Partitioning `price_items` by `partner_id`

3. **Caching**: Use Redis for frequently accessed services/partners

4. **Load Testing**:
   ```bash
   # Using locust
   locust -f locustfile.py --host=http://localhost:8000
   ```

## 👨‍💻 Development Guide

### Adding a New File Format

1. Create parser in `tasks_parsing.py`:
```python
class MyFormatParser:
    @staticmethod
    def parse(file_path: str) -> List[Dict]:
        # Implementation
        return items

@shared_task(bind=True, max_retries=3)
def parse_myformat(self, document_id: int, file_path: str) -> Dict:
    # Task wrapper
```

2. Register in `main.py` upload endpoint:
```python
elif file_ext == "myformat":
    task = parse_myformat.delay(document.id, file_path)
```

### Debugging

```bash
# View task status
celery -A celery_app inspect active

# View worker stats
celery -A celery_app inspect stats

# View Celery logs with timestamps
celery -A celery_app worker --loglevel=debug

# Database queries (if DEBUG=true)
# SQLAlchemy will log all SQL
```

### Testing

```bash
# Run all tests
pytest

# With coverage
pytest --cov=. --cov-report=html

# Specific test
pytest tests/test_matching.py::test_fuzzy_matching
```

### Code Quality

```bash
# Format code
black .
isort .

# Lint
flake8 .

# Type checking
mypy .
```

## 📞 Support & Issues

For issues or questions:
1. Check API docs: http://localhost:8000/docs
2. Review logs: `docker-compose logs app`
3. Check Celery tasks: http://localhost:5555 (Flower)
4. Submit issue on GitHub

## 📄 License

Proprietary - MedPartners 2024#   M e d T e c h H a c h a t h o n  
 
# MedPartners API Reference

Complete API specification for the MedPartners backend. All endpoints are available at `http://localhost:8000/api/v1` (configurable via `API_PREFIX`).

## Base URL
```
http://localhost:8000/api/v1
```

## Authentication
Currently no authentication required. For production, add JWT bearer tokens.

---

## 📊 Health & Status

### Health Check
Check if the application is running.

```http
GET /health
```

**Response (200 OK):**
```json
{
  "status": "healthy",
  "app": "MedPartners Backend",
  "version": "0.1.0",
  "timestamp": "2024-01-15T14:30:00.123456"
}
```

---

## 🔍 Services Management

### List Services
Get all active medical services with optional filtering.

```http
GET /services
```

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `category` | string | null | Filter by category (e.g., "Cardiology") |
| `skip` | integer | 0 | Number of items to skip (pagination) |
| `limit` | integer | 20 | Max items per page (1-100) |

**Example:**
```bash
curl "http://localhost:8000/api/v1/services?category=Radiology&limit=10&skip=0"
```

**Response (200 OK):**
```json
[
  {
    "id": 1,
    "name": "Echocardiography",
    "code": "ECHO",
    "category": "Cardiology",
    "description": "Cardiac ultrasound examination",
    "synonyms": {
      "aliases": ["Cardiac Echo", "Cardiac Ultrasound"]
    },
    "is_active": true,
    "created_at": "2024-01-01T10:00:00",
    "updated_at": "2024-01-15T14:30:00"
  }
]
```

---

### Get Service by ID
Retrieve a specific service with all details.

```http
GET /services/{service_id}
```

**Path Parameters:**
- `service_id` (integer, required): Service ID

**Example:**
```bash
curl http://localhost:8000/api/v1/services/1
```

**Response (200 OK):**
```json
{
  "id": 1,
  "name": "Echocardiography",
  "code": "ECHO",
  "category": "Cardiology",
  "description": "Cardiac ultrasound examination",
  "synonyms": {
    "aliases": ["Cardiac Echo", "Cardiac Ultrasound"]
  },
  "metadata": {
    "requires_appointment": true,
    "average_duration_minutes": 30
  },
  "is_active": true,
  "created_at": "2024-01-01T10:00:00",
  "updated_at": "2024-01-15T14:30:00"
}
```

**Error Response (404 Not Found):**
```json
{
  "error": "Not found",
  "detail": "Service not found"
}
```

---

### Create Service
Add a new medical service to the database.

```http
POST /services
Content-Type: application/json
```

**Request Body:**
```json
{
  "name": "MRI - Brain",
  "code": "MRI_BRAIN",
  "category": "Radiology",
  "description": "Magnetic resonance imaging of the brain",
  "synonyms": {
    "aliases": ["Brain MRI", "Cerebral MRI", "脑部MRI"]
  },
  "metadata": {
    "contraindications": ["metal_implants"],
    "average_duration_minutes": 45
  }
}
```

**Response (201 Created):**
```json
{
  "id": 42,
  "name": "MRI - Brain",
  "code": "MRI_BRAIN",
  "category": "Radiology",
  "description": "Magnetic resonance imaging of the brain",
  "synonyms": {
    "aliases": ["Brain MRI", "Cerebral MRI", "脑部MRI"]
  },
  "metadata": {
    "contraindications": ["metal_implants"],
    "average_duration_minutes": 45
  },
  "is_active": true,
  "created_at": "2024-01-15T14:30:00",
  "updated_at": "2024-01-15T14:30:00"
}
```

**Error Response (409 Conflict):**
```json
{
  "error": "Conflict",
  "detail": "Service code already exists"
}
```

---

### Update Service
Modify an existing service (all fields optional).

```http
PUT /services/{service_id}
Content-Type: application/json
```

**Request Body (partial update):**
```json
{
  "synonyms": {
    "aliases": ["Brain MRI", "Head MRI"]
  },
  "is_active": false
}
```

**Response (200 OK):**
```json
{
  "id": 42,
  "name": "MRI - Brain",
  "code": "MRI_BRAIN",
  "category": "Radiology",
  "synonyms": {
    "aliases": ["Brain MRI", "Head MRI"]
  },
  "is_active": false,
  "created_at": "2024-01-15T14:30:00",
  "updated_at": "2024-01-15T14:35:00"
}
```

---

## 🏥 Partners Management

### List Partners
Get all active medical partners/clinics.

```http
GET /partners
```

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `city` | string | null | Filter by city |
| `category` | string | null | Filter by type (Hospital, Clinic, etc.) |
| `skip` | integer | 0 | Pagination offset |
| `limit` | integer | 20 | Max items per page |

**Example:**
```bash
curl "http://localhost:8000/api/v1/partners?city=Almaty&limit=10"
```

**Response (200 OK):**
```json
[
  {
    "id": 5,
    "name": "City Clinic",
    "code": "CITYCLINIC",
    "category": "Private Hospital",
    "address": "ul. Dostoevskogo 45",
    "city": "Almaty",
    "phone": "+77001234567",
    "email": "info@cityclinic.kz",
    "synonyms": {
      "aliases": ["City Medical Center"]
    },
    "metadata": {
      "beds": 150,
      "founded": 2010
    },
    "is_active": true,
    "created_at": "2024-01-01T10:00:00",
    "updated_at": "2024-01-15T14:30:00"
  }
]
```

---

### Get Partner by ID
Retrieve a specific partner with all details.

```http
GET /partners/{partner_id}
```

**Response (200 OK):**
```json
{
  "id": 5,
  "name": "City Clinic",
  "code": "CITYCLINIC",
  "category": "Private Hospital",
  "address": "ul. Dostoevskogo 45",
  "city": "Almaty",
  "phone": "+77001234567",
  "email": "info@cityclinic.kz",
  "is_active": true,
  "created_at": "2024-01-01T10:00:00",
  "updated_at": "2024-01-15T14:30:00"
}
```

---

### Create Partner
Add a new medical facility.

```http
POST /partners
Content-Type: application/json
```

**Request Body:**
```json
{
  "name": "Almaty Medical Center",
  "code": "ALMMEDCTR",
  "category": "Multi-specialty Hospital",
  "address": "Prospekt Abaya 99",
  "city": "Almaty",
  "phone": "+77775551234",
  "email": "contact@almmedcenter.kz"
}
```

**Response (201 Created):**
```json
{
  "id": 45,
  "name": "Almaty Medical Center",
  "code": "ALMMEDCTR",
  "category": "Multi-specialty Hospital",
  "address": "Prospekt Abaya 99",
  "city": "Almaty",
  "phone": "+77775551234",
  "email": "contact@almmedcenter.kz",
  "is_active": true,
  "created_at": "2024-01-15T14:30:00",
  "updated_at": "2024-01-15T14:30:00"
}
```

---

## 📤 File Upload & Processing

### Upload Price File
Upload a price document (PDF, XLSX, DOCX, or image) for async processing.

```http
POST /uploads
Content-Type: multipart/form-data
```

**Form Parameters:**
- `file` (file, required): Price document file (max 500MB)
- `partner_id` (integer, optional): Associated partner ID

**cURL Example:**
```bash
curl -X POST \
  -F "file=@price_list.pdf" \
  -F "partner_id=5" \
  http://localhost:8000/api/v1/uploads
```

**Response (202 Accepted):**
```json
{
  "document_id": 123,
  "celery_task_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "filename": "price_list.pdf",
  "status": "accepted",
  "message": "File accepted for processing"
}
```

**File Type Support:**
| Format | Extension | Parser |
|--------|-----------|--------|
| PDF Documents | `.pdf` | pdfplumber |
| Excel Spreadsheets | `.xlsx`, `.xls` | pandas |
| Word Documents | `.docx`, `.doc` | python-docx |
| Scanned Images | `.png`, `.jpg`, `.jpeg`, `.tiff` | Tesseract OCR |

---

### Check Task Status
Poll the status of an async processing task.

```http
GET /task-status/{task_id}
```

**Path Parameters:**
- `task_id` (string, required): Celery task ID from upload response

**Example:**
```bash
curl http://localhost:8000/api/v1/task-status/f47ac10b-58cc-4372-a567-0e02b2c3d479
```

**Response (200 OK) - Pending:**
```json
{
  "task_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "status": "pending",
  "result": null,
  "error": null
}
```

**Response (200 OK) - Processing:**
```json
{
  "task_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "status": "progress",
  "result": null,
  "error": null
}
```

**Response (200 OK) - Success:**
```json
{
  "task_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "status": "success",
  "result": {
    "status": "success",
    "items_count": 156
  },
  "error": null
}
```

**Response (200 OK) - Failed:**
```json
{
  "task_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "status": "failure",
  "result": null,
  "error": "Failed to parse PDF: Corrupted file header"
}
```

---

## 🔎 Search & Discovery

### Search Services and Partners
Search across services and partners using multiple search algorithms.

```http
GET /search
```

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `q` | string | required | Search query |
| `search_type` | enum | "combined" | Algorithm: fuzzy, semantic, text, or combined |
| `limit` | integer | 20 | Max results (1-100) |
| `offset` | integer | 0 | Pagination offset |

**Search Types:**
- `fuzzy`: RapidFuzz string matching (handles typos)
- `semantic`: Embedding-based similarity (understands meaning)
- `text`: PostgreSQL full-text search
- `combined`: All three methods combined (recommended)

**Example:**
```bash
curl "http://localhost:8000/api/v1/search?q=cardiac+ultrasound&search_type=combined&limit=10"
```

**Response (200 OK):**
```json
{
  "query": "cardiac ultrasound",
  "total_results": 5,
  "limit": 10,
  "offset": 0,
  "results": [
    {
      "id": 1,
      "name": "Echocardiography",
      "code": "ECHO",
      "type": "service",
      "similarity_score": 0.97,
      "category": "Cardiology"
    },
    {
      "id": 2,
      "name": "Cardiac Ultrasound",
      "code": "CARDIAC_US",
      "type": "service",
      "similarity_score": 0.95,
      "category": "Cardiology"
    },
    {
      "id": 7,
      "name": "Heart Care Clinic",
      "code": "HEARTCARE",
      "type": "partner",
      "similarity_score": 0.72,
      "category": "Cardiology Clinic"
    }
  ],
  "execution_ms": 245.6
}
```

---

## 💰 Pricing Information

### Get Service Partners and Prices
Get all partners offering a specific service with current prices.

```http
GET /services/{service_id}/partners
```

**Path Parameters:**
- `service_id` (integer, required): Service ID

**Example:**
```bash
curl http://localhost:8000/api/v1/services/1/partners
```

**Response (200 OK):**
```json
[
  {
    "partner_id": 5,
    "partner_name": "City Clinic",
    "partner_code": "CITYCLINIC",
    "prices": [
      {
        "price_resident": 5000.00,
        "price_non_resident": 7500.00,
        "currency": "KZT",
        "effective_date": "2024-01-01T00:00:00",
        "expiry_date": null,
        "is_active": true
      }
    ]
  },
  {
    "partner_id": 12,
    "partner_name": "Almaty Medical Center",
    "partner_code": "ALMMEDCTR",
    "prices": [
      {
        "price_resident": 4500.00,
        "price_non_resident": 6500.00,
        "currency": "KZT",
        "effective_date": "2024-01-15T00:00:00",
        "expiry_date": null,
        "is_active": true
      }
    ]
  }
]
```

---

## ⚙️ Admin Operations

### List Unmatched Items
Get price items that haven't been matched to services or need manual review.

```http
GET /unmatched
```

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `skip` | integer | 0 | Pagination offset |
| `limit` | integer | 20 | Max items per page |

**Response (200 OK):**
```json
{
  "total": 234,
  "limit": 20,
  "offset": 0,
  "items": [
    {
      "id": 456,
      "service_name_raw": "УЗИ сердца (эхокардиография)",
      "partner_id": 5,
      "partner_name": "City Clinic",
      "price_resident": 5000.00,
      "price_non_resident": 7500.00,
      "effective_date": "2024-01-01T00:00:00",
      "needs_review": true,
      "validation_errors": {
        "price_delta": {
          "resident": 5000,
          "non_resident": 7500,
          "delta_percent": 50.0
        }
      }
    }
  ]
}
```

---

### Resolve Service Mapping
Manually assign a service to an unmatched price item.

```http
POST /match
Content-Type: application/json
```

**Request Body:**
```json
{
  "item_id": 456,
  "service_id": 1,
  "action": "manual",
  "notes": "Confirmed as Echocardiography during manual review"
}
```

**Actions:**
- `auto`: Automatically mapped by system
- `manual`: Manually confirmed by admin
- `reject`: Not a valid service, skip

**Response (200 OK):**
```json
{
  "item_id": 456,
  "service_id": 1,
  "action": "manual",
  "success": true,
  "message": "Mapping resolved successfully"
}
```

---

## 📊 Dashboard & Statistics

### Get Dashboard Statistics
Retrieve overall system statistics for monitoring and reporting.

```http
GET /dashboard/stats
```

**Response (200 OK):**
```json
{
  "total_documents": 150,
  "successfully_processed": 145,
  "failed_documents": 3,
  "documents_pending": 2,
  "total_services": 250,
  "total_partners": 85,
  "total_price_items": 5420,
  "unmatched_items": 234,
  "items_needing_review": 156,
  "average_processing_time_seconds": 45.3,
  "success_rate": 0.9667,
  "last_processed_at": "2024-01-15T14:30:00"
}
```

---

## Error Handling

### Standard Error Response

All error responses follow this format:

```json
{
  "error": "Error type",
  "detail": "Detailed error message",
  "error_code": "OPTIONAL_CODE",
  "timestamp": "2024-01-15T14:30:00"
}
```

### HTTP Status Codes

| Status | Meaning | Example |
|--------|---------|---------|
| 200 | Success | GET request successful |
| 201 | Created | Resource created successfully |
| 202 | Accepted | Async task accepted |
| 400 | Bad Request | Invalid parameters or file type |
| 404 | Not Found | Resource doesn't exist |
| 409 | Conflict | Duplicate code or constraint violation |
| 413 | Too Large | File exceeds size limit |
| 422 | Validation Error | Invalid data format |
| 500 | Server Error | Internal server error |

### Common Errors

**Invalid File Type:**
```json
{
  "error": "Bad Request",
  "detail": "Unsupported file type",
  "error_code": "INVALID_FILE_TYPE"
}
```

**File Too Large:**
```json
{
  "error": "Payload Too Large",
  "detail": "File size exceeds 500MB limit",
  "error_code": "FILE_TOO_LARGE"
}
```

**Service Not Found:**
```json
{
  "error": "Not Found",
  "detail": "Service not found",
  "error_code": "SERVICE_NOT_FOUND"
}
```

---

## 🔄 Rate Limiting

Currently no rate limiting is implemented. For production:
- Implement token-bucket rate limiting
- Recommended: 100 requests/minute per IP

---

## 📝 Examples

### Complete Workflow

1. **Upload file:**
```bash
curl -X POST \
  -F "file=@prices.xlsx" \
  -F "partner_id=5" \
  http://localhost:8000/api/v1/uploads
```
Returns: `document_id=123`, `task_id=abc-123`

2. **Poll task status:**
```bash
curl http://localhost:8000/api/v1/task-status/abc-123
```
Repeat until status is `success` or `failure`

3. **Check unmatched items:**
```bash
curl http://localhost:8000/api/v1/unmatched?limit=10
```

4. **Resolve mappings:**
```bash
curl -X POST \
  -H "Content-Type: application/json" \
  -d '{"item_id":456,"service_id":1,"action":"manual"}' \
  http://localhost:8000/api/v1/match
```

5. **View dashboard:**
```bash
curl http://localhost:8000/api/v1/dashboard/stats
```

---

## 🔐 Security Notes

For production deployment:
- [ ] Enable HTTPS/TLS
- [ ] Add JWT authentication
- [ ] Implement rate limiting
- [ ] Add CORS restrictions
- [ ] Use API keys for service-to-service calls
- [ ] Encrypt sensitive data in database
- [ ] Set secure database passwords
- [ ] Enable audit logging

---

## 📚 Additional Resources

- **Interactive Docs**: http://localhost:8000/docs (Swagger UI)
- **Alternative Docs**: http://localhost:8000/redoc (ReDoc)
- **Celery Monitoring**: http://localhost:5555 (Flower)
- **GitHub**: https://github.com/medpartners/backend
- **Documentation**: See README.md
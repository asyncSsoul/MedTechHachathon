"""
Celery configuration and task definitions.
Handles async file processing, OCR, and background tasks.
"""

import logging
from datetime import timedelta

from celery import Celery, Task
from celery.schedules import crontab

from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


# Initialize Celery
class ContextTask(Task):
    """Celery task with application context."""
    def __call__(self, *args, **kwargs):
        # Can be extended for Flask/FastAPI context if needed
        return self.run(*args, **kwargs)


celery_app = Celery(
    settings.APP_NAME,
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    task_cls=ContextTask,
)

# Celery configuration
celery_app.conf.update(
    # Task settings
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    
    # Time limits
    task_soft_time_limit=settings.CELERY_TASK_SOFT_TIME_LIMIT,
    task_time_limit=settings.CELERY_TASK_TIME_LIMIT,
    
    # Result backend
    result_expires=3600,  # Results expire after 1 hour
    result_backend_transport_options={
        "master_name": "mymaster",
        "retry_on_timeout": True,
    },
    
    # Worker settings
    worker_prefetch_multiplier=4,
    worker_max_tasks_per_child=1000,
    
    # Task routing
    task_routes={
        "tasks.parsing.parse_pdf": {"queue": "parsing"},
        "tasks.parsing.parse_xlsx": {"queue": "parsing"},
        "tasks.parsing.parse_docx": {"queue": "parsing"},
        "tasks.parsing.parse_with_ocr": {"queue": "ocr", "max_retries": 1},
        "tasks.normalization.normalize_prices": {"queue": "normalization"},
    },
    
    # Periodic tasks
    beat_schedule={
        "cleanup-old-documents": {
            "task": "tasks.maintenance.cleanup_old_documents",
            "schedule": crontab(hour=2, minute=0),  # Daily at 2 AM
        },
        "recalculate-search-vectors": {
            "task": "tasks.maintenance.recalculate_search_vectors",
            "schedule": crontab(hour=3, minute=0),  # Daily at 3 AM
        },
    },
)


# Configure task error handling
@celery_app.task(bind=True)
def debug_task(self):
    """Debug task for testing Celery."""
    print(f"Request: {self.request!r}")


# Import task modules to register them
def load_tasks():
    """Load all task modules."""
    from tasks import parsing, normalization, maintenance
    logger.info("Task modules loaded")


if __name__ == "__main__":
    celery_app.start()
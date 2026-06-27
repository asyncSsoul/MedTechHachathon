"""
Celery tasks for maintenance and background operations.
Location: tasks/maintenance.py
"""

import logging
from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config import get_settings
from models import PriceDocument, PriceItem, PriceDocumentStatus
from matching_engine import NormalizationPipeline

logger = logging.getLogger(__name__)
settings = get_settings()

# Database setup
DATABASE_URL = settings.DATABASE_URL
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


from celery import shared_task


@shared_task
def cleanup_old_documents():
    """Delete old failed documents to save storage."""
    db = SessionLocal()
    try:
        # Delete documents older than 90 days that failed
        cutoff_date = datetime.utcnow() - timedelta(days=90)
        
        old_docs = db.query(PriceDocument).filter(
            PriceDocument.status == PriceDocumentStatus.FAILED,
            PriceDocument.created_at < cutoff_date,
        ).all()
        
        for doc in old_docs:
            # Delete associated price items
            db.query(PriceItem).filter(PriceItem.document_id == doc.id).delete()
            db.delete(doc)
        
        db.commit()
        logger.info(f"Cleaned up {len(old_docs)} old documents")
        
        return {"cleaned": len(old_docs)}
    except Exception as e:
        logger.error(f"Error cleaning up documents: {e}")
        return {"error": str(e)}
    finally:
        db.close()


@shared_task
def recalculate_search_vectors():
    """Recalculate search vectors for better full-text search."""
    db = SessionLocal()
    try:
        # Update service search vectors
        from sqlalchemy import text
        
        db.execute(text("""
            UPDATE services 
            SET search_vector = to_tsvector('english', 
                name || ' ' || COALESCE(description, ''))
            WHERE is_active = true
        """))
        
        # Update partner search vectors
        db.execute(text("""
            UPDATE partners 
            SET search_vector = to_tsvector('english', 
                name || ' ' || COALESCE(city, '') || ' ' || COALESCE(address, ''))
            WHERE is_active = true
        """))
        
        db.commit()
        logger.info("Search vectors recalculated")
        return {"status": "success"}
    except Exception as e:
        logger.error(f"Error recalculating search vectors: {e}")
        return {"error": str(e)}
    finally:
        db.close()


@shared_task
def normalize_unmatched_batch():
    """Re-run normalization on unmatched items (useful after new services added)."""
    db = SessionLocal()
    try:
        # Get unmatched items
        unmatched = db.query(PriceItem).filter(
            PriceItem.service_id == None
        ).limit(1000).all()
        
        pipeline = NormalizationPipeline(db)
        results = pipeline.normalize_batch(unmatched)
        
        logger.info(
            f"Normalization batch: {results['matched']} matched, "
            f"{results['unmatched']} still unmatched"
        )
        
        return results
    except Exception as e:
        logger.error(f"Error normalizing batch: {e}")
        return {"error": str(e)}
    finally:
        db.close()


@shared_task
def process_pending_documents():
    """Find and process documents that failed to be queued."""
    db = SessionLocal()
    try:
        # Find documents stuck in PENDING without a task ID
        pending = db.query(PriceDocument).filter(
            PriceDocument.status == PriceDocumentStatus.PENDING,
            PriceDocument.celery_task_id == None,
            PriceDocument.created_at < datetime.utcnow() - timedelta(hours=1),
        ).all()
        
        logger.info(f"Found {len(pending)} stuck documents")
        # TODO: Re-queue these documents
        
        return {"found": len(pending)}
    except Exception as e:
        logger.error(f"Error processing pending documents: {e}")
        return {"error": str(e)}
    finally:
        db.close()


@shared_task
def archive_old_inactive_items():
    """Archive inactive price items older than 1 year."""
    db = SessionLocal()
    try:
        cutoff_date = datetime.utcnow() - timedelta(days=365)
        
        # Mark old inactive items for archival (in production, move to separate table)
        old_items = db.query(PriceItem).filter(
            PriceItem.is_active == False,
            PriceItem.updated_at < cutoff_date,
        ).update({"metadata": {"archived": True}})
        
        db.commit()
        logger.info(f"Archived {old_items} old inactive items")
        
        return {"archived": old_items}
    except Exception as e:
        logger.error(f"Error archiving items: {e}")
        return {"error": str(e)}
    finally:
        db.close()
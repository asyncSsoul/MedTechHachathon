"""
Celery tasks for parsing different file formats.
Handles PDF, XLSX, DOCX, and OCR for scanned documents.
Location: tasks/parsing.py
"""

import io
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import pdfplumber
import pandas as pd
from docx import Document
from PIL import Image

from celery import shared_task
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config import get_settings
from models import PriceDocument, PriceItem, PriceDocumentStatus

logger = logging.getLogger(__name__)
settings = get_settings()


# Database setup for tasks
DATABASE_URL = settings.DATABASE_URL
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class ParsingError(Exception):
    """Base exception for parsing errors."""
    pass


class PDFParser:
    """Parser for PDF documents."""

    @staticmethod
    def extract_tables(pdf_path: str) -> List[Dict]:
        """Extract tables from PDF using pdfplumber."""
        results = []
        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page_num, page in enumerate(pdf.pages):
                    tables = page.extract_tables()
                    if tables:
                        for table_idx, table in enumerate(tables):
                            results.append({
                                "page": page_num + 1,
                                "table_index": table_idx,
                                "data": table,
                                "extracted_at": datetime.utcnow().isoformat(),
                            })
        except Exception as e:
            logger.error(f"Error extracting tables from PDF {pdf_path}: {e}")
            raise ParsingError(f"Failed to extract tables: {str(e)}")
        return results

    @staticmethod
    def extract_text(pdf_path: str) -> str:
        """Extract text from PDF."""
        text_content = ""
        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    text_content += page.extract_text() or ""
                    text_content += "\n---PAGE BREAK---\n"
        except Exception as e:
            logger.error(f"Error extracting text from PDF {pdf_path}: {e}")
            raise ParsingError(f"Failed to extract text: {str(e)}")
        return text_content


class XLSXParser:
    """Parser for Excel spreadsheets."""

    @staticmethod
    def parse_sheets(xlsx_path: str) -> Dict[str, pd.DataFrame]:
        """Parse all sheets from Excel file."""
        sheets = {}
        try:
            xls = pd.ExcelFile(xlsx_path)
            for sheet_name in xls.sheet_names:
                # Use iterator for large files to avoid memory issues
                df = pd.read_excel(xlsx_path, sheet_name=sheet_name)
                sheets[sheet_name] = df.to_dict(orient="records")
        except Exception as e:
            logger.error(f"Error parsing XLSX {xlsx_path}: {e}")
            raise ParsingError(f"Failed to parse XLSX: {str(e)}")
        return sheets

    @staticmethod
    def extract_price_items(sheets: Dict[str, List]) -> List[Dict]:
        """Extract price items from parsed sheets."""
        items = []
        for sheet_name, rows in sheets.items():
            for row_idx, row in enumerate(rows):
                try:
                    item = {
                        "sheet_name": sheet_name,
                        "row_index": row_idx,
                        "service_name_raw": row.get("Услуга") or row.get("Service") or row.get("service_name"),
                        "price_resident": _to_float(row.get("Цена (резидент)") or row.get("Price Resident")),
                        "price_non_resident": _to_float(row.get("Цена (нерезидент)") or row.get("Price Non-Resident")),
                        "currency": row.get("Валюта") or row.get("Currency") or "KZT",
                        "effective_date": row.get("Дата вступления") or row.get("Effective Date") or datetime.utcnow(),
                        "raw_row": row,
                    }
                    if item["service_name_raw"]:  # Only add if service name exists
                        items.append(item)
                except Exception as e:
                    logger.warning(f"Error parsing row {row_idx} in sheet {sheet_name}: {e}")
        return items


class DOCXParser:
    """Parser for Word documents."""

    @staticmethod
    def extract_tables(docx_path: str) -> List[Dict]:
        """Extract tables from DOCX."""
        results = []
        try:
            doc = Document(docx_path)
            for table_idx, table in enumerate(doc.tables):
                rows = []
                for row in table.rows:
                    cells = [cell.text for cell in row.cells]
                    rows.append(cells)
                results.append({
                    "table_index": table_idx,
                    "data": rows,
                })
        except Exception as e:
            logger.error(f"Error extracting tables from DOCX {docx_path}: {e}")
            raise ParsingError(f"Failed to extract tables: {str(e)}")
        return results

    @staticmethod
    def extract_text(docx_path: str) -> str:
        """Extract all text from DOCX."""
        text_content = ""
        try:
            doc = Document(docx_path)
            for para in doc.paragraphs:
                text_content += para.text + "\n"
        except Exception as e:
            logger.error(f"Error extracting text from DOCX {docx_path}: {e}")
            raise ParsingError(f"Failed to extract text: {str(e)}")
        return text_content


class OCRParser:
    """Parser for image-based documents using Tesseract."""

    @staticmethod
    def extract_text_from_image(image_path: str) -> str:
        """Extract text from image using Tesseract OCR."""
        try:
            import pytesseract
            img = Image.open(image_path)
            text = pytesseract.image_to_string(img, lang="rus+eng")
            return text
        except ImportError:
            logger.error("pytesseract not installed. Install with: pip install pytesseract")
            raise ParsingError("OCR not available")
        except Exception as e:
            logger.error(f"OCR Error on {image_path}: {e}")
            raise ParsingError(f"OCR extraction failed: {str(e)}")


# Celery Tasks
@shared_task(bind=True, max_retries=3)
def parse_pdf(self, document_id: int, file_path: str) -> Dict:
    """Parse PDF document and extract price data."""
    db = SessionLocal()
    document = db.query(PriceDocument).filter(PriceDocument.id == document_id).first()
    
    if not document:
        logger.error(f"Document {document_id} not found")
        return {"status": "error", "message": "Document not found"}

    try:
        document.status = PriceDocumentStatus.PROCESSING
        document.celery_task_id = self.request.id
        db.commit()

        # Extract tables and text
        tables = PDFParser.extract_tables(file_path)
        text = PDFParser.extract_text(file_path)

        # Create price items from tables
        items = _create_price_items_from_pdf_tables(tables)

        document.raw_content = {
            "tables_found": len(tables),
            "text_preview": text[:1000],
            "items_extracted": len(items),
        }
        document.items_found = len(items)
        document.status = PriceDocumentStatus.SUCCESS
        document.processed_at = datetime.utcnow()
        db.commit()

        logger.info(f"PDF parsing complete for document {document_id}: {len(items)} items")
        return {"status": "success", "items_count": len(items)}

    except ParsingError as e:
        logger.error(f"Parsing error for document {document_id}: {e}")
        document.status = PriceDocumentStatus.FAILED
        document.error_message = str(e)
        db.commit()
        return {"status": "error", "message": str(e)}

    except Exception as e:
        logger.error(f"Unexpected error parsing document {document_id}: {e}")
        document.error_message = str(e)
        db.commit()
        # Retry with exponential backoff
        raise self.retry(exc=e, countdown=2 ** self.request.retries)

    finally:
        db.close()


@shared_task(bind=True, max_retries=3)
def parse_xlsx(self, document_id: int, file_path: str) -> Dict:
    """Parse Excel spreadsheet and extract price data."""
    db = SessionLocal()
    document = db.query(PriceDocument).filter(PriceDocument.id == document_id).first()
    
    if not document:
        logger.error(f"Document {document_id} not found")
        return {"status": "error", "message": "Document not found"}

    try:
        document.status = PriceDocumentStatus.PROCESSING
        document.celery_task_id = self.request.id
        db.commit()

        # Parse all sheets
        sheets = XLSXParser.parse_sheets(file_path)
        items = XLSXParser.extract_price_items(sheets)

        document.raw_content = {
            "sheets_found": len(sheets),
            "sheet_names": list(sheets.keys()),
            "items_extracted": len(items),
        }
        document.items_found = len(items)
        document.status = PriceDocumentStatus.SUCCESS
        document.processed_at = datetime.utcnow()
        db.commit()

        logger.info(f"XLSX parsing complete for document {document_id}: {len(items)} items")
        return {"status": "success", "items_count": len(items)}

    except ParsingError as e:
        logger.error(f"Parsing error for document {document_id}: {e}")
        document.status = PriceDocumentStatus.FAILED
        document.error_message = str(e)
        db.commit()
        return {"status": "error", "message": str(e)}

    except Exception as e:
        logger.error(f"Unexpected error parsing document {document_id}: {e}")
        document.error_message = str(e)
        db.commit()
        raise self.retry(exc=e, countdown=2 ** self.request.retries)

    finally:
        db.close()


@shared_task(bind=True, max_retries=3)
def parse_docx(self, document_id: int, file_path: str) -> Dict:
    """Parse Word document and extract price data."""
    db = SessionLocal()
    document = db.query(PriceDocument).filter(PriceDocument.id == document_id).first()
    
    if not document:
        logger.error(f"Document {document_id} not found")
        return {"status": "error", "message": "Document not found"}

    try:
        document.status = PriceDocumentStatus.PROCESSING
        document.celery_task_id = self.request.id
        db.commit()

        # Extract tables and text
        tables = DOCXParser.extract_tables(file_path)
        text = DOCXParser.extract_text(file_path)

        # Create price items from tables
        items = _create_price_items_from_docx_tables(tables)

        document.raw_content = {
            "tables_found": len(tables),
            "text_preview": text[:1000],
            "items_extracted": len(items),
        }
        document.items_found = len(items)
        document.status = PriceDocumentStatus.SUCCESS
        document.processed_at = datetime.utcnow()
        db.commit()

        logger.info(f"DOCX parsing complete for document {document_id}: {len(items)} items")
        return {"status": "success", "items_count": len(items)}

    except ParsingError as e:
        logger.error(f"Parsing error for document {document_id}: {e}")
        document.status = PriceDocumentStatus.FAILED
        document.error_message = str(e)
        db.commit()
        return {"status": "error", "message": str(e)}

    except Exception as e:
        logger.error(f"Unexpected error parsing document {document_id}: {e}")
        document.error_message = str(e)
        db.commit()
        raise self.retry(exc=e, countdown=2 ** self.request.retries)

    finally:
        db.close()


@shared_task(bind=True, max_retries=1)
def parse_with_ocr(self, document_id: int, file_path: str) -> Dict:
    """Parse image-based document using OCR."""
    db = SessionLocal()
    document = db.query(PriceDocument).filter(PriceDocument.id == document_id).first()
    
    if not document:
        logger.error(f"Document {document_id} not found")
        return {"status": "error", "message": "Document not found"}

    try:
        document.status = PriceDocumentStatus.PROCESSING
        document.celery_task_id = self.request.id
        db.commit()

        text = OCRParser.extract_text_from_image(file_path)

        document.raw_content = {
            "text": text,
            "method": "ocr",
        }
        document.status = PriceDocumentStatus.SUCCESS
        document.processed_at = datetime.utcnow()
        db.commit()

        logger.info(f"OCR parsing complete for document {document_id}")
        return {"status": "success", "text_extracted": len(text) > 0}

    except ParsingError as e:
        logger.error(f"OCR error for document {document_id}: {e}")
        document.status = PriceDocumentStatus.FAILED
        document.error_message = str(e)
        db.commit()
        return {"status": "error", "message": str(e)}

    except Exception as e:
        logger.error(f"Unexpected error in OCR for document {document_id}: {e}")
        document.error_message = str(e)
        db.commit()
        raise self.retry(exc=e, countdown=60)

    finally:
        db.close()


# Helper functions
def _to_float(value) -> Optional[float]:
    """Safely convert value to float."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def _create_price_items_from_pdf_tables(tables: List[Dict]) -> List[Dict]:
    """Convert PDF tables to price items."""
    items = []
    for table_data in tables:
        # Assume first row is headers
        if table_data["data"] and len(table_data["data"]) > 1:
            headers = [str(h).lower() for h in table_data["data"][0]]
            for row in table_data["data"][1:]:
                item = _parse_price_row(headers, row)
                if item:
                    items.append(item)
    return items


def _create_price_items_from_docx_tables(tables: List[Dict]) -> List[Dict]:
    """Convert DOCX tables to price items."""
    items = []
    for table_data in tables:
        if table_data["data"] and len(table_data["data"]) > 1:
            headers = [str(h).lower() for h in table_data["data"][0]]
            for row in table_data["data"][1:]:
                item = _parse_price_row(headers, row)
                if item:
                    items.append(item)
    return items


def _parse_price_row(headers: List[str], row: List) -> Optional[Dict]:
    """Parse a single row into a price item."""
    try:
        data = {}
        for i, header in enumerate(headers):
            if i < len(row):
                data[header] = row[i]
        
        service_name = next(
            (data.get(h) for h in ["услуга", "service", "service_name", "name"]
             if h in data), None
        )
        
        if not service_name:
            return None
        
        return {
            "service_name_raw": str(service_name),
            "price_resident": _to_float(data.get("цена (резидент)") or data.get("price_resident")),
            "price_non_resident": _to_float(data.get("цена (нерезидент)") or data.get("price_non_resident")),
            "currency": data.get("валюта") or data.get("currency") or "KZT",
            "effective_date": datetime.utcnow(),
        }
    except Exception as e:
        logger.warning(f"Error parsing row: {e}")
        return None
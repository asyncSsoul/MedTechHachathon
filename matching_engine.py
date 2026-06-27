"""
Service normalization and matching engine using RapidFuzz and embeddings.
Matches raw service names to standardized services.
"""

import logging
from typing import List, Tuple, Optional, Dict

import numpy as np
from rapidfuzz import fuzz, process
from sentence_transformers import SentenceTransformer
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from config import get_settings
from models import Service, ServiceMapping, PriceItem

logger = logging.getLogger(__name__)
settings = get_settings()

# Initialize database
engine = create_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Initialize embedding model (lazy load)
_embedding_model = None


def get_embedding_model():
    """Lazy load the embedding model."""
    global _embedding_model
    if _embedding_model is None:
        logger.info(f"Loading embedding model: {settings.EMBEDDING_MODEL}")
        _embedding_model = SentenceTransformer(settings.EMBEDDING_MODEL)
    return _embedding_model


class ServiceMatcher:
    """Matches raw service names to standardized services."""

    def __init__(self, session: Session):
        self.session = session
        self.services = self._load_services()
        self.embedding_model = get_embedding_model()
        self._embeddings_cache = {}

    def _load_services(self) -> List[Dict]:
        """Load all active services from database."""
        services = self.session.query(Service).filter(Service.is_active).all()
        return [
            {
                "id": s.id,
                "name": s.name,
                "code": s.code,
                "synonyms": s.synonyms.get("aliases", []) if s.synonyms else [],
            }
            for s in services
        ]

    def _get_service_names(self) -> List[str]:
        """Get all service names and aliases for fuzzy matching."""
        names = []
        for service in self.services:
            names.append(service["name"])
            names.extend(service["synonyms"])
        return names

    def _compute_fuzzy_score(
        self, raw_name: str, service_name: str, scorer=fuzz.token_set_ratio
    ) -> float:
        """Compute fuzzy matching score using RapidFuzz."""
        return scorer(raw_name.lower(), service_name.lower()) / 100.0

    def _compute_semantic_score(self, raw_name: str, service_name: str) -> float:
        """Compute semantic similarity using embeddings."""
        try:
            # Get embeddings (with caching)
            if raw_name not in self._embeddings_cache:
                self._embeddings_cache[raw_name] = self.embedding_model.encode(raw_name)
            
            if service_name not in self._embeddings_cache:
                self._embeddings_cache[service_name] = self.embedding_model.encode(service_name)
            
            emb1 = self._embeddings_cache[raw_name]
            emb2 = self._embeddings_cache[service_name]
            
            # Cosine similarity
            similarity = np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2))
            return float(np.clip(similarity, 0, 1))
        except Exception as e:
            logger.warning(f"Error computing semantic score: {e}")
            return 0.0

    def match_service(self, raw_name: str) -> Tuple[Optional[int], float, Dict]:
        """
        Match a raw service name to a standardized service.
        
        Returns:
            (service_id, confidence_score, match_info)
        """
        # Check if already mapped
        existing_mapping = self.session.query(ServiceMapping).filter(
            ServiceMapping.service_name_raw == raw_name
        ).first()
        
        if existing_mapping:
            return (
                existing_mapping.service_id,
                existing_mapping.confidence_score,
                {"type": "cached", "matched_service": existing_mapping.service.name}
            )

        best_match = None
        best_score = 0.0
        match_info = {"type": "none"}

        # Fuzzy matching pass
        fuzzy_matches = process.extract(
            raw_name,
            self._get_service_names(),
            scorer=fuzz.token_set_ratio,
            limit=5,
            score_cutoff=70,  # Minimum 70% similarity
        )

        if fuzzy_matches:
            # Get the best fuzzy match
            best_fuzzy_name, fuzzy_score = fuzzy_matches[0][0], fuzzy_matches[0][1] / 100.0
            
            # Find corresponding service
            for service in self.services:
                if service["name"] == best_fuzzy_name or best_fuzzy_name in service["synonyms"]:
                    # Refine with semantic matching
                    semantic_score = self._compute_semantic_score(raw_name, service["name"])
                    
                    # Weighted combination of scores
                    combined_score = (0.6 * fuzzy_score) + (0.4 * semantic_score)
                    
                    if combined_score > best_score:
                        best_score = combined_score
                        best_match = service
                        match_info = {
                            "type": "fuzzy_semantic",
                            "fuzzy_score": fuzzy_score,
                            "semantic_score": semantic_score,
                            "combined_score": combined_score,
                        }
                    break

        # Auto-mapping if confidence is high
        if best_match and best_score >= settings.FUZZY_MATCH_THRESHOLD:
            # Save the mapping
            mapping = ServiceMapping(
                service_name_raw=raw_name,
                service_id=best_match["id"],
                confidence_score=best_score,
                action="auto",
            )
            self.session.add(mapping)
            self.session.commit()
            
            match_info["auto_mapped"] = True
            logger.info(
                f"Auto-mapped '{raw_name}' -> '{best_match['name']}' "
                f"(score: {best_score:.2f})"
            )
            return best_match["id"], best_score, match_info

        # If no confident match, flag for manual review
        if best_match and best_score >= settings.FUZZY_MATCH_THRESHOLD * 0.9:
            # Save as tentative mapping
            existing = self.session.query(ServiceMapping).filter(
                ServiceMapping.service_name_raw == raw_name
            ).first()
            
            if not existing:
                mapping = ServiceMapping(
                    service_name_raw=raw_name,
                    service_id=best_match["id"],
                    confidence_score=best_score,
                    action="manual",  # Requires review
                )
                self.session.add(mapping)
                self.session.commit()
            
            match_info["needs_review"] = True
            logger.warning(
                f"Tentative match for '{raw_name}' -> '{best_match['name']}' "
                f"(score: {best_score:.2f}) - Needs review"
            )
            return best_match["id"], best_score, match_info

        # No match found
        logger.warning(f"No suitable match found for service: '{raw_name}'")
        return None, 0.0, match_info


class NormalizationPipeline:
    """Pipeline for processing and normalizing price items."""

    def __init__(self, session: Session):
        self.session = session
        self.matcher = ServiceMatcher(session)

    def normalize_price_item(self, price_item: PriceItem) -> Dict:
        """
        Normalize a single price item.
        
        Updates:
            - service_id (via matching)
            - needs_review flag
            - matching_confidence
            - validation_errors
        """
        result = {
            "item_id": price_item.id,
            "original_name": price_item.service_name_raw,
            "errors": [],
        }

        # 1. Match service name
        service_id, confidence, match_info = self.matcher.match_service(price_item.service_name_raw)
        price_item.service_id = service_id
        price_item.matching_confidence = confidence
        price_item.needs_review = match_info.get("needs_review", False)

        if service_id:
            result["matched_service_id"] = service_id
            result["confidence"] = confidence
        else:
            result["matched_service_id"] = None
            price_item.needs_review = True

        # 2. Validate prices
        validation_errors = self._validate_prices(price_item)
        if validation_errors:
            price_item.validation_errors = validation_errors
            result["errors"].extend(list(validation_errors.keys()))

        # 3. Validate dates
        if not self._validate_dates(price_item):
            price_item.needs_review = True
            result["errors"].append("date_invalid")

        self.session.add(price_item)
        return result

    def normalize_batch(self, price_items: List[PriceItem]) -> Dict:
        """Normalize a batch of price items."""
        results = {
            "total": len(price_items),
            "matched": 0,
            "unmatched": 0,
            "needs_review": 0,
            "items": [],
            "errors": [],
        }

        for item in price_items:
            try:
                result = self.normalize_price_item(item)
                results["items"].append(result)
                
                if result.get("matched_service_id"):
                    results["matched"] += 1
                else:
                    results["unmatched"] += 1
                
                if item.needs_review:
                    results["needs_review"] += 1
            except Exception as e:
                logger.error(f"Error normalizing price item {item.id}: {e}")
                results["errors"].append(f"Item {item.id}: {str(e)}")

        self.session.commit()
        return results

    @staticmethod
    def _validate_prices(price_item: PriceItem) -> Dict:
        """Validate price data and return errors."""
        errors = {}

        # Check for price anomalies (50% delta)
        if price_item.price_resident and price_item.price_non_resident:
            delta = abs(price_item.price_resident - price_item.price_non_resident)
            max_price = max(price_item.price_resident, price_item.price_non_resident)
            
            if delta / max_price > 0.5:  # 50% difference
                errors["price_delta"] = {
                    "resident": price_item.price_resident,
                    "non_resident": price_item.price_non_resident,
                    "delta_percent": (delta / max_price) * 100,
                }

        # Check for negative prices
        if price_item.price_resident is not None and price_item.price_resident < 0:
            errors["negative_resident_price"] = price_item.price_resident
        
        if price_item.price_non_resident is not None and price_item.price_non_resident < 0:
            errors["negative_non_resident_price"] = price_item.price_non_resident

        # Check for missing prices
        if not price_item.price_resident and not price_item.price_non_resident:
            errors["no_price"] = True

        return errors

    @staticmethod
    def _validate_dates(price_item: PriceItem) -> bool:
        """Validate date logic. Returns True if valid."""
        from datetime import datetime
        
        # Check effective date is not in future
        if price_item.effective_date > datetime.utcnow():
            return False
        
        # Check expiry date is after effective date if present
        if price_item.expiry_date and price_item.expiry_date < price_item.effective_date:
            return False
        
        return True


def sync_service_cache():
    """Refresh service cache (run periodically or on service updates)."""
    logger.info("Syncing service cache...")
    # This would clear the cached services in the matcher
    # Useful when new services are added to the database


def resolve_unmatched_items(session: Session):
    """Get all unmatched items that need manual review."""
    unmatched = session.query(PriceItem).filter(
        (PriceItem.service_id == None) | (PriceItem.needs_review == True)
    ).all()
    return unmatched
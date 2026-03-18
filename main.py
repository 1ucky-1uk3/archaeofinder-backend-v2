"""
ArchaeoFinder Backend v2.0
Google Cloud Vision API + Domain-Whitelist
"""

import os
from typing import List, Optional
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from google.cloud import vision
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(
    title="ArchaeoFinder API",
    version="2.0.0",
    description="Google Lens für Archäologie - Visual Search für Museumsartefakte"
)

# CORS
allowed_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Google Vision Client
vision_client = vision.ImageAnnotatorClient()

# Domain-Whitelist (25+ kuratierte Museen)
DOMAIN_WHITELIST = {
    # Tier 1 - Große Museen
    "metmuseum.org",
    "collections.vam.ac.uk",
    "artic.edu",
    "britishmuseum.org",
    "clevelandart.org",
    "rijksmuseum.nl",
    
    # Tier 2 - Archäologie-Spezialisten
    "finds.org.uk",
    "arachne.dainst.org",
    "europeana.eu",
    
    # Tier 3 - Regionale/Spezialisierte
    "museum-digital.de",
    "pop.culture.gouv.fr",
    "wikimedia.org",
    "balat.kikirpa.be",
    "harvardartmuseums.org",
    "smithsonian.org",
    
    # Tier 4 - Akademisch
    "jstor.org",
    "archive.org",
    "academia.edu",
    
    # Zusätzliche wichtige Quellen
    "uni-heidelberg.de",
    "dainst.org",
    "rgzm.de",
    "blfi.de",
    "rgzm.de",
    "kulturarv.dk",
    "shm.fi",
    "khm.at",
}


def matches_whitelist(url: str) -> bool:
    """Prüft ob URL in Domain-Whitelist ist."""
    url_lower = url.lower()
    for domain in DOMAIN_WHITELIST:
        if domain in url_lower:
            return True
    return False


class SearchResult(BaseModel):
    url: str
    title: str
    type: str  # visually_similar, page_match, partial_match
    score: float
    domain: str
    context: Optional[str] = None


class VisualSearchResponse(BaseModel):
    query_image: str
    results: List[SearchResult]
    detected_entities: List[dict]
    best_guess: List[str]
    total_google_results: int
    filtered_results: int
    filter_rate: str


@app.get("/")
async def root():
    return {
        "name": "ArchaeoFinder API",
        "version": "2.0.0",
        "status": "online",
        "mode": "google_cloud_vision",
        "whitelist_domains": len(DOMAIN_WHITELIST)
    }


@app.get("/health")
async def health():
    return {"status": "healthy", "vision_api": "connected"}


@app.post("/api/visual-search", response_model=VisualSearchResponse)
async def visual_search(file: UploadFile = File(...)):
    """
    Lädt ein Bild hoch und findet visuell ähnliche Artefakte
    aus der Domain-Whitelist.
    """
    try:
        # Bild lesen
        image_content = await file.read()
        image = vision.Image(content=image_content)
        
        # Google Cloud Vision Web Detection
        response = vision_client.web_detection(image=image)
        web_detection = response.web_detection
        
        if not web_detection:
            raise HTTPException(
                status_code=404,
                detail="Keine visuellen Ähnlichkeiten gefunden"
            )
        
        # Alle Ergebnisse sammeln
        all_results = []
        
        # 1. Visuell ähnliche Bilder (beste Treffer)
        if web_detection.visually_similar_images:
            for img in web_detection.visually_similar_images:
                all_results.append({
                    "url": img.url,
                    "type": "visually_similar",
                    "score": getattr(img, 'score', 0.8),
                    "context": None
                })
        
        # 2. Seiten mit passenden Bildern
        if web_detection.pages_with_matching_images:
            for page in web_detection.pages_with_matching_images:
                # Versuche Bild von der Seite zu extrahieren
                if hasattr(page, 'full_matching_images') and page.full_matching_images:
                    for img in page.full_matching_images:
                        all_results.append({
                            "url": img.url,
                            "type": "page_match",
                            "score": getattr(page, 'score', 0.6),
                            "context": getattr(page, 'page_title', None)
                        })
        
        # 3. Teilweise passende Bilder
        if web_detection.partial_matching_images:
            for img in web_detection.partial_matching_images:
                all_results.append({
                    "url": img.url,
                    "type": "partial_match",
                    "score": getattr(img, 'score', 0.4),
                    "context": None
                })
        
        total_google_results = len(all_results)
        
        # 4. DOMAIN-FILTER (Herzstück)
        filtered_results = []
        for result in all_results:
            if matches_whitelist(result["url"]):
                # Domain extrahieren für Anzeige
                url = result["url"]
                domain = next(
                    (d for d in DOMAIN_WHITELIST if d in url.lower()),
                    "unknown"
                )
                
                # Titel aus URL oder Context generieren
                title = result.get("context") or f"Artefakt von {domain}"
                
                filtered_results.append(SearchResult(
                    url=result["url"],
                    title=title,
                    type=result["type"],
                    score=result["score"],
                    domain=domain
                ))
        
        # Nach Score sortieren (höchste zuerst)
        filtered_results.sort(key=lambda x: x.score, reverse=True)
        
        # Max 20 Ergebnisse
        filtered_results = filtered_results[:20]
        
        # Web Entities als Kontext extrahieren
        detected_entities = []
        if web_detection.web_entities:
            for entity in web_detection.web_entities:
                if entity.score > 0.3:  # Nur relevante Entities
                    detected_entities.append({
                        "name": entity.description,
                        "score": float(entity.score)
                    })
        
        # Best Guess Labels
        best_guess = []
        if web_detection.best_guess_labels:
            best_guess = [label.label for label in web_detection.best_guess_labels]
        
        return VisualSearchResponse(
            query_image=file.filename,
            results=filtered_results,
            detected_entities=detected_entities,
            best_guess=best_guess,
            total_google_results=total_google_results,
            filtered_results=len(filtered_results),
            filter_rate=f"{len(filtered_results)}/{total_google_results}"
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Fehler bei der Bildanalyse: {str(e)}"
        )


@app.get("/api/domains")
async def list_domains():
    """Listet alle Domains in der Whitelist."""
    return {
        "total": len(DOMAIN_WHITELIST),
        "domains": sorted(list(DOMAIN_WHITELIST))
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

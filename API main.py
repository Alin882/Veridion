from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from api.models import CompanyMatchRequest, MatchResponse
from api.matching.matcher import CompanyMatcher
from indexer.elasticsearch_client import ElasticsearchManager
import logging
from datetime import datetime

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Company Data API",
    version="1.0.0",
    description="Intelligent company profile matching API",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Elasticsearch and matcher
try:
    es_manager = ElasticsearchManager()
    matcher = CompanyMatcher(es_manager.client)
    logger.info("Successfully initialized Elasticsearch and matcher")
except Exception as e:
    logger.error(f"Failed to initialize: {e}")
    es_manager = None
    matcher = None

@app.on_event("startup")
async def startup_event():
    """Run on application startup"""
    logger.info("Starting Company Data API")
    if es_manager:
        doc_count = es_manager.get_document_count()
        logger.info(f"Elasticsearch index contains {doc_count} documents")

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "Company Data API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        if es_manager and es_manager.client.ping():
            doc_count = es_manager.get_document_count()
            return {
                "status": "healthy",
                "elasticsearch": "connected",
                "documents": doc_count,
                "timestamp": datetime.utcnow().isoformat()
            }
        else:
            return {
                "status": "unhealthy",
                "elasticsearch": "disconnected",
                "timestamp": datetime.utcnow().isoformat()
            }
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }

@app.post("/api/v1/companies/match", response_model=MatchResponse)
async def match_company(request: CompanyMatchRequest):
    """
    Match a company based on provided fields.
    
    Provide at least one of: name, website, phone, facebook, linkedin, twitter
    
    Returns the best matching company profile with confidence score.
    """
    if not matcher:
        raise HTTPException(
            status_code=503,
            detail="Service unavailable: Elasticsearch not connected"
        )
    
    # Convert request to dict and remove None values
    input_data = request.dict(exclude_none=True)
    
    if not input_data:
        raise HTTPException(
            status_code=400,
            detail="At least one field required (name, website, phone, or social media)"
        )
    
    logger.info(f"Matching request: {input_data}")
    
    try:
        result = matcher.match(input_data)
        
        if not result:
            raise HTTPException(
                status_code=404,
                detail="No matching company found"
            )
        
        logger.info(f"Match found with confidence: {result['confidence_score']}")
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during matching: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
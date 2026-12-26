from fastapi import FastAPI
from app.api.routers.embeddings import router as embeddings_router
from app.api.routers.retrieval import router as retrieval_router
from app.api.routers.ingestion import router as ingestion_router
from app.api.routers.rag import router as rag_router
from app.api.routers import auth
from app.api.routers.documents import router as documents_router
from app.api.routers.conversations import router as conversations_router


from contextlib import asynccontextmanager

from app.db.database import Base, engine
from app.db import models  # Important: registers User model

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create authentication tables if they don't exist.
    Base.metadata.create_all(bind=engine)

    yield

app = FastAPI(title="VaultRAG",lifespan=lifespan)
app.include_router(embeddings_router)#//
app.include_router(retrieval_router)
app.include_router(ingestion_router)
app.include_router(rag_router)
app.include_router(auth.router)
app.include_router(documents_router)
app.include_router(conversations_router)

@app.get("/health")
def health_check():
    return {"status": "ok"}
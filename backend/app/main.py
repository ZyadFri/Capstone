import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes import auth, marketplace
from app.db.database import Base, apply_column_migrations, engine

Base.metadata.create_all(bind=engine)
apply_column_migrations()

app = FastAPI(
    title="PROMPTLY API",
    description="Capability-based planning and execution for specialized AI agents.",
    version="1.0.0",
)

origins = os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
wildcard = "*" in origins
app.add_middleware(CORSMiddleware, allow_origins=["*"] if wildcard else origins, allow_credentials=not wildcard, allow_methods=["*"], allow_headers=["*"])

app.include_router(auth.router, prefix="/api")
app.include_router(marketplace.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "PROMPTLY", "version": "1.0.0"}

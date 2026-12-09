import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .database import Base, engine
from . import models  # noqa: F401  (registers tables)
from .routes import router
from .routes_extra import router as extra

Base.metadata.create_all(bind=engine)

app = FastAPI(title="VIZHIRA API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:8000").split(","),
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
app.include_router(extra)

FRONT = os.path.join(os.path.dirname(__file__), "..", "..", "frontend")
if os.path.isdir(FRONT):                       # serve the web app from the same server
    app.mount("/", StaticFiles(directory=FRONT, html=True), name="web")

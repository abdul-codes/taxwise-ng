from fastapi import FastAPI

from api._routes import ask, calculate, health, sources

app = FastAPI(title="TaxWise NG", docs_url=None, redoc_url=None)
app.include_router(health.router, prefix="/api")
app.include_router(calculate.router, prefix="/api")
app.include_router(ask.router, prefix="/api")
app.include_router(sources.router, prefix="/api")

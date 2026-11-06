"""Vercel entrypoint. The only .py file directly in api/; routers live in api/_routes/."""

from fastapi import FastAPI

from api._routes import health, spike

app = FastAPI(title="TaxWise NG", docs_url=None, redoc_url=None)
app.include_router(health.router, prefix="/api")
# TEMPORARY (Phase 0 deployment spike): remove before the end of Phase 1.
app.include_router(spike.router, prefix="/api/spike")

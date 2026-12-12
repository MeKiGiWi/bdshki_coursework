from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, catalog, rentals, reports, admin, admin_users
from app.core.errors import install_error_handlers

app = FastAPI(title="Прокат спортивного инвентаря", version="1.0.0", description="API учебной системы проката: каталог, аренда, обслуживание и отчёты.", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://localhost:3000"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
install_error_handlers(app)
app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(rentals.router)
app.include_router(reports.router)
app.include_router(admin.router)
app.include_router(admin_users.router)


@app.get("/api/health", tags=["System"])
def health():
    return {"status": "ok"}

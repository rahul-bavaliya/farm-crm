from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

import db
from auth import same_origin
from routes import accounts, business, crm, farms


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    db.close()


app = FastAPI(title="Farm CRM", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
              dependencies=[Depends(same_origin)])
app.include_router(accounts.router)
app.include_router(business.router)  # before the routes that match any table name
app.include_router(farms.router)
app.include_router(crm.router)


@app.exception_handler(db.NotConfigured)
def not_configured(_: Request, __: db.NotConfigured):
    return JSONResponse({"detail": "The database is not connected yet. Set DATABASE_URL."}, status_code=503)

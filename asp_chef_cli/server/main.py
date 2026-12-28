from fastapi import Depends
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .origins import RefuseOtherOrigins, allowed_origins
from .routers import clingo, dumbo, opa

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_credentials=False,
    allow_methods=["POST"],
    allow_headers=["*"],
)
app.add_middleware(RefuseOtherOrigins, origins=allowed_origins())     # the last one added is the first one to run
app.include_router(dumbo.router, prefix="/dumbo", tags=["dumbo"])
app.include_router(clingo.router, prefix="/clingo", tags=["clingo"])
app.include_router(opa.router, prefix="/opa", tags=["opa"])

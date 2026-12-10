from fastapi import FastAPI

from app.api.routes import router
from app.services.session import SessionStore
from app.storage.memory import MemoryStore


app = FastAPI()
app.state.store = SessionStore(MemoryStore())
app.include_router(router)

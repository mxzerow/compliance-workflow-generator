from fastapi import FastAPI
from agents.api.routes import router

app = FastAPI(title="Compliance Workflow Agents", version="0.1.0")
app.include_router(router)

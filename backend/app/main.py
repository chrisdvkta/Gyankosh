from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import auth, chat, health, papers, qa, search, topics, user

app = FastAPI(
    title="AI CS Research Platform API",
    description="Backend API for AI-driven Computer Science research platform",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(health.router)
app.include_router(papers.router, tags=["papers"])
app.include_router(qa.router)
app.include_router(search.router, tags=["search"])
app.include_router(user.router)
app.include_router(chat.router)
app.include_router(topics.router)


@app.get("/")
async def root():
    return {"message": "AI CS Research Platform API is running"}

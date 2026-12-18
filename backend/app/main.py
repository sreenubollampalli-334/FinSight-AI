from fastapi import FastAPI

app = FastAPI(
    title="FinSight AI",
    description="Multi-Agent Financial Research Assistant",
    version="0.1.0"
)

@app.get("/")
def root():
    return {
        "application": "FinSight AI",
        "message": "Backend running successfully"
    }

@app.get("/health")
def health():
    return {"status": "healthy"}
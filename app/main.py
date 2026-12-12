from fastapi import FastAPI

from app.fees.routes import router as fees_router

app = FastAPI()

app.include_router(fees_router, prefix="/fees")

@app.get("/")
def home():
    return {"message": "Welcome to PayLink!"}

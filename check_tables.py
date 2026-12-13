from app import models  # noqa: F401 - registers all model tables
from app.database import Base, engine

Base.metadata.create_all(bind=engine)
print("Tables created successfully!")

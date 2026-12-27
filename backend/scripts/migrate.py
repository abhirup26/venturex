"""Create or update the VentureX database schema."""

from app.core.config import settings
from app.database.session import engine
from app.database.sa_models import Base

Base.metadata.create_all(bind=engine)
print("Migration complete:", settings.database_url)

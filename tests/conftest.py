import os

# Settings are validated when first used; give the unit tests a harmless placeholder.
os.environ.setdefault("DATABASE_URL", "postgresql://user:pw@localhost:5432/placeholder")

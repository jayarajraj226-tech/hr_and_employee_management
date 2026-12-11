
import os

# Project configuration
APP_NAME = "WorkForce Pro"
APP_VERSION = "1.0.0"

# Base directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Database configuration
DATABASE_DIR = os.path.join(BASE_DIR, "database")
DATABASE_PATH = os.path.join(DATABASE_DIR, "workforce.db")

# Create database directory if it doesn't exist
os.makedirs(DATABASE_DIR, exist_ok=True)

print("DATABASE PATH:", DATABASE_PATH)
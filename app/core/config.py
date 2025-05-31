import os

import dotenv

dotenv.load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

S3_ENDPOINT = os.getenv("S3_ENDPOINT")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY")
S3_BUCKET = os.getenv("S3_BUCKET")
LOCAL_STORAGE_DIR = os.getenv("LOCAL_DESTINATION_DIR")
os.makedirs(LOCAL_STORAGE_DIR, exist_ok=True)
FILE_CHUNK_SIZE = 1024 * 1024  # 1MB
LOGGING_DIR = os.getenv("LOG_DIR")
ENVIRONMENT = os.getenv("ENVIRONMENT")

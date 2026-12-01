import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

API_KEY = os.getenv("API_KEY")
MODEL = os.getenv("MODEL")
BASE_URL = os.getenv("BASE_URL")
TEST_DIR = Path(os.getenv("TEST_DIR")).resolve()

client = OpenAI(
    base_url=BASE_URL,
    api_key=API_KEY,
    max_retries=5,
    timeout=120,
)

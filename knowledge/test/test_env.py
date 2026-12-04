import os

from dotenv import load_dotenv

load_dotenv()  # Load environment variables from .env file

if __name__ == "__main__":
    print(os.getenv("OPENAI_API_KEY"))
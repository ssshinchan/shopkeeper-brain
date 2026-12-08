import os

from dotenv import load_dotenv

load_dotenv()  # .env ファイルから環境変数を読み込む

if __name__ == "__main__":
    print(os.getenv("OPENAI_API_KEY"))
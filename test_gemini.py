import os
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

api_key = os.getenv("GOOGLE_API_KEY")
model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if not api_key:
    raise ValueError("GOOGLE_API_KEY is missing in .env file")

llm = ChatGoogleGenerativeAI(model=model_name, google_api_key=api_key,temperature=0)

response = llm.invoke("Explain MCP in banking applications in two simple sentences.")

print("\nGemini Response: ")
print(response.content)
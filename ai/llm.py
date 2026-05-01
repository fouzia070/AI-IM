from langchain_groq import ChatGroq
from config import GROQ_API_KEY, MODEL_NAME

def get_llm():
    llm = ChatGroq(
        model=MODEL_NAME,
        groq_api_key=GROQ_API_KEY,
        temperature=0.7,
    )
    return llm
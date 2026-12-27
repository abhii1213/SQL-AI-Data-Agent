from langchain_groq import ChatGroq
from utils.config import settings
from langchain_ollama import ChatOllama


# def pick_llm(level: str = "medium") -> ChatGroq:
#     """Return a configured Groq ChatModel based on task complexity."""
#     level = level.lower()

#     tier_config = {
#         "low": {"model": "openai/gpt-oss-20b", "max_tokens": 512},
#         "medium": {"model": "openai/gpt-oss-20b", "max_tokens": 1024},
#         "high": {"model": "openai/gpt-oss-20b", "max_tokens": 2048},
#     }

    

#     if level not in tier_config:
#         raise ValueError(f"Unsupported LLM level '{level}'. Use: low, medium, or high.")

#     cfg = tier_config[level]
#     return ChatGroq(
#         model=cfg["model"],
#         temperature=0,
#         max_tokens=cfg["max_tokens"],
#         api_key=settings.groq_api_key,
#     )


# Ollama -qwen2.5-coder:1.5b model
def pick_llm(level: str = "medium") -> ChatOllama:
    """Return a configured Ollama ChatModel based on task complexity."""
    level = level.lower()

    tier_config = {
        "low": {"model": "qwen3:4b", "num_predict": 512},
        "medium": {"model": "qwen3:4b", "num_predict": 1024},
        "high": {"model": "qwen3:4b", "num_predict": 2048},
    }

    if level not in tier_config:
        raise ValueError(f"Unsupported LLM level '{level}'. Use: low, medium, or high.")

    cfg = tier_config[level]
    return ChatOllama(
        model=cfg["model"],
        temperature=0,
        num_predict=cfg["num_predict"],
    )



# if __name__ == "__main__":
#     llm = pick_llm("low")
#     print("LLM test:", llm.invoke("Reply with 'Groq connected!' only.").content)

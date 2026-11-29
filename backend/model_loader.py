from functools import lru_cache
from config.settings import get_settings
from langchain_google_genai import ChatGoogleGenerativeAI
# from langchain_openai import ChatOpenAI
from sentence_transformers import SentenceTransformer
import joblib


@lru_cache(maxsize=1)
def get_llm_model() -> ChatGoogleGenerativeAI:
    """Zwraca instancję modelu LLM Google GenAI"""
    settings = get_settings()

    return ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", api_key=settings.GEMINI_API)

# @lru_cache(maxsize=1)
# def get_llm_model() -> ChatOpenAI:
#     """Zwraca instancję modelu LLM OpenAI"""
#     settings = get_settings()

#     return ChatOpenAI(model="gpt-4o-mini", openai_api_key=settings.OPENAI_API)

@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    """Zwraca instancję modelu embeddingów"""
    settings = get_settings()

    print("Ładowanie modelu " + settings.MODEL_NAME + " do pamięci...")
    model = SentenceTransformer(settings.MODEL_NAME, token=settings.HF_TOKEN, trust_remote_code=True)
    print("Model załadowany pomyślnie.")

    return model


def get_embedding(text: str) -> list[float]:
    """Generuje wektor embeddingów z podanego tekstu."""
    clean_text = (text or "").strip()
    if not clean_text:
        return []

    model = get_embedding_model()
    embedding = model.encode(clean_text, normalize_embeddings=True)

    return embedding.tolist()


@lru_cache(maxsize=1)
def get_als_artifacts() -> dict:
    """Zwraca zestaw artefaktów ALS (model, macierz, mapowania)."""
    artifacts = joblib.load("als_artifacts.joblib")

    if "app_to_index" not in artifacts:
        artifacts["app_to_index"] = {
            int(appid): int(idx) for idx, appid in artifacts["index_to_app"].items()
        }

    return artifacts


def score_als_candidates(user_id: int, candidate_appids: list[int]) -> dict[int, float]:
    """Liczy znormalizowany score ALS wyłącznie dla podanej listy appid."""
    artifacts = get_als_artifacts()
    model = artifacts["model"]
    user_to_index = artifacts["user_to_index"]
    app_to_index = artifacts["app_to_index"]  # odwrotność index_to_app

    if user_id not in user_to_index or not candidate_appids:
        return {}

    target_idx = user_to_index[user_id]
    user_vec = model.user_factors[target_idx]

    # Bierzemy tylko te gry z kandydatów, które model ALS zna ze zbioru treningowego
    valid_apps = [aid for aid in candidate_appids if aid in app_to_index]
    if not valid_apps:
        return {}

    item_indices = [app_to_index[aid] for aid in valid_apps]
    item_vecs = model.item_factors[item_indices]

    # Surowy score ALS to po prostu iloczyn skalarny wektora usera i itemów
    raw_scores = item_vecs @ user_vec

    # Normalizacja Min-Max w obrębie kandydatów
    min_s, max_s = raw_scores.min(), raw_scores.max()
    if max_s - min_s == 0:
        return {aid: 0.0 for aid in valid_apps}

    norm_scores = (raw_scores - min_s) / (max_s - min_s)
    return {int(aid): float(score) for aid, score in zip(valid_apps, norm_scores)}

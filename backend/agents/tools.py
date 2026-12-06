import re
from datetime import date
from typing import Any

from database.database import get_db
from database.models import (
    Genres,
    Languages,
    Platforms,
    SteamGames,
    Tags,
    UserGameLibrary,
)
from model_loader import get_embedding
from pydantic import ValidationError
from rapidfuzz import fuzz, process
from schemas.schemas import GameFilter
from sqlalchemy.orm import Session

VECTOR_SIMILARITY_THRESHOLD = 0.75
FUZZY_SCORE_THRESHOLD = 80.0

def _ensure_list(value: Any) -> list[str]:
    """Upewnia się, że wartość filtra tekstowego jest listą niepustych stringów."""
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple, set)):
        return [str(v) for v in value if v is not None and str(v).strip()]
    return []


def apply_filters(query, filters: GameFilter | dict[str, Any] | None):
    """Aplikuje filtry użytkownika do zapytania SQLAlchemy."""
    if not filters:
        return query

    # Jeśli podano obiekt Pydantic, przekształć go na słownik
    if isinstance(filters, GameFilter):
        filters_dict = filters.model_dump(exclude_none=True)
    elif isinstance(filters, dict):
        filters_dict = {k: v for k, v in filters.items() if v is not None}
    else:
        return query

    for filter_name, value in filters_dict.items():
        if value is None or value == "" or value == []:
            continue

        # Filtry ceny
        if filter_name == "price_max":
            try:
                query = query.filter(SteamGames.price <= float(value))
            except (ValueError, TypeError):
                continue

        # Filtry premier
        elif filter_name == "IsReleased":
            query = query.filter(SteamGames.is_released == int(value))

        # Filtry dat
        elif filter_name == "release_date_min_year":
            try:
                query = query.filter(SteamGames.release_date >= date(int(value), 1, 1))
            except (ValueError, TypeError):
                continue
        elif filter_name == "release_date_max_year":
            try:
                query = query.filter(SteamGames.release_date <= date(int(value), 12, 31))
            except (ValueError, TypeError):
                continue

        # Filtry relacyjne (zabezpieczone przed rozbiciem stringa na znaki)
        # Filtry gatunków
        elif filter_name == "genres":
            for genre_name in _ensure_list(value):
                query = query.filter(SteamGames.genres.any(Genres.genre.ilike(f"%{genre_name}%")))

        # Filtry języków
        elif filter_name == "languages":
            for lang_name in _ensure_list(value):
                query = query.filter(SteamGames.languages.any(Languages.language.ilike(f"%{lang_name}%")))

        # Filtry tagów
        elif filter_name == "tags":
            for tag_name in _ensure_list(value):
                query = query.filter(SteamGames.tags.any(Tags.tag.ilike(f"%{tag_name}%")))

        # Filtry platform
        elif filter_name == "platforms":
            for platform_name in _ensure_list(value):
                query = query.filter(SteamGames.platforms.any(Platforms.platform.ilike(f"%{platform_name}%")))

    return query


def search_game_id_exact(game_name: str, db: Session) -> dict[str, Any]:
    """Szybkie wyszukiwanie dokładnego tytułu w bazie (ignoruje wielkość liter)."""
    clean_name = (game_name or "").strip()
    if not clean_name:
        return {"status": "error", "message": "Pusta nazwa gry", "appid": None}

    escaped_name = (
        clean_name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )

    try:
        row = (
            db.query(SteamGames.appid, SteamGames.name)
            .filter(SteamGames.name.ilike(escaped_name, escape="\\"))
            .first()
        )

        if row:
            appid, best_title = row
            print(f"🎯 Exact Match: '{clean_name}' -> '{best_title}' (appid: {appid})")
            return {
                "status": "success",
                "appid": appid,
                "matched_name": best_title,
                "searched_query": clean_name,
                "match_type": "exact",
            }

        return {
            "status": "not_found",
            "message": f"Brak dokładnego dopasowania dla: {clean_name}",
            "appid": None,
            "searched_query": clean_name,
        }

    except Exception as e:
        print(f"❌ Błąd w search_game_id_exact: {e}")
        return {"status": "error", "message": str(e), "appid": None}


def search_game_id_fuzzy(game_name: str, db: Session) -> dict[str, Any]:
    """Wyszukuje ID (appid) oraz dokładną nazwę gry w bazie danych (RapidFuzz)."""
    clean_name = (game_name or "").strip()
    if not clean_name:
        return {"status": "error", "message": "Pusta nazwa gry", "appid": None}

    try:
        games_dict = dict(
            db.query(SteamGames.name, SteamGames.appid)
            .filter(SteamGames.name.isnot(None))
            .all()
        )

        if not games_dict:
            return {
                "status": "not_found",
                "message": "Baza gier jest pusta",
                "appid": None,
            }

        fuzzy_match = process.extractOne(
            clean_name, choices=games_dict.keys(), scorer=fuzz.WRatio
        )

        if fuzzy_match and fuzzy_match[1] >= FUZZY_SCORE_THRESHOLD:
            best_title, score = fuzzy_match[0], fuzzy_match[1]
            ref_id = games_dict[best_title]
            print(
                f"🎯 RapidFuzz Match: '{clean_name}' -> '{best_title}' (appid: {ref_id}, match: {score:.1f}%)"
            )
            return {
                "status": "success",
                "appid": ref_id,
                "matched_name": best_title,
                "searched_query": clean_name,
                "match_type": "fuzzy",
            }

        print(f"⚠️ Brak lub słabe dopasowanie fuzzy dla '{clean_name}'")
        return {
            "status": "not_found",
            "message": f"Nie znaleziono gry: {clean_name}",
            "appid": None,
            "searched_query": clean_name,
        }

    except Exception as e:
        print(f"❌ Błąd w search_game_id_fuzzy: {e}")
        return {"status": "error", "message": str(e), "appid": None}


def search_game_id_vector(game_name: str, db: Session) -> dict[str, Any]:
    """Wyszukuje ID (appid) oraz dokładną nazwę gry przy użyciu embeddingów (pgvector)."""
    clean_name = (game_name or "").strip()
    if not clean_name:
        return {"status": "error", "message": "Pusta nazwa gry", "appid": None}

    try:
        query_vector = get_embedding(clean_name)

        result = (
            db.query(
                SteamGames.appid,
                SteamGames.name,
                SteamGames.embedding_name.cosine_distance(query_vector).label(
                    "distance"
                ),
            )
            .filter(
                SteamGames.name.isnot(None),
                SteamGames.embedding_name.isnot(None),
            )
            .order_by("distance")
            .first()
        )

        if not result:
            return {
                "status": "not_found",
                "message": "Baza gier jest pusta lub brak wygenerowanych embeddingów",
                "appid": None,
                "searched_query": clean_name,
            }

        appid, best_title, distance = result
        similarity = max(0.0, 1.0 - float(distance))

        if similarity >= VECTOR_SIMILARITY_THRESHOLD:
            print(
                f"🎯 Vector Match: '{clean_name}' -> '{best_title}' "
                f"(appid: {appid}, similarity: {similarity * 100:.1f}%)"
            )
            return {
                "status": "success",
                "appid": appid,
                "matched_name": best_title,
                "searched_query": clean_name,
                "match_type": "vector",
            }

        print(
            f"⚠️ Zbyt słabe dopasowanie wektorowe dla '{clean_name}' "
            f"(najbliżej: '{best_title}', similarity: {similarity * 100:.1f}%)"
        )
        return {
            "status": "not_found",
            "message": f"Nie znaleziono gry: {clean_name}",
            "appid": None,
            "searched_query": clean_name,
        }

    except Exception as e:
        print(f"❌ Błąd w search_game_id_vector: {e}")
        return {"status": "error", "message": str(e), "appid": None}


def resolve_game_id(game_name: str, db: Session) -> dict[str, Any]:
    """
    Główna funkcja łącząca wszystkie strategie wyszukiwania w kolejności:
    1. Exact / Near-Exact (SQL ilike, case-insensitive)
    2. RapidFuzz (literówki, brakujące podtytuły)
    3. pgvector (skróty, nazwy potoczne i inne języki)
    """

    clean_name = (game_name or "").strip()
    if not clean_name:
        return {"status": "error", "message": "Pusta nazwa gry", "appid": None}

    # 1. Exact / Near-exact
    res = search_game_id_exact(clean_name, db=db)
    if res["status"] == "success":
        return res

    # 2. Fuzzy match
    res = search_game_id_fuzzy(clean_name, db=db)
    if res["status"] == "success":
        return res

    # 3. Vector search
    res = search_game_id_vector(clean_name, db=db)
    return res


def get_user_library(user_id: int | None) -> list[int]:
    """Zwraca listę appid gier posiadanych przez użytkownika (status == 2)."""
    if user_id is None:
        return []

    db = next(get_db())
    try:
        library_games = (
            db.query(UserGameLibrary.appid)
            .filter(
                UserGameLibrary.user_id == user_id,
                UserGameLibrary.status == 2,
            )
            .all()
        )
        return [appid for (appid,) in library_games]
    finally:
        db.close()


def _to_game_filter(data: GameFilter | dict[str, Any] | None) -> GameFilter:
    """Bezpiecznie konwertuje słownik lub obiekt na GameFilter, ignorując błędne pola."""
    if isinstance(data, GameFilter):
        return data
    if not isinstance(data, dict) or not data:
        return GameFilter()

    try:
        return GameFilter(**data)
    except ValidationError as e:
        # Usuwamy tylko te klucze, które nie przeszły walidacji
        invalid_keys = {err["loc"][0] for err in e.errors() if err.get("loc")}
        cleaned_data = {k: v for k, v in data.items() if k not in invalid_keys}
        return GameFilter(**cleaned_data)


def merge_filters(
    message_filters: GameFilter | dict | None,
    config_filters: GameFilter | dict | None,
) -> GameFilter:
    """Scala filtry z konfiguracji oraz wiadomości użytkownika (wiadomość ma wyższy priorytet)"""
    msg_filters = _to_game_filter(message_filters)
    cfg_filters = _to_game_filter(config_filters)

    merged_filters = cfg_filters.model_dump(exclude_none=True) | msg_filters.model_dump(exclude_none=True)

    return GameFilter(**merged_filters)

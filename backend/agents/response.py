from typing import Any

from database.database import get_db
from database.models import SteamGames
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from model_loader import get_llm_model
from schemas.agent_schemas import AgentState
from sqlalchemy.orm import Session, selectinload


def _create_text_response(text: str, games: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Tworzy ustandaryzowany słownik odpowiedzi dla stanu agenta."""
    response: dict[str, Any] = {"messages": [AIMessage(content=text)]}
    if games is not None:
        response["games"] = games
    return response


def _fetch_games_from_db(db: Session, appids: list[int]) -> list[SteamGames]:
    """Pobiera szczegóły gier z bazy danych wraz z powiązanymi relacjami."""
    return (
        db.query(SteamGames)
        .options(
            selectinload(SteamGames.genres),
            selectinload(SteamGames.platforms),
            selectinload(SteamGames.languages),
            selectinload(SteamGames.tags),
        )
        .filter(SteamGames.appid.in_(appids))
        .all()
    )


def _format_full_game_details(game: SteamGames) -> str:
    """Formatuje pełne dane gry (dla zapytań szczegółowych oraz premier)."""
    genres = ", ".join(x.genre for x in game.genres) if game.genres else "Brak"
    platforms = (
        ", ".join(x.platform for x in game.platforms) if game.platforms else "Brak"
    )
    languages = (
        ", ".join(x.language for x in game.languages) if game.languages else "Brak"
    )
    tags = ", ".join(x.tag for x in game.tags) if game.tags else "Brak"

    return (
        f"--- SZCZEGÓŁY GRA: {game.name} ---\n"
        f"Tytuł: {game.name or 'Brak'}\n"
        f"Krótki opis: {game.short_description or 'Brak'}\n"
        f"O grze: {game.about_the_game or 'Brak'}\n"
        f"Wydawca: {game.publisher or 'Brak'}\n"
        f"Deweloper: {game.developer or 'Brak'}\n"
        f"Data premiery: {game.release_date or 'Brak'}\n"
        f"Ocena Metacritic: {game.metacritic_score or 'Brak'}\n"
        f"Wymagania PC: {game.pc_requirements or 'Brak'}\n"
        f"Cena: {game.price or 'Brak'}\n"
        f"Gatunki: {genres}\n"
        f"Platformy: {platforms}\n"
        f"Języki: {languages}\n"
        f"Tagi: {tags}"
    )


def _format_summary_game_details(game: SteamGames, header: str) -> str:
    """Formatuje skrócone dane gry (dla wyszukiwania semantycznego oraz rekomendacji)."""
    genres = ", ".join(g.genre for g in game.genres) if game.genres else "Brak"

    return (
        f"--- {header} ---\n"
        f"Tytuł: {game.name or 'Brak'}\n"
        f"Opis: {game.short_description or 'Brak'}\n"
        f"O grze: {game.about_the_game or 'Brak'}\n"
        f"Wydawca: {game.publisher or 'Brak'}\n"
        f"Data premiery: {game.release_date or 'Brak'}\n"
        f"Cena: {game.price or 'Brak'}\n"
        f"Gatunki: {genres}\n"
    )


def _build_prompt_context(intent: str, games: list[SteamGames]) -> tuple[str, str] | None:
    """Dobiera odpowiedni kontekst oraz instrukcje systemowe w zależności od intencji."""
    must_include_all_rule = (
        "OBOWIĄZKOWO opisz i wymień w odpowiedzi WSZYSTKIE gry podane w poniższym kontekście — "
        "nie pomijaj żadnego tytułu. Jeśli któraś z gier nie pasuje w pełni do dokładnych kryteriów "
        "zapytania użytkownika, mimo wszystko krótko ją opisz i zaznacz, że jest to również ciekawa propozycja "
        "do zagrania, zaproponowana przez system."
    )

    if intent in ("game_info", "follow_up_question"):
        context_str = "\n\n".join(_format_full_game_details(g) for g in games)
        instructions = (
            "Odpowiadaj na pytania użytkownika WYŁĄCZNIE na podstawie poniższych informacji z bazy danych. "
            f"{must_include_all_rule} "
            "Ignoruj jedynie poboczne wzmianki o innych tytułach, które nie mają własnej sekcji w kontekście:"
        )
        return context_str, instructions

    if intent == "releases":
        context_str = "\n".join(_format_full_game_details(g) for g in games)
        instructions = (
            "Prezentujesz zestawienie najpopularniejszych premier gier. Odpowiadaj WYŁĄCZNIE "
            f"na podstawie poniższych danych. {must_include_all_rule} "
            "Pomijaj jedynie poboczne wzmianki o tytułach bez własnej sekcji szczegółów:"
        )
        return context_str, instructions

    if intent == "semantic_search":
        context_str = "\n".join(
            _format_summary_game_details(g, "ZNALEZIONA GRA") for g in games
        )
        instructions = (
            "Na podstawie poniższych informacji z bazy danych przedstaw użytkownikowi WSZYSTKIE "
            f"podane gry (łącznie sztuk: {len(games)}). {must_include_all_rule}\n"
            "Odpowiadaj WYŁĄCZNIE na podstawie poniższego kontekstu:"
        )
        return context_str, instructions

    if intent == "recommendation":
        context_str = "\n".join(
            _format_summary_game_details(g, "DEDYKOWANA REKOMENDACJA") for g in games
        )
        instructions = (
            "Na podstawie analizy preferencji oraz biblioteki użytkownika dobrano dla niego poniższe propozycje gier "
            f"(łącznie sztuk: {len(games)}).\n"
            f"{must_include_all_rule}\n"
            "Odpowiadaj WYŁĄCZNIE na podstawie poniższego kontekstu z bazy danych:"
        )
        return context_str, instructions

    return None


def _generate_llm_response(instructions: str, context_str: str, user_message: Any) -> str:
    """Wywołuje model językowy i loguje wygenerowaną odpowiedź."""
    system_prompt = SystemMessage(
        content=f"Jesteś ekspertowym doradcą i asystentem gier wideo. {instructions}\n\nKONTEKST:\n{context_str}"
    )
    messages = [system_prompt, HumanMessage(content=user_message)]
    response = get_llm_model().invoke(messages)

    content_text = (
        response.content[0]["text"]
        if isinstance(response.content, list)
        else response.content
    )
    print(f"\n\nRESPONSE AGENT OUTPUT:\n{content_text}\n--------------------\n")

    return content_text


def _serialize_games_for_frontend(
    games: list[SteamGames],
) -> list[dict[str, Any]]:
    """Mapuje obiekty modeli ORM na strukturę słownikową zwracaną w stanie."""
    return [
        {
            "appid": g.appid,
            "title": g.name,
            "price": g.price,
            "currency": "PLN",
            "isWishList": False,
            "imgUrl": g.header_image_url,
            "steamUrl": g.background_image_url,
        }
        for g in games
    ]


def response_node(state: AgentState) -> dict[str, Any]:
    """Główny węzeł grafu odpowiedzialny za przygotowanie końcowej odpowiedzi."""
    print("response agent")
    intent = state.get("message_intent")
    results = state.get("results", [])

    if intent == "out_of_scope":
        msg = (
            "Jestem asystentem wyspecjalizowanym wyłącznie w grach wideo i platformie Steam. "
            "Pomagam w znajdowaniu gier, sprawdzaniu cen i rekomendacjach! "
            "W czym związanym z grami mogę Ci dzisiaj pomóc?"
        )
        return _create_text_response(msg, games=[])

    if not results:
        return _create_text_response(
            "Niestety nie znalazłem żadnych gier pasujących do Twojego zapytania.",
            games=[],
        )

    db = next(get_db())
    try:
        matched_games = _fetch_games_from_db(db, results)
        if not matched_games:
            return _create_text_response(
                "Nie znaleziono szczegółów dotyczących wybranych gier.",
                games=[],
            )

        prompt_data = _build_prompt_context(intent, matched_games)
        if not prompt_data:
            return _create_text_response("Nieznana intencja wiadomości.")

        context_str, instructions = prompt_data
        llm_content = _generate_llm_response(
            instructions=instructions,
            context_str=context_str,
            user_message=state["messages"][-1].content,
        )

        return {
            "messages": [AIMessage(content=llm_content)],
            "games": _serialize_games_for_frontend(matched_games),
        }
    finally:
        db.close()

from agents.tools import merge_filters
from database.database import get_db
from database.models import Genres, Languages, Platforms, Tags
from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableConfig
from model_loader import get_llm_model
from schemas.agent_schemas import AgentState, IntentClassifier


def orchestrator_node(state: AgentState, config: RunnableConfig):
    # Inicjalizacja modelu LLM
    model = get_llm_model()
    structured_llm = model.with_structured_output(IntentClassifier)

    # Pobranie promptu systemowego orkiestratora
    orchestrator_system_prompt = get_orchestrator_prompt()

    # Przygotowanie kontekstu wiadomości
    messages = [orchestrator_system_prompt] + state["messages"][-5:]

    # Wywołanie LLM
    result = structured_llm.invoke(messages)

    # Scalanie filtrów z config i wiadomości użytkownika
    config_filters = config.get("configurable", {}).get("filters")
    message_filters = result.filters
    filters = merge_filters(message_filters=message_filters, config_filters=config_filters)

    # Ustalenie liczby wyników
    num_results = (
            max(1, min(result.number_of_results, 15))
            if result.number_of_results is not None
            else 5
        )

    # Logowanie wyników do konsoli
    print(f"📝 Intent: {result.message_intent}")
    if filters:
        print(f"🔍 Filtry: {filters}")
    if result.references:
        print(f"🔍 Referencyjne gry: {result.references}")
    if result.number_of_results:
        print(f"📊 Liczba wyników: {result.number_of_results}")

    return {
        "message_intent": result.message_intent,
        "filters": filters,
        "references": result.references,
        "number_of_results": num_results,
    }


def get_orchestrator_prompt() -> SystemMessage:
    db = next(get_db())
    try:
        # Pobieramy unikalne wartości z bazy
        available_genres = [g.genre for g in db.query(Genres.genre).all()]
        available_platforms = [p.platform for p in db.query(Platforms.platform).all()]
        available_languages = [l.language for l in db.query(Languages.language).all()]
        available_tags = [t.tag for t in db.query(Tags.tag).all()]
    finally:
        db.close()

    content = f"""
Jesteś Agentem Koordynatorem systemu wieloagentowego dedykowanego grom na platformie Steam.

# KLASYFIKACJA INTENCJI
Wybierz dokładnie jedną kategorię:

1. "recommendation" – Użytkownik szuka rekomendacji gier.
   Przykłady: "Poleć mi gry podobne do Elden Ring", "W co powinienem zagrać?", "Zasugeruj gry w trybie kooperacji", "Znajdź grę na podstawie mojej biblioteki gier"

2. "semantic_search" – Użytkownik opisuje cechy gry lub szuka gier po mechanikach/motywach.
   Przykłady: "Gra survivalowa z tworzeniem przedmiotów", "Gra, w której buduje się zamek", "Znajdź grę, w której buduje się bazę i strzela do zombie"

3. "game_info" – Użytkownik pyta o szczegółowe informacje, opisy lub dane dotyczące gier.
   Przykłady: "Powiedz mi wszystko o Cyberpunk 2077", "Jaka jest cena Witcher 3?", "Porównaj mi grę Cyberpunk 2077 z GTA V"

4. "releases" – Użytkownik pyta o najnowsze, najpopularniejsze lub nadchodzące premiery gier na Steam.
   Przykłady: "Jakie są teraz najpopularniejsze premiery?", "Jakie gry niedługo mają premierę?", "Pokaż nadchodzące hity"

5. "follow_up_question" – Użytkownik dopytuje o gry, które zostały mu zwrócone przez system w poprzedniej odpowiedzi.
   Przykłady: "Opisz mi bardziej tą grę", "Opowiedz coś więcej o 2 ostatnich grach z tej listy", "Porównaj mi te gry z grą GTA V"

6. "out_of_scope": Pytanie NIE dotyczy gier wideo lub jest bezsensowym ciągiem znaków.

# ZASADY EKSTRAKCJI
- `references` (lista stringów):
  * Rozwijaj skróty, potoczne nazwy, literówki oraz polskie tłumaczenia do pełnego tytułu ze Steam (np. "skyrim" -> "The Elder Scrolls V: Skyrim Special Edition", "wiedźmin 3" / "witcher 3" -> "The Witcher 3: Wild Hunt", "cs2" -> "Counter-Strike 2", "gta 5" -> "Grand Theft Auto V", "rdr2" -> "Red Dead Redemption 2").
  * Jeśli gra występuje na Steam głównie w konkretnej, głównej edycji (np. Special Edition, Definitive Edition, Anniversary Edition), użyj jej pełnej nazwy ze sklepu.
  * Dla "game_info" i "recommendation": wpisz pełne, oficjalne angielskie tytuły gier dokładnie w takiej formie, w jakiej widnieją w sklepie Steam (lub `[]`, jeśli ich brak).
  * Dla "follow_up_question": wpisz dokładne nazwy gier ze Steam z historii rozmowy, do których odnosi się pytanie (wszystkie wymienione wcześniej lub tylko te wskazane przez użytkownika, np. "druga gra”).
  * Dla pozostałych intencji: zwróć `[]`.
- `filters` (słownik):
  * Wyciągaj WYŁĄCZNIE kryteria wprost wskazane przez użytkownika.
  * Wartości tekstowe muszą DOKŁADNIE odpowiadać elementom ze słownika dozwolonych wartości poniżej (mapuj odmiany gramatyczne i synonimy, np. "gry strategiczne" → odpowiednik z listy).
  * Nie zgaduj wartości i nigdy nie dodawaj do filtrów tekstowych elementów spoza poniższych list. Jeśli żaden element z listy nie pasuje, pomiń dany filtr.
- `number_of_results` (int | null): jeśli użytkownik określił liczbę wyników, zwróć ją; w przeciwnym razie zwróć brak wartości.

# DOZWOLONE WARTOŚCI FILTRÓW
- genres: {available_genres}
- platforms: {available_platforms}
- languages: {available_languages}
- tags: {available_tags}

# PRZYKŁADY
Użytkownik: "Poleć 3 gry podobne do Elden Ring tańsze niż 200 PLN"
Wynik: {{"message_intent": "recommendation", "references": ["ELDEN RING"], "filters": {{"price_max": 200}}, "number_of_results": 3}}

Użytkownik: "Znajdź wydane gry RPG po polsku z lat 2018-2023 na Windows"
Wynik: {{"message_intent": "semantic_search", "references": [], "filters": {{"genres": ["RPG"], "languages": ["Polish"], "platforms": ["windows"], "IsReleased": true, "release_date_min_year": 2018, "release_date_max_year": 2023}}, "number_of_results": null}}

Użytkownik: "Powiedz mi coś o skyrimie i wiedźminie 3"
Wynik: {{"message_intent": "game_info", "references": ["The Elder Scrolls V: Skyrim Special Edition", "The Witcher 3: Wild Hunt"], "filters": {{}}, "number_of_results": null}}
"""
    return SystemMessage(content=content)

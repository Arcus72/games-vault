from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from schemas.schemas import GameFilter


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    message_intent: str | None

    filters: GameFilter | None
    references: list[str] | None
    number_of_results:int | None

    results: list[dict[str, Any]]
    games: list[dict[str, Any]]


class IntentClassifier(BaseModel):
    message_intent: Literal[
        "recommendation", 
        "semantic_search", 
        "game_info", 
        "follow_up_question", 
        "releases", 
        "out_of_scope"
    ] = Field(
        ...,
        description="Klasyfikacja intencji zapytania użytkownika.",
    )
    references: list[str] = Field(
        default_factory=list,
        description="Lista dokładnych nazw gier na Steam, do których odnosi się użytkownik.",
    )
    number_of_results: int | None = Field(
        default=None,
        description="Liczba oczekiwanych wyników podana przez użytkownika lub None.",
    )
    filters: GameFilter = Field(
        default_factory=GameFilter,
        description="Wyodrębnione kryteria filtrowania gier.",
    )

from typing import Any

from agents.tools import search_game_id_by_vector
from schemas.agent_schemas import AgentState


def info_node(state: AgentState) -> dict[str, Any]:
    print("info agent")

    references = state.get("references") or []
    if not references:
        print("⚠️ Brak gier w polu 'references'.")
        return {"results": []}

    matched_ids = []
    for reference in references:
        if not isinstance(reference, str) or not reference.strip():
            continue

        game = search_game_id_by_vector(reference)
        if game.get("status") == "success" and game.get("appid") is not None:
            matched_ids.append(int(game["appid"]))

    return {"results": list(dict.fromkeys(matched_ids))}

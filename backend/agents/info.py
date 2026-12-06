from typing import Any

from agents.tools import resolve_game_id
from database.database import get_db
from schemas.agent_schemas import AgentState


def info_node(state: AgentState) -> dict[str, Any]:
    print("info agent")
    db = next(get_db())

    try:
        references = state.get("references") or []
        if not references:
            print("⚠️ Brak gier w polu 'references'.")
            return {"results": []}

        matched_ids = []
        for reference in references:
            if not isinstance(reference, str) or not reference.strip():
                continue

            game = resolve_game_id(reference, db=db)
            if game.get("status") == "success" and game.get("appid") is not None:
                matched_ids.append(int(game["appid"]))

        return {"results": list(dict.fromkeys(matched_ids))}

    except Exception as e:
        print(f"❌ Błąd podczas info: {e}")
        return {"results": []}
    finally:
        db.close()

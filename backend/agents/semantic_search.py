from schemas.agent_schemas import AgentState

from database.database import get_db
from model_loader import get_embedding
from database.models import SteamGames
from agents.tools import apply_filters


def semantic_search_node(state: AgentState) -> AgentState:
    print("semantic search agent")

    messages = state.get("messages") or []
    last_content = messages[-1].content if messages else ""
    if not isinstance(last_content, str) or not last_content.strip():
        return {"results": []}

    query_vector = get_embedding(last_content)
    if not query_vector:
        return {"results": []}

    filters = state.get("filters") or {}
    num_of_results = state.get("number_of_results")

    db = next(get_db())
    try:
        query = db.query(SteamGames.appid, SteamGames.name).filter(
            SteamGames.embedding.isnot(None)
        )
        query = apply_filters(query, filters)

        matched_games = (
            query.order_by(SteamGames.embedding.cosine_distance(query_vector))
            .limit(num_of_results)
            .all()
        )

        results = [game.appid for game in matched_games]
        for matched_game in matched_games:
            print(f"🎯 Znaleziono w bazie: {matched_game.name} (appid: {matched_game.appid})")

        return {"results": results}

    except Exception as e:
        print(f"❌ Błąd w info_node: {e}")
        return {"results": []}
    finally:
        db.close()

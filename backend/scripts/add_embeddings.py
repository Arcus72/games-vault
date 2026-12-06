def add_embeddings(batch_size: int = 4):
    from sqlalchemy import or_
    from database.database import SessionLocal
    from model_loader import get_embedding_model
    from database.models import SteamGames

    with SessionLocal.begin() as db:
        missing_filter = or_(
            SteamGames.embedding.is_(None),
            SteamGames.embedding_name.is_(None),
        )

        # Pobieramy wszystkie brakujące gry
        games = db.query(SteamGames).filter(missing_filter).all()
        if not games:
            print("Wszystkie gry mają już wygenerowane embeddingi.")
            return

        print(f"Znaleziono {len(games)} gier z brakującymi embeddingami.")
        embedding_model = get_embedding_model()

        doc_texts = []
        game_names = []

        # Przygotowanie tekstów do zakodowania
        for game in games:
            game_names.append(game.name or "")

            short_desc = (game.short_description or "").strip()
            about_game = (game.about_the_game or "").strip()

            text_parts = [
                f"Tytuł: {game.name}",
                f"Deweloper: {game.developer or ''}",
                f"Wydawca: {game.publisher or ''}",
            ]

            if short_desc == about_game or not about_game:
                if short_desc:
                    text_parts.append(f"Opis: {short_desc}")
            else:
                if short_desc:
                    text_parts.append(f"Opis: {short_desc}")
                if about_game:
                    text_parts.append(f"O grze: {about_game}")

            doc_texts.append("\n".join(text_parts))

        # Wygenerowanie wektorów
        desc_vectors = embedding_model.encode(
            doc_texts, batch_size=batch_size, show_progress_bar=True
        )
        name_vectors = embedding_model.encode(
            game_names,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=True,
        )

        # Przypisanie wektorów do obiektów ORM
        for game, desc_vec, name_vec in zip(games, desc_vectors, name_vectors):
            if game.embedding is None:
                game.embedding = (
                    desc_vec.tolist() if hasattr(desc_vec, "tolist") else list(desc_vec)
                )

            if game.embedding_name is None:
                game.embedding_name = (
                    name_vec.tolist() if hasattr(name_vec, "tolist") else list(name_vec)
                )

    # Po wyjściu z bloku `with` następuje automatyczny commit i zamknięcie sesji
    print(f"Zapisano {len(games)} gier. Proces zakończony sukcesem!")


if __name__ == "__main__":
    add_embeddings()

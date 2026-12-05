
def add_embeddings(batch_size: int = 4):
    from sqlalchemy import or_
    from database.database import SessionLocal
    from model_loader import get_embedding_model
    from database.models import SteamGames
    
    with SessionLocal.begin() as db:
        embedding_model = get_embedding_model()

        # Brakuje embeddingu opisu lub embeddingu nazwy
        missing_filter = or_(
            SteamGames.embedding.is_(None),
            SteamGames.embedding_name.is_(None),
        )

        try:
            total_games = db.query(SteamGames).filter(missing_filter).count()
            print(f"Znaleziono {total_games} gier z brakującymi embeddingami.")
            processed = 0

            while True:
                # Pobieramy porcjami z bazy, zamiast ładować wszystko naraz do pamięci
                batch = db.query(SteamGames).filter(missing_filter).limit(batch_size).all()
                if not batch:
                    break

                doc_texts = []
                game_names = []

                # 1. Przygotowanie tekstów do zakodowania
                for game in batch:
                    # Przygotowanie samego tytułu
                    game_names.append(game.name or "")

                    # Przygotowanie pełnego tekstu opisowego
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

                # 2. Wygenerowanie wektorów w paczkach (Batching)
                desc_vectors = embedding_model.encode(doc_texts)
                name_vectors = embedding_model.encode(game_names, normalize_embeddings=True)

                # 3. Przypisanie wektorów do obiektów ORM (tylko tam, gdzie ich brakuje)
                for game, desc_vec, name_vec in zip(batch, desc_vectors, name_vectors):
                    if game.embedding is None:
                        game.embedding = (
                            desc_vec.tolist()
                            if hasattr(desc_vec, "tolist")
                            else list(desc_vec)
                        )

                    if game.embedding_name is None:
                        game.embedding_name = (
                            name_vec.tolist()
                            if hasattr(name_vec, "tolist")
                            else list(name_vec)
                        )

                # 4. Zapis do bazy
                db.commit()
                processed += len(batch)
                print(f"Zapisano {processed} / {total_games} gier")

            print("Proces generowania embeddingów zakończony sukcesem!")

        except Exception as e:
            db.rollback()
            print(f"Błąd podczas generowania embeddingów: {e}")
        finally:
            db.close()

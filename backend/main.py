import secrets
import hashlib
import json
from bcrypt import checkpw
from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, Depends, HTTPException, Request, Response, Body
from sqlalchemy import and_, nulls_last
from sqlalchemy.orm import Session
from config.settings import get_settings
from fastapi.middleware.cors import CORSMiddleware
from database.database import get_db
from auth.user_auth import (
    authenticate_session, 
    create_new_session, 
    authenticate_user, 
    attach_user_to_session
)
from database.functions import (
    gen_password_hash, 
    get_filtered_steam_games, 
    get_searched_games, 
    filter_user_library, 
    GamesPagination, 
    GET_STEAM64, 
    get_steam_library_games_list, 
    send_activation_email,
    check_steam_id64_exists
)
from database.models import (
    UserActivationTokens, 
    Users, 
    UserSession, 
    SteamGames, 
    UserGameLibrary, 
    Tags, 
    Platforms, 
    Genres, 
    Languages,
    UserChatHistory
)
from schemas.schemas import (
    GameFilter,
    GamesFilterRespone,
    UserCreate, 
    UserLogin, 
    GameSearchRespone, 
    GameRespone, 
    UserLibraryFilters, 
    UserPasswordChange, 
    SteamIdUpdate, 
    UserSessionResponse, 
    SessionResponse
)
from graph import chatbot_app
from langchain_core.messages import HumanMessage
from contextlib import asynccontextmanager
from model_loader import get_als_artifacts, get_embedding_model, get_llm_model


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- STARTUP (wykonuje się raz przy uruchomieniu serwera) ---
    print("🚀 Inicjalizacja zasobów aplikacji...")
    get_embedding_model()
    get_als_artifacts()
    get_llm_model()
    print("✅ Wszystkie modele załadowane do pamięci.")

    yield  # W tym momencie aplikacja zaczyna przyjmować zapytania

    # --- SHUTDOWN (wykonuje się przy zamykaniu serwera) ---
    print("🛑 Zamykanie aplikacji i czyszczenie zasobów...")
    get_embedding_model.cache_clear()
    get_als_artifacts.cache_clear()
    get_llm_model.cache_clear()


app = FastAPI(
    title="Games Vault API",
    description="API for managing Steam game libraries and recommendations.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    debug=get_settings().DEBUG,
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

page_size = 30

@app.post("/api/set_user_session", response_model=dict)
def set_user_session(response: Response, session: UserSession = Depends(authenticate_session), db: Session = Depends(get_db)) -> dict:
    if not session:
        new_session = create_new_session(response, db, user_id = None)
        return {"message": "New user session created."}
    return {"message": "User session set successfully."}

@app.get("/api/get_user_session", response_model=SessionResponse)
def get_user_session(session: UserSession = Depends(authenticate_session)) -> SessionResponse:
    if session and session.session_id:
        return SessionResponse(
            session_id=session.session_id if get_settings().DEBUG else None,
            user_id=session.user_id,
            expires_at=session.expires_at
        )
    else:
        raise HTTPException(status_code=401, detail="Sesja użytkownika nie została znaleziona lub wygasła.")

@app.get("/api/get_user_info", response_model=UserSessionResponse | dict)
def get_user_info(user_session: UserSession = Depends(authenticate_user)) -> UserSessionResponse | dict:
    if user_session.user:
        return UserSessionResponse(
            session_id=user_session.session_id if get_settings().DEBUG else None,
            user_id=user_session.user.id,
            username=user_session.user.username,
            email=user_session.user.email,
            steam_id=user_session.user.steam_id
        )
    return {"message": "Użytkownik nie jest zalogowany."}

@app.post("/api/create_user", response_model=dict)
async def create_user(request: Request, data: UserCreate, session: UserSession = Depends(authenticate_session), db: Session = Depends(get_db)) -> dict:
    username = data.username
    email = data.email
    password = data.password

    if not username or not email or not password:
        raise HTTPException(status_code=400, detail="Missing required fields.")

    existing_user = db.query(Users).filter((Users.username == username) | (Users.email == email)).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Użytkownik o podanej nazwie użytkownika lub adresie e-mail już istnieje.")

    password_hash = gen_password_hash(password)
    new_user = Users(
        username=username,
        email=email,
        password_hash=password_hash,
        active=0
    )
    db.add(new_user)
    db.flush()

    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    new_activation_token = UserActivationTokens(
        user_id=new_user.id,
        token=token_hash,
        created_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=1)
    )
    db.add(new_activation_token)
    status = send_activation_email(new_user.email, token)
    if status.get("status") != "200":
        db.rollback()
        raise HTTPException(status_code=500, detail=status.get("message", "Wystąpił błąd podczas wysyłania emaila aktywacyjnego ze wględu na błedny mail lub błąd. Konto nie zostało dodane"))
    db.commit()
    db.refresh(new_user)
    db.refresh(new_activation_token)
    return {"message": "Użytkownik utworzony pomyślnie. Po aktywacji będzie można się zalogować do konta.", "user_id": new_user.id}

@app.post("/api/activate_user/{token}", response_model=dict)
async def activate_user(token: str, db: Session = Depends(get_db)) -> dict:
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    activation_token = db.query(UserActivationTokens).filter(UserActivationTokens.token == token_hash).first()
    if not activation_token:
        raise HTTPException(status_code=404, detail="Token aktywacyjny nie został znaleziony.")

    if activation_token.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Token aktywacyjny wygasł.")

    user = db.query(Users).filter(Users.id == activation_token.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Użytkownik nie został znaleziony.")

    user.active = 1
    db.delete(activation_token)
    db.commit()

    return {"message": "Konto zostało aktywowane pomyślnie."}

@app.post("/api/login", response_model=dict)
async def login(request: Request, response: Response, data: UserLogin, db: Session = Depends(get_db), session: UserSession = Depends(authenticate_session)) -> dict:
    if session and session.user_id is not None:
        return {"message": "Użytkownik jest już zalogowany.", "user_id": session.user_id}
    username_or_email = data.username_or_email
    password = data.password

    if not username_or_email or not password:
        raise HTTPException(status_code=400, detail="Brakujące wymagane pola.")
    user = db.query(Users).filter((Users.username == username_or_email) | (Users.email == username_or_email)).first()
    if not user:
        raise HTTPException(status_code=401, detail="Błędny mail lub hasło.")
    elif not user.active:
        raise HTTPException(status_code=403, detail="Konto jest nieaktywne. Należy je aktywować poprzez kliknięcie w link aktywacyjny wysłany na adres e-mail.")
    elif not checkpw(password.encode('utf-8'), user.password_hash.encode('utf-8')):
        raise HTTPException(status_code=401, detail="Błędny mail lub hasło.")

    attach_user_to_session(session, response, user.id, db)
    return {"message": "Zalogowano pomyślnie.", "user_id": user.id}

@app.delete("/api/logout", response_model=dict)
def logout(response: Response, user_session: UserSession = Depends(authenticate_user), db: Session = Depends(get_db)) -> dict:
    if user_session.user_id is None:
        raise HTTPException(status_code=401, detail="Użytkownik nie jest zalogowany.")

    db.delete(user_session)
    db.commit()
    response.delete_cookie(key="user_session_id")
    return {"message": "Wylogowano pomyślnie."}

@app.patch("/api/change_password", response_model=dict)
def change_password(data: UserPasswordChange, user_session: UserSession = Depends(authenticate_user), db: Session = Depends(get_db)) -> dict:
    if not data.old_password or not data.new_password:
        raise HTTPException(status_code=400, detail="Brakujące wymagane pola.")

    user = db.query(Users).filter(Users.id == user_session.user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="Użytkownik nie został znaleziony.")

    if not checkpw(data.old_password.encode('utf-8'), user.password_hash.encode('utf-8')):
        raise HTTPException(status_code=401, detail="Błędne stare hasło.")

    hashed_password = gen_password_hash(data.new_password)
    user.password_hash = hashed_password
    db.commit()

    return {"message": "Hasło zostało pomyślnie zmienione."}

@app.patch("/api/add_steam_id", response_model=dict)
def add_steam_id(data: SteamIdUpdate, user_session: UserSession = Depends(authenticate_user), db: Session = Depends(get_db)) -> dict:
    steam_id = data.steam_id
    if not steam_id or user_session.user_id is None or 'https://steamcommunity.com/' not in steam_id:
        raise HTTPException(status_code=400, detail="Nieprawidłowy link do profilu Steam.")

    user = db.query(Users).filter(Users.id == user_session.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Użytkownik nie został znaleziony.")

    if not check_steam_id64_exists(GET_STEAM64(steam_id)):
        raise HTTPException(status_code=404, detail="Takie konto nie isntieje albo użytkownik ma profil prywatny")
    
    user.steam_id = steam_id
    db.commit()
    return {"message": "Dodano Steam ID do profilu"}

@app.post("/api/get_steam_games", response_model=GamesFilterRespone)
def get_steam_games(filters: GameFilter, session: UserSession = Depends(authenticate_session), db: Session = Depends(get_db)) -> GamesFilterRespone:

    page = filters.page
    if not page or page < 1:
        page = 1
    query = get_filtered_steam_games(db, filters)
    if session.user_id is not None:
        query = query.outerjoin(
            UserGameLibrary,
            and_(
                UserGameLibrary.appid == SteamGames.appid,
                UserGameLibrary.user_id == session.user_id
            )
        ).add_entity(UserGameLibrary)
    games, total_pages = GamesPagination(query, page, page_size)
    if not games or total_pages == 0:
        raise HTTPException(status_code=404, detail="Nie znaleziono gier.")

    if session.user_id is not None:
            games_result = [
                GameRespone(
                    appid=game.appid,
                    name=game.name,
                    price=game.price,
                    release_date=game.release_date,
                    header_image=game.header_image_url,
                    status=lib.status if lib else 0,
                    FromSteam=lib.FromSteam if lib else 0
                )
                for game, lib in games
            ]
    else:
        games_result = [
            GameRespone(
                appid=game.appid,
                name=game.name,
                price=game.price,
                release_date=game.release_date,
                header_image=game.header_image_url,
                status=0,
                FromSteam=0
            )
            for game in games
        ]

    return GamesFilterRespone(
        games=games_result,
        page=page,
        pages=total_pages,
    )

@app.post("/api/get_user_library", response_model=GamesFilterRespone)
def get_user_library(filters: UserLibraryFilters, db: Session = Depends(get_db), user_session: UserSession = Depends(authenticate_user)) -> GamesFilterRespone:
    page = filters.page
    if not page or page < 1:
        page = 1

    user_id = user_session.user.id
    query_user_library = filter_user_library(user_id, db, filters)
    user_library, total_pages = GamesPagination(query_user_library, page, page_size)
    if not user_library:
        raise HTTPException(status_code=404, detail="Nie znaleziono gier w bibliotece użytkownika.")

    library_result = [
        GameRespone(
            appid=game.appid,
            name=game.name,
            price=game.price,
            release_date=game.release_date,
            header_image=game.header_image_url,
            status=lib.status,
            FromSteam=lib.FromSteam
        ) for game, lib in user_library
    ]

    return GamesFilterRespone(
        games=library_result,
        page=page,
        pages=total_pages,
    )

@app.get("/api/games_search_bar", response_model=list[GameSearchRespone])
def games_search_bar(filter: str, session: UserSession = Depends(authenticate_session), db: Session = Depends(get_db)) -> list[GameSearchRespone]:
    if filter is None or filter.strip() == "":
        raise HTTPException(status_code=400, detail="Searchbar jest pusty. Wprowadź nazwę gry lub jej fragment.")
    searchbar_size = 6
    query = get_searched_games(db, filter)
    games = query.order_by(nulls_last(SteamGames.recommendations.desc())).limit(searchbar_size).all()

    if not games:
        raise HTTPException(status_code=404, detail="Nie znaleziono gier.")
    return [
        GameSearchRespone(
            appid=game.appid,
            name=game.name,
            capsule_image=game.capsule_image_url
        ) for game in games
    ]

@app.get("/api/get_tags", response_model=list[str])
def get_tags(db: Session = Depends(get_db), session: UserSession = Depends(authenticate_session)) -> list[str]:
    tags = db.query(Tags).order_by(Tags.tag.asc()).all()
    return [tag.tag for tag in tags]

@app.get("/api/get_platforms", response_model=list[str])
def get_platforms(db: Session = Depends(get_db), session: UserSession = Depends(authenticate_session)) -> list[str]:
    platforms = db.query(Platforms).order_by(Platforms.platform.asc()).all()
    return [platform.platform for platform in platforms]

@app.get("/api/get_genres", response_model=list[str])
def get_genres(db: Session = Depends(get_db), session: UserSession = Depends(authenticate_session)) -> list[str]:
    genres = db.query(Genres).order_by(Genres.genre.asc()).all()
    return [genre.genre for genre in genres]

@app.get("/api/get_languages", response_model=list[str])
def get_languages(db: Session = Depends(get_db), session: UserSession = Depends(authenticate_session)) -> list[str]:
    languages = db.query(Languages).order_by(Languages.language.asc()).all()
    return [language.language for language in languages]

@app.post("/api/toggle_library_game", response_model=dict)
def toggle_library_game(app_id: int = Body(embed=False), user_session: UserSession = Depends(authenticate_user), db: Session = Depends(get_db)) -> dict:
    user_id = user_session.user_id
    app = db.get(SteamGames, app_id)
    if app and app.appid and user_id:
        library = db.query(UserGameLibrary).filter(UserGameLibrary.user_id == user_id).filter(UserGameLibrary.appid == app_id).filter(UserGameLibrary.status == 2)
        wishlist = db.query(UserGameLibrary).filter(UserGameLibrary.user_id == user_id).filter(UserGameLibrary.appid == app_id).filter(UserGameLibrary.status == 1).first()
        if library.count() > 0:
            db.delete(library.first())
            db.commit()
            return {"status": 0, "message": "Usunięto z biblioteki"}
        elif wishlist:
            wishlist.status = 2
            db.commit()
            return {"status": 2, "message": "Dodano do biblioteki"}
        elif not wishlist and library.count() == 0:
            new_lib_game = UserGameLibrary(user_id=user_id,appid=app_id,status=2,FromSteam=0)
            db.add(new_lib_game)
            db.commit()
            db.refresh(new_lib_game)
            return {"status": 2, "message": "Dodano do biblioteki"}
        raise HTTPException(status_code=404, detail="Błąd przetawrzania")
    raise HTTPException(status_code=404, detail="Nie ma takiej gry w bazie danych")

@app.post("/api/add_games_from_steam", response_model=dict)
def add_games_from_steam(user_session: UserSession = Depends(authenticate_user), db: Session = Depends(get_db)) -> dict:
    user_id = user_session.user_id
    if user_id:
        if user_session.last_steam_games_refresh_at and user_session.last_steam_games_refresh_at + timedelta(hours=24) > datetime.now(timezone.utc).replace(tzinfo=None):
            raise HTTPException(status_code=429, detail="Nie można odświeżyć biblioteki Steam częściej niż raz na 24 godziny.")

        user = db.query(Users).filter(Users.id == user_id).first()
        if not user or not user.steam_id:
            raise HTTPException(status_code=404, detail="Nie znaleziono użytkownika lub brak Steam ID.")

        steam_id64 = GET_STEAM64(user.steam_id)
        games_list = get_steam_library_games_list(steam_id64)

        query = db.query(SteamGames).filter(SteamGames.appid.in_(games_list.keys())).all()
        GamesID = [game.appid for game in query]

        games_already_in_library = db.query(UserGameLibrary).filter(UserGameLibrary.user_id == user_id).filter(UserGameLibrary.appid.in_(GamesID)).filter(UserGameLibrary.FromSteam == 1).all()
        games_already_in_library_ids = [game.appid for game in games_already_in_library]

        query_update = db.query(UserGameLibrary).filter(UserGameLibrary.user_id == user_id).filter(UserGameLibrary.appid.in_(GamesID)).all()

        for game in query_update:
            game.FromSteam = 1
            game.playtime_forever = games_list[game.appid]

        GamesID_Insert = list(set(GamesID) - {game.appid for game in query_update} - set(games_already_in_library_ids))

        if not GamesID_Insert:
            user_session.last_steam_games_refresh_at = datetime.now(timezone.utc)
            db.commit()
            return {"status": "success", "message": "odświeżono biblioteke Steam. Brak nowych gier do dodania."}

        objects_to_insert = [
            UserGameLibrary(
                user_id=user_id,
                appid=appid,
                status=2,
                FromSteam=1,
                playtime_forever=games_list[appid],
            )
            for appid in GamesID_Insert
        ]
        user_session.last_steam_games_refresh_at = datetime.now(timezone.utc)
        db.bulk_save_objects(objects_to_insert)
        db.commit()
        return {"status": "success", "message": "Gry z biblioteki Steam zostały dodane do Twojej biblioteki."}
    raise HTTPException(status_code=404, detail="Błąd przetwarzania.")

@app.post("/api/toggle_wishlist_game", response_model=dict)
def toggle_wishlist_game(app_id: int = Body(embed=False), user_session: UserSession = Depends(authenticate_user), db: Session = Depends(get_db)) -> dict:
    user_id = user_session.user_id
    app = db.get(SteamGames, app_id)
    if app and app.appid and user_id:
        wishlist = db.query(UserGameLibrary).filter(UserGameLibrary.user_id == user_id).filter(UserGameLibrary.appid == app_id).filter(UserGameLibrary.status == 1).first()
        library = db.query(UserGameLibrary).filter(UserGameLibrary.user_id == user_id).filter(UserGameLibrary.appid == app_id).filter(UserGameLibrary.status == 2).count()
        if library > 0:
            raise HTTPException(status_code=404, detail="Nie można dodać do listy życzeń gdy gra jest w bibliotece")
        elif wishlist:
            db.delete(wishlist)
            db.commit()
            return {"status": 0, "message": "Usunięto z listy życzeń"}
        elif library == 0 and not wishlist:
            new_wish_game = UserGameLibrary(user_id=user_id,appid=app_id,status=1,FromSteam=0)
            db.add(new_wish_game)
            db.commit()
            db.refresh(new_wish_game)
            return {"status": 1, "message": "Dodano do listy życzeń"}
        raise HTTPException(status_code=404, detail="Błąd przetawrzania")
    raise HTTPException(status_code=404, detail="Nie ma takiej gry w bazie danych")

@app.post("/api/toggle_hide_game", response_model=dict)
def toggle_hide_game(app_id: int = Body(embed=False), user_session: UserSession = Depends(authenticate_user), db: Session = Depends(get_db)) -> dict:
    user_id = user_session.user_id
    app = db.get(SteamGames, app_id)
    if app and app.appid and user_id:
        lib = db.query(UserGameLibrary).filter(UserGameLibrary.user_id == user_id).filter(UserGameLibrary.appid == app_id).first()
        if lib and lib.status == 2:
            lib.status = 3
            db.commit()
            return {"status": 3, "message": "ukryto grę"}
        elif lib and lib.status == 3:
            lib.status = 2
            db.commit()
            return {"status": 2, "message": "odkryto grę"}
        elif lib and lib.status == 1:
            raise HTTPException(status_code=404, detail="Nie można ukryć gry, która jest na liście życzeń")
        elif not lib:
            raise HTTPException(status_code=404, detail="Nie można ukryć gry, która nie jest w bibliotece")
        raise HTTPException(status_code=404, detail="Błąd przetawrzania")
    raise HTTPException(status_code=404, detail="Nie ma takiej gry w bazie danych")

@app.post("/api/message", response_model=dict)
async def get_message(
    data: dict,
    user_session: UserSession = Depends(authenticate_user),
    db: Session = Depends(get_db),
):
    user_message = (data.get("question") or "").strip()
    if not user_message:
        raise HTTPException(status_code=400, detail="Wiadomość nie może być pusta.")

    filters = data.get("filters", {})

    config = {
        "configurable": {
            "thread_id": str(user_session.user_id),
            "user_id": user_session.user_id,
            "filters": filters
        }
    }

    inputs = {"messages": [HumanMessage(content=user_message)]}
    result = await chatbot_app.ainvoke(inputs, config=config)

    if not result or not result.get("messages"):
        raise HTTPException(status_code=500, detail="Błąd przetwarzania odpowiedzi.")

    bot_reply = result["messages"][-1].content
    games = result.get("games", [])

    response = {
        "success": True,
        "response": bot_reply,
        "games": games,
    }

    user_history_entry = UserChatHistory(
        user_id = user_session.user_id,
        request = user_message,
        respone = json.dumps(response) 
    )

    db.add(user_history_entry)
    db.commit()

    return response

@app.get("/api/history", response_model=dict)
async def get_chat_history(
    user_session: UserSession = Depends(authenticate_user),
    db: Session = Depends(get_db),
):
    messages = (
        db.query(UserChatHistory)
        .filter(UserChatHistory.user_id == user_session.user_id)
        .order_by(UserChatHistory.created_at.asc(), UserChatHistory.id.asc())
        .all()
    )

    formatted_messages = []
    for msg in messages:
        parsed_response = json.loads(msg.respone)
        formatted_messages.append(
            {
                "id": msg.id,
                "request": msg.request,
                "response": parsed_response.get("response", ""),
                "games": parsed_response.get("games", []),
                "created_at": msg.created_at.isoformat(),
            }
        )

    return {"success": True, "messages": formatted_messages}

@app.delete("/api/history", response_model=dict)
async def reset_chat_history(
    user_session: UserSession = Depends(authenticate_user),
    db: Session = Depends(get_db),
):
    # Usuwamy wszystkie wiadomości użytkownika z bazy
    db.query(UserChatHistory).filter(
        UserChatHistory.user_id == user_session.user_id
    ).delete()
    db.commit()

    # Czyścimy pamięć wątku w LangGraph, żeby bot nie pamiętał starej rozmowy
    thread_id = str(user_session.user_id)
    if hasattr(chatbot_app, "checkpointer") and chatbot_app.checkpointer:
        await chatbot_app.checkpointer.adelete_thread(thread_id)

    return {"success": True}

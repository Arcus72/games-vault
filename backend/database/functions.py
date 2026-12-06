import requests
import smtplib
from bcrypt import gensalt, hashpw
from sqlalchemy import func, nulls_last, extract
from sqlalchemy.orm import Session
from config.settings import Settings, get_settings
from database.models import SteamGames, Genres, Platforms, Languages, Tags, UserGameLibrary
from schemas.schemas import GameFilter, UserLibraryFilters
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

def gen_password_hash(password: str) -> str:
    salt = gensalt()
    hashed_password = hashpw(password.encode('utf-8'), salt)
    return hashed_password.decode('utf-8')

def get_filtered_steam_games(db: Session, filters: GameFilter):
    query = db.query(SteamGames)

    if filters.name is not None:
        query = query.filter(func.lower(SteamGames.name).contains(func.lower(filters.name)))
    if filters.IsReleased is not None:
        query = query.filter(SteamGames.is_released == (1 if filters.IsReleased else 0))
    if filters.release_date_min_year is not None:
        query = query.filter(extract('year', SteamGames.release_date) >= filters.release_date_min_year)
    if filters.release_date_max_year is not None:
        query = query.filter(extract('year', SteamGames.release_date) <= filters.release_date_max_year)
    if filters.price_max is not None:
        query = query.filter(SteamGames.price <= filters.price_max)
    if filters.genres is not None:
        query = query.join(SteamGames.genres).filter(Genres.genre.in_(filters.genres))
    if filters.platforms is not None:
        query = query.join(SteamGames.platforms).filter(Platforms.platform.in_(filters.platforms))
    if filters.languages is not None:
        query = query.join(SteamGames.languages).filter(Languages.language.in_(filters.languages))
    if filters.tags is not None:
        query = query.join(SteamGames.tags).filter(Tags.tag.in_(filters.tags))
    if filters.sorting is not None:
        if filters.sorting.sort_by is not None and filters.sorting.sort_by in SteamGames.__mapper__.attrs.keys():
            sort_column = getattr(SteamGames, filters.sorting.sort_by)
            if filters.sorting.ascending == 1:
                query = query.order_by(nulls_last(sort_column.asc()))
            else:
                query = query.order_by(nulls_last(sort_column.desc()))
        else:
            query = query.order_by(nulls_last(SteamGames.popularity.desc()))
    else:
        query = query.order_by(nulls_last(SteamGames.popularity.desc()))
    return query.distinct()

def get_searched_games(db: Session, search_query: str):
    query = db.query(SteamGames).filter(func.lower(SteamGames.name).contains(func.lower(search_query)))
    return query

def filter_user_library(user_id: int, db: Session, filters: UserLibraryFilters):
    query = get_filtered_steam_games(db, filters)
    query = query.add_entity(UserGameLibrary)
    query = query.join(UserGameLibrary, UserGameLibrary.appid == SteamGames.appid).filter(UserGameLibrary.user_id == user_id)

    if filters.status is not None:
        query = query.filter(UserGameLibrary.status == filters.status)

    return query.distinct()

def GamesPagination(query, page: int, page_size: int):
    total_games = query.count()
    total_pages = (total_games + page_size - 1) // page_size
    games = query.offset((page - 1) * page_size).limit(page_size).all()
    return games, total_pages

def GET_STEAM64(steam_profile_url: str, settings: Settings = get_settings()) -> str:
    if 'https://steamcommunity.com/id/' in steam_profile_url:
        custom_id = steam_profile_url.split('https://steamcommunity.com/id/')[1].replace('/', '')
        STEAMID64 = requests.get('https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1/?key={}&vanityurl={}'.format(settings.STEAM_API_KEY, custom_id)).json()
        STEAMID64 = STEAMID64['response']['steamid']
    elif 'https://steamcommunity.com/profiles/' in steam_profile_url:
        STEAMID64 = steam_profile_url.split('https://steamcommunity.com/profiles/')[1].replace('/', '')
    return STEAMID64

def get_steam_library_games_list(steam_id64: str, settings: Settings = get_settings()):
    url = (
        "https://api.steampowered.com/IPlayerService/GetOwnedGames/v0001/?key={}&steamid={}&include_appinfo=false&include_played_free_games=1&format=json"
    ).format(settings.STEAM_API_KEY, steam_id64)

    response = requests.get(url)
    if response.status_code == 200:
        data = response.json()
        games = data['response']['games']

        if not games:
                raise ValueError("Nie znaleziono gier w bibliotece Steam dla podanego uzytkownika albo profil jest prywatny. Sprawdź ustawienia prywatności konta Steam.")
        
        games_list = {}
        for game in games:
            if game['playtime_forever'] > 0:
                games_list[game['appid']] = game['playtime_forever']
        return games_list

    elif response.status_code == 403:
        raise ValueError("Nieprawidłowy klucz API Steam. Sprawdź ustawienia.")
    elif response.status_code == 429:
        raise ValueError("Przekroczono limit żądań do API Steam. Spróbuj ponownie później.")

def check_steam_id64_exists(steam_id64: str) -> bool:
    if (
        not isinstance(steam_id64, str)
        or len(steam_id64) != 17
        or not steam_id64.isascii()
        or not steam_id64.isdecimal()
    ):
        return False

    url = (
        "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/?key={}&steamids={}"
    ).format(get_settings().STEAM_API_KEY, steam_id64)

    response = requests.get(url)
    if response.status_code == 200:
        try:
            data = response.json()
        except ValueError:
            return False
        if not isinstance(data, dict):
            return False
        response_data = data.get("response")
        if not isinstance(response_data, dict):
            return False
        players = response_data.get("players")
        return isinstance(players, list) and bool(players)
    return False

def send_activation_email(email: str, token: str, settings: Settings = get_settings()) -> dict:

    activation_link = f"{settings.FRONTEND_URL.rstrip('/')}/aktywacja?token={token}"
    subject = "Aktywacja konta w Games Vault"
    body = f"Witaj,\n\nDziękujemy za rejestrację w Games Vault! Aby aktywować swoje konto, kliknij w poniższy link:\n\n{activation_link}\n\nLink jest ważny przez 24 godziny.\n\nPozdrawiamy,\nZespół Games Vault"

    msg = MIMEMultipart()
    msg['From'] = settings.SMTP_USER
    msg['To'] = email
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))

    try:
        with smtplib.SMTP('smtp.gmail.com', 587) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
            return {"status": "200", "message": "Email aktywacyjny został wysłany."}
    except Exception as e:
        return {"status": "500", "message": "Bład wysłania maila konto nie zostało dodane"}

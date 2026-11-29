def update_game(appid: int):
    import sys
    import requests
    from datetime import datetime
    from pathlib import Path
    from time import sleep

    POLISH_MONTHS = {
        "stycznia": 1,
        "lutego": 2,
        "marca": 3,
        "kwietnia": 4,
        "maja": 5,
        "czerwca": 6,
        "lipca": 7,
        "sierpnia": 8,
        "września": 9,
        "października": 10,
        "listopada": 11,
        "grudnia": 12
    }
    
    backend_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(backend_dir))

    error_log_file = backend_dir / "error_log.txt"

    from database.database import SessionLocal
    from database.models import SteamGames

    with SessionLocal.begin() as db:
        game = db.query(SteamGames).filter(SteamGames.appid == appid).first()

        if game:
            details_url = f"https://store.steampowered.com/api/appdetails?appids={appid}&l=polish"
            while True:
                response = requests.get(details_url) 

                if response.status_code == 200:
                    data = response.json()
                    game_data = data[str(appid)]["data"]

                    release_date_str = game_data.get("release_date", {}).get("date", None)
                    release_date = release_date_str.split(" ")[0] + "." + str(POLISH_MONTHS.get(release_date_str.split(" ")[1], 1)) + "." + release_date_str.split(" ")[2] if release_date_str else None
                    release_date = datetime.strptime(release_date, "%d.%m.%Y").date() if release_date else None
                    is_released = (1 if game_data.get("release_date", {}).get("coming_soon", True) == False 
                        or game_data.get("release_date", {}).get("date", None) < datetime.now().date() 
                        else 0
                    ) 
                    metacritic_score = game_data.get("metacritic", {}).get("score", None)
                    recommendations = game_data.get("recommendations", {}).get("total", None)

                    game.metacritic_score = metacritic_score
                    game.recommendations = recommendations
                    game.release_date = release_date
                    game.is_released = is_released
                    break
                elif response.status_code == 429:
                    sleep(60)
                else:
                    with open(error_log_file, "a") as f:
                        f.write(f"Error fetching data for appid {appid}: {response.status_code}\n")
                    break
        db.commit()
        return {"status": "ok"}

def update_games_data() -> None:
    import os
    import sys
    from pathlib import Path
    from sqlalchemy import func

    backend_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(backend_dir))
    os.chdir(backend_dir)

    from database.database import SessionLocal
    from database.models import SteamGames
    from datetime import datetime, timedelta

    with SessionLocal.begin() as db:

        app_ids = []
        games_missing_release_date = db.query(SteamGames).filter(
            SteamGames.release_date == None,
            SteamGames.last_update < (datetime.now() - timedelta(days=60))
        ).order_by(SteamGames.last_update, SteamGames.release_date).limit(50).all()

        recent_releases = db.query(SteamGames).filter(
            SteamGames.release_date != None,
            func.to_date(SteamGames.release_date, 'DD.MM.YYYY') >= (datetime.now() - timedelta(days=60)),
            SteamGames.last_update < (datetime.now() - timedelta(days=14)) 
        ).order_by(SteamGames.last_update, SteamGames.release_date).limit(50).all()

        last_year_releases = db.query(SteamGames).filter(
            SteamGames.release_date != None,
            SteamGames.release_date.between((datetime.now() - timedelta(days=365)).date(), (datetime.now() - timedelta(days=60)).date()),
            SteamGames.last_update < (datetime.now() - timedelta(days=60)) 
        ).order_by(SteamGames.last_update, SteamGames.release_date).limit(100).all()

        old_releases = db.query(SteamGames).filter(
            SteamGames.release_date != None,
            SteamGames.release_date < (datetime.now() - timedelta(days=365)).date(),
            SteamGames.last_update < (datetime.now() - timedelta(days=180)) 
        ).order_by(SteamGames.last_update, SteamGames.release_date).limit(200).all()

        for game in games_missing_release_date:
            app_ids.append(game.appid)

        for game in recent_releases:
            app_ids.append(game.appid)

        for game in last_year_releases:
            app_ids.append(game.appid)

        for game in old_releases:
            app_ids.append(game.appid)

        for app_id in app_ids:
            update_game(app_id)
        
    print("Game releases update completed.")



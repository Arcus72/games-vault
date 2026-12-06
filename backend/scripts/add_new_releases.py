def clean_language(language: str) -> str:
    import re
    if not language:
        return ""

    language = re.sub(r"<[^>]+>", " ", language)
    language = re.sub(r"\[/?[^\]]+\]", "", language)
    language = re.sub(
        r"(?i)języki z pełnym udźwiękowieniem|\(full audio\)|\(text only\)|#lang_\w+",
        "",
        language
    )
    language = language.replace("\xa0", " ").replace("*", "").replace(";", "")
    language = re.sub(r"\s+", " ", language).strip()

    words = language.split(" ")
    return words[0] if words else ""

def add_new_releases(app_ids: list[int]) -> None:
    import requests
    from database.database import SessionLocal
    import json
    import sys
    from pathlib import Path

    backend_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(backend_dir))

    error_log_path = backend_dir / "scripts" /"error_log.txt"

    from database.models import SteamGames, Tags, Platforms, Languages
    from datetime import datetime
    from time import sleep

    PLATFORM_MAPPING = {
    "windows": "Windows",
    "mac": "Mac",
    "linux": "Linux",
    }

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

    with SessionLocal.begin() as db:
        existing_games = db.query(SteamGames.appid).filter(SteamGames.appid.in_(app_ids)).all()
        not_existing_app_ids = set(app_ids) - {game.appid for game in existing_games}
        if not_existing_app_ids:
            for app_id in not_existing_app_ids:
                try:
                    details_url = f"https://store.steampowered.com/api/appdetails?appids={app_id}&l=polish"

                    while True:    
                        response = requests.get(details_url) 
                        if response.status_code == 200:
                            data = response.json()
                            if (
                                not data.get(str(app_id), {}).get("success")
                                or "data" not in data[str(app_id)]
                            ):
                                with open(error_log_path, "a") as f:
                                    f.write(f"No data for appid {app_id}.\n")
                                break

                            game_data = data[str(app_id)]["data"]
                            release_date_str = game_data.get("release_date", {}).get("date", None)
                            date_parts = release_date_str.split(" ") if release_date_str else []
                            release_date = date_parts[0] + "." + str(POLISH_MONTHS.get(date_parts[1], 1)) + "." + date_parts[2] if len(date_parts) == 3 and date_parts[1] in POLISH_MONTHS else None
                            release_date = datetime.strptime(release_date, "%d.%m.%Y").date() if release_date else None
                            is_released = 1 if game_data.get("release_date", {}).get("coming_soon", True) == False or (release_date is not None and release_date < datetime.now().date()) else 0
                            pc_requirements = json.dumps(game_data.get("pc_requirements", {}), ensure_ascii=False) if game_data.get("pc_requirements") else None

                            new_game = SteamGames(
                                appid=app_id,
                                name=game_data.get("name"),
                                short_description=game_data.get("short_description"),
                                about_the_game=game_data.get("about_the_game"),
                                publisher=", ".join(game_data.get("publishers", [])),
                                developer=", ".join(game_data.get("developers", [])),
                                release_date=release_date,
                                is_released=is_released,
                                price=game_data.get("price_overview", {}).get("final", None) / 100 if game_data.get("price_overview") else 0,
                                website=game_data.get("website"),
                                pc_requirements=pc_requirements,
                                recommendations=game_data.get("recommendations", {}).get("total", None),
                                metacritic_score=game_data.get("metacritic", {}).get("score", None),
                                header_image_url=game_data.get("header_image"),
                                capsule_image_url=game_data.get("capsule_imagev5"),  
                                background_image_url=game_data.get("background"),  
                            )

                            platforms = game_data.get("platforms", {})
                            for platform, is_supported in platforms.items():
                                if is_supported and platform in PLATFORM_MAPPING:
                                    platform_name = PLATFORM_MAPPING[platform]
                                    platform_entry = db.query(Platforms).filter_by(platform=platform_name).first()
                                    if platform_entry:
                                        new_game.platforms.append(platform_entry)
                                
                            languages = game_data.get("supported_languages", "")
                            for language in languages.split(","):
                                cleaned_language = clean_language(language)
                                if cleaned_language:
                                    language_entry = db.query(Languages).filter_by(language=cleaned_language).first()
                                    if language_entry:
                                        new_game.languages.append(language_entry)

                            tags = game_data.get("categories", [])
                            for tag in tags:
                                tag_name = tag.get("description")
                                if tag_name:
                                    tag_entry = db.query(Tags).filter_by(tag=tag_name).first()
                                    if tag_entry:
                                        new_game.tags.append(tag_entry)

                            db.add(new_game)
                            break
                        elif response.status_code == 429:
                            sleep(60)
                        else:
                            with open(error_log_path, "a") as f:
                                f.write(f"Failed to fetch details for appid {app_id}.\n")
                            break
                except Exception as e:
                    with open(error_log_path, "a") as f:
                        f.write(f"Error processing appid {app_id}: {str(e)}\n")
        else:
            print("All provided app_ids already exist in the database.")
            return
    print("New game releases added.")
    return

from sqlalchemy import Integer, PrimaryKeyConstraint, String, Float, ForeignKey, DateTime, Date, func, case
from sqlalchemy.orm import Mapped, mapped_column, relationship, column_property
from pgvector.sqlalchemy import Vector
from database.database import Base
from datetime import date

metacritic_default = 30
metacritic_score_wage = 0.15
recommendations_wage = 0.75
release_date_wage = 0.10

class UserSession(Base):
    __tablename__ = "tbl_UserSessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_Users.id"), index=True, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, index=True, nullable=False)
    expires_at: Mapped[DateTime] = mapped_column(DateTime, index=True, nullable=False)
    last_steam_games_refresh_at: Mapped[DateTime] = mapped_column(DateTime, index=True, nullable=True, default=None)

    user: Mapped["Users"] = relationship()

class Users(Base):
    __tablename__ = "tbl_Users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String, unique=True, index=True)
    email: Mapped[str] = mapped_column(String, unique=True, index=True)
    steam_id: Mapped[str] = mapped_column(String, index=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    active: Mapped[int] = mapped_column(Integer, default=0)

class UserActivationTokens(Base):
    __tablename__ = "tbl_UserActivationTokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_Users.id"), index=True, nullable=False)
    token: Mapped[str] = mapped_column(String, unique=True, index=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, index=True, nullable=False, default=func.now())
    expires_at: Mapped[DateTime] = mapped_column(DateTime, index=True, nullable=False)

    user: Mapped["Users"] = relationship()

class SteamGames(Base):
    __tablename__ = "tbl_SteamGames"

    appid: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, index=True, nullable=False)
    short_description: Mapped[str] = mapped_column(String, index=False, nullable=True)
    about_the_game: Mapped[str] = mapped_column(String, index=False, nullable=True)
    publisher: Mapped[str] = mapped_column(String, index=True, nullable=True)
    developer: Mapped[str] = mapped_column(String, index=True, nullable=True)
    release_date: Mapped[date] = mapped_column(Date, index=True, nullable=True)
    is_released: Mapped[int] = mapped_column(Integer, index=True, nullable=True, server_default='1')
    price: Mapped[float] = mapped_column(Float, index=True, nullable=True)
    website: Mapped[str] = mapped_column(String, index=False, nullable=True)
    pc_requirements: Mapped[str] = mapped_column(String, index=False, nullable=True)
    recommendations: Mapped[int] = mapped_column(Integer, index=True, nullable=True)
    metacritic_score: Mapped[float] = mapped_column(Float, index=True, nullable=True)
    header_image_url: Mapped[str] = mapped_column(String, index=False, nullable=False)
    capsule_image_url: Mapped[str] = mapped_column(String, index=False, nullable=True)
    background_image_url: Mapped[str] = mapped_column(String, index=False, nullable=True)
    last_update: Mapped[DateTime] = mapped_column(DateTime, index=True, nullable=True, default=func.now())
    embedding: Mapped[list[float]] = mapped_column(Vector(1024), nullable=True)
    embedding_name: Mapped[list[float]] = mapped_column(Vector(1024), nullable=True)

    genres: Mapped[list["Genres"]] = relationship(
        secondary="tbl_SteamGenres"
    )

    languages: Mapped[list["Languages"]] = relationship(
        secondary="tbl_SteamLanguages"
    )

    platforms: Mapped[list["Platforms"]] = relationship(
        secondary="tbl_SteamPlatforms"
    )

    tags: Mapped[list["Tags"]] = relationship(
        secondary="tbl_SteamTags"
    )

    popularity = column_property(
    (
        recommendations_wage * (100 * func.power(func.ln(1 + func.greatest(0, func.coalesce(recommendations, 0)))/ func.ln(1_000_001), 0.85))
        +
        release_date_wage * (100 * func.exp(-case((release_date.is_(None), 0), else_=func.greatest(0,func.current_date() - release_date)) / 2190.0))
        +
        metacritic_score_wage * func.coalesce(metacritic_score, metacritic_default) 
    )
    )

class SteamGenres(Base):
    __tablename__ = "tbl_SteamGenres"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    appid: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_SteamGames.appid"), index=True, nullable=False)
    genre_id: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_Genres.id"), index=True, nullable=False)

class Genres(Base):
    __tablename__ = "tbl_Genres"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    genre: Mapped[str] = mapped_column(String, index=True, nullable=False, unique=True)

class SteamLanguages(Base):
    __tablename__ = "tbl_SteamLanguages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    appid: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_SteamGames.appid"), index=True, nullable=False)
    language_id: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_Languages.id"), index=True, nullable=False)

class Languages(Base):
    __tablename__= "tbl_Languages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    language: Mapped[str] = mapped_column(String, index=True, nullable=False, unique=True)

class SteamTags(Base):
    __tablename__ = "tbl_SteamTags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    appid: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_SteamGames.appid"), index=True, nullable=False)
    tag_id: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_Tags.id"), index=True, nullable=False)

class Tags(Base):
    __tablename__= "tbl_Tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tag: Mapped[str] = mapped_column(String, index=True, nullable=False, unique=True)

class SteamPlatforms(Base):
    __tablename__ = "tbl_SteamPlatforms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    appid: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_SteamGames.appid"), index=True, nullable=False)
    platform_id: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_Platforms.id"), index=True, nullable=False)

class Platforms(Base):
    __tablename__ = "tbl_Platforms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    platform: Mapped[str] = mapped_column(String, index=True, nullable=False, unique=True)

class UserGameLibrary(Base):
    __tablename__ = "tbl_UserGameLibrary"

    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_Users.id"), index=True, nullable=False)
    appid: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_SteamGames.appid"), index=True, nullable=False)
    status: Mapped[int] = mapped_column(Integer, index=True, nullable=False)    # 1 -> Wishlist 2 -> Library 3 -> Library_Hidden
    FromSteam: Mapped[int] = mapped_column(Integer, index=True, nullable=False, default=0) # 0 -> Nie z Steam, 1 -> Z Steam
    playtime_forever: Mapped[int] = mapped_column(Integer, index=True, nullable=True, default=0) # Czas gry w minutach

    __table_args__ = (
        PrimaryKeyConstraint('user_id', 'appid', name='user_game_library_pk'),
    )

class UserChatHistory(Base):
    __tablename__ = "tbl_UserChatHistory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("tbl_Users.id"), index=True, nullable=False)
    request: Mapped[str] = mapped_column(String, index=False, nullable=False)
    respone: Mapped[str] = mapped_column(String, index=False, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, index=True, nullable=False, default=func.now())

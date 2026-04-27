from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool
from contextlib import contextmanager
import urllib.parse
from config import get_config

config = get_config()

password = urllib.parse.quote_plus(config.DB_PASSWORD)
DATABASE_URL = f"{config.DB_DIALECT}+{config.DB_DRIVER}://{config.DB_USERNAME}:{password}@{config.DB_HOST}:{config.DB_PORT}/{config.DB_DATABASE}?charset={config.DB_CHARSET}"

engine = create_engine(
    DATABASE_URL,
    echo=config.DB_ECHO,
    poolclass=QueuePool,
    pool_size=config.DB_POOL_SIZE,
    max_overflow=config.DB_MAX_OVERFLOW,
    pool_recycle=config.DB_POOL_RECYCLE,
    pool_pre_ping=config.DB_POOL_PRE_PING,
    connect_args={
        "connect_timeout": 10,
    }
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def get_db_context():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception as e:
        db.rollback()
        raise e
    finally:
        db.close()


def init_db():
    Base.metadata.create_all(bind=engine)


def test_connection():
    try:
        with engine.connect():
            return True
    except Exception as e:
        print(f"Database connection failed: {e}")
        return False

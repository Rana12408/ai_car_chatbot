from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False)
    username = Column(String(100))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class UserAlert(Base):
    __tablename__ = "user_alerts"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    brand = Column(String(50))
    model = Column(String(50))
    price_min = Column(Numeric)
    price_max = Column(Numeric)
    year_min = Column(Integer)
    year_max = Column(Integer)
    km_max = Column(Integer)
    fuel = Column(String(30))
    transmission = Column(String(30))
    city = Column(String(50))
    color = Column(String(30))
    deadline = Column(Date)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Listing(Base):
    __tablename__ = "listings"

    id = Column(Integer, primary_key=True)
    listing_id = Column(String(100), unique=True, nullable=False)
    platform = Column(String(30))
    seller_type = Column(String(20))
    title = Column(String(255))
    price = Column(Numeric)
    km = Column(Integer)
    year = Column(Integer)
    fuel = Column(String(30))
    city = Column(String(50))
    url = Column(Text)
    last_seen = Column(DateTime(timezone=True), server_default=func.now())


class SentNotification(Base):
    __tablename__ = "sent_notifications"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    listing_id = Column(Integer, ForeignKey("listings.id"))
    sent_at = Column(DateTime(timezone=True), server_default=func.now())


class PriceHistory(Base):
    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True)
    listing_id = Column(Integer, ForeignKey("listings.id"))
    price = Column(Numeric)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())


class BrandModelUrlCache(Base):
    __tablename__ = "brand_model_url_cache"

    id = Column(Integer, primary_key=True)
    brand = Column(String(50), nullable=False)
    model = Column(String(50), nullable=False)
    resolved_url = Column(Text, nullable=False)
    match_score = Column(Numeric)
    suggestion_text = Column(String(255))
    resolved_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("brand", "model", name="uq_brand_model_url_cache_brand_model"),
    )

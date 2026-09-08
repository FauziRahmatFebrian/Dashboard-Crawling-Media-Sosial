import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import relationship

from app.db import Base


class ApiKey(Base):
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, autoincrement=True)
    label = Column(String(255), nullable=True)
    key_hash = Column(String(64), unique=True, nullable=False, index=True)
    prefix = Column(String(16), nullable=False)
    context = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    last_used_at = Column(DateTime, nullable=True)


class AdminUser(Base):
    __tablename__ = "admin_users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="superadmin")
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    last_login_at = Column(DateTime, nullable=True)


class ScrapeLog(Base):
    __tablename__ = "scrape_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    url = Column(String(2048), nullable=False)
    status = Column(String(20), nullable=False)
    duration_seconds = Column(Float, nullable=False)
    extraction_method = Column(String(50), nullable=True)
    error_message = Column(Text, nullable=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True)
    source = Column(String(20), nullable=False, default="api")
    ip_address = Column(String(64), nullable=True)
    result_title = Column(Text, nullable=True)
    result_content = Column(Text().with_variant(mysql.LONGTEXT(), "mysql"), nullable=True)
    result_published_at = Column(String(64), nullable=True)
    result_updated_at = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)

    api_key = relationship("ApiKey")


class SiteSetting(Base):
    __tablename__ = "site_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    site_name = Column(String(255), nullable=False, default="Crawl Odeva")
    logo_path = Column(String(500), nullable=True)
    favicon_path = Column(String(500), nullable=True)
    scrape_rate_limit_per_minute = Column(Integer, nullable=False, default=30)
    playground_rate_limit_per_minute = Column(Integer, nullable=False, default=10)
    default_search_provider = Column(String(20), nullable=False, default="serper")
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, nullable=False)


class BlockedIp(Base):
    __tablename__ = "blocked_ips"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ip_address = Column(String(64), unique=True, nullable=False, index=True)
    reason = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)


class SerperToken(Base):
    __tablename__ = "serper_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    token = Column(String(255), unique=True, nullable=False)
    label = Column(String(255), nullable=True)
    status = Column(String(20), nullable=False, default="active")
    is_active = Column(Boolean, default=True, nullable=False)
    last_response = Column(Text, nullable=True)
    last_used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)


class GoogleSearchToken(Base):
    __tablename__ = "google_search_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    api_key = Column(String(255), unique=True, nullable=False)
    cx = Column(String(255), nullable=False)
    label = Column(String(255), nullable=True)
    status = Column(String(20), nullable=False, default="active")
    is_active = Column(Boolean, default=True, nullable=False)
    last_response = Column(Text, nullable=True)
    last_used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)


class SearchContext(Base):
    __tablename__ = "search_contexts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)


class SearchLog(Base):
    __tablename__ = "search_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    query = Column(String(1000), nullable=False)
    context = Column(String(255), nullable=True)
    status = Column(String(20), nullable=False)
    duration_seconds = Column(Float, nullable=False, default=0)
    provider = Column(String(20), nullable=False, default="serper")
    country = Column(String(10), nullable=True)
    language = Column(String(10), nullable=True)
    num = Column(Integer, nullable=True)
    page = Column(Integer, nullable=True)
    result = Column(Text().with_variant(mysql.LONGTEXT(), "mysql"), nullable=True)
    error_message = Column(Text, nullable=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True)
    search_token_id = Column(Integer, ForeignKey("serper_tokens.id", ondelete="SET NULL"), nullable=True)
    google_token_id = Column(Integer, ForeignKey("google_search_tokens.id", ondelete="SET NULL"), nullable=True)
    source = Column(String(20), nullable=False, default="api")
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)

    api_key = relationship("ApiKey")
    search_token = relationship("SerperToken")
    google_token = relationship("GoogleSearchToken")

class SocialMediaCookie(Base):
    __tablename__ = "social_media_cookies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tipe = Column(String(50), nullable=False)
    file_path = Column(String(255), nullable=False)
    status = Column(String(20), nullable=False, default="active")
    last_response = Column(Text().with_variant(mysql.LONGTEXT(), "mysql"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    
    
class Proxy(Base):
    __tablename__ = "proxies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    provider = Column(String(255), nullable=False)
    proxy = Column(String(255), nullable=False)
    status = Column(String(20), nullable=False, default="active")
    last_response = Column(Text().with_variant(mysql.LONGTEXT(), "mysql"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    
class ScrapeSocialMediaLog(Base):
    __tablename__ = "scrape_social_media_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    platform = Column(String(50), nullable=False)
    tipe = Column(String(50), nullable=False)
    username = Column(String(255), nullable=False)
    limit_count = Column(Integer, nullable=True)
    status = Column(String(20), nullable=False)
    duration_seconds = Column(Float, nullable=False)
    extraction_method = Column(String(50), nullable=True)
    error_message = Column(Text, nullable=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True)
    source = Column(String(50), nullable=False, default="api/playground")
    ip_address = Column(String(64), nullable=True)
    result_json = Column(Text().with_variant(mysql.LONGTEXT(), "mysql"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)

    api_key = relationship("ApiKey")
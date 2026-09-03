from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ScrapeRequest(BaseModel):
    url: HttpUrl


class ScrapeResponse(BaseModel):
    url: str
    title: Optional[str] = None
    content: Optional[str] = None
    published_at: Optional[str] = None
    updated_at: Optional[str] = None


class ApiKeyCreateRequest(BaseModel):
    label: Optional[str] = None
    api_key: Optional[str] = None


class ApiKeyCreateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: Optional[str] = None
    api_key: str
    created_at: datetime


class ApiKeyDeleteRequest(BaseModel):
    api_key: str


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: Optional[str] = None
    prefix: str
    is_active: bool
    created_at: datetime
    revoked_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None


class SearchGoogleRequest(BaseModel):
    query: str
    context: Optional[str] = Field(None, description="Search context or category to narrow down results (e.g., 'covid'). Use '*' or leave empty for a general search without specific context.")
    num: int = 10
    country: str = "id"
    language: str = "en"
    page: int = 1
    provider: str = Field("serper", description="Which search provider to use: 'google' or 'serper'")


class SearchResultItem(BaseModel):
    title: str
    link: str
    description: str

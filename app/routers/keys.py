from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_generate_secret
from app.db import get_db
from app.schemas import ApiKeyCreateRequest, ApiKeyCreateResponse, ApiKeyDeleteRequest, ApiKeyOut
from app.services import api_keys as api_keys_service

router = APIRouter(prefix="/api/generate/keys", tags=["api-keys"], dependencies=[Depends(require_generate_secret)])


@router.post("", response_model=ApiKeyCreateResponse)
async def create_key(payload: ApiKeyCreateRequest, db: AsyncSession = Depends(get_db)):
    result = await api_keys_service.create_api_key(db, payload.label, payload.api_key, payload.context)
    if not result:
        raise HTTPException(status_code=400, detail="This api_key value already exists")
    record, raw_key = result
    return ApiKeyCreateResponse(
        id=record.id,
        label=record.label,
        api_key=raw_key,
        context=record.context,
        created_at=record.created_at,
    )


@router.get("", response_model=list[ApiKeyOut])
async def list_keys(db: AsyncSession = Depends(get_db)):
    return await api_keys_service.list_api_keys(db)


@router.post("/revoke", response_model=ApiKeyOut)
async def revoke_key(payload: ApiKeyDeleteRequest, db: AsyncSession = Depends(get_db)):
    record = await api_keys_service.revoke_api_key_by_value(db, payload.api_key)
    if not record:
        raise HTTPException(status_code=404, detail="Key not found")
    return record


@router.delete("")
async def delete_key(payload: ApiKeyDeleteRequest, db: AsyncSession = Depends(get_db)):
    deleted = await api_keys_service.delete_api_key_by_value(db, payload.api_key)
    if not deleted:
        raise HTTPException(status_code=404, detail="Key not found")
    return {"deleted": True, "api_key": payload.api_key}


@router.delete("/{key_id}")
async def delete_key_by_id(key_id: int, db: AsyncSession = Depends(get_db)):
    deleted = await api_keys_service.delete_api_key(db, key_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Key not found")
    return {"deleted": True, "id": key_id}


"""
Announcement endpoints for the High School Management System API
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..database import announcements_collection, teachers_collection

router = APIRouter(
    prefix="/announcements",
    tags=["announcements"]
)


class AnnouncementInput(BaseModel):
    message: str = Field(min_length=1, max_length=400)
    expiration_date: datetime
    start_date: Optional[datetime] = None


def _ensure_teacher_signed_in(teacher_username: Optional[str]) -> None:
    if not teacher_username:
        raise HTTPException(status_code=401, detail="Authentication required")

    teacher = teachers_collection.find_one({"_id": teacher_username})
    if not teacher:
        raise HTTPException(status_code=401, detail="Invalid teacher credentials")


def _validate_dates(start_date: Optional[datetime], expiration_date: datetime) -> None:
    if start_date and start_date >= expiration_date:
        raise HTTPException(
            status_code=400,
            detail="start_date must be earlier than expiration_date"
        )


def _normalize(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def _serialize_announcement(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": str(doc["_id"]),
        "message": doc["message"],
        "start_date": doc.get("start_date"),
        "expiration_date": doc["expiration_date"],
        "created_at": doc.get("created_at"),
        "updated_at": doc.get("updated_at")
    }


@router.get("/active", response_model=List[Dict[str, Any]])
def get_active_announcements() -> List[Dict[str, Any]]:
    """Get currently active announcements for display."""
    now = datetime.utcnow()
    query = {
        "$and": [
            {"expiration_date": {"$gte": now}},
            {
                "$or": [
                    {"start_date": None},
                    {"start_date": {"$exists": False}},
                    {"start_date": {"$lte": now}}
                ]
            }
        ]
    }

    docs = announcements_collection.find(query).sort("expiration_date", 1)
    return [_serialize_announcement(doc) for doc in docs]


@router.get("", response_model=List[Dict[str, Any]])
@router.get("/", response_model=List[Dict[str, Any]])
def list_announcements(teacher_username: Optional[str] = Query(None)) -> List[Dict[str, Any]]:
    """List all announcements. Requires signed-in teacher."""
    _ensure_teacher_signed_in(teacher_username)

    docs = announcements_collection.find({}).sort("expiration_date", 1)
    return [_serialize_announcement(doc) for doc in docs]


@router.post("", response_model=Dict[str, Any])
@router.post("/", response_model=Dict[str, Any])
def create_announcement(payload: AnnouncementInput, teacher_username: Optional[str] = Query(None)) -> Dict[str, Any]:
    """Create a new announcement. Requires signed-in teacher."""
    _ensure_teacher_signed_in(teacher_username)

    start_date = _normalize(payload.start_date) if payload.start_date else None
    expiration_date = _normalize(payload.expiration_date)
    _validate_dates(start_date, expiration_date)

    now = datetime.utcnow()
    document = {
        "message": payload.message.strip(),
        "expiration_date": expiration_date,
        "created_at": now,
        "updated_at": now
    }

    if start_date:
        document["start_date"] = start_date

    result = announcements_collection.insert_one(document)
    created = announcements_collection.find_one({"_id": result.inserted_id})
    if not created:
        raise HTTPException(status_code=500, detail="Failed to create announcement")

    return _serialize_announcement(created)


@router.put("/{announcement_id}", response_model=Dict[str, Any])
def update_announcement(
    announcement_id: str,
    payload: AnnouncementInput,
    teacher_username: Optional[str] = Query(None)
) -> Dict[str, Any]:
    """Update an existing announcement. Requires signed-in teacher."""
    _ensure_teacher_signed_in(teacher_username)

    try:
        object_id = ObjectId(announcement_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid announcement id")

    start_date = _normalize(payload.start_date) if payload.start_date else None
    expiration_date = _normalize(payload.expiration_date)
    _validate_dates(start_date, expiration_date)

    updates: Dict[str, Any] = {
        "message": payload.message.strip(),
        "expiration_date": expiration_date,
        "updated_at": datetime.utcnow()
    }

    if start_date:
        updates["start_date"] = start_date
    else:
        updates["start_date"] = None

    result = announcements_collection.update_one(
        {"_id": object_id},
        {"$set": updates}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Announcement not found")

    updated = announcements_collection.find_one({"_id": object_id})
    if not updated:
        raise HTTPException(status_code=500, detail="Failed to load updated announcement")

    return _serialize_announcement(updated)


@router.delete("/{announcement_id}")
def delete_announcement(announcement_id: str, teacher_username: Optional[str] = Query(None)) -> Dict[str, str]:
    """Delete an announcement. Requires signed-in teacher."""
    _ensure_teacher_signed_in(teacher_username)

    try:
        object_id = ObjectId(announcement_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid announcement id")

    result = announcements_collection.delete_one({"_id": object_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Announcement not found")

    return {"message": "Announcement deleted"}

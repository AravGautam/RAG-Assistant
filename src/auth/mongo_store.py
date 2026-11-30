"""
MongoDB persistence layer for users, tenant sessions, and per-tenant document metadata.
"""
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from src.config.settings import get_settings

logger = logging.getLogger(__name__)

_MONGO_STORE_INSTANCE: Optional["MongoTenantStore"] = None


class MongoTenantStore:
    """Manages users, active sessions, and tenant-scoped document records in MongoDB."""

    def __init__(
        self,
        mongodb_uri: Optional[str] = None,
        db_name: Optional[str] = None,
        database: Optional[Database] = None,
    ) -> None:
        settings = get_settings()
        self.mongodb_uri = (mongodb_uri if mongodb_uri is not None else settings.mongodb_uri).strip()
        self.db_name = db_name or settings.mongodb_db_name

        if database is not None:
            self._client = None
            self._db = database
        else:
            if not self.mongodb_uri:
                raise ValueError("MONGODB_URI is not configured in environment or settings.")
            self._client = MongoClient(
                self.mongodb_uri,
                serverSelectionTimeoutMS=8000,
                connectTimeoutMS=8000,
            )
            self._db = self._client[self.db_name]

        self.users = self._db["users"]
        self.sessions = self._db["sessions"]
        self.documents = self._db["documents"]
        self._indexes_ensured = False

    def ensure_indexes(self) -> None:
        """Create required unique and lookup indexes lazily on first DB operation."""
        if self._indexes_ensured:
            return
        self.users.create_index([("email", ASCENDING)], unique=True)
        self.users.create_index([("user_id", ASCENDING)], unique=True)
        self.users.create_index([("tenant_id", ASCENDING)])

        self.sessions.create_index([("session_id", ASCENDING)], unique=True)
        self.sessions.create_index([("tenant_id", ASCENDING), ("user_id", ASCENDING), ("active", ASCENDING)])

        self.documents.create_index([("tenant_id", ASCENDING), ("filename", ASCENDING)], unique=True)
        self.documents.create_index([("tenant_id", ASCENDING), ("session_id", ASCENDING)])
        self._indexes_ensured = True

    def ping(self) -> bool:
        """Check MongoDB cluster connectivity."""
        try:
            self._db.command("ping")
            return True
        except PyMongoError as exc:
            logger.warning("MongoDB ping failed: %s", exc)
            return False

    def create_user(self, user_doc: Dict[str, Any]) -> Dict[str, Any]:
        """Insert a new user record; raises DuplicateKeyError on existing email."""
        self.ensure_indexes()
        self.users.insert_one(user_doc)
        return user_doc

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Fetch a user by normalized email."""
        self.ensure_indexes()
        return self.users.find_one({"email": email}, {"_id": 0})

    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a user by user_id."""
        self.ensure_indexes()
        return self.users.find_one({"user_id": user_id}, {"_id": 0})

    def create_session(self, session_doc: Dict[str, Any]) -> Dict[str, Any]:
        """Record a newly issued authenticated session."""
        self.ensure_indexes()
        self.sessions.insert_one(session_doc)
        return session_doc

    def get_active_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve an active, non-expired session by session_id."""
        self.ensure_indexes()
        session = self.sessions.find_one({"session_id": session_id, "active": True}, {"_id": 0})
        if not session:
            return None

        expires_at = session.get("expires_at")
        if expires_at is not None:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at <= datetime.now(timezone.utc):
                self.deactivate_session(session_id)
                return None
        return session

    def deactivate_session(self, session_id: str) -> bool:
        """Mark a session as inactive (logout/revocation)."""
        self.ensure_indexes()
        res = self.sessions.update_one(
            {"session_id": session_id},
            {"$set": {"active": False, "logged_out_at": datetime.now(timezone.utc)}},
        )
        return res.modified_count > 0

    def list_user_sessions(
        self, user_id: str, tenant_id: str, limit: int = 20
    ) -> List[Dict[str, Any]]:
        """Return recent sessions belonging to the user and tenant."""
        self.ensure_indexes()
        cursor = (
            self.sessions.find(
                {"user_id": user_id, "tenant_id": tenant_id},
                {"_id": 0},
            )
            .sort("created_at", DESCENDING)
            .limit(limit)
        )
        return list(cursor)

    def upsert_document_record(
        self,
        tenant_id: str,
        user_id: str,
        session_id: str,
        filename: str,
        stats: Dict[str, Any],
    ) -> None:
        """Record or update metadata for an uploaded document scoped to a tenant/session."""
        self.ensure_indexes()
        now = datetime.now(timezone.utc)
        self.documents.update_one(
            {"tenant_id": tenant_id, "filename": filename},
            {
                "$set": {
                    "tenant_id": tenant_id,
                    "user_id": user_id,
                    "session_id": session_id,
                    "filename": filename,
                    "total_pages": int(stats.get("total_pages", 1)),
                    "total_chunks": int(stats.get("total_chunks", 0)),
                    "total_characters": int(stats.get("total_characters", 0)),
                    "updated_at": now,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )

    def list_tenant_documents(
        self, tenant_id: str, session_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List document records owned by a tenant (optionally filtered to one session)."""
        self.ensure_indexes()
        query: Dict[str, Any] = {"tenant_id": tenant_id}
        if session_id:
            query["session_id"] = session_id
        return list(
            self.documents.find(query, {"_id": 0}).sort("updated_at", DESCENDING)
        )

    def delete_tenant_document(self, tenant_id: str, filename: str) -> int:
        """Delete a document metadata record for a specific tenant."""
        self.ensure_indexes()
        res = self.documents.delete_one({"tenant_id": tenant_id, "filename": filename})
        return int(res.deleted_count)

    def clear_tenant_documents(self, tenant_id: str, session_id: Optional[str] = None) -> int:
        """Delete all document metadata records for a tenant (or specific session)."""
        self.ensure_indexes()
        query: Dict[str, Any] = {"tenant_id": tenant_id}
        if session_id:
            query["session_id"] = session_id
        res = self.documents.delete_many(query)
        return int(res.deleted_count)


def get_mongo_store() -> MongoTenantStore:
    """Return the shared MongoTenantStore singleton."""
    global _MONGO_STORE_INSTANCE
    if _MONGO_STORE_INSTANCE is None:
        _MONGO_STORE_INSTANCE = MongoTenantStore()
    return _MONGO_STORE_INSTANCE

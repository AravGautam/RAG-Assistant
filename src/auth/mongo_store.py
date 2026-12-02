"""
MongoDB persistence layer for users, tenant sessions, and per-tenant document metadata.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from src.config.settings import get_settings

logger = logging.getLogger(__name__)

_MONGO_STORE_INSTANCE: Optional["MongoTenantStore"] = None

DEFAULT_TEAM_DEVELOPERS: List[Dict[str, Any]] = [
    {
        "dev_id": "dev_arav_gautam",
        "name": "Arav Gautam",
        "initials": "AG",
        "role": "Creative Developer & Full-Stack Engineer",
        "email": "work.aravgautam@gmail.com",
        "portfolio": "https://arav-portfolio-website.vercel.app/",
        "github": "https://github.com/AravGautam/",
        "linkedin": "https://www.linkedin.com/in/arav-gautam-007swerty2024/",
        "bio": "Full-stack developer and CSE engineer focused on React, Node.js, AI/ML pipelines, and interactive high-performance web applications.",
        "extra_links": [],
        "order": 1,
    },
    {
        "dev_id": "dev_gaurav_mishra",
        "name": "Gaurav Mishra",
        "initials": "GM",
        "role": "Full Stack Developer & Software Engineer",
        "email": "iamgauravmisra@gmail.com",
        "portfolio": "https://iamgauravmisra.vercel.app/",
        "github": "https://github.com/iamgauravmisra",
        "linkedin": "https://www.linkedin.com/in/gaurav-mishra-8aa936288",
        "bio": "B.Tech CSE engineer specializing in Python, React, React Native, Node.js, SQL, and intelligent document Q&A systems.",
        "extra_links": [],
        "order": 2,
    },
    {
        "dev_id": "dev_anjali_mishra",
        "name": "Anjali Mishra",
        "initials": "AM",
        "role": "Full-Stack & AI Engineer",
        "email": "officialanjalimishra27@gmail.com",
        "portfolio": "",
        "github": "",
        "linkedin": "https://www.linkedin.com/in/anjali-mishra-17a0922aa",
        "bio": "Computer Science engineer focused on full-stack web development, clean user experiences, and AI-powered document workflows.",
        "extra_links": [],
        "order": 3,
    },
    {
        "dev_id": "dev_riddhima_parihar",
        "name": "Riddhima Singh Parihar",
        "initials": "RP",
        "role": "Full-Stack & AI Engineer",
        "email": "pariharriddhima1907@gmail.com",
        "portfolio": "",
        "github": "",
        "linkedin": "https://www.linkedin.com/in/riddhima-singh-parihar-51a411337",
        "bio": "Computer Science engineer building scalable web applications, backend services, and intelligent knowledge assistants.",
        "extra_links": [],
        "order": 4,
    },
]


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
        self.admin_settings = self._db["admin_settings"]
        self.admin_login_attempts = self._db["admin_login_attempts"]
        self.team_developers = self._db["team_developers"]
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

        self.admin_login_attempts.create_index([("key", ASCENDING)], unique=True)
        self.team_developers.create_index([("dev_id", ASCENDING)], unique=True)
        self.team_developers.create_index([("order", ASCENDING)])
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
        """Record a newly issued authenticated session and prune logs beyond 5 pages (50 records)."""
        self.ensure_indexes()
        self.sessions.insert_one(session_doc)
        try:
            self.prune_excess_sessions(max_records=50)
        except PyMongoError:
            pass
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

    def deactivate_session(self, session_id: str, revoked_by: Optional[str] = None) -> bool:
        """Mark a session as inactive (logout/revocation)."""
        self.ensure_indexes()
        update_fields: Dict[str, Any] = {
            "active": False,
            "logged_out_at": datetime.now(timezone.utc),
        }
        if revoked_by:
            update_fields["revoked_by"] = revoked_by
        res = self.sessions.update_one(
            {"session_id": session_id},
            {"$set": update_fields},
        )
        return res.modified_count > 0

    def prune_excess_sessions(self, max_records: int = 50) -> int:
        """
        Keep at most `max_records` login sessions (5 pages x 10 rows).
        Prioritizes deleting the oldest inactive/expired sessions first so live sessions are preserved.
        """
        self.ensure_indexes()
        all_sessions = list(
            self.sessions.find(
                {},
                {"_id": 0, "session_id": 1, "active": 1, "expires_at": 1, "created_at": 1},
            ).sort("created_at", DESCENDING)
        )
        excess = len(all_sessions) - max_records
        if excess <= 0:
            return 0

        now = datetime.now(timezone.utc)
        inactive_oldest_first: List[str] = []
        active_oldest_first: List[str] = []

        for s in reversed(all_sessions):
            sid = s.get("session_id")
            if not sid:
                continue
            expires_at = s.get("expires_at")
            is_expired = False
            if isinstance(expires_at, datetime):
                exp_utc = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
                is_expired = exp_utc <= now
            is_live = bool(s.get("active", False)) and not is_expired
            if is_live:
                active_oldest_first.append(sid)
            else:
                inactive_oldest_first.append(sid)

        to_delete = inactive_oldest_first[:excess]
        remaining = excess - len(to_delete)
        if remaining > 0:
            to_delete.extend(active_oldest_first[:remaining])

        if not to_delete:
            return 0
        res = self.sessions.delete_many({"session_id": {"$in": to_delete}})
        return int(res.deleted_count)

    def clear_ended_sessions(self) -> int:
        """Delete all closed or expired sessions, keeping only currently active sessions."""
        self.ensure_indexes()
        now = datetime.now(timezone.utc)
        res = self.sessions.delete_many(
            {
                "$or": [
                    {"active": False},
                    {"expires_at": {"$lte": now}},
                ]
            }
        )
        return int(res.deleted_count)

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

    # ------------------------------------------------------------------
    # Admin & Brute-Force Protection Persistence
    # ------------------------------------------------------------------

    def update_last_login(self, user_id: str, timestamp: Optional[datetime] = None) -> None:
        """Record the timestamp of the user's most recent successful login."""
        self.ensure_indexes()
        self.users.update_one(
            {"user_id": user_id},
            {"$set": {"last_login_at": timestamp or datetime.now(timezone.utc)}},
        )

    def get_admin_pin_record(self) -> Optional[Dict[str, Any]]:
        """Fetch the stored admin PIN hash document."""
        self.ensure_indexes()
        return self.admin_settings.find_one({"_id": "admin_pin"})

    def upsert_admin_pin_hash(self, pin_hash: str) -> None:
        """Insert or update the hashed admin PIN."""
        self.ensure_indexes()
        now = datetime.now(timezone.utc)
        self.admin_settings.update_one(
            {"_id": "admin_pin"},
            {
                "$set": {"pin_hash": pin_hash, "updated_at": now},
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )

    def get_admin_lockout_seconds(self, key: str) -> int:
        """Return remaining lockout seconds for a rate-limit key, or 0 if not locked."""
        self.ensure_indexes()
        rec = self.admin_login_attempts.find_one({"key": key}, {"_id": 0})
        if not rec:
            return 0
        locked_until = rec.get("locked_until")
        if not locked_until:
            return 0
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if locked_until > now:
            return max(1, int((locked_until - now).total_seconds()))
        # Lockout expired; clean up record
        self.admin_login_attempts.delete_one({"key": key})
        return 0

    def record_admin_failure(
        self,
        key: str,
        max_attempts: int = 5,
        window_seconds: int = 900,
        lockout_seconds: int = 900,
    ) -> Dict[str, Any]:
        """Increment failed admin PIN attempts and lock out if threshold is reached."""
        self.ensure_indexes()
        now = datetime.now(timezone.utc)
        rec = self.admin_login_attempts.find_one({"key": key}, {"_id": 0})

        failures = 1
        first_failure_at = now
        if rec:
            prev_first = rec.get("first_failure_at") or now
            if prev_first.tzinfo is None:
                prev_first = prev_first.replace(tzinfo=timezone.utc)
            if (now - prev_first).total_seconds() <= window_seconds:
                failures = int(rec.get("failures", 0)) + 1
                first_failure_at = prev_first

        locked_until = None
        if failures >= max_attempts:
            locked_until = now + timedelta(seconds=lockout_seconds)

        self.admin_login_attempts.update_one(
            {"key": key},
            {
                "$set": {
                    "key": key,
                    "failures": failures,
                    "first_failure_at": first_failure_at,
                    "last_failure_at": now,
                    "locked_until": locked_until,
                }
            },
            upsert=True,
        )
        return {
            "failures": failures,
            "remaining_attempts": max(0, max_attempts - failures),
            "locked_seconds": lockout_seconds if locked_until else 0,
        }

    def clear_admin_failures(self, key: str) -> None:
        """Reset failed attempt counter after a successful admin login."""
        self.ensure_indexes()
        self.admin_login_attempts.delete_one({"key": key})

    def list_all_users(self) -> List[Dict[str, Any]]:
        """List all registered users across tenants (excluding password hashes)."""
        self.ensure_indexes()
        return list(
            self.users.find({}, {"_id": 0, "password_hash": 0}).sort("created_at", DESCENDING)
        )

    def list_all_sessions(self, limit: int = 250) -> List[Dict[str, Any]]:
        """List recent login sessions across all tenants."""
        self.ensure_indexes()
        return list(
            self.sessions.find({}, {"_id": 0}).sort("created_at", DESCENDING).limit(limit)
        )

    def list_document_counts_by_tenant(self) -> Dict[str, int]:
        """Return count of MongoDB document records grouped by tenant_id."""
        self.ensure_indexes()
        pipeline = [{"$group": {"_id": "$tenant_id", "count": {"$sum": 1}}}]
        counts: Dict[str, int] = {}
        for row in self.documents.aggregate(pipeline):
            if row.get("_id"):
                counts[str(row["_id"])] = int(row.get("count", 0))
        return counts

    def set_user_suspended(self, user_id: str, suspended: bool) -> Optional[Dict[str, Any]]:
        """Suspend or unsuspend a user. Suspending immediately revokes all active sessions."""
        self.ensure_indexes()
        now = datetime.now(timezone.utc)
        update_doc: Dict[str, Any] = {
            "$set": {
                "is_active": not suspended,
                "suspended_at": now if suspended else None,
                "updated_at": now,
            }
        }
        res = self.users.update_one({"user_id": user_id}, update_doc)
        if res.matched_count == 0:
            return None

        revoked_sessions = 0
        if suspended:
            sess_res = self.sessions.update_many(
                {"user_id": user_id, "active": True},
                {"$set": {"active": False, "logged_out_at": now, "revoked_by": "admin"}},
            )
            revoked_sessions = int(sess_res.modified_count)

        user = self.users.find_one({"user_id": user_id}, {"_id": 0, "password_hash": 0})
        if user is not None:
            user["revoked_sessions"] = revoked_sessions
        return user

    def delete_user_completely(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Remove a user, all their sessions, and all their document records from MongoDB."""
        self.ensure_indexes()
        user = self.users.find_one({"user_id": user_id}, {"_id": 0, "password_hash": 0})
        if not user:
            return None

        tenant_id = user["tenant_id"]
        sess_res = self.sessions.delete_many({"$or": [{"user_id": user_id}, {"tenant_id": tenant_id}]})
        doc_res = self.documents.delete_many({"tenant_id": tenant_id})
        self.users.delete_one({"user_id": user_id})

        return {
            "user": user,
            "tenant_id": tenant_id,
            "sessions_deleted": int(sess_res.deleted_count),
            "documents_deleted": int(doc_res.deleted_count),
        }

    # ------------------------------------------------------------------
    # Team / About Developers Management
    # ------------------------------------------------------------------

    def _ensure_team_seeded(self) -> None:
        """Seed the 4 default developers once if team_developers has not been initialized."""
        self.ensure_indexes()
        meta = self.admin_settings.find_one({"_id": "team_seed_meta"})
        if meta and meta.get("seeded"):
            return

        now = datetime.now(timezone.utc)
        if self.team_developers.count_documents({}) == 0:
            for item in DEFAULT_TEAM_DEVELOPERS:
                doc = {**item, "created_at": now, "updated_at": now}
                self.team_developers.update_one(
                    {"dev_id": doc["dev_id"]},
                    {"$setOnInsert": doc},
                    upsert=True,
                )
        self.admin_settings.update_one(
            {"_id": "team_seed_meta"},
            {"$set": {"seeded": True, "seeded_at": now}},
            upsert=True,
        )

    def list_team_developers(self) -> List[Dict[str, Any]]:
        """Return ordered list of developer profiles for the About page."""
        self._ensure_team_seeded()
        return list(
            self.team_developers.find({}, {"_id": 0}).sort([("order", ASCENDING), ("created_at", ASCENDING)])
        )

    def upsert_team_developer(self, dev_doc: Dict[str, Any]) -> Dict[str, Any]:
        """Create or update a developer profile in MongoDB."""
        self._ensure_team_seeded()
        now = datetime.now(timezone.utc)
        dev_id = dev_doc["dev_id"]
        existing = self.team_developers.find_one({"dev_id": dev_id})

        order_val = dev_doc.get("order")
        if order_val is None:
            if existing and "order" in existing:
                order_val = existing["order"]
            else:
                last = self.team_developers.find_one({}, sort=[("order", DESCENDING)])
                order_val = int(last.get("order", 0)) + 1 if last else 1

        clean_payload = {
            "dev_id": dev_id,
            "name": (dev_doc.get("name") or "").strip(),
            "initials": (dev_doc.get("initials") or "").strip()[:4].upper(),
            "role": (dev_doc.get("role") or "").strip(),
            "email": (dev_doc.get("email") or "").strip(),
            "portfolio": (dev_doc.get("portfolio") or "").strip(),
            "github": (dev_doc.get("github") or "").strip(),
            "linkedin": (dev_doc.get("linkedin") or "").strip(),
            "bio": (dev_doc.get("bio") or "").strip(),
            "extra_links": dev_doc.get("extra_links") or [],
            "order": int(order_val),
            "updated_at": now,
        }

        self.team_developers.update_one(
            {"dev_id": dev_id},
            {"$set": clean_payload, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        return self.team_developers.find_one({"dev_id": dev_id}, {"_id": 0}) or clean_payload

    def delete_team_developer(self, dev_id: str) -> bool:
        """Delete a developer profile by dev_id."""
        self._ensure_team_seeded()
        res = self.team_developers.delete_one({"dev_id": dev_id})
        return int(res.deleted_count) > 0


def get_mongo_store() -> MongoTenantStore:
    """Return the shared MongoTenantStore singleton."""
    global _MONGO_STORE_INSTANCE
    if _MONGO_STORE_INSTANCE is None:
        _MONGO_STORE_INSTANCE = MongoTenantStore()
    return _MONGO_STORE_INSTANCE

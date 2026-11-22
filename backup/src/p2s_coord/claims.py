"""Same-checkout advisory claims backed by private files and a public index."""

import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .atomic import (
    atomic_write_json,
    create_json_exclusive,
    recoverable_lock as exclusive_lock,
)
from .errors import ConfigError, ConflictError, StateConsistencyError
from .paths import normalize_repo_path, paths_overlap
from .state_store import ACTIVE_RECORD_LIMIT, ActiveIndexStore


def _default_case_insensitive() -> bool:
    return os.name == "nt"


@dataclass(frozen=True)
class ClaimRequest:
    work_key: str
    owner: str
    paths: tuple[str, ...]
    summary: str
    base_head: str
    now: str | datetime
    expires_at: str | datetime


class ClaimService:
    def __init__(self, root: Path, case_insensitive: bool | None = None) -> None:
        self.root = Path(root)
        self.case_insensitive = (
            _default_case_insensitive()
            if case_insensitive is None
            else case_insensitive
        )
        self.runtime_dir = self.root / ".agent-coordination" / "runtime"
        self.claims_dir = self.runtime_dir / "claims"
        self.active_index = ActiveIndexStore(
            self.root, case_insensitive=self.case_insensitive
        )

    def claim(self, request: ClaimRequest) -> dict[str, Any]:
        work_key = self._required(request.work_key, "Work-Key")
        owner = self._required(request.owner, "owner")
        base_head = self._required(request.base_head, "base head")
        if not isinstance(request.summary, str):
            raise ConfigError("summary must be a string")
        paths = self._normalize_paths(request.paths)
        now = self._timestamp(request.now, "now")
        expires_at = self._timestamp(request.expires_at, "expires_at")

        with exclusive_lock(self.active_index.lock_path):
            records = self.active_index.load()
            if len(records) >= ACTIVE_RECORD_LIMIT:
                raise ConflictError("active index is limited to 20 records")
            if any(record["workKey"] == work_key for record in records):
                raise ConflictError(f"Work-Key is already active: {work_key}")
            existing_claims = self._load_all_claims()
            if any(claim.get("workKey") == work_key for claim in existing_claims):
                raise ConflictError(f"Work-Key is already claimed: {work_key}")
            for existing in existing_claims:
                for current_path in paths:
                    for old_path in existing["paths"]:
                        if paths_overlap(current_path, old_path):
                            raise ConflictError(
                                "claim path overlap: "
                                f"existing Work-Key={existing['workKey']} "
                                f"owner={existing['owner']} path={old_path} "
                                f"expiresAt={existing['expiresAt']}; "
                                f"requested Work-Key={work_key} path={current_path}"
                            )

            claim = {
                "workKey": work_key,
                "owner": owner,
                "ownerToken": secrets.token_hex(24),
                "paths": paths,
                "summary": request.summary,
                "baseHead": base_head,
                "claimedAt": now,
                "updatedAt": now,
                "expiresAt": expires_at,
            }
            claim_path = self._claim_path(work_key)
            try:
                create_json_exclusive(claim_path, claim)
            except FileExistsError as error:
                raise ConflictError(f"Work-Key is already claimed: {work_key}") from error
            try:
                self.active_index.replace([*records, self._active_record(claim)], locked=True)
            except BaseException as primary_error:
                try:
                    claim_path.unlink(missing_ok=True)
                except BaseException as rollback_error:
                    raise StateConsistencyError(
                        "claim creation", primary_error, rollback_error
                    ) from rollback_error
                raise
            return claim

    acquire = claim

    def has_claim(self, work_key: str) -> bool:
        path = self._claim_path(work_key)
        if not path.exists():
            return False
        claim = self._read_claim_path(path)
        return claim.get("workKey") == work_key

    def public_metadata(self, work_key: str) -> dict[str, Any] | None:
        try:
            claim = self._load_claim(work_key)
        except ConflictError:
            return None
        return {key: value for key, value in claim.items() if key != "ownerToken"}

    def validate_owner_token(self, work_key: str, owner_token: str) -> bool:
        try:
            claim = self._load_claim(work_key)
        except ConflictError:
            return False
        expected = claim.get("ownerToken")
        return (
            isinstance(owner_token, str)
            and isinstance(expected, str)
            and self._tokens_match(expected, owner_token)
        )

    def release(self, work_key: str, owner_token: str) -> None:
        with exclusive_lock(self.active_index.lock_path):
            claim = self._load_claim(work_key)
            self._require_token(claim, owner_token)
            records = self.active_index.load()
            record_index = self._record_index(records, work_key)
            claim_path = self._claim_path(work_key)
            claim_path.unlink()
            try:
                self.active_index.replace(
                    records[:record_index] + records[record_index + 1 :], locked=True
                )
            except BaseException as primary_error:
                try:
                    create_json_exclusive(claim_path, claim)
                except BaseException as rollback_error:
                    raise StateConsistencyError(
                        "claim release", primary_error, rollback_error
                    ) from rollback_error
                raise

    def release_to_handoff(self, work_key: str, owner_token: str, now: str | datetime) -> None:
        updated_at = self._timestamp(now, "now")
        with exclusive_lock(self.active_index.lock_path):
            claim = self._load_claim(work_key)
            self._require_token(claim, owner_token)
            records = self.active_index.load()
            record_index = self._record_index(records, work_key)
            updated_records = [dict(record) for record in records]
            updated_records[record_index]["lifecycleState"] = "handoff-pending"
            updated_records[record_index]["updatedAt"] = updated_at
            self.active_index.replace(updated_records, locked=True)
            try:
                self._claim_path(work_key).unlink()
            except BaseException as primary_error:
                try:
                    self.active_index.replace(records, locked=True)
                except BaseException as rollback_error:
                    raise StateConsistencyError(
                        "release to handoff", primary_error, rollback_error
                    ) from rollback_error
                raise

    def retain_for_handoff(
        self,
        work_key: str,
        owner_token: str,
        lifecycle: str,
        now: str | datetime,
    ) -> None:
        if lifecycle not in {"blocked", "paused"}:
            raise ConfigError("retained handoff lifecycle must be blocked or paused")
        updated_at = self._timestamp(now, "now")
        with exclusive_lock(self.active_index.lock_path):
            claim = self._load_claim(work_key)
            self._require_token(claim, owner_token)
            records = self.active_index.load()
            record_index = self._record_index(records, work_key)
            updated_claim = dict(claim, updatedAt=updated_at)
            updated_records = [dict(record) for record in records]
            updated_records[record_index]["lifecycleState"] = lifecycle
            updated_records[record_index]["updatedAt"] = updated_at
            self._replace_claim_and_index(claim, updated_claim, updated_records)

    def renew(
        self,
        work_key: str,
        owner_token: str,
        expires_at: str | datetime,
        now: str | datetime,
    ) -> dict[str, Any]:
        updated_at = self._timestamp(now, "now")
        new_expiry = self._timestamp(expires_at, "expires_at")
        with exclusive_lock(self.active_index.lock_path):
            claim = self._load_claim(work_key)
            self._require_token(claim, owner_token)
            records = self.active_index.load()
            record_index = self._record_index(records, work_key)
            updated_claim = dict(claim, updatedAt=updated_at, expiresAt=new_expiry)
            updated_records = [dict(record) for record in records]
            updated_records[record_index]["updatedAt"] = updated_at
            updated_records[record_index]["expiresAt"] = new_expiry
            self._replace_claim_and_index(claim, updated_claim, updated_records)
            return updated_claim

    def takeover(
        self,
        work_key: str,
        owner: str,
        reason: str,
        now: str | datetime,
        expires_at: str | datetime,
    ) -> dict[str, Any]:
        new_owner = self._required(owner, "owner")
        takeover_reason = self._required(reason, "takeover reason")
        updated_at = self._timestamp(now, "now")
        new_expiry = self._timestamp(expires_at, "expires_at")
        with exclusive_lock(self.active_index.lock_path):
            claim = self._load_claim(work_key)
            records = self.active_index.load()
            record_index = self._record_index(records, work_key)
            updated_claim = dict(
                claim,
                owner=new_owner,
            ownerToken=secrets.token_hex(24),
                updatedAt=updated_at,
                expiresAt=new_expiry,
                previousOwner=claim["owner"],
                reason=takeover_reason,
            )
            updated_records = [dict(record) for record in records]
            updated_records[record_index]["owner"] = new_owner
            updated_records[record_index]["updatedAt"] = updated_at
            updated_records[record_index]["expiresAt"] = new_expiry
            self._replace_claim_and_index(claim, updated_claim, updated_records)
            return updated_claim

    def _replace_claim_and_index(
        self,
        old_claim: dict[str, Any],
        new_claim: dict[str, Any],
        new_records: list[dict[str, Any]],
    ) -> None:
        claim_path = self._claim_path(old_claim["workKey"])
        atomic_write_json(claim_path, new_claim)
        try:
            self.active_index.replace(new_records, locked=True)
        except BaseException as primary_error:
            try:
                atomic_write_json(claim_path, old_claim)
            except BaseException as rollback_error:
                raise StateConsistencyError(
                    "claim and index update", primary_error, rollback_error
                ) from rollback_error
            raise

    @staticmethod
    def _record_index(records: list[dict[str, Any]], work_key: str) -> int:
        matches = [
            index
            for index, record in enumerate(records)
            if record.get("workKey") == work_key
        ]
        if len(matches) != 1:
            raise ConfigError(f"active index must contain exactly one record for {work_key}")
        return matches[0]

    @staticmethod
    def _require_token(claim: dict[str, Any], owner_token: str) -> None:
        expected = claim.get("ownerToken")
        if (
            not isinstance(owner_token, str)
            or not isinstance(expected, str)
            or not ClaimService._tokens_match(expected, owner_token)
        ):
            raise ConflictError("invalid owner token")

    @staticmethod
    def _tokens_match(expected: str, provided: str) -> bool:
        return hmac.compare_digest(
            expected.encode("utf-8", errors="surrogatepass"),
            provided.encode("utf-8", errors="surrogatepass"),
        )

    def _load_all_claims(self) -> list[dict[str, Any]]:
        if not self.claims_dir.exists():
            return []
        return [self._read_claim_path(path) for path in sorted(self.claims_dir.glob("*.json"))]

    def _load_claim(self, work_key: str) -> dict[str, Any]:
        claim = None
        path = self._claim_path(work_key)
        if path.exists():
            claim = self._read_claim_path(path)
        if claim is None or claim.get("workKey") != work_key:
            raise ConflictError(f"claim not found: {work_key}")
        return claim

    def _read_claim_path(self, path: Path) -> dict[str, Any]:
        try:
            claim = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            raise ConfigError(f"malformed claim file: {error}") from error
        if not isinstance(claim, dict):
            raise ConfigError("malformed claim file: expected an object")
        for field in ("workKey", "owner", "ownerToken"):
            value = claim.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ConfigError(
                    f"malformed claim file: {field} must be a nonempty string"
                )
        for field in ("summary", "baseHead"):
            if not isinstance(claim.get(field), str):
                raise ConfigError(f"malformed claim file: {field} must be a string")
        raw_paths = claim.get("paths")
        if not isinstance(raw_paths, list) or not raw_paths:
            raise ConfigError("malformed claim file: paths must be a nonempty list")
        normalized_paths: list[str] = []
        for raw_path in raw_paths:
            if not isinstance(raw_path, str) or not raw_path.strip():
                raise ConfigError(
                    "malformed claim file: paths must contain nonempty strings"
                )
            try:
                normalized = normalize_repo_path(
                    self.root, raw_path, self.case_insensitive
                )
            except ConfigError as error:
                raise ConfigError(
                    f"malformed claim file: unsafe path {raw_path!r}"
                ) from error
            if normalized != raw_path:
                raise ConfigError(
                    f"malformed claim file: path is not normalized: {raw_path!r}"
                )
            normalized_paths.append(normalized)
        if len(set(normalized_paths)) != len(normalized_paths):
            raise ConfigError("malformed claim file: duplicate paths")
        for field in ("claimedAt", "expiresAt", "updatedAt"):
            self._validate_iso_timestamp(claim.get(field), field, malformed=True)
        for field in ("previousOwner", "reason"):
            if field in claim and not isinstance(claim[field], str):
                raise ConfigError(f"malformed claim file: {field} must be a string")
        if path != self._claim_path(claim["workKey"]):
            raise ConfigError("malformed claim file: Work-Key does not match filename")
        return claim

    def _claim_path(self, work_key: str) -> Path:
        digest = hashlib.sha256(str(work_key).encode("utf-8")).hexdigest()
        return self.claims_dir / f"{digest}.json"

    def _normalize_paths(self, paths: object) -> list[str]:
        if not isinstance(paths, (list, tuple)) or not paths:
            raise ConfigError("claim paths must be nonempty")
        normalized: list[str] = []
        for path in paths:
            if not isinstance(path, str) or not path.strip():
                raise ConfigError("claim paths must be nonempty")
            normalized.append(normalize_repo_path(self.root, path, self.case_insensitive))
        if len(set(normalized)) != len(normalized):
            raise ConfigError("claim paths must not contain duplicates")
        return normalized

    @staticmethod
    def _required(value: object, name: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"{name} must be nonblank")
        return value

    @staticmethod
    def _timestamp(value: str | datetime, name: str) -> str:
        if isinstance(value, datetime):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ConfigError(f"{name} must be an aware ISO datetime")
            return value.isoformat().replace("+00:00", "Z")
        ClaimService._validate_iso_timestamp(value, name)
        return value

    @staticmethod
    def _validate_iso_timestamp(
        value: object, name: str, *, malformed: bool = False
    ) -> None:
        prefix = "malformed claim file: " if malformed else ""
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"{prefix}{name} must be an ISO datetime")
        if "T" not in value and " " not in value:
            raise ConfigError(f"{prefix}{name} must be an aware ISO datetime")
        candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError as error:
            raise ConfigError(
                f"{prefix}{name} must be an aware ISO datetime"
            ) from error
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ConfigError(f"{prefix}{name} must be an aware ISO datetime")

    @staticmethod
    def _active_record(claim: dict[str, Any]) -> dict[str, Any]:
        return {
            "workKey": claim["workKey"],
            "lifecycleState": "active",
            "verificationResult": "unverified",
            "owner": claim["owner"],
            "scope": list(claim["paths"]),
            "baseHead": claim["baseHead"],
            "claimedAt": claim["claimedAt"],
            "updatedAt": claim["updatedAt"],
            "expiresAt": claim["expiresAt"],
            "summary": claim["summary"][:120],
            "itemCounts": {"total": 0, "terminal": 0},
        }

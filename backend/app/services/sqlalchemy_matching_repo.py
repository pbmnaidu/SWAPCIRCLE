"""SQLAlchemy repository & notification emitter bridging Member 2's DB with Member 3."""

from __future__ import annotations

from typing import Any, Optional
from uuid import uuid4

from sqlalchemy.orm import Session, joinedload

from app.core.enums import (
    AccountStatus,
    AvailabilityStatus,
    LocationType,
    ReservationStatus,
)
from app.models.admin import PlatformConfig
from app.models.exchange import Notification, Reservation
from app.models.item import Item, WantedItem
from app.models.matching import CandidateMatch, DismissedMatch
from app.models.user import User, UserLocation
from app.services import _engine as _  # noqa: F401
from models import (
    AccountStatus as EngineAccountStatus,
    AvailabilityStatus as EngineAvailabilityStatus,
    CandidateCycle,
    Coordinates,
    ExchangeType,
    HandoverHop,
    ItemCondition,
    ListingItem,
    MatchEdge,
    MatchQuality,
    PreferenceType,
    ScoreBreakdown,
    UserProfile,
    VerificationStatus as EngineVerificationStatus,
    WantedPreference,
)


def _map_condition(value: str) -> ItemCondition:
    try:
        return ItemCondition(value)
    except ValueError:
        return ItemCondition.GOOD


def _map_availability(value: str) -> EngineAvailabilityStatus:
    try:
        return EngineAvailabilityStatus(value)
    except ValueError:
        return EngineAvailabilityStatus.UNAVAILABLE


def _map_verification(value: str) -> EngineVerificationStatus:
    try:
        return EngineVerificationStatus(value)
    except ValueError:
        return EngineVerificationStatus.PENDING


def _map_preference_type(value: str) -> PreferenceType:
    if value == "text":
        return PreferenceType.TEXT
    try:
        return PreferenceType(value)
    except ValueError:
        return PreferenceType.TEXT


def _serialize_cycle_payload(cycle: CandidateCycle) -> dict[str, Any]:
    assert cycle.score_breakdown is not None
    return {
        "cycle_hash": cycle.cycle_hash,
        "exchange_type": cycle.exchange_type.value,
        "participant_count": cycle.participant_count,
        "participant_ids": list(cycle.participant_ids),
        "item_ids": sorted(cycle.item_ids),
        "edges_json": [
            {
                "from_user_id": e.from_user_id,
                "to_user_id": e.to_user_id,
                "offered_item_id": e.offered_item_id,
                "target_item_id": e.target_item_id,
                "wanted_id": e.wanted_id,
                "match_quality": e.match_quality.value,
                "preference_priority": e.preference_priority,
                "handover_distance_km": e.handover_distance_km,
            }
            for e in cycle.edges
        ],
        "hops_json": [
            {
                "giver_user_id": h.giver_user_id,
                "giver_display_name": h.giver_display_name,
                "receiver_user_id": h.receiver_user_id,
                "receiver_display_name": h.receiver_display_name,
                "item_id": h.item_id,
                "item_name": h.item_name,
                "item_condition": h.item_condition.value,
                "match_quality": h.match_quality.value,
                "approximate_distance_km": h.approximate_distance_km,
            }
            for h in cycle.hops
        ],
        "compatibility_score": cycle.compatibility_score,
        "score_breakdown_json": {
            "exact_match_score": cycle.score_breakdown.exact_match_score,
            "category_compatibility_score": cycle.score_breakdown.category_compatibility_score,
            "condition_score": cycle.score_breakdown.condition_score,
            "preference_priority_score": cycle.score_breakdown.preference_priority_score,
            "geographical_convenience_score": cycle.score_breakdown.geographical_convenience_score,
            "verification_availability_score": cycle.score_breakdown.verification_availability_score,
            "reputation_signal_score": cycle.score_breakdown.reputation_signal_score,
            "cycle_simplicity_score": cycle.score_breakdown.cycle_simplicity_score,
        },
        "reasons_json": list(cycle.reasons),
        "max_handover_distance_km": cycle.max_handover_distance_km,
        "avg_handover_distance_km": cycle.avg_handover_distance_km,
        "total_distance_km": cycle.total_distance_km,
        "has_item_conflict": cycle.has_item_conflict,
        "conflicting_cycle_hashes": list(cycle.conflicting_cycle_hashes),
    }


def _deserialize_cycle_row(row: CandidateMatch) -> CandidateCycle:
    edges = tuple(
        MatchEdge(
            from_user_id=e["from_user_id"],
            to_user_id=e["to_user_id"],
            offered_item_id=e["offered_item_id"],
            target_item_id=e["target_item_id"],
            wanted_id=e["wanted_id"],
            match_quality=MatchQuality(e["match_quality"]),
            preference_priority=int(e.get("preference_priority", 1)),
            handover_distance_km=e.get("handover_distance_km"),
        )
        for e in row.edges_json
    )
    hops = tuple(
        HandoverHop(
            giver_user_id=h["giver_user_id"],
            giver_display_name=h["giver_display_name"],
            receiver_user_id=h["receiver_user_id"],
            receiver_display_name=h["receiver_display_name"],
            item_id=h["item_id"],
            item_name=h["item_name"],
            item_condition=_map_condition(h["item_condition"]),
            match_quality=MatchQuality(h["match_quality"]),
            approximate_distance_km=h.get("approximate_distance_km"),
        )
        for h in row.hops_json
    )
    sb = row.score_breakdown_json
    return CandidateCycle(
        cycle_hash=row.cycle_hash,
        exchange_type=ExchangeType(row.exchange_type),
        participant_count=row.participant_count,
        edges=edges,
        hops=hops,
        item_ids=frozenset(row.item_ids),
        participant_ids=tuple(row.participant_ids),
        compatibility_score=row.compatibility_score,
        score_breakdown=ScoreBreakdown(**sb),
        reasons=tuple(row.reasons_json),
        max_handover_distance_km=row.max_handover_distance_km,
        avg_handover_distance_km=row.avg_handover_distance_km,
        total_distance_km=row.total_distance_km,
        has_item_conflict=row.has_item_conflict,
        conflicting_cycle_hashes=tuple(row.conflicting_cycle_hashes),
    )


class DatabaseNotificationEmitter:
    """Persists wishlist match alerts to Member 2's `notifications` table."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def emit_new_compatible_item_alert(
        self,
        recipient_user_id: str,
        new_item_id: str,
        new_item_name: str,
        approximate_distance_km: float,
        general_locality: str,
    ) -> str:
        notification_id = str(uuid4())
        _ = new_item_id
        self.db.add(
            Notification(
                notification_id=notification_id,
                user_id=recipient_user_id,
                notification_type="new_compatible_item",
                content=(
                    f"New compatible item '{new_item_name}' listed in "
                    f"{general_locality} (~{approximate_distance_km} km away)."
                ),
                is_read=False,
            )
        )
        self.db.commit()
        return notification_id


class SqlAlchemyMatchingRepository:
    """SQLAlchemy-backed repository reading Member 2's tables & persisting match cycles."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _user_registered_location(self, user: User) -> Optional[UserLocation]:
        if user.registered_location_id:
            loc = (
                self.db.query(UserLocation)
                .filter(UserLocation.location_id == user.registered_location_id)
                .first()
            )
            if loc is not None:
                return loc
        return (
            self.db.query(UserLocation)
            .filter(
                UserLocation.user_id == user.user_id,
                UserLocation.location_type == LocationType.REGISTERED.value,
            )
            .first()
        )

    def _to_user_profile(self, user: User) -> UserProfile:
        loc = self._user_registered_location(user)
        coords = (
            Coordinates(latitude=loc.latitude, longitude=loc.longitude)
            if loc is not None
            else None
        )
        locality = loc.locality if loc is not None else "Unknown"
        try:
            acct_status = EngineAccountStatus(user.account_status)
        except ValueError:
            acct_status = EngineAccountStatus.SUSPENDED
        return UserProfile(
            user_id=user.user_id,
            display_name=user.display_name,
            account_status=acct_status,
            verification_status=user.verification_status,
            location=coords,
            general_locality=locality,
            avg_rating=None,
            review_count=0,
        )

    def _active_reserved_item_ids(self) -> set[str]:
        rows = (
            self.db.query(Reservation.item_id)
            .filter(Reservation.reservation_status == ReservationStatus.ACTIVE.value)
            .all()
        )
        return {row[0] for row in rows}

    def _to_listing_item(self, item: Item, reserved_ids: set[str]) -> ListingItem:
        wants = tuple(
            WantedPreference(
                wanted_id=w.wanted_id,
                item_id=w.item_id,
                preference_type=_map_preference_type(w.preference_type),
                preferred_item_id=w.target_item_id,
                preferred_item_name=w.preferred_item_name,
                preferred_category=w.preferred_category,
                description=w.description,
                priority_rank=idx + 1,
            )
            for idx, w in enumerate(item.wanted_items)
        )
        return ListingItem(
            item_id=item.item_id,
            owner_id=item.owner_id,
            item_name=item.item_name,
            category_id=item.category_id,
            description=item.description,
            condition=_map_condition(item.condition),
            defects=item.defects,
            availability_status=_map_availability(item.availability_status),
            verification_status=_map_verification(item.verification_status),
            is_reserved=item.item_id in reserved_ids,
            wanted_preferences=wants,
        )

    def get_platform_rule(self, key: str, default: Any) -> Any:
        cfg = (
            self.db.query(PlatformConfig)
            .filter(PlatformConfig.config_key == key)
            .first()
        )
        if cfg and isinstance(cfg.config_value, dict) and "value" in cfg.config_value:
            return cfg.config_value["value"]
        return default

    def get_user(self, user_id: str) -> Optional[UserProfile]:
        user = self.db.query(User).filter(User.user_id == user_id).first()
        if user is None:
            return None
        return self._to_user_profile(user)

    def list_eligible_users(self) -> list[UserProfile]:
        users = (
            self.db.query(User)
            .filter(User.account_status == AccountStatus.ACTIVE.value)
            .all()
        )
        return [self._to_user_profile(u) for u in users]

    def list_eligible_items(self) -> list[ListingItem]:
        reserved_ids = self._active_reserved_item_ids()
        items = (
            self.db.query(Item)
            .options(joinedload(Item.wanted_items))
            .filter(
                Item.availability_status == AvailabilityStatus.AVAILABLE.value,
                Item.verification_status == "verified",
            )
            .all()
        )
        return [
            self._to_listing_item(item, reserved_ids)
            for item in items
            if item.item_id not in reserved_ids
        ]

    def get_item(self, item_id: str) -> Optional[ListingItem]:
        item = (
            self.db.query(Item)
            .options(joinedload(Item.wanted_items))
            .filter(Item.item_id == item_id)
            .first()
        )
        if item is None:
            return None
        reserved_ids = self._active_reserved_item_ids()
        return self._to_listing_item(item, reserved_ids)

    def save_search_location(
        self, user_id: str, coords: Coordinates, general_locality: str
    ) -> str:
        existing = (
            self.db.query(UserLocation)
            .filter(
                UserLocation.user_id == user_id,
                UserLocation.location_type == LocationType.SEARCH.value,
            )
            .first()
        )
        if existing is not None:
            existing.latitude = coords.latitude
            existing.longitude = coords.longitude
            existing.locality = general_locality
            self.db.commit()
            self.db.refresh(existing)
            return existing.location_id

        loc = UserLocation(
            user_id=user_id,
            latitude=coords.latitude,
            longitude=coords.longitude,
            locality=general_locality,
            location_type=LocationType.SEARCH.value,
        )
        self.db.add(loc)
        self.db.commit()
        self.db.refresh(loc)
        return loc.location_id

    def get_search_location(self, user_id: str) -> Optional[tuple[Coordinates, str]]:
        search_loc = (
            self.db.query(UserLocation)
            .filter(
                UserLocation.user_id == user_id,
                UserLocation.location_type == LocationType.SEARCH.value,
            )
            .first()
        )
        if search_loc is not None:
            return Coordinates(search_loc.latitude, search_loc.longitude), search_loc.locality

        user = self.db.query(User).filter(User.user_id == user_id).first()
        if user is None:
            return None
        reg_loc = self._user_registered_location(user)
        if reg_loc is not None:
            return Coordinates(reg_loc.latitude, reg_loc.longitude), reg_loc.locality
        return None

    def save_candidate_cycles(self, cycles: list[CandidateCycle]) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for cycle in cycles:
            payload = _serialize_cycle_payload(cycle)
            existing = (
                self.db.query(CandidateMatch)
                .filter(CandidateMatch.cycle_hash == cycle.cycle_hash)
                .first()
            )
            if existing is not None:
                for field, value in payload.items():
                    setattr(existing, field, value)
                mapping[cycle.cycle_hash] = existing.match_id
            else:
                match_id = str(uuid4())
                row = CandidateMatch(match_id=match_id, **payload)
                self.db.add(row)
                mapping[cycle.cycle_hash] = match_id
        self.db.commit()
        return mapping

    def get_candidate_cycle_by_match_id(
        self, match_id: str
    ) -> Optional[tuple[str, CandidateCycle]]:
        row = (
            self.db.query(CandidateMatch)
            .filter(CandidateMatch.match_id == match_id)
            .first()
        )
        if row is None:
            return None
        return row.match_id, _deserialize_cycle_row(row)

    def list_candidate_cycles_for_user(
        self, user_id: str
    ) -> list[tuple[str, CandidateCycle]]:
        dismissed_hashes = {
            r[0]
            for r in self.db.query(DismissedMatch.cycle_hash)
            .filter(DismissedMatch.user_id == user_id)
            .all()
        }
        rows = (
            self.db.query(CandidateMatch)
            .order_by(CandidateMatch.compatibility_score.desc())
            .all()
        )
        results: list[tuple[str, CandidateCycle]] = []
        for row in rows:
            if user_id in row.participant_ids and row.cycle_hash not in dismissed_hashes:
                results.append((row.match_id, _deserialize_cycle_row(row)))
        return results

    def dismiss_cycle(self, user_id: str, match_id: str) -> bool:
        row = (
            self.db.query(CandidateMatch)
            .filter(CandidateMatch.match_id == match_id)
            .first()
        )
        if row is None or user_id not in row.participant_ids:
            return False
        existing = (
            self.db.query(DismissedMatch)
            .filter(
                DismissedMatch.user_id == user_id,
                DismissedMatch.cycle_hash == row.cycle_hash,
            )
            .first()
        )
        if existing is None:
            self.db.add(DismissedMatch(user_id=user_id, cycle_hash=row.cycle_hash))
            self.db.commit()
        return True

    def is_cycle_dismissed(self, user_id: str, cycle_hash: str) -> bool:
        return (
            self.db.query(DismissedMatch)
            .filter(
                DismissedMatch.user_id == user_id,
                DismissedMatch.cycle_hash == cycle_hash,
            )
            .first()
            is not None
        )

"""Integrated FastAPI tests for Member 3 using Member 2's real DB, JWT auth & models."""

from __future__ import annotations

from datetime import timedelta

from app.core.enums import (
    AccountStatus,
    AvailabilityStatus,
    ExchangeStatus,
    ExchangeType,
    ItemCategory,
    ItemCondition,
    LocationType,
    PreferenceType,
    ReservationStatus,
    VerificationStatus,
)
from app.database.base import utc_now
from app.models import (
    ExchangeCycle,
    Item,
    Notification,
    Reservation,
    User,
    UserLocation,
    WantedItem,
)
from tests.conftest import make_jwt


def _assert_no_raw_coordinates(obj: object) -> None:
    """Recursively verify raw GPS coordinates never leak in JSON responses."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert k.lower() not in {"latitude", "longitude", "lat", "lon", "lng"}, (
                f"Sensitive coordinate key '{k}' leaked in response!"
            )
            _assert_no_raw_coordinates(v)
    elif isinstance(obj, list):
        for item in obj:
            _assert_no_raw_coordinates(item)


def test_auth_required_on_member3_endpoints(test_env):
    client, _ = test_env
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/locations/discover").status_code == 401
    assert client.get("/api/v1/matching/cycles").status_code == 401


def test_location_discovery_radius_filters_and_privacy(test_env, seed_circle):
    client, SessionLocal = test_env
    seed_circle()
    you_headers = {"Authorization": f"Bearer {make_jwt('auth_you')}"}

    # Add a faraway user (> 30 km from Rushikonda) to verify radius filtering
    db = SessionLocal()
    try:
        far_user = User(
            user_id="usr_far",
            auth_user_id="auth_far",
            display_name="FarUser",
        )
        db.add(far_user)
        db.flush()
        far_loc = UserLocation(
            location_id="loc_far",
            user_id="usr_far",
            latitude=18.2500,
            longitude=83.8900,
            locality="Srikakulam",
            location_type=LocationType.REGISTERED.value,
        )
        db.add(far_loc)
        db.flush()
        far_user.registered_location_id = "loc_far"
        db.add(
            Item(
                item_id="item_far_cam",
                owner_id="usr_far",
                item_name="Film Camera",
                category_id=ItemCategory.ELECTRONICS.value,
                description="Vintage 35mm camera",
                condition=ItemCondition.GOOD.value,
                availability_status=AvailabilityStatus.AVAILABLE.value,
                verification_status=VerificationStatus.VERIFIED.value,
                declared_location_id="loc_far",
            )
        )
        db.commit()
    finally:
        db.close()

    # Manual locality lookup (Rushikonda)
    lookup = client.get("/api/v1/locations/lookup", params={"q": "Rushikonda"}, headers=you_headers)
    assert lookup.status_code == 200
    assert lookup.json()["resolved_locality"] == "Rushikonda"
    _assert_no_raw_coordinates(lookup.json())

    # Set GPS search context
    set_loc = client.post(
        "/api/v1/locations/search-context",
        json={"mode": "gps", "latitude": 17.7815, "longitude": 83.3770},
        headers=you_headers,
    )
    assert set_loc.status_code == 200
    _assert_no_raw_coordinates(set_loc.json())

    # Invalid coordinates rejected
    bad_loc = client.post(
        "/api/v1/locations/search-context",
        json={"mode": "gps", "latitude": 120.0, "longitude": 83.3},
        headers=you_headers,
    )
    assert bad_loc.status_code == 422

    # Default 20 km discovery excludes far user & excludes own headphones
    disc20 = client.get("/api/v1/locations/discover", headers=you_headers)
    assert disc20.status_code == 200
    data20 = disc20.json()
    _assert_no_raw_coordinates(data20)
    names20 = {item["item_name"] for item in data20["items"]}
    assert "Steel Bottle" in names20
    assert "Atomic Habits" in names20
    assert "Film Camera" not in names20
    assert "Wireless Headphones" not in names20

    # Shrink radius to 4 km -> MVP Colony (Atomic Habits ~6.4 km) excluded, Madhurawada (~3.2 km) stays
    disc4 = client.get("/api/v1/locations/discover", params={"radius_km": 4}, headers=you_headers)
    assert disc4.status_code == 200
    names4 = {item["item_name"] for item in disc4.json()["items"]}
    assert "Steel Bottle" in names4
    assert "Atomic Habits" not in names4


def test_matching_lifecycle_dismiss_and_reservation_revalidation(test_env, seed_circle):
    client, SessionLocal = test_env
    seed_circle()
    you_headers = {"Authorization": f"Bearer {make_jwt('auth_you')}"}
    rohan_headers = {"Authorization": f"Bearer {make_jwt('auth_rohan')}"}

    # Add wanted preferences closing the 3-way loop:
    # You (Headphones) -> Meera (Book) -> Kabir (Bottle) -> You
    db = SessionLocal()
    try:
        db.add_all(
            [
                WantedItem(
                    item_id="item_headphones",
                    preferred_item_name="Atomic Habits",
                    preferred_category=ItemCategory.BOOKS.value,
                    preference_type=PreferenceType.SPECIFIC_ITEM.value,
                    target_item_id="item_book",
                ),
                WantedItem(
                    item_id="item_bottle",
                    preferred_item_name="Wireless Headphones",
                    preferred_category=ItemCategory.ELECTRONICS.value,
                    preference_type=PreferenceType.SPECIFIC_ITEM.value,
                    target_item_id="item_headphones",
                ),
                WantedItem(
                    item_id="item_book",
                    preferred_item_name="Steel Bottle",
                    preferred_category=ItemCategory.OTHER.value,
                    preference_type=PreferenceType.SPECIFIC_ITEM.value,
                    target_item_id="item_bottle",
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    gen = client.post("/api/v1/matching/generate", headers=you_headers)
    assert gen.status_code == 200
    body = gen.json()
    _assert_no_raw_coordinates(body)
    assert body["total"] == 1
    cycle = body["cycles"][0]
    assert cycle["exchange_type"] == "three_way"
    assert cycle["participant_count"] == 3
    match_id = cycle["match_id"]

    # Non-participant Rohan cannot view candidate circle details
    assert client.get(f"/api/v1/matching/cycles/{match_id}", headers=rohan_headers).status_code == 403

    # Participant You can inspect details & pre-reservation validation succeeds
    assert client.get(f"/api/v1/matching/cycles/{match_id}", headers=you_headers).status_code == 200
    val_ok = client.post("/api/v1/matching/validate", json={"match_id": match_id}, headers=you_headers)
    assert val_ok.status_code == 200
    assert val_ok.json()["is_valid"] is True

    # Simulate an active Reservation on Kabir's Steel Bottle in ex_1043
    db = SessionLocal()
    try:
        db.add(
            Reservation(
                exchange_id="ex_1043",
                item_id="item_bottle",
                owner_id="usr_kabir",
                reservation_status=ReservationStatus.ACTIVE.value,
                expires_at=utc_now() + timedelta(hours=48),
            )
        )
        db.commit()
    finally:
        db.close()

    val_fail = client.post("/api/v1/matching/validate", json={"match_id": match_id}, headers=you_headers)
    assert val_fail.status_code == 200
    assert val_fail.json()["is_valid"] is False
    assert any("Steel Bottle" in r for r in val_fail.json()["invalid_reasons"])

    # Dismiss suggestion hides it from user_you
    dismiss = client.post(f"/api/v1/matching/cycles/{match_id}/dismiss", headers=you_headers)
    assert dismiss.status_code == 200
    after_dismiss = client.get("/api/v1/matching/cycles", headers=you_headers)
    assert all(c["match_id"] != match_id for c in after_dismiss.json()["cycles"])


def test_wishlist_new_listing_alerts_persist_notifications(test_env, seed_circle):
    client, SessionLocal = test_env
    seed_circle()
    you_headers = {"Authorization": f"Bearer {make_jwt('auth_you')}"}

    db = SessionLocal()
    try:
        # You's Headphones wants Atomic Habits (Books)
        db.add(
            WantedItem(
                item_id="item_headphones",
                preferred_item_name="Atomic Habits",
                preferred_category=ItemCategory.BOOKS.value,
                preference_type=PreferenceType.SPECIFIC_ITEM.value,
                target_item_id="item_book",
            )
        )
        db.commit()
    finally:
        db.close()

    resp = client.post("/api/v1/matching/alerts/check-listing/item_book", headers=you_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "usr_you" in data["notified_user_ids"]

    db = SessionLocal()
    try:
        notif = (
            db.query(Notification)
            .filter(
                Notification.user_id == "usr_you",
                Notification.notification_type == "new_compatible_item",
            )
            .first()
        )
        assert notif is not None
        assert "Atomic Habits" in notif.content
    finally:
        db.close()

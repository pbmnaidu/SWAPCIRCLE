"""Location discovery and geocoding service (Section 6).

Integrates with Member 2's `UserLocation`, `Item`, `User`, and `PlatformConfig` tables,
while supporting PostGIS ST_DWithin/ST_Distance semantics and strict GPS coordinate privacy.
"""

from __future__ import annotations

from typing import Optional

import httpx
from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import SwapCircleError
from app.schemas.location import (
    DiscoveredItemOut,
    DiscoveryResponse,
    ManualLookupResponse,
    PublicOwnerSummary,
    SearchLocationRequest,
    SearchLocationResponse,
)
from app.services import _engine as _  # noqa: F401
from app.services.sqlalchemy_matching_repo import SqlAlchemyMatchingRepository
from graph_builder import are_users_blocked, is_item_eligible
from location import (
    ALLOWED_RADIUS_OPTIONS_KM,
    haversine_km,
    sanitize_distance_km,
    validate_coordinates,
)
from models import Coordinates

# Offline-safe locality coordinates for development, testing & seeded demo areas.
_LOCAL_LOCALITY_DIRECTORY: dict[str, tuple[Coordinates, str]] = {
    "indiranagar": (Coordinates(12.9716, 77.6412), "Indiranagar, Bengaluru"),
    "indiranagar, bengaluru": (Coordinates(12.9716, 77.6412), "Indiranagar, Bengaluru"),
    "koramangala": (Coordinates(12.9352, 77.6245), "Koramangala, Bengaluru"),
    "koramangala, bengaluru": (Coordinates(12.9352, 77.6245), "Koramangala, Bengaluru"),
    "whitefield": (Coordinates(12.9698, 77.7499), "Whitefield, Bengaluru"),
    "whitefield, bengaluru": (Coordinates(12.9698, 77.7499), "Whitefield, Bengaluru"),
    "hebbal": (Coordinates(13.0358, 77.5970), "Hebbal, Bengaluru"),
    "hebbal, bengaluru": (Coordinates(13.0358, 77.5970), "Hebbal, Bengaluru"),
    "rushikonda": (Coordinates(17.7815, 83.3770), "Rushikonda"),
    "madhurawada": (Coordinates(17.7680, 83.3500), "Madhurawada"),
    "mvp colony": (Coordinates(17.7420, 83.3320), "MVP Colony"),
    "lawson's bay": (Coordinates(17.7550, 83.3400), "Lawson's Bay"),
}


class LocationService:
    """Coordinates search location updates and spatial nearby item discovery."""

    def __init__(self, repo: SqlAlchemyMatchingRepository) -> None:
        self.repo = repo
        self.settings = get_settings()

    def _default_radius_km(self) -> float:
        val = self.repo.get_platform_rule(
            "default_search_radius_km", self.settings.default_search_radius_km
        )
        return float(val)

    def geocode_locality(self, locality_query: str) -> tuple[Coordinates, str]:
        """Resolve a manual locality string into private internal coordinates."""
        cleaned = locality_query.strip().lower()
        if cleaned in _LOCAL_LOCALITY_DIRECTORY:
            return _LOCAL_LOCALITY_DIRECTORY[cleaned]

        for key, value in _LOCAL_LOCALITY_DIRECTORY.items():
            if cleaned in key:
                return value

        if self.settings.enable_live_geocoding:
            try:
                resp = httpx.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={"q": locality_query, "format": "json", "limit": 1},
                    headers={"User-Agent": self.settings.geocoding_user_agent},
                    timeout=self.settings.geocoding_timeout_sec,
                )
                resp.raise_for_status()
                results = resp.json()
                if results:
                    lat = float(results[0]["lat"])
                    lon = float(results[0]["lon"])
                    display = str(results[0].get("display_name", locality_query)).split(",")[0]
                    return validate_coordinates(lat, lon), display
            except httpx.HTTPError as exc:
                raise SwapCircleError(
                    code="GEOCODING_UNAVAILABLE",
                    message=f"Geocoding service temporarily unavailable: {exc}",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                ) from exc

        raise SwapCircleError(
            code="NOT_FOUND",
            message=(
                f"Could not resolve locality '{locality_query}'. "
                "Please select a recognized area or enable browser location."
            ),
            status_code=status.HTTP_404_NOT_FOUND,
        )

    def set_search_location(
        self, user_id: str, payload: SearchLocationRequest
    ) -> SearchLocationResponse:
        """Persist user's search location without exposing raw coordinates."""
        if payload.mode == "gps":
            try:
                coords = validate_coordinates(payload.latitude, payload.longitude)  # type: ignore[arg-type]
            except ValueError as exc:
                raise SwapCircleError(
                    code="VALIDATION_ERROR",
                    message=str(exc),
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                ) from exc
            general_locality = "Current selected area"
        else:
            coords, general_locality = self.geocode_locality(payload.locality_query or "")

        location_id = self.repo.save_search_location(user_id, coords, general_locality)
        return SearchLocationResponse(
            location_id=location_id,
            general_locality=general_locality,
            default_radius_km=self._default_radius_km(),
        )

    def lookup_manual_locality(self, query: str) -> ManualLookupResponse:
        """Validate a manual locality query and return public-safe locality text."""
        _, resolved_locality = self.geocode_locality(query)
        return ManualLookupResponse(
            query=query,
            resolved_locality=resolved_locality,
            supported_radii_km=list(ALLOWED_RADIUS_OPTIONS_KM),
        )

    def discover_nearby_items(
        self,
        user_id: str,
        radius_km: Optional[float] = None,
        category: Optional[str] = None,
        condition: Optional[str] = None,
        search_query: Optional[str] = None,
        page: int = 1,
        limit: int = 20,
    ) -> DiscoveryResponse:
        """Return nearby eligible items with approximate distances (never exact coordinates)."""
        effective_radius = radius_km if radius_km is not None else self._default_radius_km()
        if effective_radius <= 0 or effective_radius > 100.0:
            raise SwapCircleError(
                code="VALIDATION_ERROR",
                message="radius_km must be between 1 and 100.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        origin_context = self.repo.get_search_location(user_id)
        if origin_context is None:
            raise SwapCircleError(
                code="LOCATION_NOT_SET",
                message="Search location is not set. Provide GPS coordinates or select a locality first.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        origin_coords, search_locality = origin_context

        requester = self.repo.get_user(user_id)
        users_by_id = {u.user_id: u for u in self.repo.list_eligible_users()}
        eligible_items = self.repo.list_eligible_items()

        matched: list[tuple[float, DiscoveredItemOut]] = []
        q_norm = search_query.strip().lower() if search_query else None
        cat_norm = category.strip().lower() if category else None
        cond_norm = condition.strip().lower() if condition else None

        for item in eligible_items:
            if item.owner_id == user_id:
                continue
            owner = users_by_id.get(item.owner_id)
            if not is_item_eligible(item, owner) or owner is None or owner.location is None:
                continue
            if requester is not None and are_users_blocked(requester, owner):
                continue
            if cat_norm and item.category_id.lower() != cat_norm:
                continue
            if cond_norm and item.condition.value.lower() != cond_norm:
                continue
            if q_norm and (
                q_norm not in item.item_name.lower() and q_norm not in item.description.lower()
            ):
                continue

            exact_km = haversine_km(origin_coords, owner.location)
            if exact_km > effective_radius:
                continue

            approx_km = sanitize_distance_km(exact_km) or 1.0
            matched.append(
                (
                    exact_km,
                    DiscoveredItemOut(
                        item_id=item.item_id,
                        item_name=item.item_name,
                        category=item.category_id,
                        description=item.description,
                        condition=item.condition.value,
                        defects=item.defects,
                        verification_status=item.verification_status.value,
                        availability_status=item.availability_status.value,
                        general_locality=owner.general_locality,
                        approximate_distance_km=approx_km,
                        owner=PublicOwnerSummary(
                            user_id=owner.user_id,
                            display_name=owner.display_name,
                            avg_rating=owner.avg_rating,
                            review_count=owner.review_count,
                        ),
                    ),
                )
            )

        matched.sort(key=lambda pair: (pair[0], pair[1].item_name))
        total = len(matched)
        start = (page - 1) * limit
        end = start + limit
        page_items = [item_out for _, item_out in matched[start:end]]

        return DiscoveryResponse(
            search_locality=search_locality,
            radius_km=effective_radius,
            supported_radii_km=list(ALLOWED_RADIUS_OPTIONS_KM),
            total=total,
            page=page,
            limit=limit,
            items=page_items,
        )

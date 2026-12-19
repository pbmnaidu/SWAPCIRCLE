# SwapCircle Shared API Contracts (`v1`)

Base URL prefix: `/api/v1` (M2 & M3) and `/api` / `/ws` (M4)  
Authentication: `Authorization: Bearer <supabase_access_token>`  
Source of truth: [SWAPCIRCLE_doc.docx](../SWAPCIRCLE_doc.docx) and [SwapCircle Three-Way Exchange.pdf](../SwapCircle%20Three-Way%20Exchange.pdf).

---

## 1. Standard Error Response Envelope (M2 / M3)
```json
{
  "error": {
    "code": "RESERVATION_CONFLICT",
    "message": "One or more items are already reserved in another exchange.",
    "details": {}
  }
}
```

## 2. Canonical Status & Classification Enums
- **Item Categories:** `electronics`, `books`, `furniture`, `clothing_accessories`, `sports_equipment`, `stationery`, `home_appliances`, `musical_instruments`, `other`
- **Item Condition:** `new`, `like_new`, `good`, `fair`, `usable_with_defects`
- **Availability Status:** `available`, `unavailable`, `exchanged`, `removed`
- **Verification Status:** `pending`, `verified`, `failed`, `requires_manual_review`
- **Exchange Status (10-state lifecycle):** `proposed`, `awaiting_participant_acceptance`, `awaiting_owner_availability_confirmation`, `reserved`, `ready_for_handover`, `handover_in_progress`, `completed`, `cancelled`, `expired`, `disputed`
- **Reservation Status:** `active`, `released`, `expired`, `completed`

---

## 3. Member 2 – Core Auth, Users, Items, Geotag, Reservations & Admin (`/api/v1`)
- `GET /api/v1/health` – DB connectivity probe
- `POST /api/v1/auth/sync` – Idempotent Supabase Auth user sync
- `GET|PATCH /api/v1/users/me`, `PUT /api/v1/users/me/location`, `GET /api/v1/users/{user_id}/public`, `POST /api/v1/users/me/deactivate`
- `POST|GET /api/v1/items`, `GET /api/v1/items/mine`, `GET|PATCH|DELETE /api/v1/items/{item_id}`
- `PATCH /api/v1/items/{item_id}/availability`, `PUT /api/v1/items/{item_id}/wanted`
- `POST /api/v1/items/{item_id}/images`, `DELETE /api/v1/items/{item_id}/images/{image_id}`, `GET /api/v1/items/{item_id}/ownership-history`
- `POST /api/v1/reservations/validate`, `POST /api/v1/reservations`, `GET /api/v1/reservations/{exchange_id}`, `POST /api/v1/reservations/{exchange_id}/release`
- `POST /api/v1/internal/jobs/expire-reservations` (`X-Cron-Secret`)
- `GET /api/v1/admin/stats`, `GET /api/v1/admin/users`, `PATCH /api/v1/admin/users/{user_id}/status`, `GET /api/v1/admin/listings/pending-review`, `GET /api/v1/admin/verifications/{verification_id}/evidence`, `PATCH /api/v1/admin/listings/{item_id}/moderate`, `GET /api/v1/admin/exchanges`, `GET /api/v1/admin/reservations`, `GET /api/v1/admin/audit-logs`, `GET|PUT /api/v1/admin/config`

---

## 4. Member 3 – Location Discovery & Graph-Based Matching (`/api/v1`)
- `POST /api/v1/locations/search-context` – Store browser GPS (`gps`) or manual area (`manual`), returns general locality only
- `GET /api/v1/locations/lookup?q=<locality>` – Manual locality lookup
- `GET /api/v1/locations/discover?radius_km=20&category=&condition=&q=&page=1&limit=20` – Nearby eligible items (`approximate_distance_km` & `general_locality` only; **never** raw `latitude`/`longitude`)
- `POST /api/v1/matching/generate` – Build item-level NetworkX graph & detect 2-person, mandatory 3-person, and bounded 4+ person cycles
- `GET /api/v1/matching/cycles` – Retrieve ranked non-dismissed candidate cycles
- `GET /api/v1/matching/cycles/{match_id}` – Cycle hop details & explainable score breakdown
- `POST /api/v1/matching/cycles/{match_id}/dismiss` – Dismiss suggestion (`Not this one`)
- `POST /api/v1/matching/validate` – Pre-reservation revalidation against live availability/reservations
- `POST /api/v1/matching/alerts/check-listing/{item_id}` – Trigger non-reserving `new_compatible_item` wishlist notifications (also invoked automatically upon geotag verification in `items.py`)

---

## 5. Member 4 – Exchange Lifecycle, Chat, Notifications, Reviews & Disputes
- `POST /api/exchanges/proposals`, `GET /api/exchanges/{exchange_id}`
- `POST /api/exchanges/{exchange_id}/accept|reject|confirm-availability|confirm-handover|confirm-receipt|cancel`
- `GET /api/exchanges/history/me`, `GET /api/exchanges/impact/summary`
- `GET /api/conversations`, `GET /api/conversations/{conversation_id}/messages`, `POST /api/conversations/{conversation_id}/attachments`
- `WS /ws/chat/{conversation_id}` & `WS /ws/notifications/{user_id}`
- `GET /api/notifications`, `PATCH /api/notifications/{notification_id}/read`, `PATCH /api/notifications/read-all`
- `POST /api/exchanges/{exchange_id}/reviews`, `GET /api/users/{user_id}/reviews`
- `POST /api/exchanges/{exchange_id}/disputes`, `POST /api/disputes/{dispute_id}/respond`, `POST /api/admin/disputes/{dispute_id}/decision`, `POST /api/misconduct/{misconduct_id}/appeal`, `POST /api/admin/appeals/{appeal_id}/decision`

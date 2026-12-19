# SwapCircle frontend

## Run locally

From the frontend directory, run `npm install` and `npm run dev`. Open the address printed by Vite.
Run `npm run build` to check TypeScript and produce a production build.

## Current scope

The interface runs as a local demonstration using React state and sample data. Changes reset when the page reloads. Navigation uses URL fragments so browser back and forward work.

- My items supports creating, editing, removing and changing availability for demo listings. Select at least two photos and enter wanted items and defect details. New listings remain unavailable until their simulated verification is reviewed and the owner enables availability.
- Discover filters sample listings by search, category, condition and distance. Locality selection records a label and does not calculate real distances.
- Circles offers two-, three- and four-person examples. Exchange actions simulate each participant separately. Reservation follows acceptance and availability confirmation. Receipt confirmation follows the corresponding handover.
- Activity contains demo notifications, reports, appeals and post-completion reviews.
- Profile and Admin preview provide local interface examples.

## Backend Integration Status

This repository combines all four team modules: Member 1 (`frontend/`), Member 2 (core FastAPI backend, auth, items, geotag, reservations, admin in `../backend`), Member 3 (`../matching-engine` and `/api/v1/locations/*`, `/api/v1/matching/*`), and Member 4 (exchange lifecycle, WebSockets, reviews, disputes in `../backend`).

When running Vite alongside FastAPI (`uvicorn app.main:app --port 8000`), `/api` and `/ws` proxy automatically to the backend (see `vite.config.ts` and `src/services/swapApi.ts`). Most workspace screens currently run interactive React demo state so all 9 tabs can be explored immediately; live API wiring is progressively connected via `src/services/swapApi.ts` and `../docs/api-contracts.md`.

## Manual checks

1. Create a listing with a category, condition, defects, wanted items and two photos. Verify it appears under My items.
2. Review the listing in Admin preview, then enable availability from My items.
3. Filter Discover by category, condition and distance.
4. Start a three-person circle. Accept each participant, confirm each owner's availability, and verify the reservation appears only after all confirmations.
5. Confirm handovers and corresponding receipts individually. Open Impact and submit a review in Activity.
6. Submit a demo report, review it in Admin preview, and submit an appeal in Activity.
7. Check the layout at narrow and wide viewport sizes.

# Farm CRM

Farms across the US and Canada on one map, with crop history, soil, weather, water, drought, farm records and
follow-up work. Every outside value shows its source and date. Where there is no real value, the app says "Not available".

- `frontend/`: React and MapLibre, built with Vite
- `backend/`: Python FastAPI and Postgres
- `vercel.json`: runs both as one Vercel project, with `/api/*` going to FastAPI ([Vercel Services](https://vercel.com/docs/services), in beta)

## Portals

| | Admin | Sales | Farmer |
|---|---|---|---|
| Farms | All | Farms staff added, and farms a farmer shares | Their own |
| Farmer's yields and soil tests | Yes | Only after the farmer turns sharing on | Their own |
| Owner names on the public map | Yes | Yes | No |
| Contacts, notes, visits, tasks | Shared with sales | Shared with admin | Private to them |
| Accounts, linking a farmer to a farm | Yes | No | No |

## Deploy on Vercel

1. Create a free Postgres database, for example on [Neon](https://neon.com), and copy its **pooled** connection string.
2. Import this repository in Vercel. `vercel.json` sets up both services.
3. Add the environment variables from `.env.example`. `DATABASE_URL` and `SETUP_KEY` are required.
4. Open the site and create the first admin with your `SETUP_KEY`. Tables are created on first use.

Vercel's free Hobby plan is for [personal or non-commercial use](https://vercel.com/terms). A business sales team needs
a paid plan or another host.

## Run it locally

```bash
cd backend && uv sync
DATABASE_URL=postgresql://... SETUP_KEY=dev uv run uvicorn main:app --reload --port 8000
cd frontend && npm install && npm run dev      # http://localhost:5173
```

Tests: `cd backend && TEST_DATABASE_URL=postgresql://.../farm_test uv run pytest`. They empty that database, so never
point it at real data. `uv run python scripts/check_sources.py` asks every public source about real places.

## Where the data comes from

| | United States | Canada |
|---|---|---|
| Boundaries | USDA field shapes; Montana and Wisconsin tax parcels | ParcelMap BC; elsewhere draw or upload |
| Owner of record | Montana, Wisconsin | Not published for free |
| Crop by year | USDA Crop Sequence Boundaries, 2018 to 2025 | AAFC Annual Crop Inventory, 2011 to 2025 |
| Average yields | USDA NASS, by county (free key) | Statistics Canada, by province |
| Soil | USDA SSURGO | Soil Landscapes of Canada (1:1M) |
| Weather | NASA POWER, National Weather Service | NASA POWER, Environment Canada stations |
| Wells | USGS | Saskatchewan; BC and Alberta by link only |
| Drought | US Drought Monitor, by county | Canadian Drought Monitor |

**A farm's own yield is not public anywhere.** It appears only when someone imports it, and is never filled in from an
average. Crop maps are satellite classifications and can be wrong for one field. Owner names are public tax records:
check the state's rules before using them for mailings.

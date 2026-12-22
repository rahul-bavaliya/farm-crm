# Farm CRM

Fields across the US and Canada on one map, with crop history, soil, weather, water, drought, farm records and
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
| Seeing the site as another role or person | Yes, without making changes | No | No |

An admin looking at a farmer's view sees that farmer's farms, but never their private contacts, notes and tasks.

## Planning and selling

"What to grow" adds up ten years of daily heat at the field (NASA POWER) and compares it with each crop's published need,
the first frost, the soil temperature a crop can be planted at, what is grown within 8 km, and the field's own history.
`backend/planning.py` holds the rules and `backend/cropdata.py` the published figures with their sources. A crop with no
published figure is shown as not checked, never estimated. "Crop life" turns the same heat into dates for each stage.

Prices are USDA Agricultural Prices and Statistics Canada table 32-10-0077-01, both free and without a key. Crop dates
follow a farmer's sharing choice. Sales are private to the person who enters them. Staff have a shared deals board.
The Profit tab works out margin and break-even from the farmer's own costs (`frontend/src/profit.ts`, tested with
`npm test`). It has no default costs. Official prices convert between tonnes and bushels only for crops whose bushel
weight the published tables agree on, so barley and oats are not converted. Saved plans are private to their author.

The look follows the device's light or dark setting until someone picks one. Photos, film and birdsong in
`frontend/public/media` are from Wikimedia Commons; `/#/credits` lists every author and licence, so update it with any change.

`/#/trust` tells anyone, signed in or not, where the data comes from, how it is used and who can see what.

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
| Crop map | USDA Cropland Data Layer 2025 | AAFC Annual Crop Inventory 2025 |
| Boundaries | USDA field shapes; Montana and Wisconsin tax parcels | Quarter sections in Alberta, Saskatchewan and Manitoba; ParcelMap BC; elsewhere draw or upload |
| Owner of record | Montana, Wisconsin | Not published for free |
| Crop by year | USDA Crop Sequence Boundaries, 2018 to 2025 | AAFC Annual Crop Inventory, 2011 to 2025 |
| Average yields | USDA NASS, by county (free key) | Statistics Canada, by province |
| Soil | USDA SSURGO | Soil Landscapes of Canada (1:1M) |
| Weather | NASA POWER, National Weather Service | NASA POWER, Environment Canada stations |
| Wells | USGS | Saskatchewan; BC and Alberta by link only |
| Drought | US Drought Monitor, by county | Canadian Drought Monitor |
| Planting dates | USDA usual dates by state (2010) | Soil temperature and heat only |
| Crop stages | Kansas State MF3740, Montana State MT200103 | Montana State MT200103, measured in Saskatchewan |
| Farm prices | USDA, by state | Statistics Canada, by province |

Nothing has to be saved first. Zoom in, click a field or quarter section, and its page asks the official sources.
Saving it as a farm adds contacts, notes, tasks and records. A quarter section is a legal land unit of about 160 acres,
not a farm or proof of ownership.

The Saskatchewan shapes come from a provincial heritage-screening service and the Manitoba ones from a Ducks Unlimited
Canada service. Both are public to read, but neither states reuse terms, so ask them before republishing the shapes.

**A farm's own yield is not public anywhere.** It appears only when someone imports it, and is never filled in from an
average. Crop maps are satellite classifications and can be wrong for one field. Owner names are public tax records:
check the state's rules before using them for mailings.

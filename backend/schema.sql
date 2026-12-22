CREATE TABLE IF NOT EXISTS users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email text NOT NULL UNIQUE,
  name text NOT NULL,
  password_hash text NOT NULL,
  role text NOT NULL CHECK (role IN ('admin','sales','farmer')),
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash text PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
  expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS login_failures (
  email text NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS login_failures_email ON login_failures (email, at);
CREATE TABLE IF NOT EXISTS farms (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  country text NOT NULL CHECK (country IN ('US','CA')),
  region text NOT NULL,
  county_name text,
  county_fips text,
  geometry jsonb NOT NULL,
  lat double precision NOT NULL,
  lon double precision NOT NULL,
  area_ha double precision NOT NULL,
  boundary_source text NOT NULL,
  boundary_url text,
  boundary_ref text,
  boundary_as_of text,
  boundary_retrieved_at timestamptz NOT NULL DEFAULT now(),
  owner_name text,
  owner_address text,
  owner_source text,
  owner_url text,
  owner_as_of text,
  owner_retrieved_at timestamptz,
  created_by uuid REFERENCES users ON DELETE SET NULL,
  created_by_staff boolean NOT NULL,
  farmer_id uuid REFERENCES users ON DELETE SET NULL,
  share_records boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS facts (
  farm_id uuid NOT NULL REFERENCES farms ON DELETE CASCADE,
  kind text NOT NULL,
  sections jsonb NOT NULL,
  fetched_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (farm_id, kind)
);
-- The same information for a public field or land parcel nobody has saved. ref is 'layer:feature id'.
CREATE TABLE IF NOT EXISTS public_places (
  ref text PRIMARY KEY,
  place jsonb NOT NULL,
  fetched_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public_facts (
  ref text NOT NULL REFERENCES public_places ON DELETE CASCADE,
  kind text NOT NULL,
  sections jsonb NOT NULL,
  fetched_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (ref, kind)
);
-- scope: 'staff' for admin and sales, or a farmer's user id for that farmer's own private entries
CREATE TABLE IF NOT EXISTS contacts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  scope text NOT NULL,
  farm_id uuid REFERENCES farms ON DELETE CASCADE,
  name text NOT NULL,
  relationship text,
  phone text,
  email text,
  created_by uuid REFERENCES users ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS activities (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  scope text NOT NULL,
  farm_id uuid REFERENCES farms ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('note','visit','call')),
  body text NOT NULL,
  happened_on date NOT NULL,
  created_by uuid REFERENCES users ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS tasks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  scope text NOT NULL,
  farm_id uuid REFERENCES farms ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('task','follow-up')),
  title text NOT NULL,
  due_on date,
  done_at timestamptz,
  assigned_to uuid REFERENCES users ON DELETE SET NULL,
  created_by uuid REFERENCES users ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS yield_records (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  farm_id uuid NOT NULL REFERENCES farms ON DELETE CASCADE,
  year int NOT NULL,
  crop text NOT NULL,
  area double precision,
  area_unit text,
  yield_value double precision NOT NULL,
  yield_unit text NOT NULL,
  source text NOT NULL,
  entered_by uuid REFERENCES users ON DELETE SET NULL,
  entered_by_staff boolean NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS soil_tests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  farm_id uuid NOT NULL REFERENCES farms ON DELETE CASCADE,
  sampled_on date NOT NULL,
  lab text NOT NULL,
  field text,
  depth text,
  ph double precision,
  organic_matter_pct double precision,
  nitrogen_ppm double precision,
  phosphorus_ppm double precision,
  potassium_ppm double precision,
  entered_by uuid REFERENCES users ON DELETE SET NULL,
  entered_by_staff boolean NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- Answers many fields share: climate per weather cell, nearby crops, prices per country or province.
CREATE TABLE IF NOT EXISTS shared_facts (
  key text PRIMARY KEY,
  data jsonb NOT NULL,
  fetched_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS crop_plans (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  farm_id uuid NOT NULL REFERENCES farms ON DELETE CASCADE,
  year int NOT NULL,
  crop text NOT NULL,
  area double precision,
  area_unit text,
  seeded_on date,
  harvested_on date,
  note text,
  entered_by uuid REFERENCES users ON DELETE SET NULL,
  entered_by_staff boolean NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
-- What a crop sold for is private to whoever entered it, like contacts and notes.
CREATE TABLE IF NOT EXISTS crop_sales (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  scope text NOT NULL,
  farm_id uuid NOT NULL REFERENCES farms ON DELETE CASCADE,
  crop text NOT NULL,
  sold_on date NOT NULL,
  quantity double precision NOT NULL,
  unit text NOT NULL,
  price double precision NOT NULL,
  currency text NOT NULL,
  buyer text,
  created_by uuid REFERENCES users ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS deals (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  farm_id uuid REFERENCES farms ON DELETE CASCADE,
  title text NOT NULL,
  stage text NOT NULL DEFAULT 'new' CHECK (stage IN ('new','talking','quoted','won','lost')),
  value double precision,
  currency text NOT NULL DEFAULT 'USD',
  close_on date,
  owner_id uuid REFERENCES users ON DELETE SET NULL,
  created_by uuid REFERENCES users ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  moved_at timestamptz NOT NULL DEFAULT now()
);
-- A farmer's own expected costs, yield and price. Private like sales. Costs are per acre or hectare, in area_unit.
CREATE TABLE IF NOT EXISTS budgets (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  scope text NOT NULL,
  farm_id uuid NOT NULL REFERENCES farms ON DELETE CASCADE,
  year int NOT NULL,
  crop text NOT NULL,
  area double precision NOT NULL,
  area_unit text NOT NULL,
  yield_value double precision NOT NULL,
  unit text NOT NULL,
  price double precision NOT NULL,
  currency text NOT NULL,
  costs jsonb NOT NULL,
  created_by uuid REFERENCES users ON DELETE SET NULL,
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (farm_id, scope, year, crop)
);

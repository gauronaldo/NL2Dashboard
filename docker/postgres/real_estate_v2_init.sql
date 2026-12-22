-- Canonical Vietnam Real Estate Schema (`real_estate_v2`)
-- Multi-table relational schema for nationwide Vietnam housing & land listings (63 provinces, North/Central/South).

BEGIN;

CREATE SCHEMA IF NOT EXISTS real_estate_v2;

CREATE TABLE IF NOT EXISTS real_estate_v2.regions (
    region_id text PRIMARY KEY,
    region_name text NOT NULL
);

CREATE TABLE IF NOT EXISTS real_estate_v2.provinces (
    province_id text PRIMARY KEY,
    region_id text NOT NULL REFERENCES real_estate_v2.regions(region_id),
    province_name text NOT NULL,
    sub_region text NOT NULL,
    market_tier text NOT NULL
);

CREATE TABLE IF NOT EXISTS real_estate_v2.districts (
    district_id text PRIMARY KEY,
    province_id text NOT NULL REFERENCES real_estate_v2.provinces(province_id),
    district_name text NOT NULL
);

CREATE TABLE IF NOT EXISTS real_estate_v2.property_types (
    property_type_id text PRIMARY KEY,
    property_type_name text NOT NULL,
    property_group text NOT NULL
);

CREATE TABLE IF NOT EXISTS real_estate_v2.projects (
    project_id text PRIMARY KEY,
    project_name text NOT NULL
);

CREATE TABLE IF NOT EXISTS real_estate_v2.listings (
    listing_id text PRIMARY KEY,
    district_id text NOT NULL REFERENCES real_estate_v2.districts(district_id),
    property_type_id text NOT NULL REFERENCES real_estate_v2.property_types(property_type_id),
    project_id text REFERENCES real_estate_v2.projects(project_id),
    ward_name text,
    street_name text,
    title text NOT NULL,
    published_at timestamp NOT NULL,
    published_date date NOT NULL,
    published_year integer NOT NULL,
    published_month text NOT NULL,
    published_quarter text NOT NULL,
    price_vnd numeric NOT NULL,
    price_million numeric NOT NULL,
    price_billion numeric NOT NULL,
    area_sqm numeric NOT NULL,
    price_per_sqm_million numeric NOT NULL,
    floor_count numeric,
    frontage_width_m numeric,
    house_depth_m numeric,
    road_width_m numeric,
    bedroom_count integer,
    bathroom_count integer,
    house_direction text,
    balcony_direction text,
    price_segment text NOT NULL,
    area_segment text NOT NULL,
    legal_status text NOT NULL,
    road_access_type text NOT NULL,
    is_owner_direct integer NOT NULL DEFAULT 0,
    has_car_access integer NOT NULL DEFAULT 0,
    has_legal_doc integer NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_re_v2_provinces_region_id ON real_estate_v2.provinces (region_id);
CREATE INDEX IF NOT EXISTS idx_re_v2_districts_province_id ON real_estate_v2.districts (province_id);
CREATE INDEX IF NOT EXISTS idx_re_v2_listings_district_id ON real_estate_v2.listings (district_id);
CREATE INDEX IF NOT EXISTS idx_re_v2_listings_property_type_id ON real_estate_v2.listings (property_type_id);
CREATE INDEX IF NOT EXISTS idx_re_v2_listings_project_id ON real_estate_v2.listings (project_id);
CREATE INDEX IF NOT EXISTS idx_re_v2_listings_published_month ON real_estate_v2.listings (published_month);
CREATE INDEX IF NOT EXISTS idx_re_v2_listings_published_quarter ON real_estate_v2.listings (published_quarter);
CREATE INDEX IF NOT EXISTS idx_re_v2_listings_price_segment ON real_estate_v2.listings (price_segment);
CREATE INDEX IF NOT EXISTS idx_re_v2_listings_legal_status ON real_estate_v2.listings (legal_status);
CREATE INDEX IF NOT EXISTS idx_re_v2_listings_road_access_type ON real_estate_v2.listings (road_access_type);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dashboard_reader') THEN
        GRANT USAGE ON SCHEMA real_estate_v2 TO dashboard_reader;
        GRANT SELECT ON ALL TABLES IN SCHEMA real_estate_v2 TO dashboard_reader;
        ALTER DEFAULT PRIVILEGES IN SCHEMA real_estate_v2 GRANT SELECT ON TABLES TO dashboard_reader;
    END IF;
END $$;

COMMIT;

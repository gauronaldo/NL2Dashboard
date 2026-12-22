"""ETL Adapter: Clean and load Vietnam Real Estate CSV (or deterministic demo sample)
into the Canonical Real Estate v2 Schema (`real_estate_v2`).

Usage:
    # 1. Preview cleaning & derived-column stats without writing to PostgreSQL:
    python scripts/seed_real_estate_v2.py --dry-run

    # 2. Load cleaned dataset into PostgreSQL (full or capped sample):
    python scripts/seed_real_estate_v2.py --input-csv data/raw/vietnam_real_estate.csv
    python scripts/seed_real_estate_v2.py --input-csv data/raw/vietnam_real_estate.csv --limit 250000

    # 3. Deterministic sample for CI / dev when full CSV is unavailable:
    python scripts/seed_real_estate_v2.py --demo-sample
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import math
import os
import random
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

import psycopg

csv.field_size_limit(min(sys.maxsize, 10 * 1024 * 1024))

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SQL_PATH = ROOT / "docker" / "postgres" / "real_estate_v2_init.sql"
DEFAULT_ADMIN_DSN = os.environ.get(
    "WAREHOUSE_ADMIN_DSN",
    "postgresql://postgres:local_seed_admin@127.0.0.1:15432/dashboard",
)

REGIONS: dict[str, str] = {
    "bac": "Miền Bắc",
    "trung": "Miền Trung",
    "nam": "Miền Nam",
}

SPECIAL_CITIES = {"Hà Nội", "Hồ Chí Minh"}
KEY_HUB_PROVINCES = {
    "Đà Nẵng",
    "Hải Phòng",
    "Cần Thơ",
    "Huế",
    "Khánh Hòa",
    "Bình Dương",
    "Đồng Nai",
    "Quảng Ninh",
    "Bà Rịa - Vũng Tàu",
    "Lâm Đồng",
}

# All 63 provinces mapped to (region_id, sub_region)
PROVINCE_METADATA: dict[str, tuple[str, str]] = {
    # Miền Bắc — Đồng bằng sông Hồng
    "Hà Nội": ("bac", "Đồng bằng sông Hồng"),
    "Hải Phòng": ("bac", "Đồng bằng sông Hồng"),
    "Bắc Ninh": ("bac", "Đồng bằng sông Hồng"),
    "Hà Nam": ("bac", "Đồng bằng sông Hồng"),
    "Hải Dương": ("bac", "Đồng bằng sông Hồng"),
    "Hưng Yên": ("bac", "Đồng bằng sông Hồng"),
    "Nam Định": ("bac", "Đồng bằng sông Hồng"),
    "Ninh Bình": ("bac", "Đồng bằng sông Hồng"),
    "Thái Bình": ("bac", "Đồng bằng sông Hồng"),
    "Vĩnh Phúc": ("bac", "Đồng bằng sông Hồng"),
    # Miền Bắc — Trung du & Miền núi phía Bắc
    "Bắc Giang": ("bac", "Trung du & Miền núi phía Bắc"),
    "Bắc Kạn": ("bac", "Trung du & Miền núi phía Bắc"),
    "Cao Bằng": ("bac", "Trung du & Miền núi phía Bắc"),
    "Điện Biên": ("bac", "Trung du & Miền núi phía Bắc"),
    "Hà Giang": ("bac", "Trung du & Miền núi phía Bắc"),
    "Hòa Bình": ("bac", "Trung du & Miền núi phía Bắc"),
    "Lai Châu": ("bac", "Trung du & Miền núi phía Bắc"),
    "Lạng Sơn": ("bac", "Trung du & Miền núi phía Bắc"),
    "Lào Cai": ("bac", "Trung du & Miền núi phía Bắc"),
    "Phú Thọ": ("bac", "Trung du & Miền núi phía Bắc"),
    "Quảng Ninh": ("bac", "Trung du & Miền núi phía Bắc"),
    "Sơn La": ("bac", "Trung du & Miền núi phía Bắc"),
    "Thái Nguyên": ("bac", "Trung du & Miền núi phía Bắc"),
    "Tuyên Quang": ("bac", "Trung du & Miền núi phía Bắc"),
    "Yên Bái": ("bac", "Trung du & Miền núi phía Bắc"),
    # Miền Trung — Bắc Trung Bộ
    "Thanh Hóa": ("trung", "Bắc Trung Bộ"),
    "Nghệ An": ("trung", "Bắc Trung Bộ"),
    "Hà Tĩnh": ("trung", "Bắc Trung Bộ"),
    "Quảng Bình": ("trung", "Bắc Trung Bộ"),
    "Quảng Trị": ("trung", "Bắc Trung Bộ"),
    "Huế": ("trung", "Bắc Trung Bộ"),
    # Miền Trung — Duyên hải Nam Trung Bộ
    "Đà Nẵng": ("trung", "Duyên hải Nam Trung Bộ"),
    "Quảng Nam": ("trung", "Duyên hải Nam Trung Bộ"),
    "Quảng Ngãi": ("trung", "Duyên hải Nam Trung Bộ"),
    "Bình Định": ("trung", "Duyên hải Nam Trung Bộ"),
    "Phú Yên": ("trung", "Duyên hải Nam Trung Bộ"),
    "Khánh Hòa": ("trung", "Duyên hải Nam Trung Bộ"),
    "Ninh Thuận": ("trung", "Duyên hải Nam Trung Bộ"),
    "Bình Thuận": ("trung", "Duyên hải Nam Trung Bộ"),
    # Miền Trung — Tây Nguyên
    "Kon Tum": ("trung", "Tây Nguyên"),
    "Gia Lai": ("trung", "Tây Nguyên"),
    "Đắk Lắk": ("trung", "Tây Nguyên"),
    "Đắk Nông": ("trung", "Tây Nguyên"),
    "Lâm Đồng": ("trung", "Tây Nguyên"),
    # Miền Nam — Đông Nam Bộ
    "Hồ Chí Minh": ("nam", "Đông Nam Bộ"),
    "Bà Rịa - Vũng Tàu": ("nam", "Đông Nam Bộ"),
    "Bình Dương": ("nam", "Đông Nam Bộ"),
    "Bình Phước": ("nam", "Đông Nam Bộ"),
    "Đồng Nai": ("nam", "Đông Nam Bộ"),
    "Tây Ninh": ("nam", "Đông Nam Bộ"),
    # Miền Nam — Đồng bằng sông Cửu Long
    "An Giang": ("nam", "Đồng bằng sông Cửu Long"),
    "Bạc Liêu": ("nam", "Đồng bằng sông Cửu Long"),
    "Bến Tre": ("nam", "Đồng bằng sông Cửu Long"),
    "Cà Mau": ("nam", "Đồng bằng sông Cửu Long"),
    "Cần Thơ": ("nam", "Đồng bằng sông Cửu Long"),
    "Đồng Tháp": ("nam", "Đồng bằng sông Cửu Long"),
    "Hậu Giang": ("nam", "Đồng bằng sông Cửu Long"),
    "Kiên Giang": ("nam", "Đồng bằng sông Cửu Long"),
    "Long An": ("nam", "Đồng bằng sông Cửu Long"),
    "Sóc Trăng": ("nam", "Đồng bằng sông Cửu Long"),
    "Tiền Giang": ("nam", "Đồng bằng sông Cửu Long"),
    "Trà Vinh": ("nam", "Đồng bằng sông Cửu Long"),
    "Vĩnh Long": ("nam", "Đồng bằng sông Cửu Long"),
}

PROPERTY_GROUPS: dict[str, str] = {
    "Nhà": "Nhà ở gắn đất",
    "Biệt thự/Nhà liền kề": "Nhà ở gắn đất",
    "Căn hộ chung cư": "Chung cư",
    "Đất": "Đất nền",
    "Shophouse": "Thương mại",
}

DEMO_LOCATIONS: list[tuple[str, list[tuple[str, float]], float]] = [
    ("Hà Nội", [("Cầu Giấy", 1.15), ("Tây Hồ", 1.35), ("Hoàng Mai", 0.90), ("Đống Đa", 1.25), ("Hà Đông", 0.72)], 135.0),
    ("Hải Phòng", [("Ngô Quyền", 0.78), ("Hải An", 0.65)], 70.0),
    ("Đà Nẵng", [("Hải Châu", 1.30), ("Ngũ Hành Sơn", 1.12), ("Sơn Trà", 1.08), ("Liên Chiểu", 0.68)], 92.0),
    ("Khánh Hòa", [("Nha Trang", 1.05), ("Cam Lâm", 0.55)], 68.0),
    ("Huế", [("Thành phố Huế", 0.85), ("Hương Thủy", 0.52)], 48.0),
    ("Hồ Chí Minh", [("Quận 1", 1.95), ("Quận 7", 1.15), ("Bình Thạnh", 1.22), ("Thủ Đức", 0.96), ("Tân Bình", 1.10)], 150.0),
    ("Bình Dương", [("Thủ Dầu Một", 0.80), ("Dĩ An", 0.74)], 54.0),
    ("Cần Thơ", [("Ninh Kiều", 0.85), ("Cái Răng", 0.60)], 46.0),
]

DEMO_PROJECTS = [
    ("prj_demo_01", "Vinhomes Grand Park"),
    ("prj_demo_02", "Sun Urban City"),
    ("prj_demo_03", "FPT City Đà Nẵng"),
    ("prj_demo_04", "Vinhomes Smart City"),
    ("prj_demo_05", "Phú Mỹ Hưng"),
]

LISTING_COLUMNS = [
    "listing_id",
    "district_id",
    "property_type_id",
    "project_id",
    "ward_name",
    "street_name",
    "title",
    "published_at",
    "published_date",
    "published_year",
    "published_month",
    "published_quarter",
    "price_vnd",
    "price_million",
    "price_billion",
    "area_sqm",
    "price_per_sqm_million",
    "floor_count",
    "frontage_width_m",
    "house_depth_m",
    "road_width_m",
    "bedroom_count",
    "bathroom_count",
    "house_direction",
    "balcony_direction",
    "price_segment",
    "area_segment",
    "legal_status",
    "road_access_type",
    "is_owner_direct",
    "has_car_access",
    "has_legal_doc",
]


def _slugify(value: str) -> str:
    text = value.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "khac"


def _stable_id(prefix: str, value: str) -> str:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", value).strip()
    return cleaned or None


def _parse_float(value: str | None, min_val: float | None = None, max_val: float | None = None) -> float | None:
    if not value or not value.strip():
        return None
    try:
        num = float(value)
    except ValueError:
        return None
    if not math.isfinite(num):
        return None
    if min_val is not None and num < min_val:
        return None
    if max_val is not None and num > max_val:
        return None
    return num


def _parse_int(value: str | None, min_val: int | None = None, max_val: int | None = None) -> int | None:
    num = _parse_float(value)
    if num is None:
        return None
    rounded = int(round(num))
    if min_val is not None and rounded < min_val:
        return None
    if max_val is not None and rounded > max_val:
        return None
    return rounded


def _parse_published_at(value: str | None) -> datetime | None:
    if not value or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip())
    except ValueError:
        return None


def _market_tier(province_name: str) -> str:
    if province_name in SPECIAL_CITIES:
        return "Đô thị đặc biệt"
    if province_name in KEY_HUB_PROVINCES:
        return "Thành phố & Du lịch trọng điểm"
    return "Tỉnh thành khác"


def _price_segment(price_million: float) -> str:
    if price_million < 2000:
        return "Dưới 2 tỷ"
    if price_million < 5000:
        return "2 - 5 tỷ"
    if price_million < 10000:
        return "5 - 10 tỷ"
    if price_million < 30000:
        return "10 - 30 tỷ"
    return "Trên 30 tỷ"


def _area_segment(area_sqm: float) -> str:
    if area_sqm < 50:
        return "Dưới 50 m²"
    if area_sqm < 100:
        return "50 - 100 m²"
    if area_sqm < 200:
        return "100 - 200 m²"
    return "Trên 200 m²"


def _classify_text_attributes(
    title: str,
    description: str,
    property_type_name: str,
    road_width_m: float | None,
) -> tuple[str, int, str, int, int]:
    """Derive legal_status, has_legal_doc, road_access_type, has_car_access, is_owner_direct."""
    combined = f"{title} {description}".lower()

    if "sổ đỏ" in combined or "sổ hồng" in combined:
        legal_status = "Sổ đỏ / Sổ hồng"
        has_legal_doc = 1
    elif "hợp đồng mua bán" in combined or "hđmb" in combined:
        legal_status = "Hợp đồng mua bán"
        has_legal_doc = 1
    else:
        legal_status = "Chưa rõ"
        has_legal_doc = 0

    if "mặt tiền" in combined or "mặt phố" in combined or property_type_name == "Shophouse":
        road_access_type = "Mặt tiền / Mặt phố"
        has_car_access = 1
    elif "ô tô" in combined or "oto" in combined or (road_width_m is not None and road_width_m >= 3.5):
        road_access_type = "Ô tô vào"
        has_car_access = 1
    elif "ngõ" in combined or "hẻm" in combined:
        road_access_type = "Ngõ / Hẻm"
        has_car_access = 0
    else:
        road_access_type = "Khác"
        has_car_access = 0

    is_owner_direct = 1 if "chính chủ" in combined else 0
    return legal_status, has_legal_doc, road_access_type, has_car_access, is_owner_direct


def _copy_rows(cursor: psycopg.Cursor, table: str, columns: list[str], rows: list[tuple]) -> int:
    if not rows:
        return 0
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    for row in rows:
        writer.writerow(["" if val is None else val for val in row])
    buf.seek(0)
    cols_sql = ", ".join(columns)
    with cursor.copy(f"COPY real_estate_v2.{table} ({cols_sql}) FROM STDIN WITH (FORMAT csv, NULL '')") as copy:
        copy.write(buf.getvalue())
    return len(rows)


def _upsert_dimensions(
    cursor: psycopg.Cursor,
    table: str,
    columns: list[str],
    conflict_col: str,
    rows: list[tuple],
) -> None:
    if not rows:
        return
    placeholders = ", ".join(["%s"] * len(columns))
    cols_sql = ", ".join(columns)
    cursor.executemany(
        f"INSERT INTO real_estate_v2.{table} ({cols_sql}) VALUES ({placeholders}) ON CONFLICT ({conflict_col}) DO NOTHING",
        rows,
    )


def process_vietnam_real_estate_csv(
    input_csv: Path,
    conn: psycopg.Connection | None,
    min_price_million: float = 100.0,
    max_price_million: float = 500_000.0,
    min_area: float = 10.0,
    max_area: float = 50_000.0,
    min_ppsqm: float = 1.0,
    max_ppsqm: float = 1500.0,
    limit: int | None = None,
    batch_size: int = 25_000,
) -> dict[str, int]:
    """Stream, clean, enrich, and optionally load `vietnam_real_estate.csv` into `real_estate_v2`."""
    if not input_csv.exists():
        raise FileNotFoundError(f"CSV file not found: {input_csv}")

    stats = {
        "total_read": 0,
        "dropped_missing_or_bad_date": 0,
        "dropped_missing_price_or_area": 0,
        "dropped_outlier_price_area_ppsqm": 0,
        "listings_kept": 0,
        "provinces": 0,
        "districts": 0,
        "property_types": 0,
        "projects": 0,
    }

    seen_provinces: dict[str, tuple[str, str, str, str, str]] = {}
    seen_districts: dict[str, tuple[str, str, str]] = {}
    seen_property_types: dict[str, tuple[str, str, str]] = {}
    seen_projects: dict[str, tuple[str, str]] = {}

    pending_provinces: list[tuple] = []
    pending_districts: list[tuple] = []
    pending_property_types: list[tuple] = []
    pending_projects: list[tuple] = []
    pending_listings: list[tuple] = []

    if conn is not None:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE real_estate_v2.listings, real_estate_v2.projects, "
                "real_estate_v2.property_types, real_estate_v2.districts, "
                "real_estate_v2.provinces, real_estate_v2.regions CASCADE"
            )
            _copy_rows(cur, "regions", ["region_id", "region_name"], list(REGIONS.items()))

    def flush_batch() -> None:
        if conn is None or not pending_listings:
            pending_provinces.clear()
            pending_districts.clear()
            pending_property_types.clear()
            pending_projects.clear()
            pending_listings.clear()
            return
        with conn.cursor() as cur:
            _upsert_dimensions(
                cur,
                "provinces",
                ["province_id", "region_id", "province_name", "sub_region", "market_tier"],
                "province_id",
                pending_provinces,
            )
            _upsert_dimensions(
                cur,
                "districts",
                ["district_id", "province_id", "district_name"],
                "district_id",
                pending_districts,
            )
            _upsert_dimensions(
                cur,
                "property_types",
                ["property_type_id", "property_type_name", "property_group"],
                "property_type_id",
                pending_property_types,
            )
            _upsert_dimensions(
                cur,
                "projects",
                ["project_id", "project_name"],
                "project_id",
                pending_projects,
            )
            _copy_rows(cur, "listings", LISTING_COLUMNS, pending_listings)
        conn.commit()
        pending_provinces.clear()
        pending_districts.clear()
        pending_property_types.clear()
        pending_projects.clear()
        pending_listings.clear()

    with input_csv.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row_idx, row in enumerate(reader, start=1):
            stats["total_read"] += 1

            province_name = _clean_text(row.get("province_name"))
            property_type_name = _clean_text(row.get("property_type_name")) or "Khác"
            published_dt = _parse_published_at(row.get("published_at"))
            if not province_name or published_dt is None:
                stats["dropped_missing_or_bad_date"] += 1
                continue

            price_vnd = _parse_float(row.get("price"), min_val=1.0)
            area_sqm = _parse_float(row.get("area"), min_val=0.1)
            if price_vnd is None or area_sqm is None:
                stats["dropped_missing_price_or_area"] += 1
                continue

            price_million = price_vnd / 1_000_000.0
            ppsqm = price_million / area_sqm
            if not (
                min_price_million <= price_million <= max_price_million
                and min_area <= area_sqm <= max_area
                and min_ppsqm <= ppsqm <= max_ppsqm
            ):
                stats["dropped_outlier_price_area_ppsqm"] += 1
                continue

            province_id = _slugify(province_name)
            if province_id not in seen_provinces:
                region_id, sub_region = PROVINCE_METADATA.get(province_name, ("bac", "Khác"))
                prov_rec = (province_id, region_id, province_name, sub_region, _market_tier(province_name))
                seen_provinces[province_id] = prov_rec
                pending_provinces.append(prov_rec)

            district_name = _clean_text(row.get("district_name")) or "Chưa rõ quận/huyện"
            district_id = f"{province_id}::{_slugify(district_name)}"
            if district_id in seen_districts and seen_districts[district_id][2] != district_name:
                district_id = _stable_id(f"{province_id}::d", district_name)
            if district_id not in seen_districts:
                dist_rec = (district_id, province_id, district_name)
                seen_districts[district_id] = dist_rec
                pending_districts.append(dist_rec)

            property_type_id = _slugify(property_type_name)
            if property_type_id not in seen_property_types:
                pt_rec = (
                    property_type_id,
                    property_type_name,
                    PROPERTY_GROUPS.get(property_type_name, "Khác"),
                )
                seen_property_types[property_type_id] = pt_rec
                pending_property_types.append(pt_rec)

            project_name = _clean_text(row.get("project_name"))
            project_id: str | None = None
            if project_name:
                project_id = _stable_id("prj", project_name)
                if project_id not in seen_projects:
                    prj_rec = (project_id, project_name)
                    seen_projects[project_id] = prj_rec
                    pending_projects.append(prj_rec)

            title = _clean_text(row.get("name")) or f"{property_type_name} tại {district_name}, {province_name}"
            description = row.get("description") or ""

            floor_count = _parse_float(row.get("floor_count"), min_val=1.0, max_val=60.0)
            frontage_width_m = _parse_float(row.get("frontage_width"), min_val=1.0, max_val=200.0)
            house_depth_m = _parse_float(row.get("house_depth"), min_val=1.0, max_val=500.0)
            road_width_m = _parse_float(row.get("road_width"), min_val=0.5, max_val=120.0)
            bedroom_count = _parse_int(row.get("bedroom_count"), min_val=1, max_val=30)
            bathroom_count = _parse_int(row.get("bathroom_count"), min_val=1, max_val=30)

            legal_status, has_legal_doc, road_access_type, has_car_access, is_owner_direct = (
                _classify_text_attributes(title, description, property_type_name, road_width_m)
            )

            quarter = f"Q{(published_dt.month - 1) // 3 + 1}"
            pending_listings.append((
                f"vnre_{row_idx:07d}",
                district_id,
                property_type_id,
                project_id,
                _clean_text(row.get("ward_name")),
                _clean_text(row.get("street_name")),
                title[:500],
                published_dt.isoformat(sep=" "),
                published_dt.date().isoformat(),
                published_dt.year,
                published_dt.strftime("%Y-%m"),
                quarter,
                round(price_vnd, 0),
                round(price_million, 2),
                round(price_million / 1000.0, 4),
                round(area_sqm, 2),
                round(ppsqm, 2),
                round(floor_count, 1) if floor_count is not None else None,
                round(frontage_width_m, 2) if frontage_width_m is not None else None,
                round(house_depth_m, 2) if house_depth_m is not None else None,
                round(road_width_m, 2) if road_width_m is not None else None,
                bedroom_count,
                bathroom_count,
                _clean_text(row.get("house_direction")),
                _clean_text(row.get("balcony_direction")),
                _price_segment(price_million),
                _area_segment(area_sqm),
                legal_status,
                road_access_type,
                is_owner_direct,
                has_car_access,
                has_legal_doc,
            ))
            stats["listings_kept"] += 1

            if len(pending_listings) >= batch_size:
                flush_batch()
            if limit is not None and stats["listings_kept"] >= limit:
                break

    flush_batch()

    stats["provinces"] = len(seen_provinces)
    stats["districts"] = len(seen_districts)
    stats["property_types"] = len(seen_property_types)
    stats["projects"] = len(seen_projects)

    if conn is not None:
        with conn.cursor() as cur:
            cur.execute(
                "ANALYZE real_estate_v2.regions; ANALYZE real_estate_v2.provinces; "
                "ANALYZE real_estate_v2.districts; ANALYZE real_estate_v2.property_types; "
                "ANALYZE real_estate_v2.projects; ANALYZE real_estate_v2.listings;"
            )
        conn.commit()

    return stats


def seed_demo_real_estate_v2_sample(conn: psycopg.Connection, listing_count: int = 1200) -> dict[str, int]:
    """Deterministic multi-region Vietnam real estate sample for CI and local dev."""
    rng = random.Random(1492026)

    province_rows: list[tuple[str, str, str, str, str]] = []
    district_rows: list[tuple[str, str, str]] = []
    district_choices: list[tuple[str, str, str, float]] = []
    for province_name, districts, base_ppsqm in DEMO_LOCATIONS:
        province_id = _slugify(province_name)
        region_id, sub_region = PROVINCE_METADATA[province_name]
        province_rows.append((province_id, region_id, province_name, sub_region, _market_tier(province_name)))
        for district_name, multiplier in districts:
            district_id = f"{province_id}::{_slugify(district_name)}"
            district_rows.append((district_id, province_id, district_name))
            district_choices.append((district_id, province_name, district_name, base_ppsqm * multiplier))

    property_types = list(PROPERTY_GROUPS.items())
    pt_rows = [(_slugify(name), name, group) for name, group in property_types]

    months = [6, 7, 8, 9, 10, 11, 12]
    month_weights = [0.10, 0.14, 0.14, 0.14, 0.16, 0.15, 0.17]
    directions = ["Đông Nam", "Nam", "Đông", "Tây Bắc", None]

    listing_rows: list[tuple] = []
    for i in range(listing_count):
        district_id, province_name, district_name, base_ppsqm = rng.choice(district_choices)
        pt_name, _ = rng.choices(property_types, weights=[0.46, 0.24, 0.21, 0.07, 0.02], k=1)[0]
        pt_id = _slugify(pt_name)
        project_id = rng.choice(DEMO_PROJECTS)[0] if (pt_name == "Căn hộ chung cư" or rng.random() < 0.22) else None

        month = rng.choices(months, weights=month_weights, k=1)[0]
        day = rng.randint(1, 28)
        published_dt = datetime(2025, month, day, rng.randint(8, 21), rng.randint(0, 59))
        quarter = f"Q{(month - 1) // 3 + 1}"

        area_sqm = round(
            rng.uniform(48.0, 115.0) if pt_name == "Căn hộ chung cư" else rng.uniform(35.0, 220.0),
            2,
        )
        pt_factor = {"Shophouse": 1.35, "Biệt thự/Nhà liền kề": 1.25, "Nhà": 1.0, "Căn hộ chung cư": 0.65, "Đất": 0.70}[pt_name]
        ppsqm = round(max(12.0, base_ppsqm * pt_factor * rng.uniform(0.82, 1.18)), 2)
        price_million = round(ppsqm * area_sqm, 2)
        price_vnd = round(price_million * 1_000_000.0, 0)
        price_billion = round(price_million / 1000.0, 4)

        has_legal_doc = 1 if rng.random() < 0.72 else 0
        legal_status = "Sổ đỏ / Sổ hồng" if has_legal_doc else ("Hợp đồng mua bán" if pt_name == "Căn hộ chung cư" else "Chưa rõ")
        if legal_status == "Hợp đồng mua bán":
            has_legal_doc = 1

        if pt_name == "Shophouse" or rng.random() < 0.35:
            road_access_type = "Mặt tiền / Mặt phố"
            has_car_access = 1
            road_width = round(rng.uniform(6.0, 18.0), 1)
        elif rng.random() < 0.55:
            road_access_type = "Ô tô vào"
            has_car_access = 1
            road_width = round(rng.uniform(4.0, 6.0), 1)
        else:
            road_access_type = "Ngõ / Hẻm"
            has_car_access = 0
            road_width = round(rng.uniform(2.0, 3.2), 1)

        is_owner_direct = 1 if rng.random() < 0.30 else 0
        floors = round(rng.uniform(2.0, 5.0), 0) if pt_name in ("Nhà", "Biệt thự/Nhà liền kề", "Shophouse") else None
        bedrooms = rng.randint(2, 5) if pt_name != "Đất" else None
        bathrooms = rng.randint(1, 4) if pt_name != "Đất" else None

        listing_rows.append((
            f"re_v2_demo_{i+1:05d}",
            district_id,
            pt_id,
            project_id,
            f"Phường {(i % 10) + 1}",
            f"Đường số {(i % 25) + 1}",
            f"{pt_name} tại {district_name}, {province_name}",
            published_dt.isoformat(sep=" "),
            published_dt.date().isoformat(),
            2025,
            published_dt.strftime("%Y-%m"),
            quarter,
            price_vnd,
            price_million,
            price_billion,
            area_sqm,
            ppsqm,
            floors,
            round(rng.uniform(4.0, 8.5), 1) if pt_name != "Căn hộ chung cư" else None,
            round(rng.uniform(10.0, 22.0), 1) if pt_name != "Căn hộ chung cư" else None,
            road_width,
            bedrooms,
            bathrooms,
            rng.choice(directions),
            rng.choice(directions),
            _price_segment(price_million),
            _area_segment(area_sqm),
            legal_status,
            road_access_type,
            is_owner_direct,
            has_car_access,
            has_legal_doc,
        ))

    with conn.cursor() as cur:
        cur.execute(
            "TRUNCATE real_estate_v2.listings, real_estate_v2.projects, "
            "real_estate_v2.property_types, real_estate_v2.districts, "
            "real_estate_v2.provinces, real_estate_v2.regions CASCADE"
        )
        counts = {
            "regions": _copy_rows(cur, "regions", ["region_id", "region_name"], list(REGIONS.items())),
            "provinces": _copy_rows(cur, "provinces", ["province_id", "region_id", "province_name", "sub_region", "market_tier"], province_rows),
            "districts": _copy_rows(cur, "districts", ["district_id", "province_id", "district_name"], district_rows),
            "property_types": _copy_rows(cur, "property_types", ["property_type_id", "property_type_name", "property_group"], pt_rows),
            "projects": _copy_rows(cur, "projects", ["project_id", "project_name"], DEMO_PROJECTS),
            "listings": _copy_rows(cur, "listings", LISTING_COLUMNS, listing_rows),
        }
        cur.execute(
            "ANALYZE real_estate_v2.regions; ANALYZE real_estate_v2.provinces; "
            "ANALYZE real_estate_v2.districts; ANALYZE real_estate_v2.property_types; "
            "ANALYZE real_estate_v2.projects; ANALYZE real_estate_v2.listings;"
        )
    conn.commit()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean and seed Vietnam Real Estate v2 schema (`real_estate_v2`)")
    parser.add_argument("--dsn", default=DEFAULT_ADMIN_DSN, help="Admin PostgreSQL DSN")
    parser.add_argument(
        "--input-csv",
        type=Path,
        default=ROOT / "data" / "raw" / "vietnam_real_estate.csv",
        help="Path to vietnam_real_estate.csv",
    )
    parser.add_argument("--demo-sample", action="store_true", help="Seed deterministic multi-region sample without CSV")
    parser.add_argument("--listings", type=int, default=1200, help="Listing count for --demo-sample")
    parser.add_argument("--limit", type=int, default=None, help="Optional cap on cleaned listings to load from CSV")
    parser.add_argument("--min-price-million", type=float, default=100.0)
    parser.add_argument("--max-price-million", type=float, default=500_000.0)
    parser.add_argument("--min-area", type=float, default=10.0)
    parser.add_argument("--max-area", type=float, default=50_000.0)
    parser.add_argument("--min-ppsqm", type=float, default=1.0)
    parser.add_argument("--max-ppsqm", type=float, default=1500.0)
    parser.add_argument("--batch-size", type=int, default=25_000)
    parser.add_argument("--dry-run", action="store_true", help="Clean and count rows without touching PostgreSQL")
    args = parser.parse_args()

    if args.dry_run:
        stats = process_vietnam_real_estate_csv(
            input_csv=args.input_csv,
            conn=None,
            min_price_million=args.min_price_million,
            max_price_million=args.max_price_million,
            min_area=args.min_area,
            max_area=args.max_area,
            min_ppsqm=args.min_ppsqm,
            max_ppsqm=args.max_ppsqm,
            limit=args.limit,
            batch_size=args.batch_size,
        )
        print("Dry-run cleaning summary (`real_estate_v2`):", stats)
        return

    ddl = SCHEMA_SQL_PATH.read_text(encoding="utf-8")
    with psycopg.connect(args.dsn) as conn:
        conn.execute(ddl)
        conn.commit()
        if args.demo_sample:
            stats = seed_demo_real_estate_v2_sample(conn, listing_count=args.listings)
        else:
            stats = process_vietnam_real_estate_csv(
                input_csv=args.input_csv,
                conn=conn,
                min_price_million=args.min_price_million,
                max_price_million=args.max_price_million,
                min_area=args.min_area,
                max_area=args.max_area,
                min_ppsqm=args.min_ppsqm,
                max_ppsqm=args.max_ppsqm,
                limit=args.limit,
                batch_size=args.batch_size,
            )
    print("Seeded `real_estate_v2` schema:", stats)


if __name__ == "__main__":
    main()

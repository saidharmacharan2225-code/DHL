"""Reference network: real public locations of major airports and container ports.

Airports use IATA codes, seaports use UN/LOCODEs. Coordinates are public
geography. Lanes, carriers, prices and reliabilities are synthetic and exist
only to drive the simulation. They do not describe DHL's actual network.
"""

import math

# code, name, city, country, region, kind, lat, lon
HUBS = [
    ("LEJ", "Leipzig/Halle Airport", "Leipzig", "DE", "EMEA", "air", 51.432, 12.241),
    ("FRA", "Frankfurt Airport", "Frankfurt", "DE", "EMEA", "air", 50.033, 8.570),
    ("AMS", "Amsterdam Schiphol", "Amsterdam", "NL", "EMEA", "air", 52.310, 4.768),
    ("LHR", "London Heathrow", "London", "GB", "EMEA", "air", 51.470, -0.454),
    ("CDG", "Paris Charles de Gaulle", "Paris", "FR", "EMEA", "air", 49.010, 2.548),
    ("MAD", "Madrid Barajas", "Madrid", "ES", "EMEA", "air", 40.472, -3.561),
    ("MXP", "Milan Malpensa", "Milan", "IT", "EMEA", "air", 45.630, 8.723),
    ("IST", "Istanbul Airport", "Istanbul", "TR", "EMEA", "air", 41.262, 28.742),
    ("DXB", "Dubai International", "Dubai", "AE", "EMEA", "air", 25.253, 55.365),
    ("JNB", "Johannesburg O.R. Tambo", "Johannesburg", "ZA", "EMEA", "air", -26.139, 28.246),
    ("NLRTM", "Port of Rotterdam", "Rotterdam", "NL", "EMEA", "sea", 51.950, 4.140),
    ("DEHAM", "Port of Hamburg", "Hamburg", "DE", "EMEA", "sea", 53.540, 9.970),
    ("AEJEA", "Jebel Ali Port", "Dubai", "AE", "EMEA", "sea", 25.011, 55.061),
    ("BOM", "Mumbai Chhatrapati Shivaji", "Mumbai", "IN", "APAC", "air", 19.090, 72.868),
    ("DEL", "Delhi Indira Gandhi", "Delhi", "IN", "APAC", "air", 28.556, 77.100),
    ("SIN", "Singapore Changi", "Singapore", "SG", "APAC", "air", 1.364, 103.991),
    ("SGSIN", "Port of Singapore", "Singapore", "SG", "APAC", "sea", 1.264, 103.840),
    ("HKG", "Hong Kong International", "Hong Kong", "HK", "APAC", "air", 22.308, 113.918),
    ("PVG", "Shanghai Pudong", "Shanghai", "CN", "APAC", "air", 31.144, 121.808),
    ("CNSHA", "Port of Shanghai", "Shanghai", "CN", "APAC", "sea", 30.626, 122.065),
    ("ICN", "Seoul Incheon", "Seoul", "KR", "APAC", "air", 37.460, 126.441),
    ("NRT", "Tokyo Narita", "Tokyo", "JP", "APAC", "air", 35.772, 140.393),
    ("SYD", "Sydney Kingsford Smith", "Sydney", "AU", "APAC", "air", -33.940, 151.175),
    ("CVG", "Cincinnati/Northern Kentucky", "Cincinnati", "US", "AMER", "air", 39.049, -84.668),
    ("ORD", "Chicago O'Hare", "Chicago", "US", "AMER", "air", 41.974, -87.907),
    ("JFK", "New York JFK", "New York", "US", "AMER", "air", 40.641, -73.778),
    ("LAX", "Los Angeles International", "Los Angeles", "US", "AMER", "air", 33.942, -118.408),
    ("USLAX", "Port of Los Angeles", "Los Angeles", "US", "AMER", "sea", 33.730, -118.260),
    ("MEX", "Mexico City International", "Mexico City", "MX", "AMER", "air", 19.436, -99.072),
    ("GRU", "Sao Paulo Guarulhos", "Sao Paulo", "BR", "AMER", "air", -23.432, -46.469),
]

GATEWAYS = {"LEJ", "CVG", "HKG", "DXB", "SIN"}

EXTRA_AIR = [
    ("FRA", "JFK"), ("LHR", "JFK"), ("FRA", "PVG"), ("AMS", "ORD"), ("DXB", "BOM"), ("SIN", "SYD"),
    ("HKG", "LAX"), ("ICN", "LAX"), ("NRT", "ORD"), ("GRU", "MAD"), ("JNB", "DXB"), ("MEX", "CVG"),
    ("DEL", "DXB"), ("PVG", "ICN"), ("NRT", "HKG"), ("LAX", "SYD"), ("GRU", "CVG"), ("IST", "DXB"),
    ("LEJ", "PVG"), ("LEJ", "JFK"), ("CDG", "JFK"), ("MXP", "DXB"), ("BOM", "SIN"), ("DEL", "HKG"),
]

OCEAN = [
    ("CNSHA", "SGSIN"), ("SGSIN", "AEJEA"), ("AEJEA", "NLRTM"), ("CNSHA", "USLAX"), ("NLRTM", "DEHAM"),
    ("SGSIN", "NLRTM"), ("CNSHA", "NLRTM"), ("SGSIN", "USLAX"), ("CNSHA", "DEHAM"),
]

RAIL = [
    ("CNSHA", "DEHAM"), ("DEHAM", "LEJ"), ("NLRTM", "FRA"), ("FRA", "MXP"), ("LEJ", "FRA"),
    ("CDG", "MAD"), ("ORD", "LAX"), ("CVG", "ORD"), ("JFK", "ORD"), ("DEL", "BOM"),
]

PORT_LINKS = [("NLRTM", "AMS"), ("DEHAM", "LEJ"), ("AEJEA", "DXB"), ("SGSIN", "SIN"), ("CNSHA", "PVG"), ("USLAX", "LAX")]

MODE_PARAMS = {
    #          speed km/h, circuity, handling h, $/kg/km,   fixed $/kg
    "air": (760.0, 1.05, 8.0, 0.00085, 0.45),
    "road": (58.0, 1.25, 4.0, 0.00011, 0.05),
    "rail": (40.0, 1.30, 12.0, 0.00006, 0.08),
    "ocean": (30.0, 1.35, 36.0, 0.000018, 0.12),
}

CARRIERS = {
    "air": [("Aeris Cargo", 0.93), ("Polar Wing Freight", 0.89), ("Equator Air Logistics", 0.86)],
    "road": [("Continental Haul", 0.92), ("Linehaul Partners", 0.88)],
    "rail": [("Railbridge Intermodal", 0.87), ("Silkway Rail Freight", 0.82)],
    "ocean": [("Meridian Line", 0.85), ("Bluewater Container Co", 0.80)],
}

# Well-to-wheel gCO2e per tonne-km. Illustrative defaults chosen within the
# ranges published for the GLEC Framework; replace with certified factors for
# any real reporting.
EMISSION_FACTORS_G_PER_TKM = {"air": 602.0, "road": 74.0, "rail": 22.0, "ocean": 11.0}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def build_lanes() -> list[dict]:
    """Return a bidirectional lane list with deterministic synthetic attributes."""
    hubs = {h[0]: h for h in HUBS}
    pairs: dict[tuple[str, str, str], None] = {}

    def add(a: str, b: str, mode: str) -> None:
        pairs[(a, b, mode)] = None
        pairs[(b, a, mode)] = None

    air = [h for h in HUBS if h[5] == "air"]
    for h in air:
        same_region_gw = [g for g in GATEWAYS if hubs[g][4] == h[4] and g != h[0]]
        for g in same_region_gw:
            add(h[0], g, "air")
    gws = sorted(GATEWAYS)
    for i, a in enumerate(gws):
        for b in gws[i + 1 :]:
            add(a, b, "air")
    for a, b in EXTRA_AIR:
        add(a, b, "air")
    for a, b in OCEAN:
        add(a, b, "ocean")
    for a, b in RAIL:
        add(a, b, "rail")
    for a, b in PORT_LINKS:
        add(a, b, "road")
    for i, a in enumerate(air):
        for b in air[i + 1 :]:
            if a[4] == b[4] and haversine_km(a[6], a[7], b[6], b[7]) < 1300:
                add(a[0], b[0], "road")

    lanes = []
    for _idx, (a, b, mode) in enumerate(sorted(pairs)):
        ha, hb = hubs[a], hubs[b]
        speed, circuity, handling, per_km, fixed = MODE_PARAMS[mode]
        dist = haversine_km(ha[6], ha[7], hb[6], hb[7]) * circuity
        carriers = CARRIERS[mode]
        carrier, rel = carriers[(len(a) * 7 + len(b) * 3 + ord(a[0]) + ord(b[-1])) % len(carriers)]
        lanes.append(
            {
                "origin_code": a,
                "dest_code": b,
                "mode": mode,
                "distance_km": round(dist, 1),
                "transit_hours": round(dist / speed + handling, 2),
                "cost_per_kg": round(per_km * dist + fixed, 4),
                "carrier": carrier,
                "reliability": rel,
            }
        )
    return lanes


def leg_co2e_kg(mode: str, distance_km: float, weight_kg: float) -> float:
    return EMISSION_FACTORS_G_PER_TKM[mode] * (weight_kg / 1000.0) * distance_km / 1000.0

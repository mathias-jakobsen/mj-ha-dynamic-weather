"""Geographic helpers and local Danish MeteoAlarm region resolution."""

from __future__ import annotations

import math

from .const import DANISH_REGIONS, REGION_OUTSIDE_DENMARK

Coordinate = tuple[float, float]  # (latitude, longitude)

# Simplified, non-overlapping polygons for Denmark's 8 MeteoAlarm land regions (EMMA_ID).
# Coordinates are ordered as (latitude, longitude).
DANISH_REGION_POLYGONS: dict[str, list[list[Coordinate]]] = {
    # DK003: Bornholm and Ertholmene (island enclave checked first)
    "DK003": [
        [
            (54.96, 14.62),
            (55.38, 14.62),
            (55.38, 15.26),
            (54.96, 15.26),
        ]
    ],
    # DK008: København og Nordsjælland (Region Hovedstaden excluding Bornholm)
    "DK008": [
        [
            (55.55, 12.45),  # Køge Bugt south of Ishøj / Vallensbæk
            (55.55, 12.75),  # Øresund south-east of Dragør / Amager
            (56.18, 12.70),  # North-east of Helsingør / Gilleleje
            (56.22, 11.78),  # North-west of Hundested / Halsnæs
            (55.90, 11.78),  # Isefjord west of Frederikssund
            (55.77, 11.95),  # Roskilde Fjord south of Frederikssund
            (55.72, 12.14),  # Between Roskilde and Egedal / Høje-Taastrup
            (55.61, 12.16),  # West of Høje-Taastrup
            (55.60, 12.36),  # Border between Greve and Ishøj
        ]
    ],
    # DK007: Vest- og Sydsjælland samt Lolland-Falster (Region Sjælland)
    "DK007": [
        [
            (54.52, 10.90),  # South-west of Lolland
            (55.28, 10.90),  # Storebælt west of Korsør / Kalundborg
            (56.10, 10.95),  # North-west of Sjællands Odde
            (56.12, 11.78),  # North of Odsherred
            (55.90, 11.78),  # Isefjord
            (55.77, 11.95),  # Roskilde Fjord
            (55.72, 12.14),  # East of Roskilde
            (55.61, 12.16),  # Border south of Høje-Taastrup
            (55.60, 12.36),  # Border between Greve and Ishøj
            (55.55, 12.45),  # Køge Bugt east of Greve
            (55.45, 12.60),  # East of Stevns
            (54.85, 12.70),  # East of Møn / Falster
            (54.52, 12.15),  # South of Gedser
        ]
    ],
    # DK006: Fyn (Fyn, Langeland, Ærø, Tåsinge)
    "DK006": [
        [
            (54.70, 10.16),  # South-west of Ærø (east of Als)
            (55.08, 10.08),  # Lillebælt between Als and Faaborg
            (55.18, 9.80),   # Lillebælt west of Assens
            (55.44, 9.68),   # Lillebælt south of Middelfart
            (55.525, 9.71),  # Lillebælt west of Middelfart
            (55.545, 9.76),  # Lillebælt between Fredericia and Strib
            (55.59, 9.84),   # Lillebælt north-east of Fredericia
            (55.66, 9.95),   # North of Bogense / Nordfyn
            (55.66, 10.88),  # North-east of Kerteminde / Hindsholm
            (55.28, 10.90),  # Storebælt east of Nyborg
            (54.70, 10.90),  # South-east of Langeland
        ]
    ],
    # DK001: Nordjylland (Region Nordjylland, including Mors and Læsø)
    "DK001": [
        [
            (56.60, 8.15),   # North Sea west of Thyborøn / Agger
            (57.80, 8.15),   # Skagerrak north-west
            (57.80, 11.35),  # Kattegat east of Læsø / Skagen
            (56.62, 11.35),  # Kattegat east of Mariager Fjord
            (56.62, 10.25),  # Mariager Fjord mouth (north of Randers)
            (56.60, 9.72),   # South of Hobro
            (56.65, 9.35),   # South of Aars / Vesthimmerland (north of Viborg)
            (56.66, 9.10),   # Lovns Bredning / north of Skive
            (56.66, 8.65),   # Limfjorden south of Mors (north of Struer)
            (56.60, 8.30),   # Oddesund / Nissum Bredning
        ]
    ],
    # DK004: Østjylland (Randers, Djursland, Favrskov, Aarhus, Odder, Skanderborg, Horsens, Hedensted, Samsø)
    "DK004": [
        [
            (55.70, 9.65),   # North-west of Vejle / south-west of Hedensted
            (55.80, 9.52),   # West of Horsens / Tørring
            (55.98, 9.65),   # Between Silkeborg and Ry / Skanderborg
            (56.18, 9.68),   # East of Silkeborg / west of Hammel
            (56.34, 9.68),   # East of Viborg / west of Bjerringbro-Randers
            (56.55, 9.72),   # West of Randers
            (56.60, 9.72),   # South of Hobro
            (56.62, 10.25),  # Mariager Fjord mouth
            (56.62, 11.75),  # Kattegat including Anholt
            (55.70, 10.90),  # Kattegat including Samsø
            (55.70, 10.05),  # Vejle Fjord / Juelsminde
        ]
    ],
    # DK002: Midt- og Vestjylland (Skive, Viborg, Silkeborg, Ikast-Brande, Herning, Holstebro, Lemvig, Struer, Ringkøbing-Skjern)
    "DK002": [
        [
            (55.78, 8.05),   # North Sea west of Nymindegab / Ringkøbing-Skjern
            (56.60, 8.05),   # North Sea west of Lemvig / Thyborøn
            (56.60, 8.30),   # Nissum Bredning
            (56.66, 8.65),   # Limfjorden north of Struer
            (56.66, 9.10),   # North of Skive
            (56.65, 9.35),   # North of Viborg
            (56.60, 9.72),   # North-east of Viborg
            (56.55, 9.72),   # West of Randers
            (56.34, 9.68),   # East of Viborg
            (56.18, 9.68),   # East of Silkeborg
            (55.98, 9.65),   # South-east of Silkeborg
            (55.80, 9.52),   # East of Brande / Nørre Snede
            (55.82, 9.25),   # South of Brande (north of Billund)
            (55.82, 8.65),   # South of Skjern / Tarm (north of Varde)
            (55.78, 8.20),   # South of Nymindegab
        ]
    ],
    # DK005: Syd- og Sønderjylland (Esbjerg, Varde, Billund, Vejle, Fredericia, Kolding, Haderslev, Aabenraa, Tønder, Sønderborg)
    "DK005": [
        [
            (54.82, 8.20),   # North Sea west of Rømø / Tønder
            (55.78, 8.05),   # North Sea west of Blåvand / Varde
            (55.78, 8.20),   # South of Nymindegab
            (55.82, 8.65),   # North of Varde / Grindsted
            (55.82, 9.25),   # North of Billund
            (55.80, 9.52),   # North-west of Vejle
            (55.70, 9.65),   # North of Vejle
            (55.70, 9.85),   # Vejle Fjord / north of Fredericia
            (55.59, 9.84),   # Lillebælt north-east of Fredericia
            (55.545, 9.76),  # Lillebælt between Fredericia and Strib
            (55.525, 9.71),  # Lillebælt west of Middelfart
            (55.44, 9.68),   # Lillebælt east of Kolding
            (55.18, 9.80),   # Lillebælt east of Haderslev
            (55.08, 10.08),  # East of Als
            (54.82, 10.12),  # Flensburg Fjord / south of Sønderborg
            (54.83, 9.40),   # Padborg / Kruså border
            (54.90, 8.85),   # Tønder border
        ]
    ],
}


def calculate_distance_km(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    """Calculate the great-circle distance in kilometers between two coordinates."""
    earth_radius_km = 6371.0
    delta_latitude = math.radians(latitude_b - latitude_a)
    delta_longitude = math.radians(longitude_b - longitude_a)
    haversine = (
        math.sin(delta_latitude / 2.0) ** 2
        + math.cos(math.radians(latitude_a))
        * math.cos(math.radians(latitude_b))
        * math.sin(delta_longitude / 2.0) ** 2
    )
    central_angle = 2.0 * math.atan2(math.sqrt(haversine), math.sqrt(1.0 - haversine))
    return earth_radius_km * central_angle


def _is_point_in_polygon(
    latitude: float, longitude: float, polygon: list[Coordinate]
) -> bool:
    """Determine if a (latitude, longitude) coordinate lies inside a polygon."""
    is_inside = False
    vertex_count = len(polygon)
    previous_index = vertex_count - 1

    for current_index in range(vertex_count):
        lat_current, lon_current = polygon[current_index]
        lat_previous, lon_previous = polygon[previous_index]

        crosses_latitude = (lat_current > latitude) != (lat_previous > latitude)
        if crosses_latitude:
            intersect_longitude = (
                (lon_previous - lon_current)
                * (latitude - lat_current)
                / (lat_previous - lat_current)
                + lon_current
            )
            if longitude < intersect_longitude:
                is_inside = not is_inside

        previous_index = current_index

    return is_inside


def resolve_danish_region_code(
    latitude: float | None, longitude: float | None
) -> str | None:
    """Resolve GPS coordinates to a Danish MeteoAlarm EMMA_ID (DK001-DK008), or None if outside Denmark."""
    if latitude is None or longitude is None:
        return None

    # Quick bounding-box reject for coordinates outside Denmark
    if not (54.45 <= latitude <= 57.85 and 7.95 <= longitude <= 15.35):
        return None

    for region_code, polygons in DANISH_REGION_POLYGONS.items():
        for polygon in polygons:
            if _is_point_in_polygon(latitude, longitude, polygon):
                return region_code

    return None


def resolve_danish_region_enum(
    latitude: float | None, longitude: float | None
) -> str:
    """Return a lowercase region enum key ('dk001'-'dk008' or 'outside_denmark')."""
    region_code = resolve_danish_region_code(latitude, longitude)
    if region_code is None:
        return REGION_OUTSIDE_DENMARK
    return region_code.lower()


def get_danish_region_name(region_code: str | None) -> str | None:
    """Return the official Danish region name for an EMMA_ID."""
    if not region_code:
        return None
    return DANISH_REGIONS.get(region_code.upper())

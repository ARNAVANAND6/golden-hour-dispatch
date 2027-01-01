"""City profiles: the numbers that change from one country to the next.

Each profile keeps its sources beside it. Values without a source are assumptions and say so.
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class CityProfile:
    name: str
    country: str
    # The split between main roads and side streets is an assumption. It is set so that
    # driving on a mix of both is close to the published city average.
    main_kmh: float
    side_kmh: float
    target_minutes: float
    target_note: str
    advanced_share: float
    sources: tuple[str, ...]


BENGALURU = CityProfile(
    name="bengaluru",
    country="India",
    main_kmh=20,
    side_kmh=13,
    target_minutes=20,
    target_note="National Ambulance Services standard, with a longer-term aim of 10 minutes",
    # One advanced crew per 5 lakh people and one basic crew per 1 lakh.
    advanced_share=1 / 6,
    sources=(
        # 10 km took 36 min 9 s on average in 2025, which is 16.6 km/h.
        "https://www.tomtom.com/traffic-index/city/bengaluru",
        # Response time and ambulances per population.
        "https://nhm.gov.in/New-Update-2025-26/NAS-Guidline/NAS-guidline-June-2026.pdf",
    ),
)

# The same national norms apply, so only the traffic differs.
MUMBAI = replace(
    BENGALURU,
    name="mumbai",
    main_kmh=25,
    side_kmh=16.3,
    sources=(
        # 10 km took 28 min 51 s on average in 2025, which is 20.8 km/h.
        "https://www.tomtom.com/traffic-index/city/mumbai",
        BENGALURU.sources[1],
    ),
)

DELHI = replace(
    BENGALURU,
    name="delhi",
    main_kmh=30,
    side_kmh=19.5,
    sources=(
        # New Delhi: 10 km took 24 min on average in 2025, which is 25 km/h.
        "https://www.tomtom.com/traffic-index/city/new-delhi",
        BENGALURU.sources[1],
    ),
)

LONDON = CityProfile(
    name="london",
    country="United Kingdom",
    main_kmh=20.5,
    side_kmh=13.5,
    target_minutes=15,
    target_note="NHS England standard: 90% of Category 1 calls within 15 minutes",
    advanced_share=0.3,  # assumption
    sources=(
        # 17 km/h average over 2022.
        "https://tomtom.com/newsroom/explainers-and-insights/london-is-the-worlds-slowest-city",
        "https://www.secamb.nhs.uk/what-we-do/ambulance-response-programme",
    ),
)

NEW_YORK = CityProfile(
    name="new-york",
    country="United States",
    main_kmh=22.9,
    side_kmh=14.9,
    target_minutes=8,
    target_note="NFPA 1710 objective: an advanced crew arrives within 8 minutes",
    advanced_share=0.3,  # assumption
    sources=(
        # 10 km took 31 min 35 s on average in 2025, which is 19.0 km/h.
        "https://www.tomtom.com/traffic-index/city/new-york",
        (
            "https://www.iaff.org/wp-content/uploads/"
            "English_Version_-_NFPA_1710_standards_DFSR_Summary_2022_new.pdf"
        ),
    ),
)

PROFILES = {p.name: p for p in (MUMBAI, DELHI, BENGALURU, LONDON, NEW_YORK)}

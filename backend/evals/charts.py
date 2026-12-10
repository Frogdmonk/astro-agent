"""Fixed test charts: fictional people plus the toolkit's published Example 118. Deterministic inputs only."""

from datetime import datetime

from app.astrology.models import BirthDetails

CHARTS: dict[str, BirthDetails] = {
    "example118": BirthDetails(local_datetime=datetime(1967, 3, 8, 17, 40), timezone="Asia/Kolkata",
                               latitude=26.3, longitude=73.0667),
    "bengaluru1990": BirthDetails(local_datetime=datetime(1990, 5, 17, 14, 30), timezone="Asia/Kolkata",
                                  latitude=12.97, longitude=77.59),
    "mumbai1984": BirthDetails(local_datetime=datetime(1984, 11, 2, 6, 15), timezone="Asia/Kolkata",
                               latitude=19.07, longitude=72.88),
    "newyork1978": BirthDetails(local_datetime=datetime(1978, 7, 23, 22, 10), timezone="America/New_York",
                                latitude=40.71, longitude=-74.0),
}  # fmt: skip

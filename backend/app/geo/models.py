"""Coordinates, shared by birth details and the location lookups so the ranges are defined once."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

Latitude = Annotated[float, Field(ge=-90, le=90, description="Degrees, north positive")]
Longitude = Annotated[float, Field(ge=-180, le=180, description="Degrees, east positive")]


class Coordinates(BaseModel):
    latitude: Latitude
    longitude: Longitude

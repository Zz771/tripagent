"""Data models."""

from typing import List, Optional, Union
from pydantic import BaseModel, ConfigDict, Field, field_validator


class TripRequest(BaseModel):
    city: str = Field(..., description="Destination city")
    origin_city: Optional[str] = Field(default="", description="Origin city")
    start_date: str = Field(..., description="Start date YYYY-MM-DD")
    end_date: str = Field(..., description="End date YYYY-MM-DD")
    travel_days: int = Field(..., ge=1, le=30, description="Travel days")
    transportation: str = Field(..., description="Transportation")
    accommodation: str = Field(..., description="Accommodation preference")
    preferences: List[str] = Field(default=[], description="Preferences")
    free_text_input: Optional[str] = Field(default="", description="Extra requirements")


class POISearchRequest(BaseModel):
    keywords: str = Field(..., description="Keywords")
    city: str = Field(..., description="City")
    citylimit: bool = Field(default=True, description="Limit city")


class RouteRequest(BaseModel):
    origin_address: str = Field(..., description="Origin address")
    destination_address: str = Field(..., description="Destination address")
    origin_city: Optional[str] = Field(default=None, description="Origin city")
    destination_city: Optional[str] = Field(default=None, description="Destination city")
    route_type: str = Field(default="walking", description="Route type")


class Location(BaseModel):
    longitude: float
    latitude: float


class Attraction(BaseModel):
    name: str
    address: str
    location: Location
    visit_duration: int
    description: str
    category: Optional[str] = Field(default="景点")
    rating: Optional[float] = None
    photos: Optional[List[str]] = Field(default_factory=list)
    poi_id: Optional[str] = Field(default="")
    image_url: Optional[str] = None
    ticket_price: int = Field(default=0)


class Meal(BaseModel):
    type: str
    name: str
    address: Optional[str] = None
    location: Optional[Location] = None
    description: Optional[str] = None
    estimated_cost: int = Field(default=0)


class Hotel(BaseModel):
    name: str
    address: str = ""
    location: Optional[Location] = None
    price_range: str = ""
    rating: str = ""
    distance: str = ""
    type: str = ""
    estimated_cost: int = Field(default=0)


class DayPlan(BaseModel):
    date: str
    day_index: int
    description: str
    transportation: str
    accommodation: str
    hotel: Optional[Hotel] = None
    attractions: List[Attraction] = Field(default_factory=list)
    meals: List[Meal] = Field(default_factory=list)


class WeatherInfo(BaseModel):
    date: str
    day_weather: str = ""
    night_weather: str = ""
    day_temp: Union[int, str] = 0
    night_temp: Union[int, str] = 0
    wind_direction: str = ""
    wind_power: str = ""

    @field_validator("day_temp", "night_temp", mode="before")
    @classmethod
    def parse_temperature(cls, v):
        if isinstance(v, str):
            v = v.replace("℃", "").replace("°C", "").replace("°", "").strip()
            try:
                return int(v)
            except ValueError:
                return 0
        return v


class Budget(BaseModel):
    total_attractions: int = Field(default=0)
    total_hotels: int = Field(default=0)
    total_meals: int = Field(default=0)
    total_transportation: int = Field(default=0)
    total: int = Field(default=0)


class FlightRecommendationItem(BaseModel):
    flight_no: str = Field(default="", description="Flight number")
    departure_time: str = Field(default="", description="Departure time")
    arrival_time: str = Field(default="", description="Arrival time")
    stop_type: str = Field(default="", description="Direct/stopover")
    adult_price: str = Field(default="", description="Adult price")


class FlightJourneyRecommendations(BaseModel):
    rows: List[FlightRecommendationItem] = Field(default_factory=list)


class FlightRecommendations(BaseModel):
    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    departure: FlightJourneyRecommendations = Field(default_factory=FlightJourneyRecommendations)
    return_: FlightJourneyRecommendations = Field(
        default_factory=FlightJourneyRecommendations,
        alias="return",
        serialization_alias="return",
    )


class TripPlan(BaseModel):
    city: str
    start_date: str
    end_date: str
    days: List[DayPlan]
    weather_info: List[WeatherInfo] = Field(default_factory=list)
    overall_suggestions: str
    budget: Optional[Budget] = None
    flight_recommendations: Optional[FlightRecommendations] = None


class TripPlanResponse(BaseModel):
    success: bool
    message: str = ""
    data: Optional[TripPlan] = None


class POIInfo(BaseModel):
    id: str
    name: str
    type: str
    address: str
    location: Location
    tel: Optional[str] = None


class POISearchResponse(BaseModel):
    success: bool
    message: str = ""
    data: List[POIInfo] = Field(default_factory=list)


class RouteInfo(BaseModel):
    distance: float
    duration: int
    route_type: str
    description: str


class RouteResponse(BaseModel):
    success: bool
    message: str = ""
    data: Optional[RouteInfo] = None


class WeatherResponse(BaseModel):
    success: bool
    message: str = ""
    data: List[WeatherInfo] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    success: bool = False
    message: str
    error_code: Optional[str] = None

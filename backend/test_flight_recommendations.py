import importlib.util
import sys
import types
from pathlib import Path


def install_trip_planner_import_stubs():
    sys.modules.pop("app.agents.trip_planner_agent", None)
    sys.modules.pop("app.config", None)
    sys.modules.pop("app.services.llm_service", None)
    sys.modules.pop("app.services.amap_service", None)
    sys.modules.pop("app.tools.amap_tool", None)
    sys.modules.pop("app.tools.rollinggo_hotel_tool", None)
    sys.modules.pop("app.tools.rollinggo_flight_tool", None)

    hello_agents = types.ModuleType("hello_agents")
    hello_agents.SimpleAgent = object
    sys.modules["hello_agents"] = hello_agents

    llm_service = types.ModuleType("app.services.llm_service")
    llm_service.get_llm = lambda: None
    sys.modules["app.services.llm_service"] = llm_service

    amap_service = types.ModuleType("app.services.amap_service")
    amap_service.get_amap_service = lambda: None
    sys.modules["app.services.amap_service"] = amap_service

    config = types.ModuleType("app.config")
    config.get_settings = lambda: types.SimpleNamespace(rollinggo_api_key="")
    sys.modules["app.config"] = config

    for module_name, class_name in [
        ("app.tools.amap_tool", "AmapTool"),
        ("app.tools.rollinggo_hotel_tool", "RollingGoHotelTool"),
        ("app.tools.rollinggo_flight_tool", "RollingGoFlightTool"),
    ]:
        module = types.ModuleType(module_name)
        setattr(module, class_name, object)
        sys.modules[module_name] = module


def load_trip_planner_module():
    module_name = "app.agents.trip_planner_agent"
    module_path = Path(__file__).resolve().parent / "app" / "agents" / "trip_planner_agent.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def test_build_flight_recommendations_splits_departure_and_return():
    install_trip_planner_import_stubs()
    planner_module = load_trip_planner_module()
    planner = object.__new__(planner_module.MultiAgentTripPlanner)

    outbound = """上海 -> 北京 2026-07-01 航班列表:
- MU5101 2026-07-01 08:00 -> 2026-07-01 10:15 直飞 成人票价:980 CNY
- CA1882 2026-07-01 12:30 -> 2026-07-01 15:20 1次经停 成人票价:760 CNY"""
    inbound = """北京 -> 上海 2026-07-03 航班列表:
- MU5102 2026-07-03 18:00 -> 2026-07-03 20:20 直飞 成人票价:1020 CNY"""

    recommendations = planner._build_flight_recommendations(outbound, inbound)

    assert recommendations.departure.rows[0].flight_no == "MU5101"
    assert recommendations.departure.rows[0].departure_time == "2026-07-01 08:00"
    assert recommendations.departure.rows[0].arrival_time == "2026-07-01 10:15"
    assert recommendations.departure.rows[0].stop_type == "直飞"
    assert recommendations.departure.rows[0].adult_price == "¥980"

    assert recommendations.departure.rows[1].flight_no == "CA1882"
    assert recommendations.departure.rows[1].stop_type == "1次经停"
    assert recommendations.return_.rows[0].flight_no == "MU5102"
    assert recommendations.return_.rows[0].adult_price == "¥1020"


def test_build_flight_recommendations_returns_empty_rows_for_blank_input():
    install_trip_planner_import_stubs()
    planner_module = load_trip_planner_module()
    planner = object.__new__(planner_module.MultiAgentTripPlanner)

    recommendations = planner._build_flight_recommendations("", "")

    assert recommendations.departure.rows == []
    assert recommendations.return_.rows == []


def test_load_flight_recommendations_resolves_city_codes_before_search():
    install_trip_planner_import_stubs()
    planner_module = load_trip_planner_module()
    from app.models.schemas import TripRequest

    calls = []
    resolved = []

    class FakeFlightTool:
        def resolve_city_code(self, keyword):
            resolved.append(keyword)
            return {"深圳": "SZX", "北京": "BJS"}[keyword]

        def search_flights_data(self, **kwargs):
            calls.append(kwargs)
            return [
                {
                    "validatingCarrier": "MU",
                    "totalAdultPrice": "980",
                    "fromSegments": [
                        {
                            "flightNumber": "5101",
                            "depTime": "2026-07-01T08:00:00",
                            "arrTime": "2026-07-01T10:15:00",
                        }
                    ],
                }
            ]

    planner = object.__new__(planner_module.MultiAgentTripPlanner)
    planner.flight_tool = FakeFlightTool()

    request = TripRequest(
        city="北京",
        origin_city="深圳",
        start_date="2026-07-01",
        end_date="2026-07-03",
        travel_days=3,
        transportation="公共交通",
        accommodation="经济型酒店",
    )

    recommendations = planner._load_flight_recommendations(request)

    assert resolved == ["深圳", "北京"]
    assert calls == [
        {"from_city": "SZX", "to_city": "BJS", "from_date": "2026-07-01"},
        {"from_city": "BJS", "to_city": "SZX", "from_date": "2026-07-03"},
    ]
    assert recommendations.departure.rows[0].flight_no == "MU 5101"
    assert recommendations.return_.rows[0].flight_no == "MU 5101"


def test_load_flight_recommendations_falls_back_to_airport_codes_when_city_search_is_empty():
    install_trip_planner_import_stubs()
    planner_module = load_trip_planner_module()
    from app.models.schemas import TripRequest

    calls = []

    class FakeFlightTool:
        def resolve_city_code(self, keyword):
            return {"深圳": "SZX", "北京": "BJS"}[keyword]

        def search_airports_data(self, keyword):
            return {
                "深圳": [{"airportCode": "SZX", "cityCode": "SZX"}],
                "北京": [
                    {"airportCode": "PEK", "cityCode": "BJS"},
                    {"airportCode": "PKX", "cityCode": "BJS"},
                ],
            }[keyword]

        def search_flights_data(self, **kwargs):
            calls.append(kwargs)
            from_city = kwargs.get("from_city")
            to_city = kwargs.get("to_city")
            from_airport = kwargs.get("from_airport")
            to_airport = kwargs.get("to_airport")

            if from_city or to_city:
                return []

            if (from_airport, to_airport) == ("SZX", "PEK"):
                return [
                    {
                        "validatingCarrier": "CA",
                        "totalAdultPrice": "1200",
                        "fromSegments": [
                            {
                                "flightNumber": "1301",
                                "depTime": "2026-07-01T09:00:00",
                                "arrTime": "2026-07-01T12:10:00",
                            }
                        ],
                    }
                ]

            if (from_airport, to_airport) == ("PEK", "SZX"):
                return [
                    {
                        "validatingCarrier": "CA",
                        "totalAdultPrice": "1180",
                        "fromSegments": [
                            {
                                "flightNumber": "1302",
                                "depTime": "2026-07-03T18:00:00",
                                "arrTime": "2026-07-03T21:10:00",
                            }
                        ],
                    }
                ]

            return []

    planner = object.__new__(planner_module.MultiAgentTripPlanner)
    planner.flight_tool = FakeFlightTool()

    request = TripRequest(
        city="北京",
        origin_city="深圳",
        start_date="2026-07-01",
        end_date="2026-07-03",
        travel_days=3,
        transportation="公共交通",
        accommodation="经济型酒店",
    )

    recommendations = planner._load_flight_recommendations(request)

    assert {"from_city": "SZX", "to_city": "BJS", "from_date": "2026-07-01"} in calls
    assert {"from_city": "BJS", "to_city": "SZX", "from_date": "2026-07-03"} in calls
    assert {
        "from_city": "",
        "to_city": "",
        "from_airport": "SZX",
        "to_airport": "PEK",
        "from_date": "2026-07-01",
    } in calls
    assert {
        "from_city": "",
        "to_city": "",
        "from_airport": "PEK",
        "to_airport": "SZX",
        "from_date": "2026-07-03",
    } in calls
    assert recommendations.departure.rows[0].flight_no == "CA 1301"
    assert recommendations.return_.rows[0].flight_no == "CA 1302"


def test_trip_plan_response_serializes_return_flights_for_frontend():
    from app.models.schemas import (
        FlightRecommendationItem,
        FlightJourneyRecommendations,
        FlightRecommendations,
        TripPlan,
        TripPlanResponse,
    )

    plan = TripPlan(
        city="北京",
        start_date="2026-07-01",
        end_date="2026-07-03",
        days=[],
        overall_suggestions="测试",
        flight_recommendations=FlightRecommendations(
            departure=FlightJourneyRecommendations(
                rows=[FlightRecommendationItem(flight_no="MU5101")]
            ),
            return_=FlightJourneyRecommendations(
                rows=[FlightRecommendationItem(flight_no="MU5102")]
            ),
        ),
    )

    payload = TripPlanResponse(success=True, data=plan).model_dump(mode="json")

    assert payload["data"]["flight_recommendations"]["departure"]["rows"][0]["flight_no"] == "MU5101"
    assert payload["data"]["flight_recommendations"]["return"]["rows"][0]["flight_no"] == "MU5102"
    assert "return_" not in payload["data"]["flight_recommendations"]


def test_build_planner_query_can_keep_structured_flight_table_out_of_llm_prompt():
    install_trip_planner_import_stubs()
    planner_module = load_trip_planner_module()
    from app.models.schemas import TripRequest

    request = TripRequest(
        city="北京",
        origin_city="上海",
        start_date="2026-07-01",
        end_date="2026-07-03",
        travel_days=3,
        transportation="公共交通",
        accommodation="经济型酒店",
    )

    query = planner_module.MultiAgentTripPlanner._build_planner_query(
        None,
        request,
        attractions="景点信息",
        weather="天气信息",
        hotels="酒店信息",
        flights="- MU5101 2026-07-01 08:00 -> 2026-07-01 10:15 直飞 成人票价:¥980",
        include_flights=False,
    )

    assert "MU5101" not in query
    assert "机票信息" not in query
    assert "景点信息" in query
    assert "天气信息" in query

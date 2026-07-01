import json
import sys
import types


def install_trip_planner_import_stubs():
    sys.modules.pop("app.agents.trip_planner_agent", None)
    sys.modules.pop("app.config", None)
    sys.modules.pop("app.services.llm_service", None)
    sys.modules.pop("app.tools.amap_tool", None)
    sys.modules.pop("app.tools.rollinggo_hotel_tool", None)
    sys.modules.pop("app.tools.rollinggo_flight_tool", None)

    hello_agents = types.ModuleType("hello_agents")
    hello_agents.SimpleAgent = object
    sys.modules["hello_agents"] = hello_agents

    llm_service = types.ModuleType("app.services.llm_service")
    llm_service.get_llm = lambda: None
    sys.modules["app.services.llm_service"] = llm_service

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


class FakeAgent:
    def __init__(self, response):
        self.response = response

    def run(self, _query):
        return self.response


class FakeHotelTool:
    def search_hotels_data(self, place, origin_query, place_type="城市", size=5):
        return [
            {
                "name": "北京经济型酒店",
                "address": "北京市东城区经济路1号",
                "starRating": 3,
                "price": {"lowestPrice": 398.0, "currency": "CNY"},
            }
        ]


def test_plan_trip_keeps_at_least_two_days_of_attractions_and_skips_final_day_hotel():
    install_trip_planner_import_stubs()
    from app.agents.trip_planner_agent import MultiAgentTripPlanner
    from app.models.schemas import TripRequest

    planner = object.__new__(MultiAgentTripPlanner)
    planner.attraction_agent = FakeAgent("景点A")
    planner.weather_agent = FakeAgent("天气A")
    planner.hotel_agent = FakeAgent("酒店A")
    planner.hotel_tool = FakeHotelTool()
    planner.flight_tool = None
    planner.planner_agent = FakeAgent(json.dumps({
        "city": "北京",
        "start_date": "2026-07-01",
        "end_date": "2026-07-03",
        "days": [
            {"date": "2026-07-01", "day_index": 0, "description": "第1天", "transportation": "公共交通", "accommodation": "经济型酒店", "hotel": {"name": "旧酒店", "address": "旧地址", "price_range": "300-500元/晚", "rating": "4.3", "distance": "旧距离", "type": "豪华酒店", "estimated_cost": 999}, "attractions": [{"name": "景点1"}], "meals": []},
            {"date": "2026-07-02", "day_index": 1, "description": "第2天", "transportation": "公共交通", "accommodation": "经济型酒店", "hotel": {"name": "旧酒店", "address": "旧地址", "price_range": "300-500元/晚", "rating": "4.3", "distance": "旧距离", "type": "豪华酒店", "estimated_cost": 999}, "attractions": [{"name": "景点2"}], "meals": []},
            {"date": "2026-07-03", "day_index": 2, "description": "第3天", "transportation": "公共交通", "accommodation": "不适用（返程）", "hotel": None, "attractions": [], "meals": []}
        ],
        "weather_info": [],
        "overall_suggestions": "测试",
    }, ensure_ascii=False))

    request = TripRequest(
        city="北京",
        origin_city="上海",
        start_date="2026-07-01",
        end_date="2026-07-03",
        travel_days=3,
        transportation="公共交通",
        accommodation="经济型酒店",
    )

    trip_plan = planner.plan_trip(request)

    assert len(trip_plan.days[0].attractions) > 0
    assert len(trip_plan.days[1].attractions) > 0
    assert trip_plan.days[2].hotel is None
    assert trip_plan.days[0].hotel.type == "经济型酒店"

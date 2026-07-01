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


class RecordingAgent:
    def __init__(self, response):
        self.response = response
        self.queries = []

    def run(self, query):
        self.queries.append(query)
        return self.response


class FakeHotelTool:
    def search_hotels_data(self, place, origin_query, place_type="城市", size=5):
        return [
            {
                "hotelId": 1,
                "name": "北京豪华价酒店",
                "address": "北京市东城区豪华路1号",
                "starRating": 5,
                "distanceInMeters": 300,
                "price": {"lowestPrice": 1200.0, "currency": "CNY"},
            },
            {
                "hotelId": 2,
                "name": "北京实时价酒店",
                "address": "北京市东城区实时路1号",
                "starRating": 3,
                "distanceInMeters": 850,
                "price": {"lowestPrice": 809.0, "currency": "CNY"},
            }
        ]

    def get_hotel_detail_data(self, hotel_id="", name="", check_in_date="", check_out_date=""):
        assert hotel_id == 2
        return {
            "success": True,
            "hotelId": 2,
            "name": "北京实时价酒店",
            "roomRatePlans": [
                {"currency": "CNY", "totalPrice": 0},
                {"currency": "CNY", "totalPrice": 699.0},
                {"currency": "CNY", "totalPrice": 799.0},
            ],
        }


def test_plan_trip_overwrites_llm_placeholder_hotel_price_with_realtime_mcp_price():
    install_trip_planner_import_stubs()
    from app.agents.trip_planner_agent import MultiAgentTripPlanner
    from app.models.schemas import TripRequest

    planner = object.__new__(MultiAgentTripPlanner)
    planner.attraction_agent = FakeAgent("景点信息")
    planner.weather_agent = FakeAgent("天气信息")
    planner.hotel_agent = FakeAgent("酒店文本")
    planner.hotel_tool = FakeHotelTool()
    planner.flight_tool = None
    planner.planner_agent = FakeAgent(json.dumps({
        "city": "北京",
        "start_date": "2026-07-01",
        "end_date": "2026-07-02",
        "days": [
            {
                "date": "2026-07-01",
                "day_index": 0,
                "description": "第1天行程",
                "transportation": "公共交通",
                "accommodation": "经济型酒店",
                "hotel": {
                    "name": "北京如家快捷酒店（天安门广场店）",
                    "address": "东城区前门大街56号",
                    "price_range": "300-500元/晚",
                    "rating": "4.3",
                    "distance": "距离天安门广场步行10分钟",
                    "type": "经济型酒店",
                    "estimated_cost": 400,
                },
                "attractions": [],
                "meals": [],
            },
            {
                "date": "2026-07-02",
                "day_index": 1,
                "description": "第2天行程",
                "transportation": "公共交通",
                "accommodation": "经济型酒店",
                "hotel": {
                    "name": "北京如家快捷酒店（天安门广场店）",
                    "address": "东城区前门大街56号",
                    "price_range": "300-500元/晚",
                    "rating": "4.3",
                    "distance": "距离机场约40分钟",
                    "type": "经济型酒店",
                    "estimated_cost": 400,
                },
                "attractions": [],
                "meals": [],
            }
        ],
        "weather_info": [],
        "overall_suggestions": "测试",
        "budget": {
            "total_attractions": 80,
            "total_hotels": 1050,
            "total_meals": 460,
            "total_transportation": 150,
            "total": 1740,
        },
    }, ensure_ascii=False))

    request = TripRequest(
        city="北京",
        origin_city="上海",
        start_date="2026-07-01",
        end_date="2026-07-02",
        travel_days=2,
        transportation="公共交通",
        accommodation="经济型酒店",
    )

    trip_plan = planner.plan_trip(request)

    assert trip_plan.days[0].hotel.name == "北京实时价酒店"
    assert trip_plan.days[0].hotel.price_range == "699.0 CNY/晚"
    assert trip_plan.days[0].hotel.estimated_cost == 699
    assert trip_plan.days[0].hotel.type == "经济型酒店"
    assert trip_plan.days[0].hotel.distance == "距搜索中心约850米"
    assert trip_plan.days[1].hotel is None
    assert trip_plan.budget.total_hotels == 699
    assert trip_plan.budget.total == 1389


def test_plan_trip_prefers_economy_hotel_when_accommodation_is_economy():
    install_trip_planner_import_stubs()
    from app.agents.trip_planner_agent import MultiAgentTripPlanner
    from app.models.schemas import TripRequest

    planner = object.__new__(MultiAgentTripPlanner)
    planner.attraction_agent = FakeAgent("景点信息")
    planner.weather_agent = FakeAgent("天气信息")
    planner.hotel_agent = FakeAgent("酒店文本")
    planner.hotel_tool = FakeHotelTool()
    planner.flight_tool = None
    planner.planner_agent = FakeAgent(json.dumps({
        "city": "北京",
        "start_date": "2026-07-01",
        "end_date": "2026-07-03",
        "days": [
            {
                "date": "2026-07-01",
                "day_index": 0,
                "description": "第1天行程",
                "transportation": "公共交通",
                "accommodation": "经济型酒店",
                "hotel": {
                    "name": "北京如家快捷酒店（天安门广场店）",
                    "address": "东城区前门大街56号",
                    "price_range": "300-500元/晚",
                    "rating": "4.3",
                    "distance": "距离天安门广场步行10分钟",
                    "type": "经济型酒店",
                    "estimated_cost": 400,
                },
                "attractions": [],
                "meals": [],
            },
            {
                "date": "2026-07-02",
                "day_index": 1,
                "description": "第2天行程",
                "transportation": "公共交通",
                "accommodation": "经济型酒店",
                "hotel": {
                    "name": "北京如家快捷酒店（天安门广场店）",
                    "address": "东城区前门大街56号",
                    "price_range": "300-500元/晚",
                    "rating": "4.3",
                    "distance": "距离机场约40分钟",
                    "type": "经济型酒店",
                    "estimated_cost": 400,
                },
                "attractions": [],
                "meals": [],
            },
            {
                "date": "2026-07-03",
                "day_index": 2,
                "description": "第3天行程",
                "transportation": "公共交通",
                "accommodation": "不适用（返程）",
                "hotel": None,
                "attractions": [],
                "meals": [],
            }
        ],
        "weather_info": [],
        "overall_suggestions": "测试",
        "budget": {
            "total_attractions": 80,
            "total_hotels": 1050,
            "total_meals": 460,
            "total_transportation": 150,
            "total": 1740,
        },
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

    assert trip_plan.days[0].hotel.type == "经济型酒店"
    assert trip_plan.days[1].hotel.type == "经济型酒店"
    assert trip_plan.days[2].hotel is None
    assert trip_plan.budget.total_hotels == 1398


def test_plan_trip_keeps_structured_flights_and_uses_flight_agent_summary_for_planner():
    install_trip_planner_import_stubs()
    from app.agents.trip_planner_agent import MultiAgentTripPlanner
    from app.models.schemas import TripRequest

    class FakeFlightTool:
        def search_flights_data(self, **kwargs):
            if kwargs["from_city"] == "上海":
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
            return [
                {
                    "validatingCarrier": "MU",
                    "totalAdultPrice": "1020",
                    "fromSegments": [
                        {
                            "flightNumber": "5102",
                            "depTime": "2026-07-03T18:00:00",
                            "arrTime": "2026-07-03T20:20:00",
                        }
                    ],
                }
            ]

    flight_agent = RecordingAgent("推荐航班：去程 MU 5101，返程 MU 5102。")
    planner_agent = RecordingAgent(json.dumps({
        "city": "北京",
        "start_date": "2026-07-01",
        "end_date": "2026-07-03",
        "days": [],
        "weather_info": [],
        "overall_suggestions": "测试",
        "budget": {
            "total_attractions": 0,
            "total_hotels": 0,
            "total_meals": 0,
            "total_transportation": 0,
            "total": 0,
        },
    }, ensure_ascii=False))

    planner = object.__new__(MultiAgentTripPlanner)
    planner.attraction_agent = FakeAgent("景点信息")
    planner.weather_agent = FakeAgent("天气信息")
    planner.hotel_agent = FakeAgent("酒店文本")
    planner.hotel_tool = None
    planner.flight_tool = FakeFlightTool()
    planner.flight_agent = flight_agent
    planner.planner_agent = planner_agent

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

    assert trip_plan.flight_recommendations.departure.rows[0].flight_no == "MU 5101"
    assert trip_plan.flight_recommendations.return_.rows[0].flight_no == "MU 5102"
    assert "MU 5101" in flight_agent.queries[0]
    assert "推荐航班：去程 MU 5101，返程 MU 5102。" in planner_agent.queries[0]
    assert "MU 5101 2026-07-01 08:00 -> 2026-07-01 10:15" not in planner_agent.queries[0]

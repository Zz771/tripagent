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


def test_enrich_attraction_images_populates_trip_plan_before_response():
    install_trip_planner_import_stubs()
    planner_module = load_trip_planner_module()
    from app.models.schemas import TripPlan

    trip_plan = TripPlan.model_validate(
        {
            "city": "北京",
            "start_date": "2026-06-25",
            "end_date": "2026-06-26",
            "overall_suggestions": "test",
            "days": [
                {
                    "date": "2026-06-25",
                    "day_index": 0,
                    "description": "d1",
                    "transportation": "公共交通",
                    "accommodation": "经济型酒店",
                    "attractions": [
                        {
                            "name": "天安门广场",
                            "address": "北京",
                            "location": {"longitude": 116.397, "latitude": 39.908},
                            "visit_duration": 60,
                            "description": "desc",
                            "photos": [],
                            "image_url": None,
                        }
                    ],
                    "meals": [],
                }
            ],
            "weather_info": [],
        }
    )

    fake_service = types.SimpleNamespace(
        get_poi_photos=lambda poi_id="", poi_name=None, city=None: ["https://example.com/tiananmen.jpg"]
    )

    planner = object.__new__(planner_module.MultiAgentTripPlanner)
    original_get_amap_service = planner_module.get_amap_service
    planner_module.get_amap_service = lambda: fake_service
    try:
        planner._enrich_attraction_images(trip_plan, "北京")
    finally:
        planner_module.get_amap_service = original_get_amap_service

    attraction = trip_plan.days[0].attractions[0]
    assert attraction.image_url == "https://example.com/tiananmen.jpg"
    assert attraction.photos == ["https://example.com/tiananmen.jpg"]

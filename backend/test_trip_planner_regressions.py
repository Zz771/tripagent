from pathlib import Path
import importlib
import sys
import types
from unittest.mock import Mock
from starlette.requests import Request

def install_trip_planner_import_stubs():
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


def install_run_import_stubs():
    config = types.ModuleType("app.config")
    config.get_settings = lambda: types.SimpleNamespace(
        host="0.0.0.0",
        port=8000,
        log_level="INFO",
    )
    sys.modules["app.config"] = config


def install_trip_route_import_stubs():
    agent_module = types.ModuleType("app.agents.trip_planner_agent")
    agent_module.get_trip_planner_agent = lambda: None
    sys.modules["app.agents.trip_planner_agent"] = agent_module


def install_api_main_import_stubs():
    config = types.ModuleType("app.config")
    config.get_settings = lambda: types.SimpleNamespace(
        app_name="test-app",
        app_version="1.0.0",
        get_cors_origins_list=lambda: ["http://localhost:5173"],
    )
    config.validate_config = lambda: True
    config.print_config = lambda: None
    sys.modules["app.config"] = config

    route_module = types.ModuleType("app.api.routes.trip")
    route_module.router = object()
    sys.modules["app.api.routes.trip"] = route_module


def install_flight_tool_import_stubs():
    sys.modules.pop("app.tools.rollinggo_flight_tool", None)

    hello_agents = types.ModuleType("hello_agents")
    sys.modules["hello_agents"] = hello_agents

    tools_module = types.ModuleType("hello_agents.tools")
    sys.modules["hello_agents.tools"] = tools_module

    base_module = types.ModuleType("hello_agents.tools.base")

    class Tool:
        def __init__(self, *args, **kwargs):
            pass

    class ToolParameter:
        pass

    def tool_action(name, description):
        def decorator(func):
            func.name = name
            func.description = description
            return func

        return decorator

    base_module.Tool = Tool
    base_module.ToolParameter = ToolParameter
    base_module.tool_action = tool_action
    sys.modules["hello_agents.tools.base"] = base_module

    config = types.ModuleType("app.config")
    config.get_settings = lambda: types.SimpleNamespace(rollinggo_api_key="test-key")
    sys.modules["app.config"] = config


def import_trip_request():
    from app.models.schemas import TripRequest

    return TripRequest


def make_trip_request(origin_city="上海"):
    TripRequest = import_trip_request()
    return TripRequest(
        city="北京",
        origin_city=origin_city,
        start_date="2026-06-25",
        end_date="2026-06-27",
        travel_days=3,
        transportation="公共交通",
        accommodation="经济型酒店",
        preferences=[],
        free_text_input="",
    )


def test_planner_query_includes_origin_city_when_provided():
    install_trip_planner_import_stubs()
    from app.agents.trip_planner_agent import MultiAgentTripPlanner

    request = make_trip_request()

    query = MultiAgentTripPlanner._build_planner_query(
        None,
        request,
        attractions="景点信息",
        weather="天气信息",
        hotels="酒店信息",
        flights="航班信息",
    )

    assert "- 出发城市: 上海" in query


def test_uvicorn_runs_single_process_by_default():
    install_run_import_stubs()
    from run import build_uvicorn_options

    options = build_uvicorn_options()

    assert options["reload"] is False
    assert "reload_dirs" not in options


def test_app_logging_writes_to_file(tmp_path):
    install_run_import_stubs()
    from run import configure_logging

    log_file = tmp_path / "app.log"
    configure_logging("INFO", log_file=log_file)

    logger = __import__("logging").getLogger("trip_planner.test")
    logger.info("file log probe")

    assert "file log probe" in log_file.read_text(encoding="utf-8")


def test_trip_route_request_log_is_printed_to_terminal(capsys):
    install_trip_route_import_stubs()
    from app.api.routes import trip

    message = trip._format_trip_request_log(make_trip_request(), user_id="user_1")
    trip._emit_info(message, logger=Mock())

    captured = capsys.readouterr()
    assert "收到旅行规划请求" in captured.out
    assert "origin_city=上海" in captured.out


def test_trip_planner_agent_log_is_printed_to_terminal(capsys):
    install_trip_planner_import_stubs()
    from app.agents import trip_planner_agent

    trip_planner_agent._emit_agent_info("开始多智能体协作规划旅行", logger=Mock())

    captured = capsys.readouterr()
    assert "INFO:trip_planner.agent:开始多智能体协作规划旅行" in captured.out


def test_http_request_log_is_printed_before_routing(capsys):
    install_api_main_import_stubs()
    from app.api import main

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/trip/plan",
        "headers": [],
        "query_string": b"",
        "server": ("testserver", 80),
        "scheme": "http",
        "client": ("127.0.0.1", 12345),
    }
    request = Request(scope)
    main._log_http_request_start(request, logger=Mock())

    captured = capsys.readouterr()
    assert "INFO:trip_planner.http:HTTP request started method=POST path=/api/trip/plan" in captured.out


def test_search_airports_accepts_airport_information_list(monkeypatch):
    install_flight_tool_import_stubs()
    flight_tool_module = importlib.import_module("app.tools.rollinggo_flight_tool")
    RollingGoFlightTool = flight_tool_module.RollingGoFlightTool

    monkeypatch.setattr(
        flight_tool_module,
        "_call_tool",
        lambda tool_name, arguments: {
            "airportInformationList": [
                {
                    "airportName": "福州长乐国际机场",
                    "airportCode": "FOC",
                    "cityName": "福州",
                }
            ]
        },
    )

    result = RollingGoFlightTool().search_airports("福州")

    assert "福州长乐国际机场" in result
    assert "FOC" in result
    assert "福州" in result

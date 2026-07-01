import importlib
import sys
import types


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


def test_search_airports_accepts_air_port_information_list(monkeypatch):
    install_flight_tool_import_stubs()
    flight_tool_module = importlib.import_module("app.tools.rollinggo_flight_tool")
    tool = flight_tool_module.RollingGoFlightTool()

    monkeypatch.setattr(
        flight_tool_module,
        "_call_tool",
        lambda tool_name, arguments: {
            "message": "机场搜索成功",
            "airPortInformationList": [
                {
                    "airportCode": "TFU",
                    "airportName": "Tianfu Airport",
                    "cityCode": "CTU",
                    "cityName": "Chengdu",
                    "countryCode": "CN",
                    "countryName": "China",
                    "timeZone": "+08:00",
                }
            ],
        },
    )

    result = tool.search_airports("成都")

    assert "Tianfu Airport" in result
    assert "cityCode:CTU" in result
    assert "airportCode:TFU" in result
    assert "cityName:Chengdu" in result

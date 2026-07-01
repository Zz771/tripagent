"""RollingGo flight MCP tool."""

import json
import logging
from typing import Any, Dict, List

import httpx

from hello_agents.tools.base import Tool, ToolParameter, tool_action

from ..config import get_settings

logger = logging.getLogger("trip_planner.flight_tool")

_MCP_URL = "https://mcp.rollinggo.cn/mcp/flight"
_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}


def _call_tool(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    api_key = get_settings().rollinggo_api_key
    headers = {**_HEADERS, "Authorization": f"Bearer {api_key}"}
    response = httpx.post(
        _MCP_URL,
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        },
        timeout=20,
    )
    response.raise_for_status()
    result = response.json()
    content = result.get("result", {}).get("content", [])
    if content and content[0].get("type") == "text":
        return json.loads(content[0]["text"])
    return {}


def _extract_airports(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]

    if not isinstance(payload, dict):
        return []

    for key in (
        "airPortInformationList",
        "airportInformationList",
        "airports",
        "data",
        "list",
        "items",
        "records",
    ):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]

    nested = payload.get("result")
    if nested is not None:
        return _extract_airports(nested)

    return []


def _airport_value(airport: Dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = airport.get(key)
        if value:
            return str(value)
    return ""


def _format_airport_line(airport: Dict[str, Any]) -> str:
    airport_name = _airport_value(airport, "airportName", "name", "fullName")
    airport_code = _airport_value(airport, "airportCode", "code", "iataCode", "iata")
    city_name = _airport_value(airport, "cityName", "city", "locationCityName")
    city_code = _airport_value(airport, "cityCode")
    country_name = _airport_value(airport, "countryName")
    timezone = _airport_value(airport, "timeZone")

    extras = []
    if country_name:
        extras.append(f"国家:{country_name}")
    if timezone:
        extras.append(f"时区:{timezone}")

    suffix = f"  {'  '.join(extras)}" if extras else ""
    return (
        f"- {airport_name}"
        f"  cityCode:{city_code}"
        f"  airportCode:{airport_code}"
        f"  cityName:{city_name}"
        f"{suffix}"
    )


class RollingGoFlightTool(Tool):
    """RollingGo flight search tool."""

    def __init__(self):
        super().__init__(
            name="rollinggo_flight",
            description="Search flights and airport codes through RollingGo MCP.",
            expandable=True,
        )

    def run(self, parameters: Dict[str, Any]) -> str:
        return "请使用展开后的子工具调用"

    def get_parameters(self) -> List[ToolParameter]:
        return []

    def search_airports_data(self, keyword: str) -> List[Dict[str, Any]]:
        data = _call_tool("searchAirports", {"keyword": keyword})
        return _extract_airports(data)

    def resolve_city_code(self, keyword: str) -> str:
        airports = self.search_airports_data(keyword)
        for airport in airports:
            city_code = _airport_value(airport, "cityCode")
            if city_code:
                return city_code
        return ""

    def search_flights_data(
        self,
        from_city: str,
        to_city: str,
        from_date: str,
        trip_type: str = "ONE_WAY",
        adult_number: int = 1,
        child_number: int = 0,
        cabin_grade: str = "ECONOMY",
        ret_date: str = "",
        from_airport: str = "",
        to_airport: str = "",
    ) -> List[Dict[str, Any]]:
        args: Dict[str, Any] = {
            "fromDate": from_date,
            "tripType": trip_type,
            "adultNumber": adult_number,
            "childNumber": child_number,
            "cabinGrade": cabin_grade,
        }
        if from_airport:
            args["fromAirport"] = from_airport
        else:
            args["fromCity"] = from_city

        if to_airport:
            args["toAirport"] = to_airport
        else:
            args["toCity"] = to_city
        if ret_date:
            args["retDate"] = ret_date

        logger.info(
            "searchFlights request from_city=%s to_city=%s from_airport=%s to_airport=%s from_date=%s trip_type=%s cabin_grade=%s ret_date=%s",
            from_city,
            to_city,
            from_airport or "-",
            to_airport or "-",
            from_date,
            trip_type,
            cabin_grade,
            ret_date or "-",
        )
        print(
            "INFO:trip_planner.flight_tool:"
            f"searchFlights request from_city={from_city} to_city={to_city} "
            f"from_airport={from_airport or '-'} to_airport={to_airport or '-'} "
            f"from_date={from_date} trip_type={trip_type} cabin_grade={cabin_grade} "
            f"ret_date={ret_date or '-'}",
            flush=True,
        )

        try:
            data = _call_tool("searchFlights", args)
        except Exception as exc:
            logger.exception("searchFlights failed args=%s", args)
            print(
                "ERROR:trip_planner.flight_tool:"
                f"searchFlights failed args={args} error={exc}",
                flush=True,
            )
            raise

        flights = data.get("flightInformationList", [])
        logger.info(
            "searchFlights response keys=%s flight_count=%s message=%s",
            list(data.keys()),
            len(flights) if isinstance(flights, list) else "non-list",
            data.get("message", ""),
        )
        print(
            "INFO:trip_planner.flight_tool:"
            f"searchFlights response keys={list(data.keys())} "
            f"flight_count={len(flights) if isinstance(flights, list) else 'non-list'} "
            f"message={data.get('message', '')}",
            flush=True,
        )

        if not isinstance(flights, list):
            logger.warning("searchFlights returned non-list flightInformationList raw=%s", data)
            print(
                "WARN:trip_planner.flight_tool:"
                f"searchFlights returned non-list flightInformationList raw={data}",
                flush=True,
            )
            return []

        if not flights:
            logger.warning("searchFlights returned no flights raw=%s", data)
            print(
                "WARN:trip_planner.flight_tool:"
                f"searchFlights returned no flights raw={data}",
                flush=True,
            )
            return []

        return [flight for flight in flights if isinstance(flight, dict)]

    @tool_action("search_flights", "搜索指定日期和航线的航班，返回票价和时刻信息")
    def search_flights(
        self,
        from_city: str,
        to_city: str,
        from_date: str,
        trip_type: str = "ONE_WAY",
        adult_number: int = 1,
        child_number: int = 0,
        cabin_grade: str = "ECONOMY",
        ret_date: str = "",
    ) -> str:
        try:
            flights = self.search_flights_data(
                from_city=from_city,
                to_city=to_city,
                from_date=from_date,
                trip_type=trip_type,
                adult_number=adult_number,
                child_number=child_number,
                cabin_grade=cabin_grade,
                ret_date=ret_date,
            )
            if not flights:
                return f"未找到 {from_city} 到 {to_city} 在 {from_date} 的航班"

            lines = [f"{from_city} -> {to_city} {from_date} 航班列表:"]
            for flight in flights[:8]:
                segments = flight.get("fromSegments", [])
                price = flight.get("totalAdultPrice", "")
                carrier = flight.get("validatingCarrier", "")
                if not segments:
                    continue

                segment = segments[0]
                dep_time = segment.get("depTime", "")[:16].replace("T", " ")
                arr_time = segment.get("arrTime", "")[:16].replace("T", " ")
                stops = "直飞" if len(segments) == 1 else f"{len(segments) - 1}次经停"
                flight_number = segment.get("flightNumber", "")
                lines.append(
                    f"- {carrier} {flight_number} {dep_time} -> {arr_time} {stops} 成人票价:{price} CNY"
                )

            return "\n".join(lines)
        except Exception as exc:
            return f"航班搜索失败: {exc}"

    @tool_action("search_airports", "根据关键词搜索机场信息")
    def search_airports(self, keyword: str) -> str:
        try:
            airports = self.search_airports_data(keyword)
            if not airports:
                return f"未找到与 {keyword} 匹配的机场"

            lines = [
                f"与 {keyword} 匹配的机场：",
                "预订城市航线时优先使用 cityCode；用户明确指定机场时再使用 airportCode。",
            ]
            for airport in airports[:5]:
                lines.append(_format_airport_line(airport))
            return "\n".join(lines)
        except Exception as exc:
            return f"机场搜索失败: {exc}"

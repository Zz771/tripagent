"""RollingGo 酒店 MCP 工具"""

import json
import httpx
from typing import List, Dict, Any
from hello_agents.tools.base import Tool, ToolParameter, tool_action
from ..config import get_settings

_MCP_URL = "https://mcp.rollinggo.cn/mcp"
_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}


def _call_tool(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    api_key = get_settings().rollinggo_api_key
    headers = {**_HEADERS, "Authorization": f"Bearer {api_key}"}
    resp = httpx.post(
        _MCP_URL,
        headers=headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
              "params": {"name": tool_name, "arguments": arguments}},
        timeout=20,
    )
    resp.raise_for_status()
    result = resp.json()
    content = result.get("result", {}).get("content", [])
    if content and content[0].get("type") == "text":
        return json.loads(content[0]["text"])
    return {}


class RollingGoHotelTool(Tool):
    """RollingGo 酒店搜索工具"""

    def __init__(self):
        super().__init__(
            name="rollinggo_hotel",
            description="通过 RollingGo MCP 搜索全球酒店，获取实时价格和详情",
            expandable=True,
        )

    def run(self, parameters: Dict[str, Any]) -> str:
        return "请使用展开后的子工具调用"

    def get_parameters(self) -> List[ToolParameter]:
        return []

    def search_hotels_data(
        self,
        place: str,
        origin_query: str,
        place_type: str = "城市",
        size: int = 5,
    ) -> List[Dict[str, Any]]:
        data = _call_tool("searchHotels", {
            "place": place,
            "originQuery": origin_query,
            "placeType": place_type,
            "size": min(size, 20),
        })
        hotels = data.get("hotelInformationList", [])
        if isinstance(hotels, list):
            return [hotel for hotel in hotels if isinstance(hotel, dict)]
        return []

    def get_hotel_detail_data(
        self,
        hotel_id: str | int = "",
        name: str = "",
        check_in_date: str = "",
        check_out_date: str = "",
    ) -> Dict[str, Any]:
        args: Dict[str, Any] = {}
        if hotel_id:
            args["hotelId"] = hotel_id
        if name:
            args["name"] = name
        if check_in_date or check_out_date:
            date_param: Dict[str, Any] = {}
            if check_in_date:
                date_param["checkInDate"] = check_in_date
            if check_out_date:
                date_param["checkOutDate"] = check_out_date
            args["dateParam"] = date_param
        return _call_tool("getHotelDetail", args)

    @tool_action("search_hotels", "搜索指定城市或地点的酒店，返回实时价格列表")
    def search_hotels(
        self,
        place: str,
        origin_query: str,
        place_type: str = "城市",
        size: int = 5,
    ) -> str:
        """搜索酒店

        Args:
            place: 目标城市或地点名称，如"三亚"
            origin_query: 用户原始查询语句，如"三亚五星级海景酒店"
            place_type: 地点类型，可选值：城市/景点/机场/火车站/酒店/区/县/详细地址
            size: 返回酒店数量，默认5，最多20
        """
        try:
            hotels = self.search_hotels_data(place, origin_query, place_type, size)
            if not hotels:
                return f"未找到 {place} 的酒店"
            lines = [f"在{place}找到以下酒店："]
            for h in hotels:
                price_info = h.get("price", {}) or {}
                price = price_info.get("lowestPrice", "价格未知")
                currency = price_info.get("currency", "CNY")
                stars = h.get("starRating", "")
                star_str = f"{int(stars)}星" if stars else ""
                lines.append(
                    f"- {h.get('name')}  {star_str}"
                    f"  地址:{h.get('address', '')}"
                    f"  最低价:{price} {currency}/晚"
                    f"  ID:{h.get('hotelId', '')}"
                )
            return "\n".join(lines)
        except Exception as e:
            return f"酒店搜索失败: {e}"

    @tool_action("get_hotel_detail", "获取指定酒店的详情、价格和房型信息")
    def get_hotel_detail(self, hotel_id: str, name: str = "") -> str:
        """获取酒店详情

        Args:
            hotel_id: 酒店唯一 ID，从 search_hotels 结果中获取
            name: 酒店名称（与 hotel_id 二选一）
        """
        try:
            data = self.get_hotel_detail_data(hotel_id=hotel_id, name=name)
            hotel = data.get("hotel") or data
            lines = [
                f"酒店名称：{hotel.get('name', '')}",
                f"地址：{hotel.get('address', '')}",
                f"星级：{hotel.get('starRating', '')}",
                f"品牌：{hotel.get('brand', '')}",
            ]
            price = hotel.get("price", {}) or {}
            if price.get("hasPrice"):
                lines.append(f"最低价格：{price.get('lowestPrice')} {price.get('currency', 'CNY')}/晚")
            return "\n".join(lines)
        except Exception as e:
            return f"获取酒店详情失败: {e}"

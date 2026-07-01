"""高德地图工具 - 通过 REST API 实现 POI 搜索和天气查询"""

import requests
from typing import List, Dict, Any
from hello_agents.tools.base import Tool, ToolParameter, tool_action
from ..config import get_settings


class AmapTool(Tool):
    """高德地图工具，提供 POI 搜索和天气查询能力"""

    def __init__(self):
        super().__init__(
            name="amap",
            description="高德地图服务：POI 景点搜索、天气查询",
            expandable=True,
        )
        self._api_key = get_settings().amap_api_key

    def run(self, parameters: Dict[str, Any]) -> str:
        return "请使用展开后的子工具调用"

    def get_parameters(self) -> List[ToolParameter]:
        return []

    # ---- 子工具 1: POI 搜索 ----
    @tool_action("amap_maps_text_search", "搜索城市内的 POI 景点/酒店/餐厅等")
    def search_poi(self, keywords: str, city: str) -> str:
        """搜索 POI

        Args:
            keywords: 搜索关键词，如"历史文化"、"酒店"
            city: 城市名称，如"北京"
        """
        try:
            resp = requests.get(
                "https://restapi.amap.com/v5/place/text",
                params={
                    "key": self._api_key,
                    "keywords": keywords,
                    "region": city,
                    "citylimit": "true",
                    "page_size": 10,
                    "show_fields": "business",
                },
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
            pois = data.get("pois", [])
            if not pois:
                return f"未找到 {city} 的 {keywords} 相关地点"
            lines = [f"在{city}找到以下{keywords}相关地点："]
            for p in pois[:8]:
                name = p.get("name", "")
                address = p.get("address", "")
                biz = p.get("business", {}) or {}
                rating = biz.get("rating", "")
                rating_str = f"  评分:{rating}" if rating else ""
                lines.append(f"- {name}  地址:{address}{rating_str}")
            return "\n".join(lines)
        except Exception as e:
            return f"POI 搜索失败: {e}"

    # ---- 子工具 2: 天气查询 ----
    @tool_action("amap_maps_weather", "查询城市天气预报")
    def get_weather(self, city: str) -> str:
        """查询天气

        Args:
            city: 城市名称，如"北京"
        """
        try:
            resp = requests.get(
                "https://restapi.amap.com/v3/weather/weatherInfo",
                params={
                    "key": self._api_key,
                    "city": city,
                    "extensions": "all",
                    "output": "JSON",
                },
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
            forecasts = data.get("forecasts", [])
            if not forecasts:
                return f"未获取到 {city} 的天气信息"
            casts = forecasts[0].get("casts", [])
            lines = [f"{city} 天气预报："]
            for c in casts:
                lines.append(
                    f"- {c.get('date')}  白天:{c.get('dayweather')} {c.get('daytemp')}℃"
                    f"  夜间:{c.get('nightweather')} {c.get('nighttemp')}℃"
                    f"  {c.get('daywind')}风 {c.get('daypower')}级"
                )
            return "\n".join(lines)
        except Exception as e:
            return f"天气查询失败: {e}"

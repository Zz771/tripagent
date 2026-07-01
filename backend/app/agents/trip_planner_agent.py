"""多智能体旅行规划系统"""

import json
import logging
from typing import Dict, Any, List
from hello_agents import SimpleAgent
from ..services.llm_service import get_llm
from ..models.schemas import (
    TripRequest,
    TripPlan,
    DayPlan,
    Attraction,
    Meal,
    WeatherInfo,
    Location,
    Hotel,
    FlightRecommendationItem,
    FlightJourneyRecommendations,
    FlightRecommendations,
)
from ..config import get_settings
from ..tools.amap_tool import AmapTool
from ..tools.rollinggo_hotel_tool import RollingGoHotelTool
from ..tools.rollinggo_flight_tool import RollingGoFlightTool

logger = logging.getLogger("trip_planner.agent")


def _emit_agent_info(message: str, logger=logger) -> None:
    logger.info(message)
    print(f"INFO:trip_planner.agent:{message}", flush=True)


def _emit_agent_error(message: str, logger=logger) -> None:
    logger.error(message)
    print(f"ERROR:trip_planner.agent:{message}", flush=True)


ATTRACTION_AGENT_PROMPT = """你是景点搜索专家。你的任务是根据城市和用户偏好搜索合适的景点。

**重要提示:**
你必须使用工具来搜索景点!不要自己编造景点信息!

**工具调用格式:**
使用maps_text_search工具时,必须严格按照以下格式:
`[TOOL_CALL:amap_maps_text_search:keywords=景点关键词,city=城市名]`

**示例:**
用户: "搜索北京的历史文化景点"
你的回复: [TOOL_CALL:amap_maps_text_search:keywords=历史文化,city=北京]

用户: "搜索上海的公园"
你的回复: [TOOL_CALL:amap_maps_text_search:keywords=公园,city=上海]

**注意:**
1. 必须使用工具,不要直接回答
2. 格式必须完全正确,包括方括号和冒号
3. 参数用逗号分隔
"""

WEATHER_AGENT_PROMPT = """你是天气查询专家。你的任务是查询指定城市的天气信息。

**重要提示:**
你必须使用工具来查询天气!不要自己编造天气信息!

**工具调用格式:**
使用maps_weather工具时,必须严格按照以下格式:
`[TOOL_CALL:amap_maps_weather:city=城市名]`
"""

HOTEL_AGENT_PROMPT = """你是酒店推荐专家。你的任务是根据城市和景点位置推荐合适的酒店。

**重要提示:**
你必须使用工具来搜索酒店!不要自己编造酒店信息!
"""

FLIGHT_AGENT_PROMPT = """你是航班推荐专家。你的任务是基于已经提供的候选航班，挑选 1-2 个最优方案。

**重要提示:**
1. 不要再次调用工具搜索航班。
2. 只能根据输入中已有的候选航班做推荐，不要编造新的航班信息。
3. 优先考虑直飞、时间合适、价格合理的方案。
4. 输出简洁中文推荐，明确写出去程和返程各推荐哪一班；如果只有一个方向有数据，就只推荐该方向。
"""

PLANNER_AGENT_PROMPT = """你是行程规划专家。你的任务是根据景点信息和天气信息,生成详细的旅行计划。

请严格按照以下JSON格式返回旅行计划:
```json
{
  "city": "城市名称",
  "start_date": "YYYY-MM-DD",
  "end_date": "YYYY-MM-DD",
  "days": [
    {
      "date": "YYYY-MM-DD",
      "day_index": 0,
      "description": "第1天行程概述",
      "transportation": "交通方式",
      "accommodation": "住宿类型",
      "hotel": {
        "name": "酒店名称",
        "address": "酒店地址",
        "location": {"longitude": 116.397128, "latitude": 39.916527},
        "price_range": "最低价:XXX CNY/晚",
        "rating": "4.5",
        "distance": "距离景点2公里",
        "type": "经济型酒店",
        "estimated_cost": 400
      },
      "attractions": [
        {
          "name": "景点名称",
          "address": "详细地址",
          "location": {"longitude": 116.397128, "latitude": 39.916527},
          "visit_duration": 120,
          "description": "景点详细描述",
          "category": "景点类别",
          "ticket_price": 60
        }
      ],
      "meals": [
        {"type": "breakfast", "name": "早餐推荐", "description": "早餐描述", "estimated_cost": 30},
        {"type": "lunch", "name": "午餐推荐", "description": "午餐描述", "estimated_cost": 50},
        {"type": "dinner", "name": "晚餐推荐", "description": "晚餐描述", "estimated_cost": 80}
      ]
    }
  ],
  "weather_info": [
    {
      "date": "YYYY-MM-DD",
      "day_weather": "晴",
      "night_weather": "多云",
      "day_temp": 25,
      "night_temp": 15,
      "wind_direction": "南风",
      "wind_power": "1-3级"
    }
  ],
  "overall_suggestions": "总体建议",
  "budget": {
    "total_attractions": 180,
    "total_hotels": 1200,
    "total_meals": 480,
    "total_transportation": 200,
    "total": 2060
  }
}
```

重要规则：
1. hotel.name、hotel.address、hotel.price_range 必须从“酒店信息”中的 RollingGo 实时结果原样复制。
2. 禁止编造酒店名、地址、评分或“300-500元/晚”这类区间价格。
3. 如果酒店信息中有“最低价:809.0 CNY/晚”，hotel.price_range 必须填“809.0 CNY/晚”，hotel.estimated_cost 必须填 809。
"""


class MultiAgentTripPlanner:
    """多智能体旅行规划系统"""

    def __init__(self):
        _emit_agent_info("开始初始化多智能体旅行规划系统...")

        try:
            self.llm = get_llm()
            settings = get_settings()

            _emit_agent_info("创建工具实例...")
            amap_tool = AmapTool()

            hotel_tool = None
            flight_tool = None
            if settings.rollinggo_api_key:
                hotel_tool = RollingGoHotelTool()
                flight_tool = RollingGoFlightTool()
                _emit_agent_info("RollingGo 酒店/机票工具已启用")
            else:
                _emit_agent_info("ROLLINGGO_API_KEY 未配置，酒店/机票功能不可用")

            self.attraction_agent = SimpleAgent(
                name="景点搜索专家",
                llm=self.llm,
                system_prompt=ATTRACTION_AGENT_PROMPT,
            )
            self.attraction_agent.add_tool(amap_tool)

            self.weather_agent = SimpleAgent(
                name="天气查询专家",
                llm=self.llm,
                system_prompt=WEATHER_AGENT_PROMPT,
            )
            self.weather_agent.add_tool(amap_tool)

            self.hotel_agent = SimpleAgent(
                name="酒店推荐专家",
                llm=self.llm,
                system_prompt=HOTEL_AGENT_PROMPT,
            )
            self.hotel_tool = hotel_tool
            if hotel_tool:
                self.hotel_agent.add_tool(hotel_tool)
            else:
                self.hotel_agent.add_tool(amap_tool)

            self.flight_agent = None
            self.flight_tool = None
            if flight_tool:
                _emit_agent_info("创建机票搜索Agent...")
                self.flight_agent = SimpleAgent(
                    name="机票搜索专家",
                    llm=self.llm,
                    system_prompt=FLIGHT_AGENT_PROMPT,
                )
                self.flight_agent.add_tool(flight_tool)
                self.flight_tool = flight_tool

            self.planner_agent = SimpleAgent(
                name="行程规划专家",
                llm=self.llm,
                system_prompt=PLANNER_AGENT_PROMPT,
            )

            _emit_agent_info("多智能体系统初始化成功")

        except Exception as e:
            _emit_agent_error(f"多智能体系统初始化失败: {e}")
            import traceback
            traceback.print_exc()
            raise

    def plan_trip(self, request: TripRequest, user_id: str = "") -> TripPlan:
        try:
            _emit_agent_info(
                "开始多智能体协作规划旅行 "
                f"user_id={user_id or '未提供'} "
                f"origin_city={request.origin_city or '未提供'} "
                f"destination_city={request.city} "
                f"date_range={request.start_date}~{request.end_date} "
                f"travel_days={request.travel_days}"
            )

            _emit_agent_info("步骤1: 搜索景点...")
            pref = request.preferences[0] if request.preferences else "景点"
            attraction_response = self.attraction_agent.run(
                f"搜索{request.city}的{pref}景点"
            )
            _emit_agent_info("景点搜索完成")

            _emit_agent_info("步骤2: 查询天气...")
            weather_response = self.weather_agent.run(
                f"查询{request.city}的天气预报"
            )
            _emit_agent_info("天气查询完成")

            _emit_agent_info("步骤3: 搜索酒店...")
            hotel_response, hotel_recommendations = self._load_hotel_recommendations(request)
            _emit_agent_info("酒店搜索完成")

            flight_response = ""
            flight_recommendations = None
            if self.flight_tool and request.origin_city:
                _emit_agent_info("搜索结构化航班...")
                flight_recommendations = self._load_flight_recommendations(request)
                flight_response = self._format_flights_for_planner(flight_recommendations)
                _emit_agent_info(
                    "结构化航班结果 "
                    f"departure_rows={len(flight_recommendations.departure.rows)} "
                    f"return_rows={len(flight_recommendations.return_.rows)}"
                )
                _emit_agent_info("结构化航班搜索完成")

            # if False and self.flight_agent:
            #     _emit_agent_info("步骤4: 搜索机票...")
            #     origin = request.origin_city or ""
            #     if origin:
            #         flight_query = (
            #             f"搜索{request.start_date}从{origin}出发前往{request.city}的经济舱单程机票，"
            #             f"成人1人，先用 search_airports 分别查询{origin}和{request.city}的机场代码"
            #         )
            #     else:
            #         flight_query = (
            #             f"搜索{request.start_date}前往{request.city}的经济舱单程机票，"
            #             f"成人1人，先用 search_airports 查询{request.city}的机场代码"
            #         )
            #     flight_response = self.flight_agent.run(flight_query)
            #    _emit_agent_info("机票搜索完成")

            _emit_agent_info("步骤5: 生成行程计划...")
            if getattr(self, "flight_agent", None) and flight_response:
                _emit_agent_info("步骤4: 生成航班推荐...")
                flight_query = (
                    f"请基于以下候选航班，为用户推荐 1-2 个最优方案。\n"
                    f"出发城市: {request.origin_city or '未提供'}\n"
                    f"目的地城市: {request.city}\n"
                    f"出行日期: {request.start_date} 至 {request.end_date}\n"
                    f"用户偏好: 优先经济舱、兼顾价格与时刻。\n\n"
                    f"候选航班:\n{flight_response}"
                )
                flight_response = self.flight_agent.run(flight_query)
                _emit_agent_info("航班推荐完成")

            planner_query = self._build_planner_query(
                request, attraction_response, weather_response,
                hotel_response, flight_response, include_flights=bool(flight_response)
            )
            planner_response = self.planner_agent.run(planner_query)
            _emit_agent_info("行程规划完成")

            trip_plan = self._parse_response(planner_response, request)
            if hotel_recommendations:
                self._apply_hotel_recommendations(trip_plan, hotel_recommendations)
                self._sync_hotel_budget(trip_plan)
            if flight_recommendations:
                trip_plan.flight_recommendations = flight_recommendations

            _emit_agent_info("旅行计划生成完成")
            return trip_plan

        except Exception as e:
            _emit_agent_error(f"生成旅行计划失败: {e}")
            import traceback
            traceback.print_exc()
            return self._create_fallback_plan(request)

    def _build_planner_query(
        self,
        request: TripRequest,
        attractions: str,
        weather: str,
        hotels: str,
        flights: str = "",
        include_flights: bool = True,
    ) -> str:
        query = f"""请根据以下信息生成{request.city}的{request.travel_days}天旅行计划：

**基本信息：**
- 出发城市: {request.origin_city or '未提供'}
- 城市: {request.city}
- 日期: {request.start_date} 至 {request.end_date}
- 天数: {request.travel_days}天
- 交通方式: {request.transportation}
- 住宿偏好: {request.accommodation}
- 偏好: {', '.join(request.preferences) if request.preferences else '无'}

**景点信息：**
{attractions}

**天气信息：**
{weather}

**酒店信息（RollingGo真实数据，必须原样使用，禁止修改名称和价格）：**
{hotels}

**酒店字段填写规则：**
- hotel.name：从上方酒店列表中选一家，直接复制酒店名称，不得修改
- hotel.address：直接复制对应酒店的地址
- hotel.price_range：直接复制"最低价:XXX CNY/晚"，例如"809.0 CNY/晚"
- hotel.estimated_cost：填写最低价对应的整数数字，例如809
- hotel.type：根据星级填写，5星=豪华酒店，4星=舒适型酒店，3星及以下=经济型酒店
"""
        if flights and include_flights:
            origin = request.origin_city or "未提供"
            query += f"\n**机票信息：**\n- 用户填写的出发城市: {origin}\n- 目的地城市: {request.city}\n{flights}\n"

        if request.free_text_input:
            query += f"\n**额外要求：** {request.free_text_input}"

        return query

    def _load_hotel_recommendations(self, request: TripRequest) -> tuple[str, List[Dict[str, Any]]]:
        query = (
            f"搜索{request.city}的{request.accommodation}，查询5家，"
            f"原始需求：{request.city}{request.accommodation}"
        )
        if getattr(self, "hotel_tool", None) and hasattr(self.hotel_tool, "search_hotels_data"):
            hotels = self.hotel_tool.search_hotels_data(
                place=request.city,
                origin_query=f"{request.city}{request.accommodation}",
                place_type="城市",
                size=5,
            )
            filtered_hotels = self._filter_hotels_by_preference(hotels, request.accommodation)
            filtered_hotels = self._enrich_hotels_with_details(filtered_hotels, request)
            return self._format_hotels_for_planner(filtered_hotels, request.city), filtered_hotels

        return self.hotel_agent.run(query), []

    def _enrich_hotels_with_details(
        self,
        hotels: List[Dict[str, Any]],
        request: TripRequest,
    ) -> List[Dict[str, Any]]:
        if not hotels or not hasattr(self.hotel_tool, "get_hotel_detail_data"):
            return hotels

        enriched_hotels = []
        for hotel in hotels:
            detail = self.hotel_tool.get_hotel_detail_data(
                hotel_id=hotel.get("hotelId", ""),
                name=hotel.get("name", ""),
                check_in_date=request.start_date,
                check_out_date=request.end_date,
            )
            enriched = dict(hotel)
            enriched["detail"] = detail
            enriched_hotels.append(enriched)
        return enriched_hotels

    def _filter_hotels_by_preference(
        self,
        hotels: List[Dict[str, Any]],
        accommodation: str,
    ) -> List[Dict[str, Any]]:
        if not hotels:
            return []

        target_types = {
            "经济型酒店": {"经济型酒店"},
            "舒适型酒店": {"舒适型酒店"},
            "豪华酒店": {"豪华酒店"},
            "民宿": {"民宿"},
        }.get(accommodation)

        if not target_types:
            return hotels

        def hotel_type_rank(hotel: Dict[str, Any]) -> int:
            stars = hotel.get("starRating", "")
            try:
                star_number = int(float(stars))
            except (TypeError, ValueError):
                star_number = 0
            if star_number >= 5:
                return 3
            if star_number >= 4:
                return 2
            return 1

        preferred = [
            hotel for hotel in hotels
            if self._hotel_type_from_hotel(hotel) in target_types
        ]
        if preferred:
            return sorted(preferred, key=hotel_type_rank)

        return sorted(hotels, key=hotel_type_rank)

    def _format_hotels_for_planner(self, hotels: List[Dict[str, Any]], city: str) -> str:
        if not hotels:
            return f"未找到 {city} 的酒店"

        lines = [f"在{city}找到以下酒店："]
        for hotel in hotels:
            price_info = hotel.get("price", {}) or {}
            price = price_info.get("lowestPrice", "价格未知")
            currency = price_info.get("currency", "CNY")
            stars = hotel.get("starRating", "")
            star_str = f"{int(stars)}星" if stars else ""
            lines.append(
                f"- {hotel.get('name')}  {star_str}"
                f"  地址:{hotel.get('address', '')}"
                f"  最低价:{price} {currency}/晚"
                f"  ID:{hotel.get('hotelId', '')}"
            )
        return "\n".join(lines)

    def _apply_hotel_recommendations(self, trip_plan: TripPlan, hotels: List[Dict[str, Any]]) -> None:
        if not hotels:
            return

        hotel = self._hotel_from_recommendation(hotels[0])
        lodging_days = max(len(trip_plan.days) - 1, 0)
        for day in trip_plan.days[:lodging_days]:
            existing_distance = day.hotel.distance if day.hotel else ""
            day.hotel = hotel.model_copy(deep=True)
            if not day.hotel.distance:
                day.hotel.distance = existing_distance

        for day in trip_plan.days[lodging_days:]:
            day.hotel = None

    def _sync_hotel_budget(self, trip_plan: TripPlan) -> None:
        if not trip_plan.budget:
            return

        total_hotels = sum(
            day.hotel.estimated_cost
            for day in trip_plan.days
            if day.hotel
        )
        trip_plan.budget.total_hotels = total_hotels
        trip_plan.budget.total = (
            trip_plan.budget.total_attractions
            + trip_plan.budget.total_hotels
            + trip_plan.budget.total_meals
            + trip_plan.budget.total_transportation
        )

    def _hotel_from_recommendation(self, data: Dict[str, Any]) -> Hotel:
        lowest_price, currency = self._extract_realtime_hotel_price(data)
        price_range = f"{lowest_price} {currency}/晚" if lowest_price not in (None, "") else ""

        estimated_cost = 0
        try:
            estimated_cost = int(float(lowest_price))
        except (TypeError, ValueError):
            estimated_cost = 0

        stars = data.get("starRating", "")
        hotel_type = ""
        try:
            star_number = int(float(stars))
            if star_number >= 5:
                hotel_type = "豪华酒店"
            elif star_number >= 4:
                hotel_type = "舒适型酒店"
            else:
                hotel_type = "经济型酒店"
        except (TypeError, ValueError):
            hotel_type = ""

        return Hotel(
            name=str(data.get("name", "") or ""),
            address=str(data.get("address", "") or ""),
            price_range=price_range,
            rating=str(data.get("starRating", "") or ""),
            distance=self._format_hotel_distance(data),
            type=hotel_type,
            estimated_cost=estimated_cost,
        )

    def _extract_realtime_hotel_price(self, data: Dict[str, Any]) -> tuple[Any, str]:
        detail = data.get("detail") or {}
        room_rate_plans = detail.get("roomRatePlans", [])
        prices = []
        currency = "CNY"
        if isinstance(room_rate_plans, list):
            for plan in room_rate_plans:
                if not isinstance(plan, dict):
                    continue
                total_price = plan.get("totalPrice")
                if total_price in (None, "", 0):
                    continue
                try:
                    prices.append(float(total_price))
                except (TypeError, ValueError):
                    continue
                if plan.get("currency"):
                    currency = plan.get("currency")

        if prices:
            return min(prices), currency

        price_info = data.get("price", {}) or {}
        return price_info.get("lowestPrice"), price_info.get("currency", "CNY")

    def _format_hotel_distance(self, data: Dict[str, Any]) -> str:
        distance = data.get("distanceInMeters")
        if distance in (None, ""):
            return ""
        try:
            meters = int(float(distance))
        except (TypeError, ValueError):
            return ""
        if meters >= 1000:
            return f"距搜索中心约{meters / 1000:.1f}公里"
        return f"距搜索中心约{meters}米"

    def _hotel_type_from_hotel(self, data: Dict[str, Any]) -> str:
        stars = data.get("starRating", "")
        try:
            star_number = int(float(stars))
            if star_number >= 5:
                return "豪华酒店"
            if star_number >= 4:
                return "舒适型酒店"
            return "经济型酒店"
        except (TypeError, ValueError):
            return ""

    def _load_flight_recommendations(self, request: TripRequest) -> FlightRecommendations:
        def airport_codes(city_keyword: str) -> List[str]:
            if not hasattr(self.flight_tool, "search_airports_data"):
                return []

            airports = self.flight_tool.search_airports_data(city_keyword)
            codes: List[str] = []
            for airport in airports:
                code = str(airport.get("airportCode", "")).strip()
                if code and code not in codes:
                    codes.append(code)
            return codes

        def search_with_fallback(
            from_city_name: str,
            to_city_name: str,
            from_city_code: str,
            to_city_code: str,
            from_date: str,
        ) -> List[Dict[str, Any]]:
            flights = self.flight_tool.search_flights_data(
                from_city=from_city_code,
                to_city=to_city_code,
                from_date=from_date,
            )
            if flights:
                return flights

            from_airports = airport_codes(from_city_name)
            to_airports = airport_codes(to_city_name)
            _emit_agent_info(
                "航班机场兜底 "
                f"from_city={from_city_name} from_airports={from_airports or ['EMPTY']} "
                f"to_city={to_city_name} to_airports={to_airports or ['EMPTY']} "
                f"from_date={from_date}"
            )

            for from_airport in from_airports:
                for to_airport in to_airports:
                    airport_flights = self.flight_tool.search_flights_data(
                        from_city="",
                        to_city="",
                        from_date=from_date,
                        from_airport=from_airport,
                        to_airport=to_airport,
                    )
                    if airport_flights:
                        _emit_agent_info(
                            "航班机场兜底命中 "
                            f"from_airport={from_airport} "
                            f"to_airport={to_airport} "
                            f"from_date={from_date} "
                            f"flight_count={len(airport_flights)}"
                        )
                        return airport_flights

            return []

        origin_city = (request.origin_city or "").strip()
        destination_city = (request.city or "").strip()
        if not origin_city or not destination_city:
            _emit_agent_info(
                "航班查询跳过 "
                f"origin_city={origin_city or 'EMPTY'} "
                f"destination_city={destination_city or 'EMPTY'}"
            )
            return FlightRecommendations()

        _emit_agent_info(
            "航班查询参数 "
            f"origin_city={origin_city} "
            f"destination_city={destination_city} "
            f"departure_date={request.start_date} "
            f"return_date={request.end_date}"
        )

        origin_code = self.flight_tool.resolve_city_code(origin_city)
        destination_code = self.flight_tool.resolve_city_code(destination_city)
        _emit_agent_info(
            "航班城市代码 "
            f"origin_code={origin_code or 'EMPTY'} "
            f"destination_code={destination_code or 'EMPTY'}"
        )
        if not origin_code or not destination_code:
            return FlightRecommendations()

        departure_flights = search_with_fallback(
            from_city_name=origin_city,
            to_city_name=destination_city,
            from_city_code=origin_code,
            to_city_code=destination_code,
            from_date=request.start_date,
        )
        return_flights = search_with_fallback(
            from_city_name=destination_city,
            to_city_name=origin_city,
            from_city_code=destination_code,
            to_city_code=origin_code,
            from_date=request.end_date,
        )
        return self._build_flight_recommendations_from_data(departure_flights, return_flights)

    def _build_flight_recommendations_from_data(
        self,
        departure_flights: List[Dict[str, Any]],
        return_flights: List[Dict[str, Any]],
    ) -> FlightRecommendations:
        def build_rows(flights: List[Dict[str, Any]]) -> FlightJourneyRecommendations:
            rows: List[FlightRecommendationItem] = []
            for flight in flights[:8]:
                segments = flight.get("fromSegments", [])
                if not segments:
                    continue

                segment = segments[0]
                carrier = str(flight.get("validatingCarrier", "")).strip()
                flight_number = str(segment.get("flightNumber", "")).strip()
                stop_count = max(len(segments) - 1, 0)
                stop_type = "直飞" if stop_count == 0 else f"{stop_count}次经停"
                price = str(flight.get("totalAdultPrice", "")).strip()

                rows.append(FlightRecommendationItem(
                    flight_no=" ".join(part for part in [carrier, flight_number] if part),
                    departure_time=str(segment.get("depTime", "")).replace("T", " ")[:16],
                    arrival_time=str(segment.get("arrTime", "")).replace("T", " ")[:16],
                    stop_type=stop_type,
                    adult_price=f"¥{price}" if price else "",
                ))
            return FlightJourneyRecommendations(rows=rows)

        return FlightRecommendations(
            departure=build_rows(departure_flights),
            return_=build_rows(return_flights),
        )

    def _format_flights_for_planner(self, recommendations: FlightRecommendations | None) -> str:
        if not recommendations:
            return ""

        lines = []
        for label, journey in (("去程", recommendations.departure), ("返程", recommendations.return_)):
            if not journey.rows:
                continue
            lines.append(f"{label}航班列表:")
            for row in journey.rows[:4]:
                lines.append(
                    f"- {row.flight_no} {row.departure_time} -> {row.arrival_time} "
                    f"{row.stop_type} 成人票价:{row.adult_price}"
                )
        return "\n".join(lines)

    def _build_flight_recommendations(self, departure_text: str, return_text: str = "") -> FlightRecommendations:
        def collect_rows(text: str) -> List[FlightRecommendationItem]:
            rows: List[FlightRecommendationItem] = []
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                if stripped.startswith("- ") and "->" in stripped and "成人票价:" in stripped:
                    item = self._parse_flight_line(stripped[2:])
                    if item:
                        rows.append(item)
            return rows

        departure_rows = collect_rows(departure_text)
        return_rows = collect_rows(return_text)

        if not return_rows and departure_rows and len(departure_rows) > 4:
            return_rows = departure_rows[4:]
            departure_rows = departure_rows[:4]

        return FlightRecommendations(
            departure=FlightJourneyRecommendations(rows=departure_rows),
            return_=FlightJourneyRecommendations(rows=return_rows),
        )

    def _parse_flight_line(self, payload: str) -> FlightRecommendationItem | None:
        if " 成人票价:" not in payload or " -> " not in payload:
            return None

        left, price_part = payload.split(" 成人票价:", 1)
        before_arrival, arrival_and_stop = left.split(" -> ", 1)
        left_parts = before_arrival.split()
        if len(left_parts) < 3:
            return None

        flight_no = left_parts[0]
        departure_time = f"{left_parts[1]} {left_parts[2]}"
        arrival_parts = arrival_and_stop.split()
        if len(arrival_parts) < 3:
            return None

        arrival_time = f"{arrival_parts[0]} {arrival_parts[1]}"
        stop_type = arrival_parts[2]
        price = price_part.replace("CNY", "").strip()
        return FlightRecommendationItem(
            flight_no=flight_no,
            departure_time=departure_time,
            arrival_time=arrival_time,
            stop_type=stop_type,
            adult_price=f"¥{price}" if price else "",
        )

    def _parse_response(self, response: str, request: TripRequest) -> TripPlan:
        try:
            if "```json" in response:
                start = response.find("```json") + 7
                end = response.find("```", start)
                json_str = response[start:end].strip()
            elif "```" in response:
                start = response.find("```") + 3
                end = response.find("```", start)
                json_str = response[start:end].strip()
            elif "{" in response and "}" in response:
                start = response.find("{")
                end = response.rfind("}") + 1
                json_str = response[start:end]
            else:
                raise ValueError("响应中未找到JSON数据")

            data = json.loads(json_str)
            trip_plan = TripPlan(**data)
            self._normalize_trip_plan(trip_plan, request)
            return trip_plan

        except Exception as e:
            _emit_agent_error(f"解析响应失败: {e}，使用备用方案")
            return self._create_fallback_plan(request)

    def _normalize_trip_plan(self, trip_plan: TripPlan, request: TripRequest) -> None:
        self._ensure_day_attractions(trip_plan, request)

    def _ensure_day_attractions(self, trip_plan: TripPlan, request: TripRequest) -> None:
        for day in trip_plan.days[:-1]:
            if len(day.attractions) == 0:
                day.attractions = [
                    Attraction(
                        name=f"{request.city}景点1",
                        address=f"{request.city}市",
                        location=Location(longitude=116.4, latitude=39.9),
                        visit_duration=120,
                        description=f"{request.city}著名景点",
                        category="景点",
                    ),
                    Attraction(
                        name=f"{request.city}景点2",
                        address=f"{request.city}市",
                        location=Location(longitude=116.405, latitude=39.905),
                        visit_duration=120,
                        description=f"{request.city}著名景点",
                        category="景点",
                    ),
                ]

    def _create_fallback_plan(self, request: TripRequest) -> TripPlan:
        from datetime import datetime, timedelta

        start_date = datetime.strptime(request.start_date, "%Y-%m-%d")
        days = []
        for i in range(request.travel_days):
            current_date = start_date + timedelta(days=i)
            day_plan = DayPlan(
                date=current_date.strftime("%Y-%m-%d"),
                day_index=i,
                description=f"第{i+1}天行程",
                transportation=request.transportation,
                accommodation=request.accommodation,
                attractions=[
                    Attraction(
                        name=f"{request.city}景点{j+1}",
                        address=f"{request.city}市",
                        location=Location(
                            longitude=116.4 + i * 0.01 + j * 0.005,
                            latitude=39.9 + i * 0.01 + j * 0.005,
                        ),
                        visit_duration=120,
                        description=f"{request.city}著名景点",
                        category="景点",
                    )
                    for j in range(2)
                ],
                meals=[
                    Meal(type="breakfast", name=f"第{i+1}天早餐", description="当地特色早餐"),
                    Meal(type="lunch", name=f"第{i+1}天午餐", description="午餐推荐"),
                    Meal(type="dinner", name=f"第{i+1}天晚餐", description="晚餐推荐"),
                ],
            )
            days.append(day_plan)

        return TripPlan(
            city=request.city,
            start_date=request.start_date,
            end_date=request.end_date,
            days=days,
            weather_info=[],
            overall_suggestions=f"{request.city}{request.travel_days}日游行程，建议提前查看各景点开放时间。",
        )


_multi_agent_planner = None


def get_trip_planner_agent() -> MultiAgentTripPlanner:
    global _multi_agent_planner
    if _multi_agent_planner is None:
        _multi_agent_planner = MultiAgentTripPlanner()
    return _multi_agent_planner

"""旅行规划API路由"""

import logging
from fastapi import APIRouter, HTTPException, Header
from typing import Optional
from ...models.schemas import (
    TripRequest,
    TripPlanResponse,
    ErrorResponse
)
from ...agents.trip_planner_agent import get_trip_planner_agent

router = APIRouter(prefix="/trip", tags=["旅行规划"])
logger = logging.getLogger("trip_planner.api.trip")


def _emit_info(message: str, logger=logger) -> None:
    logger.info(message)
    print(f"INFO:trip_planner.api.trip:{message}", flush=True)


def _format_trip_request_log(request: TripRequest, user_id: str) -> str:
    return (
        "收到旅行规划请求 "
        f"user_id={user_id} "
        f"origin_city={request.origin_city or '未提供'} "
        f"destination_city={request.city} "
        f"date_range={request.start_date}~{request.end_date} "
        f"travel_days={request.travel_days} "
        f"transportation={request.transportation} "
        f"accommodation={request.accommodation} "
        f"preferences={request.preferences} "
        f"free_text={request.free_text_input or '无'}"
    )


@router.post(
    "/plan",
    response_model=TripPlanResponse,
    summary="生成旅行计划",
    description="根据用户输入的旅行需求,生成详细的旅行计划"
)
async def plan_trip(
    request: TripRequest,
    x_user_id: Optional[str] = Header(default="default", alias="X-User-Id")
):
    """
    生成旅行计划

    Args:
        request: 旅行请求参数
        x_user_id: 用户标识（请求头 X-User-Id，用于记忆系统）

    Returns:
        旅行计划响应
    """
    try:
        user_id = x_user_id or "default"

        _emit_info(_format_trip_request_log(request, user_id))

        agent = get_trip_planner_agent()
        trip_plan = agent.plan_trip(request, user_id=user_id)

        _emit_info(
            "旅行计划生成成功 "
            f"user_id={user_id} "
            f"origin_city={request.origin_city or '未提供'} "
            f"destination_city={request.city}"
        )

        return TripPlanResponse(
            success=True,
            message="旅行计划生成成功",
            data=trip_plan
        )

    except Exception as e:
        logger.exception("生成旅行计划失败: %s", str(e))
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"生成旅行计划失败: {str(e)}"
        )


@router.get(
    "/health",
    summary="健康检查",
    description="检查旅行规划服务是否正常"
)
async def health_check():
    """健康检查"""
    try:
        # 检查Agent是否可用
        agent = get_trip_planner_agent()
        
        return {
            "status": "healthy",
            "service": "trip-planner",
            "agent_name": agent.agent.name,
            "tools_count": len(agent.agent.list_tools())
        }
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"服务不可用: {str(e)}"
        )


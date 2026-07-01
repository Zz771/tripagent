import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, ".")
from app.tools.rollinggo_flight_tool import RollingGoFlightTool
import json, httpx

# 直接调原始 API 看返回格式
api_key = "mcp_ceb42ffb9773470dad3ba50dd8f76645"
headers = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
    "Authorization": f"Bearer {api_key}"
}

keywords = ["上海", "Shanghai", "SHA", "beijing", "BJS", "PEK"]
results = {}
for kw in keywords:
    resp = httpx.post(
        "https://mcp.rollinggo.cn/mcp/flight",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
              "params": {"name": "searchAirports", "arguments": {"keyword": kw}}},
        timeout=15
    )
    raw = resp.json()
    results[kw] = raw

with open("airport_raw.txt", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print("完成")

import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, ".")
from app.tools.rollinggo_flight_tool import RollingGoFlightTool

tool = RollingGoFlightTool()
sub_tools = {t.name: t for t in tool.get_expanded_tools()}

# 先查机场代码
print("查询上海机场...")
r1 = sub_tools["search_airports"].run({"keyword": "上海"})
with open("flight_out.txt", "w", encoding="utf-8") as f:
    f.write("=== 上海机场 ===\n" + r1 + "\n\n")

print("查询北京机场...")
r2 = sub_tools["search_airports"].run({"keyword": "北京"})
with open("flight_out.txt", "a", encoding="utf-8") as f:
    f.write("=== 北京机场 ===\n" + r2 + "\n\n")

print("搜索航班...")
r3 = sub_tools["search_flights"].run({
    "from_city": "SHA",
    "to_city": "BJS",
    "from_date": "2025-07-01",
    "trip_type": "ONE_WAY",
    "adult_number": 1,
    "child_number": 0,
    "cabin_grade": "ECONOMY"
})
with open("flight_out.txt", "a", encoding="utf-8") as f:
    f.write("=== 航班结果 ===\n" + r3 + "\n")
print("完成")

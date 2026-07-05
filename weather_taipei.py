"""台北市中山區 天氣回報 MCP Server

改寫自 MCP 官方教學（https://modelcontextprotocol.io/docs/develop/build-server）。
官方範例用美國氣象局 API（只能查美國），這裡改用免費、免金鑰、支援全球的
Open-Meteo API，讓它可以查到台灣各縣市的天氣。

提供的工具：
  - get_zhongshan_weather : 台北市中山區目前天氣 + 未來 3 天預報
  - get_weather_by_city   : 用縣市名稱查天氣（台灣各縣市）
  - get_weather_by_coords : 用經緯度查任一地點天氣
  - get_hourly_rain       : 逐小時降雨（未來數小時的雨量與降雨機率）
"""

from datetime import datetime
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

# 初始化 MCP server
mcp = FastMCP("weather-taipei")

# 常數
OPEN_METEO_BASE = "https://api.open-meteo.com/v1/forecast"
USER_AGENT = "weather-taipei-app/1.0"

# 台北市中山區大約座標
ZHONGSHAN_LAT = 25.0637
ZHONGSHAN_LON = 121.5265

# 台灣各縣市（及台北市各行政區）大約座標
TAIWAN_LOCATIONS: dict[str, tuple[float, float]] = {
    "台北市中山區": (25.0637, 121.5265),
    "台北市": (25.0330, 121.5654),
    "新北市": (25.0169, 121.4628),
    "基隆市": (25.1276, 121.7392),
    "桃園市": (24.9936, 121.3010),
    "新竹市": (24.8138, 120.9675),
    "新竹縣": (24.8387, 121.0177),
    "苗栗縣": (24.5602, 120.8214),
    "台中市": (24.1477, 120.6736),
    "彰化縣": (24.0518, 120.5161),
    "南投縣": (23.9609, 120.9719),
    "雲林縣": (23.7092, 120.4313),
    "嘉義市": (23.4801, 120.4491),
    "嘉義縣": (23.4518, 120.2555),
    "台南市": (22.9999, 120.2270),
    "高雄市": (22.6273, 120.3014),
    "屏東縣": (22.5519, 120.5487),
    "宜蘭縣": (24.7021, 121.7378),
    "花蓮縣": (23.9871, 121.6015),
    "台東縣": (22.7583, 121.1444),
    "澎湖縣": (23.5712, 119.5793),
    "金門縣": (24.4321, 118.3171),
    "連江縣": (26.1600, 119.9500),
}

# WMO 天氣代碼 → 中文描述
WEATHER_CODES = {
    0: "晴天", 1: "大致晴朗", 2: "局部多雲", 3: "陰天",
    45: "有霧", 48: "凍霧",
    51: "毛毛雨（小）", 53: "毛毛雨（中）", 55: "毛毛雨（大）",
    56: "凍毛雨（小）", 57: "凍毛雨（大）",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "凍雨（小）", 67: "凍雨（大）",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "陣雨（小）", 81: "陣雨（中）", 82: "陣雨（大）",
    85: "陣雪（小）", 86: "陣雪（大）",
    95: "雷雨", 96: "雷雨夾冰雹（小）", 99: "雷雨夾冰雹（大）",
}


def describe_code(code: int) -> str:
    """把 WMO 天氣代碼轉成中文。"""
    return WEATHER_CODES.get(code, f"未知天氣（代碼 {code}）")


def resolve_location(name: str) -> tuple[float, float, str] | None:
    """把縣市名稱對應到座標。支援部分關鍵字（例如「高雄」→「高雄市」）。"""
    name = name.strip()
    if name in TAIWAN_LOCATIONS:
        lat, lon = TAIWAN_LOCATIONS[name]
        return lat, lon, name
    for key, (lat, lon) in TAIWAN_LOCATIONS.items():
        if name and name in key:
            return lat, lon, key
    return None


async def make_request(params: dict[str, Any]) -> dict[str, Any] | None:
    """對 Open-Meteo API 發出請求，並做基本錯誤處理。"""
    headers = {"User-Agent": USER_AGENT}
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(OPEN_METEO_BASE, params=params,
                                    headers=headers, timeout=30.0)
            resp.raise_for_status()
            return resp.json()
        except Exception:
            return None


async def fetch_weather(lat: float, lon: float, place: str) -> str:
    """查詢並格式化某地目前天氣與未來 3 天預報。"""
    params = {
        "latitude": lat,
        "longitude": lon,
        "timezone": "Asia/Taipei",
        "current": ("temperature_2m,relative_humidity_2m,apparent_temperature,"
                    "precipitation,weather_code,wind_speed_10m"),
        "daily": ("weather_code,temperature_2m_max,temperature_2m_min,"
                  "precipitation_probability_max"),
        "forecast_days": 3,
    }
    data = await make_request(params)
    if not data or "current" not in data:
        return f"無法取得 {place} 的天氣資料，請稍後再試。"

    c = data["current"]
    lines = [
        f"📍 {place} 目前天氣（{c.get('time', '')}）",
        f"天氣狀況：{describe_code(c.get('weather_code', -1))}",
        f"溫度：{c.get('temperature_2m')}°C（體感 {c.get('apparent_temperature')}°C）",
        f"相對濕度：{c.get('relative_humidity_2m')}%",
        f"降雨量：{c.get('precipitation')} mm",
        f"風速：{c.get('wind_speed_10m')} km/h",
    ]

    daily = data.get("daily")
    if daily and daily.get("time"):
        lines.append("")
        lines.append("未來 3 天預報：")
        for i, day in enumerate(daily["time"]):
            desc = describe_code(daily["weather_code"][i])
            tmax = daily["temperature_2m_max"][i]
            tmin = daily["temperature_2m_min"][i]
            pop = daily["precipitation_probability_max"][i]
            lines.append(f"  {day}：{desc}，{tmin}~{tmax}°C，降雨機率 {pop}%")

    return "\n".join(lines)


async def fetch_hourly_rain(lat: float, lon: float, place: str, hours: int) -> str:
    """查詢並格式化某地未來數小時的逐小時降雨（雨量與降雨機率）。"""
    hours = max(1, min(hours, 48))  # 限制在 1~48 小時
    params = {
        "latitude": lat,
        "longitude": lon,
        "timezone": "Asia/Taipei",
        "current": "weather_code",
        "hourly": "precipitation,precipitation_probability",
        "forecast_days": 3,
    }
    data = await make_request(params)
    if not data or "hourly" not in data:
        return f"無法取得 {place} 的逐小時降雨資料，請稍後再試。"

    hourly = data["hourly"]
    times = hourly.get("time", [])
    rain = hourly.get("precipitation", [])
    pop = hourly.get("precipitation_probability", [])

    # 找出「現在」對應的時間索引，只顯示未來的時段
    now = data.get("current", {}).get("time", "")
    start = 0
    for i, t in enumerate(times):
        if t >= now:
            start = i
            break

    lines = [f"📍 {place} 未來 {hours} 小時逐小時降雨"]
    total = 0.0
    for i in range(start, min(start + hours, len(times))):
        t = times[i][11:16]  # 只取 HH:MM
        mm = rain[i] if i < len(rain) else 0
        p = pop[i] if i < len(pop) else 0
        total += mm or 0
        mark = "  ☔" if (mm and mm > 0) else ""
        lines.append(f"  {t}　{mm} mm　降雨機率 {p}%{mark}")

    lines.append("")
    lines.append(f"這段期間預估總雨量約 {round(total, 1)} mm。")
    return "\n".join(lines)


@mcp.tool()
async def get_zhongshan_weather() -> str:
    """取得台灣台北市中山區目前的天氣與未來 3 天預報。"""
    return await fetch_weather(ZHONGSHAN_LAT, ZHONGSHAN_LON, "台北市中山區")


@mcp.tool()
async def get_weather_by_city(city: str) -> str:
    """用台灣縣市名稱查詢天氣與未來 3 天預報。

    Args:
        city: 台灣縣市名稱，例如「台中市」「高雄市」「宜蘭縣」，也可只給關鍵字「高雄」。
    """
    loc = resolve_location(city)
    if not loc:
        available = "、".join(TAIWAN_LOCATIONS.keys())
        return f"找不到「{city}」。目前支援的地點：{available}"
    lat, lon, place = loc
    return await fetch_weather(lat, lon, place)


@mcp.tool()
async def get_weather_by_coords(latitude: float, longitude: float) -> str:
    """依經緯度取得任一地點的天氣與未來 3 天預報。

    Args:
        latitude: 緯度（例如台北約 25.06）
        longitude: 經度（例如台北約 121.53）
    """
    place = f"座標 ({latitude}, {longitude})"
    return await fetch_weather(latitude, longitude, place)


@mcp.tool()
async def get_hourly_rain(city: str = "台北市中山區", hours: int = 12) -> str:
    """取得台灣某地未來數小時的逐小時降雨（雨量與降雨機率）。

    Args:
        city: 台灣縣市名稱，預設「台北市中山區」。
        hours: 要看未來幾小時（1~48），預設 12。
    """
    loc = resolve_location(city)
    if not loc:
        available = "、".join(TAIWAN_LOCATIONS.keys())
        return f"找不到「{city}」。目前支援的地點：{available}"
    lat, lon, place = loc
    return await fetch_hourly_rain(lat, lon, place, hours)


if __name__ == "__main__":
    # 以 stdio 方式執行，供 Claude 桌面版等 MCP host 連線
    mcp.run(transport="stdio")

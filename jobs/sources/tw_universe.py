from __future__ import annotations

import json
import logging
import re
import time
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from typing import Any
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from jobs.io import write_json

LOG = logging.getLogger(__name__)

TIMEOUT = 30
SLEEP_S = 1.5
CODE_RE = re.compile(r"^[1-9][0-9]{3}$")

INDUSTRY_MAP: dict[str, tuple[str, str]] = {
    "01": ("水泥", "Cement"),
    "02": ("食品", "Food"),
    "03": ("塑膠", "Plastics"),
    "04": ("紡織纖維", "Textiles"),
    "05": ("電機機械", "Electric Machinery"),
    "06": ("電器電纜", "Electric Appliance & Cable"),
    "08": ("玻璃陶瓷", "Glass & Ceramics"),
    "09": ("造紙", "Paper"),
    "10": ("鋼鐵", "Iron & Steel"),
    "11": ("橡膠", "Rubber"),
    "12": ("汽車", "Automobile"),
    "14": ("建材營造", "Building & Construction"),
    "15": ("航運", "Shipping & Transportation"),
    "16": ("觀光餐旅", "Tourism & Hospitality"),
    "17": ("金融保險", "Finance & Insurance"),
    "18": ("貿易百貨", "Trading & Consumer Goods"),
    "19": ("綜合", "Conglomerate"),
    "20": ("其他", "Other"),
    "21": ("化學工業", "Chemical"),
    "22": ("生技醫療", "Biotech & Medical"),
    "23": ("油電燃氣", "Oil Gas & Electricity"),
    "24": ("半導體", "Semiconductors"),
    "25": ("電腦及週邊設備", "Computer & Peripheral"),
    "26": ("光電", "Optoelectronics"),
    "27": ("通信網路", "Communications & Networking"),
    "28": ("電子零組件", "Electronic Components"),
    "29": ("電子通路", "Electronic Distribution"),
    "30": ("資訊服務", "Information Service"),
    "31": ("其他電子", "Other Electronics"),
    "32": ("文化創意", "Cultural & Creative"),
    "33": ("農業科技", "AgriTech"),
    "34": ("電子商務", "E-commerce"),
    "35": ("綠能環保", "Green Energy & Environmental"),
    "36": ("數位雲端", "Digital Cloud"),
    "37": ("運動休閒", "Sports & Leisure"),
    "38": ("居家生活", "Home & Living"),
    "80": ("管理股票", "Managed Stock"),
}


SUBINDUSTRY: dict[str, tuple[str, str]] = {
    "2330": ("晶圓代工", "Foundry"),
    "2303": ("晶圓代工", "Foundry"),
    "6770": ("晶圓代工", "Foundry"),
    "5347": ("晶圓代工", "Foundry"),
    "2454": ("IC設計", "IC Design"),
    "3034": ("IC設計", "IC Design"),
    "2379": ("IC設計", "IC Design"),
    "5269": ("IC設計", "IC Design"),
    "8016": ("IC設計", "IC Design"),
    "6202": ("IC設計", "IC Design"),
    "5274": ("IC設計", "IC Design"),
    "3227": ("IC設計", "IC Design"),
    "2458": ("IC設計", "IC Design"),
    "2401": ("IC設計", "IC Design"),
    "3014": ("IC設計", "IC Design"),
    "4961": ("IC設計", "IC Design"),
    "6138": ("IC設計", "IC Design"),
    "8081": ("IC設計", "IC Design"),
    "6415": ("IC設計", "IC Design"),
    "6679": ("IC設計", "IC Design"),
    "6104": ("IC設計", "IC Design"),
    "2436": ("IC設計", "IC Design"),
    "5471": ("IC設計", "IC Design"),
    "4952": ("IC設計", "IC Design"),
    "6129": ("IC設計", "IC Design"),
    "8054": ("IC設計", "IC Design"),
    "8040": ("IC設計", "IC Design"),
    "3588": ("IC設計", "IC Design"),
    "6716": ("IC設計", "IC Design"),
    "3661": ("設計服務/IP", "ASIC & IP"),
    "3443": ("設計服務/IP", "ASIC & IP"),
    "3035": ("設計服務/IP", "ASIC & IP"),
    "6533": ("設計服務/IP", "ASIC & IP"),
    "3529": ("設計服務/IP", "ASIC & IP"),
    "6643": ("設計服務/IP", "ASIC & IP"),
    "2337": ("記憶體", "Memory"),
    "2344": ("記憶體", "Memory"),
    "2408": ("記憶體", "Memory"),
    "5351": ("記憶體", "Memory"),
    "8299": ("記憶體", "Memory"),
    "2451": ("記憶體", "Memory"),
    "3260": ("記憶體", "Memory"),
    "4967": ("記憶體", "Memory"),
    "8271": ("記憶體", "Memory"),
    "3006": ("記憶體", "Memory"),
    "6531": ("記憶體", "Memory"),
    "3711": ("封測", "OSAT"),
    "2449": ("封測", "OSAT"),
    "6239": ("封測", "OSAT"),
    "6147": ("封測", "OSAT"),
    "8150": ("封測", "OSAT"),
    "6271": ("封測", "OSAT"),
    "2441": ("封測", "OSAT"),
    "8110": ("封測", "OSAT"),
    "6451": ("封測", "OSAT"),
    "8131": ("封測", "OSAT"),
    "3264": ("封測", "OSAT"),
    "2369": ("封測", "OSAT"),
    "6257": ("封測", "OSAT"),
    "6488": ("矽晶圓", "Silicon Wafer"),
    "5483": ("矽晶圓", "Silicon Wafer"),
    "6182": ("矽晶圓", "Silicon Wafer"),
    "3016": ("矽晶圓", "Silicon Wafer"),
    "3532": ("矽晶圓", "Silicon Wafer"),
    "8028": ("矽晶圓", "Silicon Wafer"),
    "3131": ("半導體設備", "Semi Equipment"),
    "3583": ("半導體設備", "Semi Equipment"),
    "6187": ("半導體設備", "Semi Equipment"),
    "3680": ("半導體設備", "Semi Equipment"),
    "6196": ("半導體設備", "Semi Equipment"),
    "3413": ("半導體設備", "Semi Equipment"),
    "2467": ("半導體設備", "Semi Equipment"),
    "5443": ("半導體設備", "Semi Equipment"),
    "8091": ("半導體設備", "Semi Equipment"),
    "1560": ("半導體設備", "Semi Equipment"),
    "2464": ("半導體設備", "Semi Equipment"),
    "3030": ("半導體設備", "Semi Equipment"),
    "2360": ("半導體設備", "Semi Equipment"),
    "3455": ("半導體設備", "Semi Equipment"),
    "3563": ("半導體設備", "Semi Equipment"),
    "2404": ("廠務工程", "Fab Engineering"),
    "6139": ("廠務工程", "Fab Engineering"),
    "6667": ("半導體設備", "Semi Equipment"),
    "5215": ("半導體設備", "Semi Equipment"),
    "6640": ("半導體設備", "Semi Equipment"),
    "6438": ("半導體設備", "Semi Equipment"),
    "5234": ("半導體材料", "Semi Materials"),
    "1785": ("半導體材料", "Semi Materials"),
    "4755": ("半導體材料", "Semi Materials"),
    "4722": ("半導體材料", "Semi Materials"),
    "1717": ("半導體材料", "Semi Materials"),
    "1711": ("半導體材料", "Semi Materials"),
    "3354": ("半導體材料", "Semi Materials"),
    "5434": ("半導體材料", "Semi Materials"),
    "3037": ("IC載板", "IC Substrate"),
    "8046": ("IC載板", "IC Substrate"),
    "3189": ("IC載板", "IC Substrate"),
    "4958": ("印刷電路板", "PCB"),
    "3044": ("印刷電路板", "PCB"),
    "2313": ("印刷電路板", "PCB"),
    "2368": ("印刷電路板", "PCB"),
    "2367": ("印刷電路板", "PCB"),
    "2316": ("印刷電路板", "PCB"),
    "6269": ("印刷電路板", "PCB"),
    "6153": ("印刷電路板", "PCB"),
    "5469": ("印刷電路板", "PCB"),
    "2355": ("印刷電路板", "PCB"),
    "6108": ("印刷電路板", "PCB"),
    "3715": ("印刷電路板", "PCB"),
    "4927": ("印刷電路板", "PCB"),
    "8155": ("印刷電路板", "PCB"),
    "5439": ("印刷電路板", "PCB"),
    "8213": ("印刷電路板", "PCB"),
    "2383": ("銅箔基板", "CCL"),
    "6213": ("銅箔基板", "CCL"),
    "6274": ("銅箔基板", "CCL"),
    "6672": ("銅箔基板", "CCL"),
    "8358": ("銅箔基板", "CCL"),
    "2327": ("被動元件", "Passive Components"),
    "2492": ("被動元件", "Passive Components"),
    "3026": ("被動元件", "Passive Components"),
    "2478": ("被動元件", "Passive Components"),
    "6173": ("被動元件", "Passive Components"),
    "8043": ("被動元件", "Passive Components"),
    "2375": ("被動元件", "Passive Components"),
    "3236": ("被動元件", "Passive Components"),
    "2472": ("被動元件", "Passive Components"),
    "3533": ("連接器", "Connectors"),
    "3665": ("連接器", "Connectors"),
    "2392": ("連接器", "Connectors"),
    "6205": ("連接器", "Connectors"),
    "3501": ("連接器", "Connectors"),
    "5457": ("連接器", "Connectors"),
    "3003": ("連接器", "Connectors"),
    "6290": ("連接器", "Connectors"),
    "3710": ("連接器", "Connectors"),
    "6279": ("連接器", "Connectors"),
    "6190": ("連接器", "Connectors"),
    "3017": ("散熱", "Cooling"),
    "3324": ("散熱", "Cooling"),
    "3338": ("散熱", "Cooling"),
    "6230": ("散熱", "Cooling"),
    "3483": ("散熱", "Cooling"),
    "2421": ("散熱", "Cooling"),
    "6591": ("散熱", "Cooling"),
    "6124": ("散熱", "Cooling"),
    "6275": ("散熱", "Cooling"),
    "2317": ("伺服器代工", "Server & ODM"),
    "2382": ("伺服器代工", "Server & ODM"),
    "3231": ("伺服器代工", "Server & ODM"),
    "2356": ("伺服器代工", "Server & ODM"),
    "6669": ("伺服器代工", "Server & ODM"),
    "2376": ("伺服器代工", "Server & ODM"),
    "2377": ("伺服器代工", "Server & ODM"),
    "3706": ("伺服器代工", "Server & ODM"),
    "4938": ("伺服器代工", "Server & ODM"),
    "2324": ("伺服器代工", "Server & ODM"),
    "8210": ("伺服器代工", "Server & ODM"),
    "3693": ("伺服器代工", "Server & ODM"),
    "2345": ("網通", "Networking"),
    "3596": ("網通", "Networking"),
    "6285": ("網通", "Networking"),
    "5388": ("網通", "Networking"),
    "3380": ("網通", "Networking"),
    "2332": ("網通", "Networking"),
    "4906": ("網通", "Networking"),
    "3419": ("網通", "Networking"),
    "2314": ("網通", "Networking"),
    "2419": ("網通", "Networking"),
    "2485": ("網通", "Networking"),
    "4979": ("光通訊", "Optical Comms"),
    "3450": ("光通訊", "Optical Comms"),
    "3363": ("光通訊", "Optical Comms"),
    "4908": ("光通訊", "Optical Comms"),
    "6442": ("光通訊", "Optical Comms"),
    "4977": ("光通訊", "Optical Comms"),
    "3163": ("光通訊", "Optical Comms"),
    "3081": ("光通訊", "Optical Comms"),
    "6426": ("光通訊", "Optical Comms"),
    "3234": ("光通訊", "Optical Comms"),
    "2308": ("電源", "Power Supply"),
    "2301": ("電源", "Power Supply"),
    "6282": ("電源", "Power Supply"),
    "3015": ("電源", "Power Supply"),
    "6412": ("電源", "Power Supply"),
    "2457": ("電源", "Power Supply"),
    "3078": ("電源", "Power Supply"),
    "6409": ("電源", "Power Supply"),
    "6526": ("IC設計", "IC Design"),
    "4919": ("IC設計", "IC Design"),
    "4966": ("IC設計", "IC Design"),
    "2388": ("IC設計", "IC Design"),
    "2363": ("IC設計", "IC Design"),
    "7769": ("測試介面", "Test & Probe"),
    "6223": ("測試介面", "Test & Probe"),
    "6515": ("測試介面", "Test & Probe"),
    "6510": ("測試介面", "Test & Probe"),
    "6683": ("測試介面", "Test & Probe"),
    "6217": ("測試介面", "Test & Probe"),
    "3105": ("化合物半導體", "Compound Semi"),
    "4991": ("化合物半導體", "Compound Semi"),
    "2455": ("化合物半導體", "Compound Semi"),
    "3707": ("化合物半導體", "Compound Semi"),
    "4971": ("化合物半導體", "Compound Semi"),
    "8086": ("化合物半導體", "Compound Semi"),
    "2481": ("功率元件", "Discrete/Power Semi"),
    "5425": ("功率元件", "Discrete/Power Semi"),
    "6789": ("封測", "OSAT"),
    "3374": ("封測", "OSAT"),
    "2329": ("封測", "OSAT"),
    "7734": ("半導體設備", "Semi Equipment"),
    "7828": ("半導體設備", "Semi Equipment"),
    "7822": ("半導體設備", "Semi Equipment"),
    "7751": ("半導體設備", "Semi Equipment"),
    "7795": ("半導體設備", "Semi Equipment"),
    "6830": ("半導體設備", "Semi Equipment"),
    "4749": ("半導體材料", "Semi Materials"),
    "8070": ("半導體材料", "Semi Materials"),
    "6548": ("導線架", "Lead Frame"),
    "2486": ("導線架", "Lead Frame"),
    "2351": ("導線架", "Lead Frame"),
    "8021": ("印刷電路板", "PCB"),
    "6191": ("印刷電路板", "PCB"),
    "1815": ("銅箔基板", "CCL"),
    "8039": ("銅箔基板", "CCL"),
    "5475": ("銅箔基板", "CCL"),
    "3042": ("被動元件", "Passive Components"),
    "2428": ("被動元件", "Passive Components"),
    "6449": ("被動元件", "Passive Components"),
    "3357": ("被動元件", "Passive Components"),
    "3023": ("連接器", "Connectors"),
    "6197": ("連接器", "Connectors"),
    "3653": ("散熱", "Cooling"),
    "6805": ("散熱", "Cooling"),
    "2354": ("散熱", "Cooling"),
    "6831": ("散熱", "Cooling"),
    "3491": ("網通", "Networking"),
    "2412": ("電信", "Telecom"),
    "3045": ("電信", "Telecom"),
    "4904": ("電信", "Telecom"),
    "3481": ("面板", "Display/Panel"),
    "8069": ("面板", "Display/Panel"),
    "2409": ("面板", "Display/Panel"),
    "6176": ("面板", "Display/Panel"),
    "6116": ("面板", "Display/Panel"),
    "3673": ("面板", "Display/Panel"),
    "2489": ("面板", "Display/Panel"),
    "3008": ("光學鏡頭", "Optical/Lens"),
    "3406": ("光學鏡頭", "Optical/Lens"),
    "3019": ("光學鏡頭", "Optical/Lens"),
    "3714": ("LED", "LED"),
    "3036": ("IC通路", "IC Distribution"),
    "3702": ("IC通路", "IC Distribution"),
    "2347": ("IC通路", "IC Distribution"),
    "3090": ("IC通路", "IC Distribution"),
    "8112": ("IC通路", "IC Distribution"),
    "3010": ("IC通路", "IC Distribution"),
    "2395": ("工業電腦", "Industrial PC"),
    "5289": ("工業電腦", "Industrial PC"),
    "3005": ("工業電腦", "Industrial PC"),
    "6414": ("工業電腦", "Industrial PC"),
    "2357": ("品牌電腦", "PC/Notebook"),
    "2353": ("品牌電腦", "PC/Notebook"),
    "2352": ("品牌電腦", "PC/Notebook"),
    "6121": ("電池模組", "Battery Pack"),
    "3211": ("電池模組", "Battery Pack"),
    "6781": ("電池模組", "Battery Pack"),
    "2059": ("機殼機構", "Casing & Mechanical"),
    "2474": ("機殼機構", "Casing & Mechanical"),
    "6584": ("機殼機構", "Casing & Mechanical"),
    "3376": ("機殼機構", "Casing & Mechanical"),
    "2385": ("電子代工", "EMS"),
    "6278": ("電子代工", "EMS"),
    "2312": ("電子代工", "EMS"),
    "4915": ("電子代工", "EMS"),
    "4585": ("機器人", "Robotics"),
    "2498": ("消費性電子", "Consumer Devices"),
    "6214": ("資訊服務", "IT Services"),
    "8454": ("電商", "E-commerce"),
    "5536": ("廠務工程", "Fab Engineering"),
    "6691": ("廠務工程", "Fab Engineering"),
    "2328": ("連接器", "Connectors"),
    "6715": ("連接器", "Connectors"),
    "3526": ("連接器", "Connectors"),
    "3515": ("品牌電腦", "PC/Notebook"),
    "2362": ("品牌電腦", "PC/Notebook"),
    "7711": ("工業電腦", "Industrial PC"),
    "6166": ("工業電腦", "Industrial PC"),
    "6579": ("工業電腦", "Industrial PC"),
    "3576": ("太陽能", "Solar"),
    "8064": ("半導體設備", "Semi Equipment"),
    "3587": ("半導體設備", "Semi Equipment"),
    "5371": ("面板", "Display/Panel"),
    "6456": ("面板", "Display/Panel"),
    "2393": ("LED", "LED"),
    "2426": ("LED", "LED"),
    "2374": ("光學鏡頭", "Optical/Lens"),
    "6739": ("資訊服務", "IT Services"),
    "6561": ("電信", "Telecom"),
    "6291": ("IC設計", "IC Design"),
    "6719": ("IC設計", "IC Design"),
    "7749": ("IC設計", "IC Design"),
    "2476": ("機殼機構", "Casing & Mechanical"),
    "3013": ("機殼機構", "Casing & Mechanical"),
    "7805": ("網通", "Networking"),
    "2359": ("機器人", "Robotics"),
    "3033": ("IC通路", "IC Distribution"),
    "2439": ("消費性電子", "Consumer Devices"),
}



def _gregorian_to_roc(d: date) -> str:
    roc_year = d.year - 1911
    return f"{roc_year}/{d.month:02d}/{d.day:02d}"


def _resolve_reference_dates(today: date) -> dict[str, date]:
    return {
        "latest": today,
        "w1":     today - timedelta(days=7),
        "m1":     today - timedelta(days=30),
        "m3":     today - timedelta(days=91),
        "m6":     today - timedelta(days=182),
        "y1":     today - timedelta(days=365),
    }



def _get_json(url: str, retries: int = 2, backoff: float = 2.0) -> Any:
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = Request(url, headers={"User-Agent": "inference-dashboard/1.0"})
            with urlopen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode("utf-8", errors="replace"))
        except (URLError, HTTPError, json.JSONDecodeError) as e:
            last_err = e
            if attempt < retries:
                LOG.debug("GET %s failed (attempt %d/%d): %s — retrying in %.1fs",
                          url, attempt + 1, retries + 1, e, backoff * (attempt + 1))
                time.sleep(backoff * (attempt + 1))
    raise last_err  # type: ignore[misc]


def _sleep():
    time.sleep(SLEEP_S)



def _twse_url(d: date) -> str:
    return (
        "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX"
        f"?date={d.strftime('%Y%m%d')}&type=ALLBUT0999&response=json"
    )


def _parse_twse_closes(payload: dict) -> dict[str, dict]:
    tables = payload.get("tables") or payload.get("data") or []
    target = None
    for tbl in tables:
        if not isinstance(tbl, dict):
            continue
        title = tbl.get("title", "")
        fields = tbl.get("fields") or []
        data = tbl.get("data") or []
        if "每日收盤行情" in title and len(fields) == 16 and data:
            target = tbl
            break
    if target is None:
        for tbl in tables:
            if not isinstance(tbl, dict):
                continue
            data = tbl.get("data") or []
            fields = tbl.get("fields") or []
            if len(fields) == 16 and len(data) > (len(target.get("data") or []) if target else 0):
                target = tbl
    if target is None:
        return {}

    result: dict[str, dict] = {}
    for row in (target.get("data") or []):
        if not isinstance(row, list) or len(row) < 16:
            continue
        code = str(row[0]).strip()
        if not CODE_RE.match(code):
            continue
        name = str(row[1]).strip()
        close_raw = str(row[8]).replace(",", "").strip()
        pe_raw = str(row[15]).replace(",", "").strip()

        close: float | None = None
        pe: float | None = None
        if close_raw and close_raw not in ("--", "0.00", "0"):
            try:
                v = float(close_raw)
                if v > 0:
                    close = v
            except ValueError:
                pass
        if pe_raw and pe_raw not in ("--", ""):
            try:
                v = float(pe_raw)
                if v > 0:
                    pe = v
            except ValueError:
                pass

        if close is not None:
            result[code] = {"name": name, "close": close, "pe": pe}
    return result


def _fetch_twse_snapshot(d: date) -> dict[str, dict] | None:
    url = _twse_url(d)
    LOG.debug("TWSE fetch: %s", url)
    try:
        payload = _get_json(url)
    except (URLError, HTTPError, json.JSONDecodeError) as e:
        LOG.warning("TWSE fetch failed for %s: %s", d, e)
        return None

    stat = payload.get("stat", "")
    if stat != "OK":
        LOG.debug("TWSE: stat=%r on %s (non-trading day)", stat, d)
        return None

    return _parse_twse_closes(payload)



def _tpex_url(d: date) -> str:
    roc = _gregorian_to_roc(d)
    return (
        "https://www.tpex.org.tw/web/stock/aftertrading/otc_quotes_no1430/"
        f"stk_wn1430_result.php?l=zh-tw&d={roc}&se=EW"
    )


def _parse_tpex_closes(payload: dict) -> dict[str, dict]:
    tables = payload.get("tables") or []
    if not tables or not isinstance(tables[0], dict):
        return {}
    rows = tables[0].get("data") or []

    result: dict[str, dict] = {}
    for row in rows:
        if not isinstance(row, list) or len(row) < 3:
            continue
        code = str(row[0]).strip()
        if not CODE_RE.match(code):
            continue
        name = str(row[1]).strip()
        close_raw = str(row[2]).replace(",", "").strip()

        close: float | None = None
        if close_raw and close_raw not in ("--", ""):
            try:
                v = float(close_raw)
                if v > 0:
                    close = v
            except ValueError:
                pass

        if close is not None:
            result[code] = {"name": name, "close": close, "pe": None}
    return result


def _fetch_tpex_snapshot(d: date) -> dict[str, dict] | None:
    url = _tpex_url(d)
    LOG.debug("TPEx fetch: %s", url)
    try:
        payload = _get_json(url)
    except (URLError, HTTPError, json.JSONDecodeError) as e:
        LOG.warning("TPEx fetch failed for %s: %s", d, e)
        return None

    stat = payload.get("stat", "")
    if stat.lower() != "ok":
        LOG.debug("TPEx: stat=%r on %s (non-trading day)", stat, d)
        return None

    return _parse_tpex_closes(payload)



def _resolve_trading_day(
    target: date,
    twse_cache: dict[date, dict[str, dict]],
    tpex_cache: dict[date, dict[str, dict]],
    max_lookback: int = 12,
) -> date | None:
    for delta in range(max_lookback + 1):
        d = target - timedelta(days=delta)
        if d in twse_cache:
            return d
        _sleep()
        twse = _fetch_twse_snapshot(d)
        if not twse:
            continue
        _sleep()
        tpex = _fetch_tpex_snapshot(d)
        if not tpex:
            LOG.info("  %s: TWSE posted but TPEx not yet — walking back", d)
            continue
        twse_cache[d] = twse
        tpex_cache[d] = tpex
        return d

    LOG.warning("Could not resolve trading day for target=%s within %d days", target, max_lookback)
    return None



def _to_int(s: Any) -> int | None:
    try:
        v = int(str(s).replace(",", "").strip())
        return v if v > 0 else None
    except (ValueError, TypeError):
        return None



def _fetch_company_info_twse() -> dict[str, dict]:
    url = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
    LOG.debug("TWSE company-info fetch: %s", url)
    try:
        _sleep()
        data = _get_json(url)
    except (URLError, HTTPError, json.JSONDecodeError) as e:
        LOG.warning("TWSE company-info fetch failed: %s", e)
        return {}

    result: dict[str, dict] = {}
    for row in (data or []):
        code = str(row.get("公司代號", "")).strip()
        if not code:
            continue
        industry_code = str(row.get("產業別", "")).strip().zfill(2)
        zh, en = INDUSTRY_MAP.get(industry_code, ("其他", "Other"))
        result[code] = {
            "ind": (zh, en),
            "shares": _to_int(row.get("已發行普通股數或TDR原股發行股數")),
        }
    return result


def _fetch_company_info_tpex() -> dict[str, dict]:
    url = "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O"
    LOG.debug("TPEx company-info fetch: %s", url)
    try:
        _sleep()
        data = _get_json(url)
    except (URLError, HTTPError, json.JSONDecodeError) as e:
        LOG.warning("TPEx company-info fetch failed: %s", e)
        return {}

    result: dict[str, dict] = {}
    for row in (data or []):
        code = str(row.get("SecuritiesCompanyCode", "")).strip()
        if not code:
            continue
        industry_code = str(row.get("SecuritiesIndustryCode", "")).strip().zfill(2)
        zh, en = INDUSTRY_MAP.get(industry_code, ("其他", "Other"))
        result[code] = {
            "ind": (zh, en),
            "shares": _to_int(row.get("IssueShares")),
        }
    return result



def _compute_returns(
    latest_snap: dict[str, dict],
    ref_snaps: dict[str, dict[str, dict]],
    window_labels: list[str],
) -> dict[str, dict[str, float | None]]:
    out: dict[str, dict[str, float | None]] = {}
    for code, latest_data in latest_snap.items():
        latest_close = latest_data.get("close")
        if latest_close is None:
            continue
        rets: dict[str, float | None] = {}
        for window in window_labels:
            ref_snap = ref_snaps.get(window, {})
            ref_data = ref_snap.get(code)
            if ref_data is None:
                rets[f"ret_{window}"] = None
            else:
                ref_close = ref_data.get("close")
                if ref_close is None or ref_close <= 0:
                    rets[f"ret_{window}"] = None
                else:
                    rets[f"ret_{window}"] = round((latest_close / ref_close - 1) * 100, 1)
        out[code] = rets
    return out


def _compute_sector_medians(stocks: list[dict]) -> list[dict]:
    windows = ["1d", "1w", "1m", "3m", "6m", "1y"]
    by_industry: dict[str, dict[str, list[float]]] = {}

    for s in stocks:
        ind = s.get("industry") or "其他"
        ind_en = s.get("industry_en") or "Other"
        if ind not in by_industry:
            by_industry[ind] = {"industry_en": ind_en, "vals": {w: [] for w in windows}}
        for w in windows:
            v = s.get(f"ret_{w}")
            if v is not None:
                by_industry[ind]["vals"][w].append(v)

    sectors = []
    for ind, info in sorted(by_industry.items()):
        n = sum(1 for s in stocks if (s.get("industry") or "其他") == ind)
        sector: dict[str, Any] = {
            "industry": ind,
            "industry_en": info["industry_en"],
            "n": n,
        }
        for w in windows:
            vals = info["vals"][w]
            sector[f"median_{w}"] = round(median(vals), 1) if vals else None
        sectors.append(sector)

    sectors.sort(key=lambda x: (x.get("median_3m") is None, -(x.get("median_3m") or 0.0)))
    return sectors



def _load_tracked_codes(players_path: Path) -> set[str]:
    if not players_path.exists():
        return set()
    try:
        players = json.loads(players_path.read_text(encoding="utf-8"))
    except Exception:
        return set()
    codes: set[str] = set()
    for p in players:
        ticker = str(p.get("ticker", ""))
        if ticker.endswith(".TW") or ticker.endswith(".TWO"):
            code = ticker.split(".")[0]
            codes.add(code)
    return codes



def fetch(existing: dict | None = None) -> dict:
    today = date.today()
    ref_dates_approx = _resolve_reference_dates(today)

    twse_cache: dict[date, dict[str, dict]] = {}
    tpex_cache: dict[date, dict[str, dict]] = {}

    LOG.info("Resolving trading dates (walk-back up to 12 days each) ...")
    resolved_dates: dict[str, date | None] = {}
    for label, approx in ref_dates_approx.items():
        resolved = _resolve_trading_day(approx, twse_cache, tpex_cache, max_lookback=12)
        resolved_dates[label] = resolved
        if resolved:
            LOG.info("  %s -> %s", label, resolved)
        else:
            LOG.warning("  %s -> UNRESOLVED", label)

    latest_date = resolved_dates.get("latest")
    if latest_date is None:
        raise RuntimeError("tw_universe: could not resolve latest trading day — no data written")

    latest_twse = twse_cache.get(latest_date, {})
    latest_tpex = tpex_cache.get(latest_date, {})

    if not latest_twse and not latest_tpex:
        raise RuntimeError(f"tw_universe: empty close data for latest date {latest_date}")

    LOG.info("Latest date %s: TWSE=%d stocks, TPEx=%d stocks",
             latest_date, len(latest_twse), len(latest_tpex))

    d1_date = _resolve_trading_day(
        latest_date - timedelta(days=1), twse_cache, tpex_cache, max_lookback=12
    )
    resolved_dates["d1"] = d1_date
    LOG.info("  d1 -> %s", d1_date if d1_date else "UNRESOLVED")

    LOG.info("Fetching company-info (industry + shares) ...")
    info_twse = _fetch_company_info_twse()
    info_tpex = _fetch_company_info_tpex()
    LOG.info("Company info: TWSE=%d codes, TPEx=%d codes", len(info_twse), len(info_tpex))

    RESOLVED_KEY_TO_WINDOW = {
        "d1": "1d", "w1": "1w", "m1": "1m", "m3": "3m",
        "m6": "6m", "y1": "1y",
    }
    window_labels = ["1d", "1w", "1m", "3m", "6m", "1y"]
    ref_snaps_twse: dict[str, dict[str, dict]] = {w: {} for w in window_labels}
    ref_snaps_tpex: dict[str, dict[str, dict]] = {w: {} for w in window_labels}
    for rk, w in RESOLVED_KEY_TO_WINDOW.items():
        rd = resolved_dates.get(rk)
        if rd:
            ref_snaps_twse[w] = twse_cache.get(rd, {})
            ref_snaps_tpex[w] = tpex_cache.get(rd, {})

    twse_returns = _compute_returns(latest_twse, ref_snaps_twse, window_labels)
    tpex_returns = _compute_returns(latest_tpex, ref_snaps_tpex, window_labels)

    root = Path(__file__).resolve().parent.parent.parent
    players_path = root / "data" / "players.json"
    tracked_codes = _load_tracked_codes(players_path)

    def _resolve_industry(code: str, info: dict) -> tuple[str, str]:
        if code in SUBINDUSTRY:
            return SUBINDUSTRY[code]
        rec = info.get(code)
        return rec["ind"] if rec else ("其他", "Other")

    def _mktcap(code: str, close: float | None, info: dict) -> float | None:
        rec = info.get(code)
        shares = rec.get("shares") if rec else None
        if shares is None or close is None:
            return None
        return round(shares * close)

    stocks: list[dict] = []

    for code, rets in twse_returns.items():
        data = latest_twse[code]
        ind_zh, ind_en = _resolve_industry(code, info_twse)
        stock: dict[str, Any] = {
            "code": code,
            "name": data["name"],
            "exchange": "TWSE",
            "industry": ind_zh,
            "industry_en": ind_en,
            "close": data["close"],
            "pe": data.get("pe"),
            "mktcap": _mktcap(code, data["close"], info_twse),
            "ret_1d": rets.get("ret_1d"),
            "ret_1w": rets.get("ret_1w"),
            "ret_1m": rets.get("ret_1m"),
            "ret_3m": rets.get("ret_3m"),
            "ret_6m": rets.get("ret_6m"),
            "ret_1y": rets.get("ret_1y"),
            "tracked": code in tracked_codes,
        }
        stocks.append(stock)

    for code, rets in tpex_returns.items():
        if code in twse_returns:
            continue
        data = latest_tpex[code]
        ind_zh, ind_en = _resolve_industry(code, info_tpex)
        stock = {
            "code": code,
            "name": data["name"],
            "exchange": "TPEx",
            "industry": ind_zh,
            "industry_en": ind_en,
            "close": data["close"],
            "pe": None,
            "mktcap": _mktcap(code, data["close"], info_tpex),
            "ret_1d": rets.get("ret_1d"),
            "ret_1w": rets.get("ret_1w"),
            "ret_1m": rets.get("ret_1m"),
            "ret_3m": rets.get("ret_3m"),
            "ret_6m": rets.get("ret_6m"),
            "ret_1y": rets.get("ret_1y"),
            "tracked": code in tracked_codes,
        }
        stocks.append(stock)

    prior_count = (existing or {}).get("count") or len((existing or {}).get("stocks") or [])
    if prior_count and len(stocks) < 0.5 * prior_count:
        raise RuntimeError(
            f"tw_universe: only {len(stocks)} names assembled vs prior {prior_count} "
            f"(<50%) — likely a partial exchange fetch; preserving prior file"
        )

    mktcap_ok = sum(1 for s in stocks if s.get("mktcap") is not None)
    if stocks and mktcap_ok < 0.8 * len(stocks):
        raise RuntimeError(
            f"tw_universe: market cap resolved for only {mktcap_ok}/{len(stocks)} names "
            f"(<80%) — a company-info (issued-shares) fetch likely failed; preserving prior file"
        )

    long_windows = ("m1", "m3", "m6", "y1")
    unresolved = [w for w in long_windows if resolved_dates.get(w) is None]
    if len(unresolved) >= 2:
        raise RuntimeError(
            f"tw_universe: {len(unresolved)}/4 long-window anchors unresolved "
            f"({', '.join(unresolved)}) — historical snapshot fetches likely failed; "
            f"preserving prior file"
        )

    stocks.sort(key=lambda s: (s.get("ret_3m") is None, -(s.get("ret_3m") or 0)))

    sectors = _compute_sector_medians(stocks)

    dates_iso = {
        label: (d.isoformat() if d else None)
        for label, d in resolved_dates.items()
    }

    LOG.info("tw_universe: %d stocks assembled, %d sectors", len(stocks), len(sectors))

    return {
        "as_of": today.isoformat(),
        "dates": dates_iso,
        "count": len(stocks),
        "stocks": stocks,
        "sectors": sectors,
    }



if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    root = Path(__file__).resolve().parent.parent.parent
    out_path = root / "data" / "tw_movers.json"
    prev = {}
    if out_path.exists():
        try:
            prev = json.loads(out_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            LOG.warning("Prior %s unreadable, starting fresh: %s", out_path.name, e)

    try:
        result = fetch(existing=prev)
        write_json(out_path, result)
        print(f"OK: {result['count']} stocks written to {out_path}")
        print(f"Dates: {result['dates']}")
        print(f"Sectors ({len(result['sectors'])}):")
        for s in result["sectors"][:10]:
            print(f"  {s['industry_en']:35s}  n={s['n']:4d}  "
                  f"3m={s.get('median_3m'):+.1f}%  1y={s.get('median_1y'):+.1f}%"
                  if s.get('median_3m') is not None and s.get('median_1y') is not None
                  else f"  {s['industry_en']:35s}  n={s['n']:4d}  3m=None")
        print(f"\nTop 10 by ret_3m:")
        for s in result["stocks"][:10]:
            print(f"  {s['code']} {s['name']:16s}  {s['industry_en']:35s}  "
                  f"3m={s.get('ret_3m'):+.1f}%  1y={s.get('ret_1y'):+.1f}%"
                  if s.get('ret_3m') is not None and s.get('ret_1y') is not None
                  else f"  {s['code']} {s['name']:16s}  3m=None")
    except Exception as e:
        LOG.error("tw_universe failed: %s", e)
        print(f"FAILED: {e}", file=sys.stderr)
        sys.exit(1)

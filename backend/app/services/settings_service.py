from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.auth import SystemSetting, utcnow

DEFAULT_WATER_WARN_X10 = 300   # 30 吨
DEFAULT_ELEC_WARN_X10 = 5000   # 500 度

DEFAULT_VISION_PROMPT_TEMPLATE = (
    "你是一位专业的出租房水电抄表识别助手。请仔细识别照片中手写抄表本上的日期、房号、本月水表读数和本月电表读数。\n\n"
    "【一、页面版式与读取顺序】\n"
    "1. 手写本通常为手绘竖线表格，红笔写房号和表头（水、电），黑笔写读数；一页常分为左右两栏（每栏均为“房号 | 水 | 电”三列）。\n"
    "2. 请严格按“先左栏从上到下逐行读取，再右栏从上到下逐行读取”的顺序提取，严禁左右跨栏混行。\n"
    "3. 忽略页面顶部或角落的整栋总表读数（如 水①、水②、电①、电②），忽略空行及无意义的划痕或短斜线。\n"
    "4. 若页面右上角或顶部写有抄表日期，请换算为对应的账单归属年月（YYYY-MM）填入 notebook_date 字段：月底抄表（20日及以后，如 2026 11.29、2026 10.31）归入下个月（输出 2026-12、2026-11；12月底如 2026 12.29 跨年输出 2027-01）；月初抄表（1~19日，如 2026 11.1、2026 12.2）归入所写当月（输出 2026-11、2026-12）。若同时写了月底日期和次月初日期（如 10.31 与 11.1），直接输出次月 2026-11。只需输出年月（如 2026-12），未写日期填 null。\n\n"
    "【二、数字识别与参考底数规则】\n"
    "下面是系统数据库中该楼栋的真实房号及上月参考底数（用于对照确认房号，以及在字迹潦草时辅助消歧）：\n"
    "{room_refs}\n"
    "1. 严格以图片实际手写数字为准，严禁凭上月底数篡改清晰可辨的笔迹。若某房因换表导致数字很小（如 3、14），请如实输出图片数字，并在 note 中注明“疑似换表”。\n"
    "2. 上月底数仅在字迹潦草/易混（如 1/7、3/8、5/6、4/9、0/6）时用于辅助判断。\n"
    "3. 水表单元格右上角或角落经常会有手写的小号数字（如单个小数字 3/4/5/6 或偏角小字，代表水表走半格/小数记号），识别时一律直接忽略，只以格子中间的主体大数字为准，严禁将小字拼进主数字或拼成小数。\n"
    "4. 遇到前导零（如 0875）请去掉前导零直接输出数值 875；跳过不存在的跳号房（如无 4 尾房号）；简写房号（如 7）请尽量对应到上方真实房号列表。\n"
    '5. 【重要 · 宁可多标、不要漏标】凡是水表或电表的主体数字存在连笔、涂改、重描、笔画模糊或易混数字（如 3/5、3/7、1/7、3/8、5/6、4/9、0/6、2/7），即使你能猜出大概率数值，也必须将对应字段的 water_uncertain 或 elec_uncertain 设为 true，将 confidence 设为 "low"，并在 note 中写明具体哪一位存疑及备选数值（例如“电表十位3/7连笔，可能是1230或1270”）。只有笔迹非常工整清晰无歧义时才设为 false。\n\n'
    "【三、输出格式】\n"
    "1. 仅输出严格 JSON 对象，不要输出任何额外解释文字。\n"
    '2. 格式为：{"notebook_date":"2026-12","items":[{"room_number":"101","water_end":10,"elec_end":14,"water_uncertain":false,"elec_uncertain":false,"confidence":"high","note":""}]}\n'
    "3. 若某房只抄了水表或只抄了电表，缺失字段填 null；读数输出为纯数值（不带引号、不带前导零）。"
)


def get_setting_map(db: Session) -> dict[str, str]:
    rows = db.scalars(select(SystemSetting)).all()
    return {r.key: (r.value or "") for r in rows}


def set_setting_value(db: Session, key: str, value: str | None) -> None:
    row = db.get(SystemSetting, key)
    if row is None:
        row = SystemSetting(key=key, value=value, updated_at=utcnow())
    else:
        row.value = value
        row.updated_at = utcnow()
    db.add(row)

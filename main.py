#!/usr/bin/env python3
"""
Демо-бот «Гид гостя» для MAX (интерактивная витрина с полным путём гостя).
Работает полностью автономно: вымышленные данные, реальный PDF-договор с подписью ПЭП,
имитация оплаты СБП и TTLock, гид 24/7, выезд, фильтрация отзывов и реальный купон −10%.

Переменные окружения на Bothost:
  BOT_TOKEN (или MAX_BOT_TOKEN) — токен демо-бота в MAX
  ADMIN_USER_ID                 — ваш user_id в MAX (уведомления о запусках + команда /demo)
  SALES_CONTACT                 — ваш контакт для кнопки «Заказать такого бота»
  SALES_MAX_URL                 — ссылка на ваш личный чат в MAX
"""

import logging
import os
import random
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
import urllib3

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    HAS_REPORTLAB = True
except Exception:
    HAS_REPORTLAB = False

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except Exception:
    HAS_PIL = False

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("demo-max-igosti")

BOT_TOKEN = (os.getenv("BOT_TOKEN") or os.getenv("MAX_BOT_TOKEN") or "").strip()
_admin_id_raw = (os.getenv("ADMIN_USER_ID") or "").strip()
ADMIN_USER_ID: Optional[int] = int(_admin_id_raw) if _admin_id_raw.isdigit() else None
SALES_CONTACT = os.getenv("SALES_CONTACT", "+7 (927) 337-94-36 (Владимир)").strip()
SALES_MAX_URL = os.getenv(
    "SALES_MAX_URL",
    "https://max.ru/u/f9LHodD0cOJzeTuetdVEQeGaNgjApAB7_OVI0zaYmqYMVO4uyiZhyMG_V4U",
).strip()
API_BASE = os.getenv("MAX_API_BASE", "https://platform-api2.max.ru").rstrip("/")
MAX_BUSINESS_URL = "https://business.max.ru"
VERIFY_SSL = False

OUTPUT_DIR = Path(tempfile.gettempdir()) / "demo_max_igosti_files"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

DEMO_SHARE_TEXT = (
    "Здравствуйте! Отправляю ссылки на демо-версии чат-бота «Гид гостя» — "
    "можно протестировать весь путь гостя от договора PDF с подписью ПЭП до выезда и купона:\n\n"
    "• Демо в Telegram: https://t.me/demo_gid_gostya_bot (@demo_gid_gostya_bot)\n"
    "• Демо в MAX: https://max.ru/id771001284350_3_bot\n\n"
    "Что внутри можно пощёлкать:\n"
    "— анкету с кнопками автозаполнения демо-данных;\n"
    "— реальный PDF-договор и его подписание ПЭП (файл придёт прямо в чат);\n"
    "— имитацию оплаты СБП и выдачу кода замка (TTLock или кейбокс);\n"
    "— гид 24/7 по квартире и городу (Wi-Fi, парковка, техника, места рядом);\n"
    "— контроль выезда, сбор отзывов и именной купон −10% на повторную бронь.\n\n"
    "Подробнее о возможностях и тарифах: https://gidguest.ru/\n\n"
    "Как посмотрите — напишите, сколько у вас квартир и как организовано заселение "
    "(умный замок, кейбокс или лично). Подберу вариант под вас и отвечу на вопросы!\n\n"
    "Владимир, +7 927 337-94-36"
)

DEMO_APTS: Dict[str, Dict[str, Any]] = {
    "1": {
        "title": "Лофт «Центральный» (демо)",
        "address": "г. Примерный, ул. Примерная, 10, подъезд 2, эт. 4, кв. 42",
        "checkin": "14:00",
        "checkout": "12:00",
        "price": "7 000 ₽",
        "deposit": "3 000 ₽",
        "wifi_name": "SmartStay_Loft",
        "wifi_pass": "guest2026demo",
        "has_barrier_btn": True,
        "parking": "Въезд во двор через шлагбаум по временной ссылке. Свободные места во дворе.",
        "iron": "в общем шкафу в коридоре",
        "trash": "выйдите из подъезда и поверните направо вдоль дома — за углом крытая площадка.",
    },
    "2": {
        "title": "Студия «Парковая» (демо)",
        "address": "г. Примерный, пр. Парковый, 25А, подъезд 1, эт. 2, кв. 8",
        "checkin": "15:00",
        "checkout": "13:00",
        "price": "6 000 ₽",
        "deposit": "3 000 ₽",
        "wifi_name": "SmartStay_Park",
        "wifi_pass": "guest2026demo",
        "has_barrier_btn": True,
        "parking": "Заезд через шлагбаум по временной ссылке (пример графика 15:00 / 13:00).",
        "iron": "в общем шкафу в коридоре",
        "trash": "выйдите из подъезда и пройдите 30 м влево к зелёным контейнерам.",
    },
    "3": {
        "title": "Панорама «25 этаж» (демо)",
        "address": "г. Примерный, б-р Видовой, 90/2, секция А, эт. 25, кв. 476",
        "checkin": "14:00",
        "checkout": "12:00",
        "price": "9 000 ₽",
        "deposit": "4 000 ₽",
        "wifi_name": "SmartStay_Sky",
        "wifi_pass": "sky2026demo",
        "has_barrier_btn": False,
        "parking": (
            "Пример объекта БЕЗ кнопки шлагбаума:\n"
            "• На шлагбауме нажмите «Секция А» и скажите: «На заселение в 476 кв.».\n"
            "• В подъезде нажмите «Консьерж».\n"
            "• Магнит от шлагбаума и домофона ждёт вас внутри квартиры."
        ),
        "iron": "в шкафу внутри квартиры",
        "trash": "выйдите из подъезда 4 во двор — контейнерная площадка справа от арки.",
    },
}

DEMO_PRESET_GUEST = {
    "full_name": "Иванов Иван Иванович",
    "passport": "80 12 № 345678, выдан Отделом УФМС (демо)",
    "source": "Островок",
    "phone": "+7 (900) 000-00-00",
    "email": "guest.demo@example.com",
}

UPSELLS: Dict[str, str] = {
    "early_late": "⏰ Ранний заезд / поздний выезд",
    "extend": "📅 Продлить проживание",
    "cleaning": "🧹 Доп. уборка при длительном проживании",
    "highchair": "🪑 Детский стульчик для кормления",
    "slippers": "🥿 Тапочки — 100 ₽",
    "dental": "🪥 Зубной набор — 50 ₽",
}

DEMO_SKATING_URL = "https://2gis.ru/ufa/search/%D0%9A%D0%B0%D1%82%D0%BA%D0%B8%20%D1%81%20%D0%BF%D1%80%D0%BE%D0%BA%D0%B0%D1%82%D0%BE%D0%BC%20%D0%BA%D0%BE%D0%BD%D1%8C%D0%BA%D0%BE%D0%B2"
DEMO_AFISHA_URL = "https://afisha.yandex.ru/ufa"

# Состояние каждого пользователя: {"step": ..., "apt_id": ..., "form": {...}, "code": ...}
USER_STATE: Dict[int, Dict[str, Any]] = {}

_PDF_FONTS_READY = False
_PDF_FONT_REG = "Helvetica"
_PDF_FONT_BOLD = "Helvetica-Bold"


def _find_font_paths() -> Tuple[Optional[str], Optional[str]]:
    reg_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    ]
    bold_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    reg = next((p for p in reg_candidates if Path(p).exists()), None)
    bold = next((p for p in bold_candidates if Path(p).exists()), reg)
    return reg, bold


def _ensure_pdf_fonts() -> None:
    global _PDF_FONTS_READY, _PDF_FONT_REG, _PDF_FONT_BOLD
    if _PDF_FONTS_READY or not HAS_REPORTLAB:
        return
    reg, bold = _find_font_paths()
    if reg:
        try:
            pdfmetrics.registerFont(TTFont("DemoSans", reg))
            pdfmetrics.registerFont(TTFont("DemoSans-Bold", bold or reg))
            _PDF_FONT_REG = "DemoSans"
            _PDF_FONT_BOLD = "DemoSans-Bold"
        except Exception as exc:
            logger.warning("Не удалось зарегистрировать кириллический шрифт для PDF: %s", exc)
    _PDF_FONTS_READY = True


def _default_dates() -> Tuple[str, str]:
    d1 = datetime.now()
    d2 = d1 + timedelta(days=2)
    return d1.strftime("%d.%m.%Y"), d2.strftime("%d.%m.%Y")


def _esc(val: str) -> str:
    return (val or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def generate_demo_contract_pdf(
    apt: Dict[str, Any],
    form: Dict[str, Any],
    out_path: Path,
    signed: bool = False,
    sign_meta: Optional[Dict[str, str]] = None,
) -> Optional[Path]:
    """Собирает аккуратный PDF-договор с кириллицей и (при signed=True) штампом ПЭП."""
    if not HAS_REPORTLAB:
        return None
    _ensure_pdf_fonts()
    if _PDF_FONT_REG == "Helvetica":
        logger.warning("Не найден кириллический шрифт TTF — PDF fallback в текст.")
        return None

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="Демо-договор найма (Гид гостя)",
    )
    st_header = ParagraphStyle("hdr", fontName=_PDF_FONT_BOLD, fontSize=13, leading=17, textColor=colors.white)
    st_sub = ParagraphStyle("sub", fontName=_PDF_FONT_REG, fontSize=8.5, leading=12, textColor=colors.HexColor("#FDE68A"))
    st_h = ParagraphStyle("h", fontName=_PDF_FONT_BOLD, fontSize=10, leading=13, textColor=colors.HexColor("#0F172A"), spaceBefore=7, spaceAfter=3)
    st_b = ParagraphStyle("b", fontName=_PDF_FONT_REG, fontSize=9, leading=12.5, textColor=colors.HexColor("#1E293B"))
    st_sm = ParagraphStyle("sm", fontName=_PDF_FONT_REG, fontSize=7.8, leading=10.5, textColor=colors.HexColor("#475569"))
    st_stamp_t = ParagraphStyle("stt", fontName=_PDF_FONT_BOLD, fontSize=9.5, leading=12.5, textColor=colors.HexColor("#14532D"))
    st_stamp_b = ParagraphStyle("stb", fontName=_PDF_FONT_REG, fontSize=8.2, leading=11.5, textColor=colors.HexColor("#166534"))

    today_str = datetime.now().strftime("%d.%m.%Y")
    d_in, d_out = form.get("checkin_date", ""), form.get("checkout_date", "")
    if not d_in or not d_out:
        d_in, d_out = _default_dates()

    story = []
    # Шапка
    hdr_tbl = Table(
        [[
            Paragraph("ДОГОВОР КРАТКОСРОЧНОГО НАЙМА № Д-1024 (ДЕМО)", st_header),
            Paragraph(f"г. Примерный<br/>{today_str}", ParagraphStyle("r", parent=st_sub, alignment=2)),
        ]],
        colWidths=[132 * mm, 46 * mm],
    )
    hdr_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
        ("LINEBELOW", (0, 0), (-1, 0), 2.5, colors.HexColor("#F5C563")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(hdr_tbl)
    story.append(Spacer(1, 5 * mm))

    story.append(Paragraph("1. СТОРОНЫ ДОГОВОРА", st_h))
    t_parties = Table(
        [
            [Paragraph("<b>Наймодатель:</b>", st_b), Paragraph("Апарт-отель «СмартСтей» (ИП Примерный А.А., ИНН 000000000000 — демо)", st_b)],
            [Paragraph("<b>Наниматель:</b>", st_b), Paragraph(_esc(form.get("full_name", DEMO_PRESET_GUEST["full_name"])), st_b)],
            [Paragraph("<b>Паспорт:</b>", st_b), Paragraph(_esc(form.get("passport", DEMO_PRESET_GUEST["passport"])), st_b)],
            [Paragraph("<b>Телефон / e-mail:</b>", st_b), Paragraph(_esc(f"{form.get('phone', DEMO_PRESET_GUEST['phone'])}  •  {form.get('email', DEMO_PRESET_GUEST['email'])}"), st_b)],
        ],
        colWidths=[42 * mm, 136 * mm],
    )
    t_parties.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t_parties)

    story.append(Paragraph("2. ОБЪЕКТ НАЙМА, ДАТЫ И РАСЧЁТ", st_h))
    t_obj = Table(
        [
            [Paragraph("<b>Квартира:</b>", st_b), Paragraph(_esc(apt["title"]), st_b)],
            [Paragraph("<b>Адрес:</b>", st_b), Paragraph(_esc(apt["address"]), st_b)],
            [Paragraph("<b>Заезд / выезд:</b>", st_b), Paragraph(f"с {_esc(d_in)} ({apt['checkin']})  по  {_esc(d_out)} (до {apt['checkout']})", st_b)],
            [Paragraph("<b>Площадка брони:</b>", st_b), Paragraph(_esc(form.get("source", DEMO_PRESET_GUEST["source"])), st_b)],
            [Paragraph("<b>Стоимость / залог:</b>", st_b), Paragraph(f"{apt['price']} (к доплате по СБП)  •  Залог {apt['deposit']} (возвращается после уборки)", st_b)],
        ],
        colWidths=[42 * mm, 136 * mm],
    )
    t_obj.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFFFF")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t_obj)

    story.append(Paragraph("3. ОСНОВНЫЕ ПРАВИЛА ПРОЖИВАНИЯ", st_h))
    rules = (
        "• Курение (включая электронные сигареты и кальян) и проведение вечеринок запрещены.<br/>"
        "• Соблюдение тишины в период с 22:00 до 08:00.<br/>"
        "• Передача кода от умного замка третьим лицам запрещена.<br/>"
        "• Стороны признают юридическую силу договора, подписанного простой электронной подписью (ПЭП) "
        "в чат-боте после подтверждения номера телефона и согласия с условиями."
    )
    story.append(Paragraph(rules, st_b))
    story.append(Spacer(1, 7 * mm))

    # Блок подписи / штамп ПЭП
    if signed and sign_meta:
        stamp_html = (
            f"✓ ПОДПИСАНО ПРОСТОЙ ЭЛЕКТРОННОЙ ПОДПИСЬЮ (ПЭП)"
        )
        stamp_info = (
            f"Наниматель: <b>{_esc(form.get('full_name', DEMO_PRESET_GUEST['full_name']))}</b><br/>"
            f"Телефон: {_esc(form.get('phone', DEMO_PRESET_GUEST['phone']))}  •  ID в мессенджере: {_esc(sign_meta.get('user_id', ''))}<br/>"
            f"Дата и время подписания: {_esc(sign_meta.get('signed_at', ''))}<br/>"
            f"Код проверки ПЭП: <b>{_esc(sign_meta.get('pep_code', ''))}</b> (демо-образец)"
        )
        sig_tbl = Table(
            [[Paragraph(stamp_html, st_stamp_t)], [Paragraph(stamp_info, st_stamp_b)]],
            colWidths=[178 * mm],
        )
        sig_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ECFDF5")),
            ("BOX", (0, 0), (-1, -1), 1.8, colors.HexColor("#16A34A")),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (0, 0), 8),
            ("BOTTOMPADDING", (0, 0), (0, 0), 2),
            ("TOPPADDING", (0, 1), (0, 1), 1),
            ("BOTTOMPADDING", (0, 1), (0, 1), 8),
        ]))
        story.append(sig_tbl)
    else:
        sig_tbl = Table(
            [
                [Paragraph("<b>Наймодатель:</b> ИП Примерный А.А.", st_b),
                 Paragraph("<b>Наниматель:</b> ____________________", st_b)],
                [Paragraph("Подписано (демо-шаблон)", st_sm),
                 Paragraph("Ожидает подписания ПЭП в боте", st_sm)],
            ],
            colWidths=[89 * mm, 89 * mm],
        )
        sig_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEFCE8")),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#EAB308")),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(sig_tbl)

    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(
        "<i>ДЕМО-ОБРАЗЕЦ. Все реквизиты и данные вымышлены. В боевом боте можно загрузить любой ваш "
        "действующий договор (Word / PDF / текст) — бот сам подставит данные гостя, соберёт PDF, "
        "сохранит копию в архив по месяцам и запишет бронь в Excel-таблицу без паспортных данных.</i>",
        st_sm,
    ))

    doc.build(story)
    return out_path if out_path.exists() else None


def generate_demo_coupon_png(guest_name: str, out_path: Path) -> Optional[Path]:
    """Генерирует именной купон −10% в PNG (демо-версия)."""
    if not HAS_PIL:
        return None
    reg, bold = _find_font_paths()
    if not reg:
        return None
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), "#0F172A")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([24, 24, W - 24, H - 24], radius=32, fill="#1E293B", outline="#F5C563", width=5)
    d.rounded_rectangle([42, 42, W - 42, H - 42], radius=24, outline="#F5C563", width=1)
    d.ellipse([-22, H // 2 - 22, 22, H // 2 + 22], fill="#0F172A")
    d.ellipse([W - 22, H // 2 - 22, W + 22, H // 2 + 22], fill="#0F172A")

    fb = lambda sz: ImageFont.truetype(bold or reg, sz)
    fr = lambda sz: ImageFont.truetype(reg, sz)

    def center(y: int, txt: str, font: Any, fill: str) -> None:
        bb = d.textbbox((0, 0), txt, font=font)
        d.text(((W - (bb[2] - bb[0])) // 2, y), txt, font=font, fill=fill)

    center(68, "ОЦЕНКА  5 / 5  ★  ДЕМО-КУПОН", fb(24), "#FDE68A")
    center(136, "СКИДКА 10%", fb(92), "#F5C563")
    center(256, "НА СЛЕДУЮЩУЮ ПРЯМУЮ БРОНЬ", fb(28), "#FFFFFF")
    for x in range(110, W - 110, 22):
        d.line([(x, 326), (min(x + 12, W - 110), 326)], fill="#64748B", width=2)
    name_line = f"{guest_name}, вы лучший гость!" if guest_name else "Вы наш лучший гость!"
    center(362, name_line, fb(38), "#FFFFFF")
    center(422, "Повторный визит — без комиссий площадок", fr(24), "#CBD5E1")
    d.rounded_rectangle([320, 486, W - 320, 550], radius=16, fill="#0F172A", outline="#F5C563", width=2)
    center(504, "ПРОСТО ПОКАЖИТЕ КУПОН", fb(24), "#FDE68A")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path, format="PNG")
    return out_path if out_path.exists() else None


class MaxDemoClient:
    def __init__(self, token: str) -> None:
        self.session = requests.Session()
        self.session.headers.update({"Authorization": token})
        self.session.verify = VERIFY_SSL

    def get_updates(self, marker: Optional[int], timeout: int = 30) -> Dict[str, Any]:
        params: Dict[str, Any] = {"timeout": timeout}
        if marker is not None:
            params["marker"] = marker
        r = self.session.get(f"{API_BASE}/updates", params=params, timeout=timeout + 10)
        r.raise_for_status()
        return r.json()

    def send_message(
        self,
        user_id: int,
        text: str,
        buttons: Optional[List[List[Dict[str, str]]]] = None,
        file_token: Optional[str] = None,
        media_type: str = "file",
    ) -> None:
        body: Dict[str, Any] = {"text": text}
        attachments: List[Dict[str, Any]] = []
        if file_token:
            attachments.append({"type": media_type, "payload": {"token": file_token}})
        if buttons:
            attachments.append({"type": "inline_keyboard", "payload": {"buttons": buttons}})
        if attachments:
            body["attachments"] = attachments
        r = self.session.post(f"{API_BASE}/messages", params={"user_id": user_id}, json=body, timeout=25)
        if not r.ok:
            if file_token and "attachment.not.ready" in r.text:
                raise requests.HTTPError(response=r)
            logger.warning("MAX send_message error %s: %s", r.status_code, r.text[:250])

    def upload_file(self, file_path: Path) -> str:
        up_req = self.session.post(f"{API_BASE}/uploads", params={"type": "file"}, timeout=20)
        up_req.raise_for_status()
        upload_url = up_req.json()["url"]
        with open(file_path, "rb") as f:
            up_res = requests.post(
                upload_url,
                files={"data": (file_path.name, f, "application/pdf")},
                timeout=60,
                verify=VERIFY_SSL,
            )
        up_res.raise_for_status()
        token = up_res.json().get("token")
        if not token:
            raise RuntimeError(f"Не удалось получить token файла: {up_res.text}")
        return token

    def upload_image(self, file_path: Path) -> str:
        up_req = self.session.post(f"{API_BASE}/uploads", params={"type": "image"}, timeout=20)
        up_req.raise_for_status()
        upload_url = up_req.json()["url"]
        with open(file_path, "rb") as f:
            up_res = requests.post(
                upload_url,
                files={"data": (file_path.name, f, "image/png")},
                timeout=60,
                verify=VERIFY_SSL,
            )
        up_res.raise_for_status()
        data = up_res.json()
        photos = data.get("photos")
        if isinstance(photos, dict):
            for meta in photos.values():
                if isinstance(meta, dict) and meta.get("token"):
                    return meta["token"]
        token = data.get("token")
        if not token:
            raise RuntimeError(f"Не удалось получить token изображения: {up_res.text}")
        return token

    def send_pdf_with_retry(
        self,
        user_id: int,
        text: str,
        file_path: Path,
        buttons: Optional[List[List[Dict[str, str]]]] = None,
    ) -> None:
        token = self.upload_file(file_path)
        for delay in (1.5, 2.5, 4.0, 6.0):
            time.sleep(delay)
            try:
                self.send_message(user_id=user_id, text=text, buttons=buttons, file_token=token, media_type="file")
                return
            except requests.HTTPError as exc:
                err_text = exc.response.text if exc.response is not None else str(exc)
                if "attachment.not.ready" in err_text:
                    continue
                raise
        raise RuntimeError("PDF ещё обрабатывается на сервере MAX (attachment.not.ready).")

    def send_image_with_retry(
        self,
        user_id: int,
        text: str,
        file_path: Path,
        buttons: Optional[List[List[Dict[str, str]]]] = None,
    ) -> None:
        token = self.upload_image(file_path)
        for delay in (0.5, 1.5, 3.0):
            time.sleep(delay)
            try:
                self.send_message(user_id=user_id, text=text, buttons=buttons, file_token=token, media_type="image")
                return
            except requests.HTTPError as exc:
                err_text = exc.response.text if exc.response is not None else str(exc)
                if "attachment.not.ready" in err_text:
                    continue
                raise
        raise RuntimeError("Изображение ещё обрабатывается на сервере MAX.")

    def answer_callback(self, callback_id: str, notification: str = "Принято") -> None:
        try:
            self.session.post(
                f"{API_BASE}/answers",
                params={"callback_id": callback_id},
                json={"notification": notification} if notification else {},
                timeout=10,
            )
        except Exception:
            pass


def format_user_info(user: Dict[str, Any]) -> str:
    uid = user.get("user_id")
    first = (user.get("first_name") or "").strip()
    last = (user.get("last_name") or "").strip()
    name = (user.get("name") or f"{first} {last}".strip() or "без имени").strip()
    username = user.get("username")
    uname_str = f"@{username}" if username else "не указан"
    return f"Имя: {name}\nЛогин: {uname_str}\nID: {uid}"


def notify_admin(bot: MaxDemoClient, user: Dict[str, Any], event_text: str, source: str = "") -> None:
    user_info = format_user_info(user)
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    src_line = f"\nИсточник: {source}" if source else ""
    logger.info("LEAD | %s | %s%s", event_text, user_info.replace("\n", " | "), f" | src={source}" if source else "")
    if not ADMIN_USER_ID:
        return
    try:
        bot.send_message(
            ADMIN_USER_ID,
            f"🔔 {event_text}\n{user_info}{src_line}\nВремя: {now}",
        )
    except Exception as exc:
        logger.warning("Не удалось отправить уведомление админу: %s", exc)


def build_start_buttons() -> List[List[Dict[str, str]]]:
    return [
        [{"type": "callback", "text": "1️⃣ Лофт «Центральный» (14:00 / 12:00)", "payload": "demo:apt:1"}],
        [{"type": "callback", "text": "2️⃣ Студия «Парковая» (15:00 / 13:00)", "payload": "demo:apt:2"}],
        [{"type": "callback", "text": "3️⃣ Панорама «25 этаж» (без шлагбаума)", "payload": "demo:apt:3"}],
        [{"type": "callback", "text": "📖 Что умеет полный бот", "payload": "demo:features"}],
        [{"type": "callback", "text": "💼 Заказать такого бота", "payload": "demo:order"}],
    ]


def build_guest_menu_buttons(apt_id: str) -> List[List[Dict[str, str]]]:
    return [
        [
            {"type": "callback", "text": "📶 Wi-Fi", "payload": f"demo:faq:wifi:{apt_id}"},
            {"type": "callback", "text": "🅿️ Парковка", "payload": f"demo:faq:parking:{apt_id}"},
        ],
        [
            {"type": "callback", "text": "📺 Техника и быт", "payload": f"demo:faq:appliances:{apt_id}"},
            {"type": "callback", "text": "🗑 Мусорные контейнеры", "payload": f"demo:faq:trash:{apt_id}"},
        ],
        [
            {"type": "callback", "text": "➕ Доп. услуги", "payload": f"demo:upsells:{apt_id}"},
            {"type": "callback", "text": "🎭 Афиша города", "payload": f"demo:afisha:{apt_id}"},
        ],
        [
            {"type": "callback", "text": "🍽 Где поесть", "payload": f"demo:nearby:{apt_id}"},
            {"type": "callback", "text": "📸 Достопримечательности", "payload": f"demo:sights:{apt_id}"},
        ],
        [
            {"type": "callback", "text": "🛒 Продукты рядом", "payload": f"demo:groceries:{apt_id}"},
            {"type": "link", "text": "⛸ Катки (2ГИС)", "url": DEMO_SKATING_URL},
        ],
        [{"type": "callback", "text": "✅ Я выехал (проверить отзывы и купон)", "payload": f"demo:checkout:{apt_id}"}],
        [{"type": "callback", "text": "💬 Задать вопрос админу (демо)", "payload": f"demo:support:{apt_id}"}],
        [{"type": "callback", "text": "🔄 В начало демо", "payload": "demo:home"}],
    ]


def send_start(bot: MaxDemoClient, user_id: int) -> None:
    text = (
        "👋 Добро пожаловать в ДЕМО-БОТ «Гид гостя» (MAX)!\n\n"
        "Пройдите весь путь гостя как в боевом боте — за 1 минуту, на вымышленных данных:\n"
        "1. Выбор квартиры (разный график заезда/выезда)\n"
        "2. Анкета с кнопками автозаполнения (ФИО, паспорт, даты, площадка, контакты)\n"
        "3. Реальный PDF-договор → подпись ПЭП → готовый подписанный PDF прямо сюда!\n"
        "4. Оплата СБП и выдача временного кода TTLock\n"
        "5. Автоприветствие после входа, меню гида 24/7, выезд, отзывы и купон −10%\n\n"
        "👇 Выберите тестовую квартиру, чтобы начать:"
    )
    bot.send_message(user_id, text, build_start_buttons())


def send_setup_guide(bot: MaxDemoClient, user_id: int) -> None:
    text = (
        "🔑 Как подключить бота в MAX (без передачи паролей)\n\n"
        "Вы сами создаёте бота и присылаете нам только API-токен — мы настраиваем всю логику под ваши объекты.\n\n"
        "1️⃣ Войдите в кабинет для бизнеса business.max.ru.\n"
        "2️⃣ Создайте чат-бота («Чат-боты» → «Создать»).\n"
        "3️⃣ Дождитесь модерации.\n"
        "4️⃣ Скопируйте API-токен в настройках бота.\n"
        "5️⃣ Отправьте токен лично нам кнопкой ниже."
    )
    buttons = [
        [{"type": "link", "text": "🌐 Открыть business.max.ru", "url": MAX_BUSINESS_URL}],
        [{"type": "link", "text": "💬 Отправить токен в MAX", "url": SALES_MAX_URL}],
        [{"type": "callback", "text": "💼 Контакты для заказа", "payload": "demo:order"}],
        [{"type": "callback", "text": "🔄 В начало демо", "payload": "demo:home"}],
    ]
    bot.send_message(user_id, text, buttons)


def _ask_form_step(bot: MaxDemoClient, user_id: int, step: str, apt_id: str) -> None:
    apt = DEMO_APTS.get(apt_id, DEMO_APTS["1"])
    d_in, d_out = _default_dates()
    if step == "name":
        bot.send_message(
            user_id,
            f"🏠 Квартира: {apt['title']}\n"
            f"📍 {apt['address']}\n"
            f"🕒 Заезд с {apt['checkin']} | Выезд до {apt['checkout']}\n\n"
            "📝 Шаг 1 из 5 — ФИО гостя\n"
            "Напишите любое имя текстом или нажмите кнопку для подстановки:",
            [
                [{"type": "callback", "text": f"✨ Подставить: {DEMO_PRESET_GUEST['full_name']}", "payload": "demo:fill:name"}],
                [{"type": "callback", "text": "⚡ Заполнить всю анкету в 1 клик", "payload": "demo:fill:all"}],
                [{"type": "callback", "text": "🔄 Выбрать другую квартиру", "payload": "demo:home"}],
            ],
        )
    elif step == "passport":
        bot.send_message(
            user_id,
            "📝 Шаг 2 из 5 — Паспортные данные (вымышленные!)\n"
            "В боевом боте гость также прикрепляет фото разворота паспорта.\n"
            "Напишите любые цифры или нажмите кнопку:",
            [
                [{"type": "callback", "text": "✨ Подставить: 80 12 № 345678", "payload": "demo:fill:passport"}],
                [{"type": "callback", "text": "⚡ Заполнить остальное сразу", "payload": "demo:fill:all"}],
            ],
        )
    elif step == "dates":
        bot.send_message(
            user_id,
            f"📝 Шаг 3 из 5 — Даты проживания\n"
            f"Укажите даты текстом (например: {d_in} - {d_out}) или нажмите кнопку:",
            [
                [{"type": "callback", "text": f"✨ Подставить: {d_in} — {d_out}", "payload": "demo:fill:dates"}],
            ],
        )
    elif step == "source":
        bot.send_message(
            user_id,
            "📝 Шаг 4 из 5 — Откуда бронь?\n"
            "(В боевом боте это нужно, чтобы после оценки 5★ направить гостя на отзыв именно на ту площадку):",
            [
                [
                    {"type": "callback", "text": "Островок", "payload": "demo:fill:src:Островок"},
                    {"type": "callback", "text": "Авито", "payload": "demo:fill:src:Авито"},
                ],
                [
                    {"type": "callback", "text": "Суточно.ру", "payload": "demo:fill:src:Суточно.ру"},
                    {"type": "callback", "text": "Напрямую", "payload": "demo:fill:src:Напрямую"},
                ],
            ],
        )
    elif step == "contacts":
        bot.send_message(
            user_id,
            "📝 Шаг 5 из 5 — Телефон и e-mail гостя\n"
            "Нажмите кнопку для подстановки вымышленных контактов:",
            [
                [{"type": "callback", "text": "✨ Подставить: +7 (900) 000-00-00", "payload": "demo:fill:contacts"}],
            ],
        )
    elif step == "review":
        st = USER_STATE.get(user_id) or {}
        form = st.get("form") or {}
        txt = (
            "📋 Проверьте данные перед сборкой PDF-договора:\n\n"
            f"• Квартира: {apt['title']}\n"
            f"• ФИО: {form.get('full_name')}\n"
            f"• Паспорт: {form.get('passport')}\n"
            f"• Даты: {form.get('checkin_date')} ({apt['checkin']}) — {form.get('checkout_date')} (до {apt['checkout']})\n"
            f"• Сервис: {form.get('source')}\n"
            f"• Контакты: {form.get('phone')} • {form.get('email')}\n"
            f"• Сумма: {apt['price']} | Залог: {apt['deposit']}"
        )
        bot.send_message(
            user_id,
            txt,
            [
                [{"type": "callback", "text": "📄 Всё верно — сформировать договор PDF", "payload": f"demo:build_pdf:{apt_id}"}],
                [{"type": "callback", "text": "🔄 Заполнить заново", "payload": f"demo:apt:{apt_id}"}],
            ],
        )


def _send_contract_pdf(
    bot: MaxDemoClient,
    user_id: int,
    apt_id: str,
    signed: bool,
    sign_meta: Optional[Dict[str, str]] = None,
) -> None:
    st = USER_STATE.get(user_id) or {}
    apt = DEMO_APTS.get(apt_id, DEMO_APTS["1"])
    form = st.get("form") or {}
    suffix = "signed" if signed else "draft"
    pdf_path = OUTPUT_DIR / f"demo_contract_{user_id}_{suffix}_{int(time.time())}.pdf"
    generated = None
    try:
        generated = generate_demo_contract_pdf(apt, form, pdf_path, signed=signed, sign_meta=sign_meta)
    except Exception as exc:
        logger.warning("Ошибка генерации PDF-договора: %s", exc)

    if not signed:
        caption = (
            "📄 Демо-договор PDF сформирован автоматически!\n"
            "Откройте файл, чтобы посмотреть, как аккуратно он выглядит.\n\n"
            "Теперь нажмите кнопку ниже, чтобы подписать его простой электронной подписью (ПЭП):"
        )
        buttons = [
            [{"type": "callback", "text": "✍️ Подписать ПЭП (подтвердить номер)", "payload": f"demo:sign_pep:{apt_id}"}],
            [{"type": "callback", "text": "🔄 Изменить данные", "payload": f"demo:apt:{apt_id}"}],
        ]
    else:
        caption = (
            "✅ Договор подписан ПЭП! Выше/ниже — финальный PDF со штампом электронной подписи.\n"
            "В боевом боте этот файл сразу уходит и гостю, и в ваш архив по месяцам (плюс запись в guests.xlsx без паспорта).\n\n"
            "Переходим к следующему этапу — оплате остатка и залога:"
        )
        buttons = [
            [{"type": "callback", "text": "💳 Перейти к оплате СБП (демо)", "payload": f"demo:pay:{apt_id}"}],
            [{"type": "callback", "text": "⚡ Пропустить к выдаче кода TTLock", "payload": f"demo:approve:{apt_id}"}],
        ]

    if generated and generated.exists():
        try:
            bot.send_pdf_with_retry(user_id=user_id, text=caption, file_path=generated, buttons=buttons)
            return
        except Exception as exc:
            logger.warning("Не удалось отправить PDF в MAX: %s", exc)

    # Текстовый fallback, если reportlab не установлен или сервер MAX не принял файл
    bot.send_message(
        user_id,
        f"{caption}\n\n"
        f"[Для реальной отправки PDF-файла установите на Bothost пакет reportlab из requirements.txt]\n"
        f"• Объект: {apt['title']}\n• Гость: {form.get('full_name')}\n"
        f"• Статус: {'ПОДПИСАНО ПЭП' if signed else 'ОЖИДАЕТ ПОДПИСИ'}",
        buttons,
    )


def handle_update(bot: MaxDemoClient, upd: Dict[str, Any]) -> None:
    utype = upd.get("update_type")

    if utype == "bot_started":
        user = upd.get("user") or {}
        uid = user.get("user_id")
        source = str(upd.get("payload") or "").strip()
        if uid:
            if source.lower() in {"setup", "token", "connect", "demo:setup"}:
                notify_admin(bot, user, "Открыл инструкцию по подключению (deep-link, MAX)", source=source)
                send_setup_guide(bot, uid)
            else:
                notify_admin(bot, user, "Новый запуск демо-бота (MAX)", source=source)
                send_start(bot, uid)
        return

    if utype == "message_callback":
        cb = upd.get("callback") or {}
        cb_id = cb.get("callback_id", "")
        payload = cb.get("payload", "")
        user = cb.get("user") or {}
        user_id = user.get("user_id")
        if not user_id:
            return
        bot.answer_callback(cb_id)

        if payload == "demo:home":
            USER_STATE.pop(user_id, None)
            send_start(bot, user_id)
            return

        if payload == "demo:setup":
            notify_admin(bot, user, "Открыл инструкцию по подключению / API-токену (MAX)")
            send_setup_guide(bot, user_id)
            return

        if payload == "demo:features":
            txt = (
                "⚙️ Что входит в боевую версию бота:\n\n"
                "• Реальный PDF-договор с подписью ПЭП и архивом по месяцам (можно загрузить ваш договор)\n"
                "• Таблица guests.xlsx без паспортных данных\n"
                "• Оплата СБП / чеки, автоматическая выдача кодов TTLock (или кейбокс без платных API)\n"
                "• Автоприветствие при открытии двери кодом гостя\n"
                "• Связка Telegram + MAX (дубль всех уведомлений админу)\n"
                "• Гид 24/7: Wi-Fi, парковка, техника, видео по мусорным бакам, афиша и 2ГИС\n"
                "• Допродажи в 1 клик + гибридная поддержка в чате\n"
                "• Контроль выезда, уведомление горничной, фильтрация отзывов (5★ → отзыв + купон −10%, 1–4★ → лично владельцу)\n"
                "• Админ-команды прямо в чате (/setvideo, /settrash, /setafisha, /setsight, /privet1..5)"
            )
            bot.send_message(user_id, txt, [
                [{"type": "callback", "text": "🚀 Пройти весь путь гостя", "payload": "demo:apt:1"}],
                [{"type": "callback", "text": "🔑 Как подключить (без паролей)", "payload": "demo:setup"}],
                [{"type": "callback", "text": "💼 Заказать такого бота", "payload": "demo:order"}],
                [{"type": "callback", "text": "◀️ В начало демо", "payload": "demo:home"}],
            ])
            return

        if payload == "demo:order":
            notify_admin(bot, user, "Нажал «Заказать такого бота» (MAX)")
            txt = (
                "💼 Внедрим такого бота под ваши квартиры, дома или апарт-отель:\n\n"
                "• MAX, Telegram или связка Telegram + MAX\n"
                "• Настройка под ваши адреса, договоры, Wi-Fi и замки TTLock / кейбокс\n"
                "• Код и база полностью ваши — без платных конструкторов\n"
                "• Безопасное подключение по API-токену без передачи паролей\n\n"
                f"📞 Телефон: {SALES_CONTACT}\n"
                f"💬 Прямой чат в MAX: {SALES_MAX_URL}"
            )
            bot.send_message(user_id, txt, [
                [{"type": "link", "text": "💬 Написать в MAX", "url": SALES_MAX_URL}],
                [{"type": "callback", "text": "🔑 Как подключить (без паролей)", "payload": "demo:setup"}],
                [{"type": "callback", "text": "🔄 В начало демо", "payload": "demo:home"}],
            ])
            return

        if payload.startswith("demo:apt:"):
            apt_id = payload.split(":")[2]
            USER_STATE[user_id] = {"step": "name", "apt_id": apt_id, "form": {}}
            _ask_form_step(bot, user_id, "name", apt_id)
            return

        if payload.startswith("demo:fill:"):
            st = USER_STATE.get(user_id)
            if not st:
                st = {"step": "name", "apt_id": "1", "form": {}}
                USER_STATE[user_id] = st
            apt_id = st.get("apt_id", "1")
            form = st.setdefault("form", {})
            d_in, d_out = _default_dates()
            parts = payload.split(":", 3)
            field = parts[2]
            if field == "all":
                form.setdefault("full_name", DEMO_PRESET_GUEST["full_name"])
                form.setdefault("passport", DEMO_PRESET_GUEST["passport"])
                form.setdefault("checkin_date", d_in)
                form.setdefault("checkout_date", d_out)
                form.setdefault("source", DEMO_PRESET_GUEST["source"])
                form.setdefault("phone", DEMO_PRESET_GUEST["phone"])
                form.setdefault("email", DEMO_PRESET_GUEST["email"])
                st["step"] = "review"
            elif field == "name":
                form["full_name"] = DEMO_PRESET_GUEST["full_name"]
                st["step"] = "passport"
            elif field == "passport":
                form["passport"] = DEMO_PRESET_GUEST["passport"]
                st["step"] = "dates"
            elif field == "dates":
                form["checkin_date"] = d_in
                form["checkout_date"] = d_out
                st["step"] = "source"
            elif field == "src":
                form["source"] = parts[3] if len(parts) > 3 else "Островок"
                st["step"] = "contacts"
            elif field == "contacts":
                form["phone"] = DEMO_PRESET_GUEST["phone"]
                form["email"] = DEMO_PRESET_GUEST["email"]
                st["step"] = "review"
            _ask_form_step(bot, user_id, st["step"], apt_id)
            return

        if payload.startswith("demo:build_pdf:"):
            apt_id = payload.split(":")[2]
            st = USER_STATE.setdefault(user_id, {"apt_id": apt_id, "form": dict(DEMO_PRESET_GUEST)})
            d_in, d_out = _default_dates()
            st.setdefault("form", {})
            st["form"].setdefault("checkin_date", d_in)
            st["form"].setdefault("checkout_date", d_out)
            st["step"] = "await_pep"
            _send_contract_pdf(bot, user_id, apt_id, signed=False)
            return

        if payload.startswith("demo:sign_pep:"):
            apt_id = payload.split(":")[2]
            st = USER_STATE.setdefault(user_id, {"apt_id": apt_id, "form": dict(DEMO_PRESET_GUEST)})
            sign_meta = {
                "user_id": str(user_id),
                "signed_at": datetime.now().strftime("%d.%m.%Y %H:%M"),
                "pep_code": f"PEP-{random.randint(1000, 9999)}",
            }
            st["step"] = "signed"
            notify_admin(bot, user, "Прошёл до подписания PDF-договора ПЭП (демо MAX)")
            _send_contract_pdf(bot, user_id, apt_id, signed=True, sign_meta=sign_meta)
            return

        if payload.startswith("demo:pay:"):
            apt_id = payload.split(":")[2]
            apt = DEMO_APTS.get(apt_id, DEMO_APTS["1"])
            txt = (
                f"💳 Этап оплаты — «{apt['title']}» (демо)\n\n"
                f"• К доплате: {apt['price']}\n"
                f"• Страховой депозит: {apt['deposit']}\n\n"
                "В боевом боте здесь выставляется ссылка СБП / ИП или реквизиты на точную сумму. "
                "Гость присылает фото/PDF чека — он мгновенно улетает администратору.\n\n"
                "Нажмите кнопку ниже, чтобы прикрепить тестовый чек:"
            )
            bot.send_message(user_id, txt, [
                [{"type": "callback", "text": "📎 Прикрепить демо-чек об оплате", "payload": f"demo:receipt:{apt_id}"}],
            ])
            return

        if payload.startswith("demo:receipt:"):
            apt_id = payload.split(":")[2]
            bot.send_message(
                user_id,
                "🧾 [Демо] Чек получен и отправлен администратору на проверку!\n"
                "В боевом боте у администратора появляются кнопки «✅ Одобрить и выдать код» и «❌ Отклонить».\n\n"
                "Сымитируйте нажатие администратором:",
                [[{"type": "callback", "text": "✅ Одобрить договор и выдать код TTLock", "payload": f"demo:approve:{apt_id}"}]],
            )
            return

        if payload.startswith("demo:approve:"):
            apt_id = payload.split(":")[2]
            apt = DEMO_APTS.get(apt_id, DEMO_APTS["1"])
            code = str(random.randint(100000, 999999))
            st = USER_STATE.setdefault(user_id, {"apt_id": apt_id, "form": {}})
            st["apt_id"] = apt_id
            st["code"] = code
            lines = [
                f"🎉 Договор одобрен! Добро пожаловать в «{apt['title']}»!",
                f"\n🔑 Ваш тестовый код TTLock: {code}#",
                "(Настоящий бот сам создаёт такой код через API замка строго на даты проживания — либо меняет код кейбокса!)",
                f"\n📍 {apt['address']}",
                f"🕒 Заезд с {apt['checkin']}, выезд до {apt['checkout']}.",
                "\n📹 [Здесь гость получает ваши видео-инструкции по входу в подъезд и квартиру]",
                "\n✨ ДО открытия двери бот не перегружает гостя лишними кнопками. "
                "Как только замок фиксирует открытие двери кодом гостя — приходит приветствие и основное меню!",
            ]
            rows: List[List[Dict[str, str]]] = []
            if apt["has_barrier_btn"]:
                rows.append([{"type": "callback", "text": "🔑 Запросить ссылку на шлагбаум", "payload": f"demo:barrier:{apt_id}"}])
            rows.append([{"type": "callback", "text": "🔓 Сымитировать открытие двери кодом", "payload": f"demo:unlock:{apt_id}"}])
            bot.send_message(user_id, "\n".join(lines), rows)
            return

        if payload.startswith("demo:barrier:"):
            apt_id = payload.split(":")[2]
            bot.send_message(
                user_id,
                "🔔 [Демо] Запрос на свежую ссылку от шлагбаума отправлен администратору!\n"
                "В боевом боте админу сразу прилетает кнопка «📤 Отправить ссылку гостю».\n\n"
                "Теперь попробуйте открыть дверь:",
                [[{"type": "callback", "text": "🔓 Сымитировать открытие двери кодом", "payload": f"demo:unlock:{apt_id}"}]],
            )
            return

        if payload.startswith("demo:unlock:"):
            apt_id = payload.split(":")[2]
            apt = DEMO_APTS.get(apt_id, DEMO_APTS["1"])
            txt = (
                f"🏠 Добро пожаловать в «{apt['title']}»!\n"
                "✨ [Автотриггер TTLock сработал — дверь открыта кодом гостя!]\n\n"
                "Располагайтесь и отдыхайте! Ниже собраны все полезные кнопки на время проживания "
                f"(выезд до {apt['checkout']}):"
            )
            bot.send_message(user_id, txt, build_guest_menu_buttons(apt_id))
            return

        if payload.startswith("demo:faq:"):
            _, _, topic, apt_id = payload.split(":", 3)
            apt = DEMO_APTS.get(apt_id, DEMO_APTS["1"])
            if topic == "wifi":
                txt = f"📶 Wi-Fi — {apt['title']}\n\n• Сеть: {apt['wifi_name']}\n• Пароль: {apt['wifi_pass']}"
            elif topic == "parking":
                txt = f"🅿️ Парковка — {apt['title']}\n\n{apt['parking']}"
            elif topic == "appliances":
                txt = (
                    f"📺 Техника и быт — {apt['title']}\n\n"
                    "• Стирально-сушильная машина: режим «Сушка в шкаф», уровень 3.\n"
                    "• Варочная панель: защита от детей снимается удержанием «замочка».\n"
                    f"• Фен: под раковиной. Утюг и доска: {apt['iron']}.\n"
                    "• Инструкция к кофеварке показывается только в квартирах, где она есть."
                )
            else:
                txt = (
                    f"🗑 Мусорные контейнеры — {apt['title']}\n\n"
                    f"{apt['trash']}\n\n"
                    "📹 [В боевом боте сразу ниже отправляется видео-инструкция, загруженная через /settrash]"
                )
            bot.send_message(user_id, txt, build_guest_menu_buttons(apt_id))
            return

        if payload.startswith("demo:upsells:"):
            apt_id = payload.split(":")[2]
            rows = [[{"type": "callback", "text": label, "payload": f"demo:upreq:{k}:{apt_id}"}] for k, label in UPSELLS.items()]
            rows.append([{"type": "callback", "text": "◀️ Назад в меню гостя", "payload": f"demo:unlock:{apt_id}"}])
            bot.send_message(user_id, "➕ Допродажи в 1 клик — выберите услугу (демо):", rows)
            return

        if payload.startswith("demo:upreq:"):
            _, _, key, apt_id = payload.split(":", 3)
            label = UPSELLS.get(key, key)
            bot.send_message(
                user_id,
                f"✅ [Демо] Запрос на «{label}» отправлен администратору!",
                build_guest_menu_buttons(apt_id),
            )
            return

        if payload.startswith("demo:afisha:"):
            apt_id = payload.split(":")[2]
            rows = [[{"type": "link", "text": "🎟 Открыть Яндекс Афишу", "url": DEMO_AFISHA_URL}]]
            rows.extend(build_guest_menu_buttons(apt_id))
            bot.send_message(
                user_id,
                "🎭 Афиша города (демо)\n\n"
                "• Праздничные шоу, концерты, стендап, театры\n"
                "• Обновляется админом прямо в чате командой /setafisha",
                rows,
            )
            return

        if payload.startswith("demo:nearby:"):
            apt_id = payload.split(":")[2]
            bot.send_message(
                user_id,
                "🍽 Где поесть / рядом (демо)\n\n"
                "• Кофейни, пекарни и бизнес-ланчи у дома\n"
                "• Необычные и видовые рестораны города\n"
                "• Круглосуточные аптеки и банкоматы",
                build_guest_menu_buttons(apt_id),
            )
            return

        if payload.startswith("demo:groceries:"):
            apt_id = payload.split(":")[2]
            bot.send_message(
                user_id,
                "🛒 Продукты рядом (демо)\n\n"
                "• Гипермаркет «Лента», «Монетка», «Чижик», «Пятёрочка»\n"
                "• Быстрая доставка «Самокат» от 15 минут до двери",
                build_guest_menu_buttons(apt_id),
            )
            return

        if payload.startswith("demo:sights:"):
            apt_id = payload.split(":")[2]
            bot.send_message(
                user_id,
                "📸 Достопримечательности (демо)\n\n"
                "• В боевом боте отправляется подборка фото с короткими описаниями локаций.\n"
                "• Загружаются админом за пару минут через команду /setsight.",
                build_guest_menu_buttons(apt_id),
            )
            return

        if payload.startswith("demo:checkout:"):
            apt_id = payload.split(":")[2]
            rows = [
                [
                    {"type": "callback", "text": "1 ⭐", "payload": f"demo:rate:1:{apt_id}"},
                    {"type": "callback", "text": "2 ⭐", "payload": f"demo:rate:2:{apt_id}"},
                    {"type": "callback", "text": "3 ⭐", "payload": f"demo:rate:3:{apt_id}"},
                    {"type": "callback", "text": "4 ⭐", "payload": f"demo:rate:4:{apt_id}"},
                    {"type": "callback", "text": "5 ⭐", "payload": f"demo:rate:5:{apt_id}"},
                ]
            ]
            bot.send_message(
                user_id,
                "🙏 Спасибо за проживание! [Демо выезда]\n"
                "• За 1,5 часа до выезда бот напоминает гостю о кнопке «Я выехал».\n"
                "• Если гость забыл нажать — админу приходят кнопки «Отправить уведомление гостю» и «Гость выехал раньше».\n"
                "• Горничная получает сигнал о проверке квартиры.\n\n"
                "Через 1 час бот просит оценить проживание от 1 до 5 (попробуйте нажать 5⭐ или 3⭐):",
                rows,
            )
            return

        if payload.startswith("demo:rate:"):
            _, _, stars, apt_id = payload.split(":", 3)
            st = USER_STATE.get(user_id) or {}
            form = st.get("form") or {}
            full_name = form.get("full_name", DEMO_PRESET_GUEST["full_name"])
            parts_n = full_name.split()
            greeting = " ".join(parts_n[1:3]) if len(parts_n) >= 3 else (parts_n[0] if parts_n else "Гость")
            if stars == "5":
                coupon_path = OUTPUT_DIR / f"demo_coupon_{user_id}_{int(time.time())}.png"
                built_coupon = None
                try:
                    built_coupon = generate_demo_coupon_png(greeting, coupon_path)
                except Exception as exc:
                    logger.warning("Ошибка генерации демо-купона: %s", exc)
                txt = (
                    f"🎉 {greeting}, спасибо за оценку 5/5!\n"
                    "В боевом боте сразу после 5★ гость получает этот именной купон −10% и ссылку на отзыв "
                    f"(на площадку «{form.get('source', 'Островок')}» или Яндекс Карты), а также кнопку прямой повторной брони!"
                )
                btns = [
                    [{"type": "callback", "text": "💼 Заказать такого бота", "payload": "demo:order"}],
                    [{"type": "callback", "text": "🔄 Пройти демо заново", "payload": "demo:home"}],
                ]
                if built_coupon and built_coupon.exists():
                    try:
                        bot.send_image_with_retry(user_id=user_id, text=txt, file_path=built_coupon, buttons=btns)
                        return
                    except Exception as exc:
                        logger.warning("Не удалось отправить картинку купона в MAX: %s", exc)
                bot.send_message(user_id, txt, btns)
            else:
                txt = (
                    f"🙏 Спасибо за оценку {stars}★!\n"
                    "[Негативные оценки 1–4★ НЕ уходят в паблик — бот предлагает написать замечание лично владельцу.]"
                )
                bot.send_message(user_id, txt, [
                    [{"type": "callback", "text": "💼 Заказать такого бота", "payload": "demo:order"}],
                    [{"type": "callback", "text": "🔄 Пройти демо заново", "payload": "demo:home"}],
                ])
            return

        if payload.startswith("demo:support:"):
            apt_id = payload.split(":")[2]
            st = USER_STATE.setdefault(user_id, {"apt_id": apt_id, "form": {}})
            st["await_support"] = True
            st["apt_id"] = apt_id
            bot.send_message(
                user_id,
                "💬 Напишите любой тестовый вопрос — покажу, как работает гибридная поддержка!\n"
                "(Для отмены — /cancel)",
            )
        return

    if utype == "message_created":
        msg = upd.get("message") or {}
        sender = msg.get("sender") or {}
        if sender.get("is_bot"):
            return
        user_id = sender.get("user_id")
        if not user_id:
            return
        text = ((msg.get("body") or {}).get("text") or "").strip()
        text_low = text.lower()
        is_admin = bool(ADMIN_USER_ID and int(user_id) == ADMIN_USER_ID)

        if text_low == "/demo":
            if is_admin:
                bot.send_message(user_id, DEMO_SHARE_TEXT)
            return

        if text_low == "/help" and is_admin:
            bot.send_message(
                user_id,
                "Команды администратора (демо-бот):\n"
                "• /demo — готовый текст для отправки демо-ботов клиенту\n"
                "• /setup — инструкция по подключению (без паролей)\n"
                "• /myid — показать ваш user_id в MAX",
            )
            return

        if text_low == "/myid":
            bot.send_message(user_id, f"Ваш user_id в MAX: {user_id}")
            return

        if text_low in {"/setup", "/token"}:
            USER_STATE.pop(user_id, None)
            notify_admin(bot, sender, "Открыл инструкцию по подключению (команда, MAX)")
            send_setup_guide(bot, user_id)
            return

        if text_low.startswith("/start"):
            parts = text.split(maxsplit=1)
            source = parts[1].strip() if len(parts) > 1 else ""
            USER_STATE.pop(user_id, None)
            if source.lower() in {"setup", "token", "connect", "demo:setup"}:
                notify_admin(bot, sender, "Открыл инструкцию по подключению (/start setup, MAX)", source=source)
                send_setup_guide(bot, user_id)
            else:
                notify_admin(bot, sender, "Новый запуск демо-бота (MAX)", source=source)
                send_start(bot, user_id)
            return

        st = USER_STATE.get(user_id) or {}
        if st.get("await_support"):
            apt_id = st.get("apt_id", "1")
            st["await_support"] = False
            if text_low in {"/cancel", "отмена"}:
                bot.send_message(user_id, "Отменено.", build_guest_menu_buttons(apt_id))
                return
            notify_admin(bot, sender, f"Тестовый вопрос в демо: «{text[:200]}»")
            bot.send_message(
                user_id,
                f"✅ [Демо] Ваше сообщение «{text[:120]}» переслано администратору.\n"
                "Администратор нажимает «↩️ Ответить гостю», и ответ приходит прямо сюда — без раскрытия личных контактов!",
                build_guest_menu_buttons(apt_id),
            )
            return

        # Обработка текстового ввода на шагах анкеты
        step = st.get("step")
        apt_id = st.get("apt_id", "1")
        if step in {"name", "passport", "dates", "contacts"} and text:
            form = st.setdefault("form", {})
            if step == "name":
                form["full_name"] = text[:120]
                st["step"] = "passport"
            elif step == "passport":
                form["passport"] = text[:120]
                st["step"] = "dates"
            elif step == "dates":
                d_in, d_out = _default_dates()
                parts_d = [p.strip() for p in text.replace("—", "-").split("-") if p.strip()]
                if len(parts_d) >= 2:
                    form["checkin_date"], form["checkout_date"] = parts_d[0][:16], parts_d[1][:16]
                else:
                    form["checkin_date"], form["checkout_date"] = d_in, d_out
                st["step"] = "source"
            elif step == "contacts":
                form["phone"] = text[:60]
                form["email"] = DEMO_PRESET_GUEST["email"]
                st["step"] = "review"
            _ask_form_step(bot, user_id, st["step"], apt_id)
            return

        send_start(bot, user_id)


def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("Укажите BOT_TOKEN или MAX_BOT_TOKEN для демо-бота MAX.")
    bot = MaxDemoClient(BOT_TOKEN)
    marker: Optional[int] = None
    logger.info(
        "Демо-бот MAX запущен! reportlab=%s | pillow=%s | ADMIN_USER_ID=%s",
        HAS_REPORTLAB,
        HAS_PIL,
        ADMIN_USER_ID or "не задан",
    )
    while True:
        try:
            data = bot.get_updates(marker=marker, timeout=30)
            for upd in data.get("updates", []):
                try:
                    handle_update(bot, upd)
                except Exception as exc:
                    logger.exception("Ошибка обработки события MAX: %s", exc)
            if data.get("marker") is not None:
                marker = data["marker"]
        except requests.RequestException as exc:
            logger.warning("Сетевая ошибка MAX: %s. Пауза 5 с...", exc)
            time.sleep(5)
        except KeyboardInterrupt:
            break


if __name__ == "__main__":
    main()
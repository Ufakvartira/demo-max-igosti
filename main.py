#!/usr/bin/env python3
"""
Демо-бот «Гид гостя» для MAX (рекламная витрина для заказчиков).
Работает полностью автономно без реальных замков TTLock, паспортов и ключей.

Переменные окружения на Bothost:
  BOT_TOKEN (или MAX_BOT_TOKEN) — токен нового демо-бота в MAX
  ADMIN_USER_ID                 — ваш user_id в MAX (чтобы получать уведомления о запусках)
  SALES_CONTACT                 — ваш контакт для кнопки «Заказать такого бота» (например @username или +7...)
"""

import logging
import os
import random
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import requests
import urllib3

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

DEMO_SHARE_TEXT = (
    "Здравствуйте! Отправляю ссылки на демо-версии чат-бота «Гид гостя» — "
    "можно протестировать весь путь гостя от договора до выезда и оценки:\n\n"
    "• Демо в Telegram: https://t.me/demo_gid_gostya_bot (@demo_gid_gostya_bot)\n"
    "• Демо в MAX: https://max.ru/id771001284350_3_bot\n\n"
    "Что внутри можно пощёлкать:\n"
    "— оформление онлайн-договора PDF с подписью ПЭП;\n"
    "— выдачу кода доступа (TTLock или кейбокс/мини-сейф);\n"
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
        "address": "ул. Примерная, 10, подъезд 2, эт. 4, кв. 42",
        "checkin": "14:00",
        "checkout": "12:00",
        "wifi_name": "SmartStay_Loft",
        "wifi_pass": "guest2026demo",
        "has_barrier_btn": True,
        "parking": "Въезд во двор через шлагбаум по временной ссылке. Свободные места во дворе.",
        "iron": "в общем шкафу в коридоре",
        "trash": "выйдите из подъезда и поверните направо вдоль дома — за углом крытая площадка.",
    },
    "2": {
        "title": "Студия «Парковая» (демо)",
        "address": "пр. Парковый, 25А, подъезд 1, эт. 2, кв. 8",
        "checkin": "15:00",
        "checkout": "13:00",
        "wifi_name": "SmartStay_Park",
        "wifi_pass": "guest2026demo",
        "has_barrier_btn": True,
        "parking": "Заезд через шлагбаум по временной ссылке (пример графика 15:00 / 13:00).",
        "iron": "в общем шкафу в коридоре",
        "trash": "выйдите из подъезда и пройдите 30 м влево к зелёным контейнерам.",
    },
    "3": {
        "title": "Панорама «25 этаж» (демо)",
        "address": "б-р Видовой, 90/2, секция А, эт. 25, кв. 476",
        "checkin": "14:00",
        "checkout": "12:00",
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

USER_STATE: Dict[int, Dict[str, Any]] = {}


class MaxDemoClient:
    def __init__(self, token: str) -> None:
        self.session = requests.Session()
        self.session.headers.update({"Authorization": token})
        self.session.verify = False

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
    ) -> None:
        body: Dict[str, Any] = {"text": text}
        if buttons:
            body["attachments"] = [{"type": "inline_keyboard", "payload": {"buttons": buttons}}]
        r = self.session.post(f"{API_BASE}/messages", params={"user_id": user_id}, json=body, timeout=20)
        if not r.ok:
            logger.warning("MAX send_message error %s: %s", r.status_code, r.text[:250])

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
        [{"type": "callback", "text": "✅ Я выехал (проверить отзывы)", "payload": f"demo:checkout:{apt_id}"}],
        [{"type": "callback", "text": "💬 Задать вопрос админу (демо)", "payload": f"demo:support:{apt_id}"}],
        [{"type": "callback", "text": "🔄 В начало демо", "payload": "demo:home"}],
    ]


def build_demo_contract_text(apt: Dict[str, Any]) -> str:
    today = datetime.now()
    tomorrow = today + timedelta(days=2)
    return (
        "📄 ДОГОВОР КРАТКОСРОЧНОГО НАЙМА № Д-1024 (ДЕМО)\n"
        f"г. Примерный  |  {today.strftime('%d.%m.%Y')}\n\n"
        "1. СТОРОНЫ\n"
        "Наймодатель: Апарт-отель «СмартСтей» (ИП Примерный А.А.)\n"
        "Наниматель: Иванов Иван Иванович (тестовые данные)\n"
        "Паспорт: 00 00 № 000000, выдан в демо-режиме\n\n"
        "2. ОБЪЕКТ И СРОК ПРОЖИВАНИЯ\n"
        f"Квартира: {apt['title']}\n"
        f"Адрес: {apt['address']}\n"
        f"Заезд: {today.strftime('%d.%m.%Y')} с {apt['checkin']}\n"
        f"Выезд: {tomorrow.strftime('%d.%m.%Y')} до {apt['checkout']}\n\n"
        "3. ОПЛАТА И ЗАЛОГ (ДЕМО)\n"
        "Стоимость проживания: 7 000 ₽ (оплачено онлайн / СБП)\n"
        "Страховой депозит: 3 000 ₽ (возвращается после проверки уборки)\n\n"
        "4. ОСНОВНЫЕ ПРАВИЛА\n"
        "• Курение и вечеринки запрещены\n"
        "• Тишина после 22:00\n"
        "• Бережное отношение к мебели и технике\n"
        "• Передача кода доступа третьим лицам запрещена\n\n"
        "Подпись Нанимателя: _________________ / Иванов И.И. / (подписано ПЭП — простой электронной подписью в боте)\n\n"
        "💡 В боевой версии можно загрузить ЛЮБОЙ ваш действующий договор "
        "(Word / PDF / текст) — бот сам подставит ФИО, паспорт, даты и адрес "
        "нужной квартиры и сформирует готовый PDF-файл."
    )


def send_start(bot: MaxDemoClient, user_id: int) -> None:
    text = (
        "👋 Добро пожаловать в ДЕМО-БОТ «Гид гостя» (MAX)!\n\n"
        "Здесь можно за 1 минуту пройти весь путь вашего будущего гостя — "
        "без реальных паспортов, оплат и замков:\n"
        "1. Выбор квартиры (с разным графиком заезда/выезда)\n"
        "2. Мгновенный демо-договор и оплата СБП\n"
        "3. Выдача временного кода умного замка TTLock\n"
        "4. Автоматическое приветствие после открытия двери кодом\n"
        "5. Полное меню гида, допродажи, поддержка и сбор отзывов 5★\n\n"
        "👇 Выберите тестовую квартиру, чтобы начать:"
    )
    bot.send_message(user_id, text, build_start_buttons())


def send_setup_guide(bot: MaxDemoClient, user_id: int) -> None:
    text = (
        "🔑 Как подключить бота в MAX (без передачи паролей)\n\n"
        "По правилам платформы доступ к вашему бизнес-кабинету остаётся только у вас. "
        "Вы сами создаёте бота и присылаете нам только API-токен — мы настраиваем всю логику под ваши объекты.\n\n"
        "1️⃣ Войдите в кабинет для бизнеса\n"
        "Откройте business.max.ru или мини-приложение «MAX для бизнеса» под профилем компании, ИП или самозанятого.\n\n"
        "2️⃣ Создайте чат-бота\n"
        "Перейдите в раздел «Чат-боты» → «Создать» (или «+ Создать»). "
        "Заполните название, логотип и описание.\n"
        "Никнейм создаётся автоматически (idИНН_bot или se(orgid)_bot) — изменить его позже нельзя.\n\n"
        "3️⃣ Дождитесь модерации\n"
        "Уведомление об одобрении придёт в личные сообщения от бота «MAX для бизнеса».\n\n"
        "4️⃣ Скопируйте API-токен\n"
        "«Чат-боты» → ваш бот → «⋮» → «Настройки» → нажмите значок копирования справа от поля «Токен доступа».\n"
        "(В боте «MAX для бизнеса» токен также доступен командой «Получить токен».)\n\n"
        "5️⃣ Отправьте токен лично нам\n"
        "Нажмите кнопку «💬 Отправить токен в MAX» ниже. "
        "Не присылайте токен в этот демо-бот и не публикуйте его в открытых чатах — при необходимости вы в любой момент можете обновить его в настройках."
    )
    buttons = [
        [{"type": "link", "text": "🌐 Открыть business.max.ru", "url": MAX_BUSINESS_URL}],
        [{"type": "link", "text": "💬 Отправить токен в MAX", "url": SALES_MAX_URL}],
        [{"type": "callback", "text": "💼 Контакты для заказа", "payload": "demo:order"}],
        [{"type": "callback", "text": "🔄 В начало демо", "payload": "demo:home"}],
    ]
    bot.send_message(user_id, text, buttons)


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
                "• Генерация реального PDF-договора с подписанием ПЭП (простой электронной подписью) и приём фото паспорта (можно загрузить ваш готовый договор)\n"
                "• Подтверждение оплаты по СБП / чекам (или авто-ссылка ИП)\n"
                "• Интеграция с умными замками TTLock (временные коды + контроль открытия двери)\n"
                "• Связка Telegram + MAX (дублирование всех уведомлений админу)\n"
                "• Уведомления для горничной (выезд, продление, доп. уборка и проверка квартиры)\n"
                "• Допродажи в 1 клик (ранний/поздний заезд и выезд, уборка при длительном проживании, тапочки, зубной набор и др.)\n"
                "• Автонапоминания о выезде и контроль просроченного выезда\n"
                "• Раздельные графики заезда/выезда по каждой квартире\n"
                "• Видео-инструкции, мусорные контейнеры, фото достопримечательностей\n"
                "• Гибридная поддержка (пересылка текста, фото и файлов в обе стороны)\n"
                "• Фильтрация отзывов: 5★ → на Яндекс Карты, 1–4★ → лично владельцу\n"
                "• Промокод на следующую прямую бронь после 5★ (экономия на комиссиях площадок)\n"
                "• Фото-отчёт горничной по чек-листу со статусом «Квартира готова»\n"
                "• Кнопка «⚠️ Что-то не так» — фото поломки сразу админу и горничной\n"
                "• Чёрный список и заметки о гостях (предупреждение при повторном заезде)\n"
                "• Месячный мини-отчёт владельцу (заезды, выручка с допродаж, отзывы)\n"
                "• Персональные QR-коды в каждой квартире (Wi-Fi, инструкции, поддержка)\n"
                "• Готовые пакеты допродаж («Детский набор», «Романтик», «С питомцем» и др.)\n"
                "• Админ-команды прямо в чате (/setvideo, /settrash, /setafisha, /setsight)\n\n"
                "✨ По вашему желанию можем добавить любой собственный функционал и сценарии под ваш бизнес."
            )
            bot.send_message(user_id, txt, [
                [{"type": "callback", "text": "📄 Посмотреть демо-договор", "payload": "demo:contract:1"}],
                [{"type": "callback", "text": "➕ Допродажи (посмотреть)", "payload": "demo:upsells:1"}],
                [{"type": "callback", "text": "🔑 Как подключить (без паролей)", "payload": "demo:setup"}],
                [{"type": "callback", "text": "💼 Заказать такого бота", "payload": "demo:order"}],
                [{"type": "callback", "text": "◀️ Выбрать квартиру и протестировать", "payload": "demo:home"}],
            ])
            return

        if payload == "demo:order":
            notify_admin(bot, user, "Нажал «Заказать такого бота» (MAX)")
            txt = (
                "💼 Внедрим такого бота под ваши квартиры, дома или апарт-отель:\n\n"
                "• MAX, Telegram или связка Telegram + MAX\n"
                "• Настройка под ваши адреса, договоры, Wi-Fi и замки TTLock\n"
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
            apt = DEMO_APTS.get(apt_id, DEMO_APTS["1"])
            today = datetime.now()
            tomorrow = today + timedelta(days=2)
            txt = (
                f"🏠 Выбрана квартира: {apt['title']}\n"
                f"📍 {apt['address']}\n"
                f"🕒 Заезд с {apt['checkin']} | Выезд до {apt['checkout']}\n\n"
                f"📄 Шаг 1 (демо): договор заполнен и подписан ПЭП (простой электронной подписью)!\n"
                f"Гость: Иванов Иван Иванович (тестовые данные)\n"
                f"Даты: {today.strftime('%d.%m.%Y')} — {tomorrow.strftime('%d.%m.%Y')}\n\n"
                "В боевом боте на этом этапе формируется PDF-договор (можно загрузить любой ваш "
                "действующий договор), запрашивается фото паспорта и заявка улетает администратору."
            )
            rows = [
                [{"type": "callback", "text": "📄 Посмотреть демо-договор", "payload": f"demo:contract:{apt_id}"}],
                [{"type": "callback", "text": "💳 Оплатить остаток по СБП (демо)", "payload": f"demo:pay:{apt_id}"}],
                [{"type": "callback", "text": "⚡ Пропустить к выдаче кода", "payload": f"demo:approve:{apt_id}"}],
                [{"type": "callback", "text": "🔄 Выбрать другую квартиру", "payload": "demo:home"}],
            ]
            bot.send_message(user_id, txt, rows)
            return

        if payload.startswith("demo:contract:"):
            apt_id = payload.split(":")[2]
            apt = DEMO_APTS.get(apt_id, DEMO_APTS["1"])
            bot.send_message(user_id, build_demo_contract_text(apt), [
                [{"type": "callback", "text": "💳 Оплатить остаток по СБП (демо)", "payload": f"demo:pay:{apt_id}"}],
                [{"type": "callback", "text": "⚡ Пропустить к выдаче кода", "payload": f"demo:approve:{apt_id}"}],
                [{"type": "callback", "text": "◀️ Назад к шагу 1", "payload": f"demo:apt:{apt_id}"}],
            ])
            return

        if payload.startswith("demo:pay:"):
            apt_id = payload.split(":")[2]
            txt = (
                "💳 Шаг 2 (демо): оплата остатка\n\n"
                "• В боевом боте здесь выставляется ссылка СБП / ИП или реквизиты на точную сумму.\n"
                "• Гость нажимает «Я оплатил» и присылает фото/PDF чека — он мгновенно уходит админу.\n\n"
                "Нажмите кнопку ниже, чтобы сымитировать одобрение администратором:"
            )
            bot.send_message(user_id, txt, [
                [{"type": "callback", "text": "✅ Одобрить договор и создать код (демо)", "payload": f"demo:approve:{apt_id}"}],
            ])
            return

        if payload.startswith("demo:approve:"):
            apt_id = payload.split(":")[2]
            apt = DEMO_APTS.get(apt_id, DEMO_APTS["1"])
            code = str(random.randint(100000, 999999))
            USER_STATE[user_id] = {"apt_id": apt_id, "code": code}
            lines = [
                f"🎉 Договор одобрен! Добро пожаловать в «{apt['title']}»!",
                f"\n🔑 Ваш тестовый код TTLock: {code}#",
                "(Настоящий бот сам создаёт такой код через API замка на даты проживания!)",
                f"\n📍 {apt['address']}",
                f"🕒 Заезд с {apt['checkin']}, выезд до {apt['checkout']}.",
                "\n📹 [Здесь гость получает ваши видео-инструкции по входу в подъезд и квартиру]",
                "\n✨ Обратите внимание: ДО открытия двери бот НЕ перегружает гостя лишними кнопками.",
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
                "• Бани и спа рядом с квартирами\n"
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
                "• Быстрая доставка «Самокат» от 15 минут до двери\n"
                "• У каждого объекта автоматически выделяется ближайший магазин",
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
                "Админу и горничной уже улетело уведомление о проверке квартиры и возврате залога.\n\n"
                "Оцените, пожалуйста, как прошло заселение (попробуйте нажать 5⭐ и 3⭐):",
                rows,
            )
            return

        if payload.startswith("demo:rate:"):
            _, _, stars, apt_id = payload.split(":", 3)
            if stars == "5":
                txt = (
                    "🎉 Спасибо за 5 звёзд!\n"
                    "[В боевом боте здесь появляется прямая кнопка на Яндекс Карты / Авито / 2ГИС для публичного отзыва!]"
                )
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
            USER_STATE[user_id] = {"await_support": True, "apt_id": apt_id}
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
            USER_STATE[user_id] = {"apt_id": apt_id}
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

        send_start(bot, user_id)


def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("Укажите BOT_TOKEN или MAX_BOT_TOKEN для демо-бота MAX.")
    bot = MaxDemoClient(BOT_TOKEN)
    marker: Optional[int] = None
    if ADMIN_USER_ID:
        logger.info("Демо-бот MAX «Гид гостя» запущен! Уведомления админу: %s", ADMIN_USER_ID)
    else:
        logger.info("Демо-бот MAX «Гид гостя» запущен! (ADMIN_USER_ID не задан — события пишутся только в логи)")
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
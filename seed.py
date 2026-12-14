"""
Наполняет БД текущими данными сайта (16 тренеров по филиалам, направления,
расписание, цены Началовского шоссе, пример отзывов) и создаёт
администратора по умолчанию.
"""
from datetime import date, timedelta
from werkzeug.security import generate_password_hash
from db import get_connection, init_db

DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = "krym2026"  # сменить после первого входа


def seed():
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    # --- admin user ---
    cur.execute("SELECT id FROM admin_users WHERE username = ?", (DEFAULT_ADMIN_USERNAME,))
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO admin_users (username, password_hash) VALUES (?, ?)",
            (DEFAULT_ADMIN_USERNAME, generate_password_hash(DEFAULT_ADMIN_PASSWORD, method="pbkdf2:sha256")),
        )

    tables_to_seed = {
        "trainers": "trainers",
        "directions": "directions",
        "schedule_items": "schedule_items",
        "prices": "prices",
        "reviews": "reviews",
    }
    already_filled = set()
    for table in tables_to_seed:
        count = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        if count > 0:
            already_filled.add(table)

    # --- тренеры (актуальный список от заказчика с фамилиями) ---
    trainers = [
        # мкр. Бабаевского (11 тренеров)
        ("babajka", "Полина Казимирова", "Плавание, аквааэробика", None, 1),
        ("babajka", "Руслан Абыков", "Бокс", None, 2),
        ("babajka", "Дамир Умбеткалиев", "Универсальный бой", None, 3),
        ("babajka", "Анатолий Гадисов", "Муай тай", None, 4),
        ("babajka", "Эльчин Абдуллаев", "Вольная борьба", None, 5),
        ("babajka", "Абдула Абдулкадиров", "Грэпплинг", None, 6),
        ("babajka", "Ксения Гонтанова", "Фитнес", None, 7),
        ("babajka", "Ринат Амирханов", "Фитнес", None, 8),
        ("babajka", "Леонид Бишаков", "Фитнес, армрестлинг", None, 9),
        ("babajka", "Елена Черкасова", "Фитнес", None, 10),
        ("babajka", "Таисия Ушакова", "Степ-фитнес", None, 11),
        # Началовское шоссе (5 тренеров)
        ("nachalovskoe", "Татьяна Казимирова", "Плавание, аквааэробика", None, 12),
        ("nachalovskoe", "Руслан Абыков", "Бокс", None, 13),
        ("nachalovskoe", "Олег Мангутов", "Бокс", None, 14),
        ("nachalovskoe", "Светлана Кирсанова", "Фитнес", None, 15),
        ("nachalovskoe", "Ильяс", "Фитнес", None, 16),
    ]
    if "trainers" not in already_filled:
        cur.executemany(
            "INSERT INTO trainers (branch, name, sport, bio, sort_order) VALUES (?, ?, ?, ?, ?)",
            trainers,
        )
    else:
        # Автоматически обновляем старые имена без фамилий в уже существующей базе Turso
        rename_map = [
            ("babajka", "Полина", "Полина Казимирова"),
            ("babajka", "Дамир", "Дамир Умбеткалиев"),
            ("babajka", "Толик", "Анатолий Гадисов"),
            ("babajka", "Эльчин", "Эльчин Абдуллаев"),
            ("babajka", "Абдулла", "Абдула Абдулкадиров"),
            ("babajka", "Ксения", "Ксения Гонтанова"),
            ("babajka", "Ринат", "Ринат Амирханов"),
            ("babajka", "Леонид", "Леонид Бишаков"),
            ("babajka", "Елена", "Елена Черкасова"),
            ("babajka", "Тая", "Таисия Ушакова"),
            ("nachalovskoe", "Татьяна", "Татьяна Казимирова"),
            ("nachalovskoe", "Света", "Светлана Кирсанова"),
        ]
        for branch, old_name, new_name in rename_map:
            cur.execute(
                "UPDATE trainers SET name = ? WHERE branch = ? AND name = ?",
                (new_name, branch, old_name),
            )

    # --- направления ---
    directions = [
        ("babajka", "Бокс", "Группы для начинающих и опытных.", 1),
        ("babajka", "Тайский бокс", "Групповые тренировки.", 2),
        ("babajka", "Вольная борьба", "Групповые тренировки.", 3),
        ("babajka", "Грэпплинг", "Групповые тренировки.", 4),
        ("babajka", "Рукопашный бой", "Групповые тренировки.", 5),
        ("babajka", "Универсальный бой", "Групповые тренировки.", 6),
        ("babajka", "Бассейн", "Свободное плавание, аквааэробика, обучение.", 7),
        ("babajka", "Тренажёрный зал", "Дневные и вечерние абонементы.", 8),
        ("babajka", "Фитнес-аэробика", "Групповые занятия.", 9),
        ("babajka", "Женский фитнес", "Отдельная фитнес-зона только для женщин.", 10),
        ("nachalovskoe", "Бассейн", "Свободное плавание, аквааэробика, обучение плаванию, сауна.", 1),
        ("nachalovskoe", "Бокс", "Групповые тренировки, разовое посещение или абонемент на 12 занятий.", 2),
        ("nachalovskoe", "Тренажёрный зал", "Свободный доступ по абонементу, дневные и вечерние тарифы.", 3),
    ]
    if "directions" not in already_filled:
        cur.executemany(
            "INSERT INTO directions (branch, title, description, sort_order) VALUES (?, ?, ?, ?)",
            directions,
        )

    # --- расписание: мкр. Бабаевского ---
    babajka_schedule = [
        ("babajka", "Пн, ср, пт", "09:00", "Обучение плаванию", 1),
        ("babajka", "Пн, ср, пт", "19:00–21:00", "Муай тай", 2),
        ("babajka", "Пн, ср, пт", "19:00–21:00", "Вольная борьба", 3),
        ("babajka", "Вт, чт, сб", "14:00–19:00", "Обучение плаванию детей", 4),
        ("babajka", "Вт, чт, сб", "19:00–20:00", "Обучение плаванию взрослых", 5),
        ("babajka", "Вт, чт", "20:00–21:00", "Аквааэробика", 6),
        ("babajka", "Вт, чт, сб", "17:00–18:30, 19:00–21:00", "Универсальный бой", 7),
        ("babajka", "Вт, чт, сб", "19:00–21:00", "Бокс", 8),
        ("babajka", "Пн, вт, чт, сб", "19:00–21:00", "Грэпплинг", 9),
    ]
    # --- расписание: Началовское шоссе ---
    nach_schedule = [
        ("nachalovskoe", "Вт, чт, сб", "09:00", "Аквааэробика", 1),
        ("nachalovskoe", "Вт, чт, сб", "10:00", "Детское обучение плаванию", 2),
        ("nachalovskoe", "Вт, чт, сб", "11:00–14:00", "Индивидуальные занятия", 3),
        ("nachalovskoe", "Вт, чт, сб", "14:00", "Детское обучение плаванию", 4),
        ("nachalovskoe", "Вт, чт, сб", "15:00", "Аквааэробика", 5),
        ("nachalovskoe", "Вт, чт, сб", "16:00–18:00", "Детское обучение плаванию", 6),
        ("nachalovskoe", "Вт, чт, сб", "19:00", "Аквааэробика", 7),
        ("nachalovskoe", "Вт, чт, сб", "20:00", "Индивидуальные занятия", 8),
        ("nachalovskoe", "Пн", "10:00", "Аквааэробика", 9),
        ("nachalovskoe", "Пн, ср, пт", "19:00", "Бокс", 10),
        ("nachalovskoe", "Вт, чт, сб", "19:00", "Бокс", 11),
    ]
    if "schedule_items" not in already_filled:
        cur.executemany(
            "INSERT INTO schedule_items (branch, days, time_range, class_name, sort_order) VALUES (?, ?, ?, ?, ?)",
            babajka_schedule + nach_schedule,
        )

    # --- цены: только Началовское шоссе ---
    nach_prices = [
        ("nachalovskoe", "Бассейн", "Разовое посещение", 300, 1),
        ("nachalovskoe", "Бассейн", "Детям до 5 лет", 150, 2),
        ("nachalovskoe", "Бассейн", "Абонемент 8 посещений", 2200, 3),
        ("nachalovskoe", "Бассейн", "Абонемент 12 посещений", 3000, 4),
        ("nachalovskoe", "Бассейн", "Свободный (безлимит)", 7000, 5),
        ("nachalovskoe", "Аквааэробика", "Разовое", 500, 6),
        ("nachalovskoe", "Аквааэробика", "8 занятий", 3800, 7),
        ("nachalovskoe", "Аквааэробика", "12 занятий", 5400, 8),
        ("nachalovskoe", "Обучение плаванию", "Разовое занятие", 450, 9),
        ("nachalovskoe", "Обучение плаванию", "Индивидуально", 1000, 10),
        ("nachalovskoe", "Сауна", "Сауна с бассейном", 1500, 11),
        ("nachalovskoe", "Бокс", "Разовое", 400, 12),
        ("nachalovskoe", "Бокс", "Абонемент 12 занятий", 3000, 13),
    ]
    if "prices" not in already_filled:
        cur.executemany(
            "INSERT INTO prices (branch, group_title, title, price, sort_order) VALUES (?, ?, ?, ?, ?)",
            nach_prices,
        )

    # --- пример отзывов ---
    reviews = [
        ("babajka", "Пример отзыва", "Хожу на бокс уже полгода — тренер объясняет технику очень подробно, прогресс видно каждую неделю.", "published", None),
        ("nachalovskoe", "Пример отзыва", "Удобно, что можно записаться онлайн и сразу видно расписание на неделю.", "published", None),
        ("babajka", "Пример отзыва", "Хороший зал, доброжелательная атмосфера. Детям тоже нравится на секции.", "published", None),
    ]
    if "reviews" not in already_filled:
        cur.executemany(
            "INSERT INTO reviews (branch, author_name, text, status, admin_reply) VALUES (?, ?, ?, ?, ?)",
            reviews,
        )

    conn.commit()
    conn.close()
    print("База заполнена. Логин администратора: {} / пароль: {}".format(
        DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD
    ))


if __name__ == "__main__":
    seed()

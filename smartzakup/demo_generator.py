"""Детерминированный генератор 4 синтетических наборов данных DraftDuken KZ."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta

from .i18n import t

DEFAULT_CALC_DATE = date(2026, 11, 30)


@dataclass(frozen=True, slots=True)
class PresetInfo:
    """Метаданные встроенного синтетического набора данных."""

    name: str
    title: str
    description: str
    sku_count: int
    supplier_count: int
    history_days: int
    coverage_period: int
    default_budget: float
    calc_date: date
    has_daily_stocks: bool
    has_baseline_prices: bool
    has_purchase_invoices: bool


_PRESETS: dict[str, PresetInfo] = {
    "control_3": PresetInfo(
        name="control_3",
        title="Контрольный пример (3 SKU)",
        description="Базовый контрольный набор (Молоко, Хлеб, Макароны) для точной сверки формул ТЗ.",
        sku_count=3,
        supplier_count=1,
        history_days=30,
        coverage_period=4,
        default_budget=9000.0,
        calc_date=DEFAULT_CALC_DATE,
        has_daily_stocks=False,
        has_baseline_prices=True,
        has_purchase_invoices=False,
    ),
    "verify_20": PresetInfo(
        name="verify_20",
        title="Проверочный набор (20 SKU)",
        description="20 SKU и 3 поставщика, покрывающие все 12 граничных сценариев и историю цен/остатков.",
        sku_count=20,
        supplier_count=3,
        history_days=30,
        coverage_period=4,
        default_budget=55000.0,
        calc_date=DEFAULT_CALC_DATE,
        has_daily_stocks=True,
        has_baseline_prices=True,
        has_purchase_invoices=True,
    ),
    "demo_300": PresetInfo(
        name="demo_300",
        title="Демо-магазин у дома (300 SKU)",
        description="Реалистичный ассортимент из 300 товаров, 10 поставщиков и 45 дней истории с динамикой цен.",
        sku_count=300,
        supplier_count=10,
        history_days=30,
        coverage_period=4,
        default_budget=650000.0,
        calc_date=DEFAULT_CALC_DATE,
        has_daily_stocks=True,
        has_baseline_prices=True,
        has_purchase_invoices=True,
    ),
    "scale_5000": PresetInfo(
        name="scale_5000",
        title="Нагрузочный набор (5 000 SKU)",
        description="Крупный синтетический каталог из 5 000 SKU и 30 поставщиков для замера производительности.",
        sku_count=5000,
        supplier_count=30,
        history_days=30,
        coverage_period=4,
        default_budget=4500000.0,
        calc_date=DEFAULT_CALC_DATE,
        has_daily_stocks=False,
        has_baseline_prices=True,
        has_purchase_invoices=False,
    ),
}


def list_presets() -> list[PresetInfo]:
    """Возвращает упорядоченный список доступных синтетических наборов."""
    return [
        _PRESETS["control_3"],
        _PRESETS["verify_20"],
        _PRESETS["demo_300"],
        _PRESETS["scale_5000"],
    ]


def get_preset_info(name: str, *, lang: str = "ru") -> PresetInfo:
    """Возвращает метаданные встроенного набора по имени."""
    info = _PRESETS.get(name)
    if info is None:
        raise ValueError(t("api.unknown_preset", lang, name=name, available=", ".join(_PRESETS)))
    return info


def _build_control_3() -> dict[str, str]:
    """Формирует набор control_3 (контрольный пример 1 из раздела 6 ТЗ v0.2)."""
    calc = DEFAULT_CALC_DATE
    calc_s = calc.isoformat()
    pdate_s = (calc - timedelta(days=5)).isoformat()
    vto_s = (calc + timedelta(days=10)).isoformat()
    base_date_s = (calc - timedelta(days=20)).isoformat()

    products = [
        "sku_code,name,category,unit,retail_price,is_active,safety_stock_days",
        "SKU-001,Молоко 2.5% 1л,Молочные продукты,шт,320.00,1,0",
        "SKU-002,Хлеб белый 450г,Хлебобулочные изделия,шт,420.00,1,0",
        "SKU-003,Макароны 500г,Бакалея,шт,550.00,1,0",
    ]
    stocks = [
        "snapshot_date,sku_code,available_qty,in_transit_qty,expected_delivery_date",
        f"{calc_s},SKU-001,20,0,",
        f"{calc_s},SKU-002,5,0,",
        f"{calc_s},SKU-003,20,0,",
    ]
    suppliers = [
        "supplier_code,name,lead_time_days,min_order_amount,delivery_cost",
        "SUP-01,Алатау Дистрибьюшн,1,0,0",
    ]
    offers = [
        "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_from,valid_to,in_stock,source",
        f"SUP-01,SKU-001,200.00,1,{pdate_s},{pdate_s},{vto_s},1,прайс",
        f"SUP-01,SKU-002,300.00,1,{pdate_s},{pdate_s},{vto_s},1,прайс",
        f"SUP-01,SKU-003,400.00,1,{pdate_s},{pdate_s},{vto_s},1,прайс",
    ]
    baseline = [
        "sku_code,baseline_price,price_date,source",
        f"SKU-001,220.00,{base_date_s},предыдущий поставщик",
        f"SKU-002,320.00,{base_date_s},предыдущий поставщик",
    ]

    sales = ["date,sku_code,qty_sold"]
    for offset in range(30, 0, -1):
        dt_s = (calc - timedelta(days=offset)).isoformat()
        sales.append(f"{dt_s},SKU-001,10")
        sales.append(f"{dt_s},SKU-002,5")
        sales.append(f"{dt_s},SKU-003,2")

    return {
        "products.csv": "\n".join(products),
        "sales.csv": "\n".join(sales),
        "stocks.csv": "\n".join(stocks),
        "suppliers.csv": "\n".join(suppliers),
        "supplier_offers.csv": "\n".join(offers),
        "baseline_prices.csv": "\n".join(baseline),
    }


def _build_verify_20() -> dict[str, str]:
    """Формирует проверочный набор verify_20 со всеми 12 граничными сценариями."""
    calc = DEFAULT_CALC_DATE
    calc_s = calc.isoformat()
    d_old = (calc - timedelta(days=20)).isoformat()
    d_prev = (calc - timedelta(days=10)).isoformat()
    d_cur = (calc - timedelta(days=3)).isoformat()
    d_exp = (calc - timedelta(days=1)).isoformat()
    d_vto = (calc + timedelta(days=14)).isoformat()
    d_inv = (calc - timedelta(days=12)).isoformat()
    d_base = (calc - timedelta(days=25)).isoformat()

    # Описание 20 SKU: (code, name, category, retail, active, stock, avg_daily)
    sku_specs = [
        ("SKU-001", "Кефир 2.5% 1л", "Молочные продукты", 260.0, 1, 5, 10),         # 1. Неизбежный дефицит
        ("SKU-002", "Печенье овсяное 300г", "Снеки", 240.0, 1, 20, 5),              # 2. Кратность 12 vs 1 (при C=4)
        ("SKU-003", "Вода 1.5л (низкая маржа)", "Напитки", 250.0, 1, 20, 10),       # 3a. Равное покрытие 2 дн., маржа ниже
        ("SKU-004", "Сок яблочный 1л (высок. маржа)", "Напитки", 550.0, 1, 20, 10), # 3b. Равное покрытие 2 дн., маржа выше
        ("SKU-005", "Горчица острая 100г", "Бакалея", 300.0, 1, 0, 0),              # 4. Нулевые продажи (ост. 0)
        ("SKU-006", "Творог 5% 200г", "Молочные продукты", 450.0, 1, 12, 6),        # 5. Пробелы в daily_stocks (15 дн. 0)
        ("SKU-007", "Рис длиннозерный 1кг", "Бакалея", 680.0, 1, 10, 4),            # 6. Просроченный прайс SUP-01
        ("SKU-008", "Гречка 800г", "Бакалея", 520.0, 1, 8, 4),                      # 7. in_stock=0 у SUP-01
        ("SKU-009", "Сыр сулугуни 300г", "Молочные продукты", 1100.0, 1, 4, 3),     # 8. Нет актуальных предложений
        ("SKU-010", "Масло подсолнечное 1л", "Бакалея", 950.0, 1, 15, 5),           # 9. Подорожание у самого дешёвого
        ("SKU-011", "Сахар-песок 1кг", "Бакалея", 520.0, 1, 18, 6),                 # 10. Удешевление к прайсу и накладной
        ("SKU-012", "Соль поваренная 1кг", "Бакалея", 180.0, 1, 90, 2),             # 11. Избыточный запас (45 дн.)
        ("SKU-013", "Лимонад сезонный 0.5л", "Напитки", 350.0, 0, 5, 0),           # 12. Неактивный SKU
        ("SKU-014", "Уксус яблочный 500мл", "Бакалея", 480.0, 1, 12, 0),            # 13. Неликвид (ост.>0, продаж 0)
        ("SKU-015", "Батон нарезной 400г", "Хлебобулочные", 260.0, 1, 16, 8),
        ("SKU-016", "Сметана 20% 400г", "Молочные продукты", 580.0, 1, 12, 6),
        ("SKU-017", "Йогурт питьевой 290г", "Молочные продукты", 340.0, 1, 14, 7),
        ("SKU-018", "Лапша быстрого пригот.", "Бакалея", 220.0, 1, 24, 12),
        ("SKU-019", "Кофе растворимый 95г", "Напитки", 1650.0, 1, 6, 2),
        ("SKU-020", "Порошок стиральный 450г", "Бытовая химия", 790.0, 1, 9, 3),
    ]

    products = ["sku_code,name,category,unit,retail_price,is_active,safety_stock_days"]
    stocks = ["snapshot_date,sku_code,available_qty,in_transit_qty,expected_delivery_date"]
    for code, name, cat, retail, active, stock, _ in sku_specs:
        products.append(f"{code},{name},{cat},шт,{retail:.2f},{active},0")
        stocks.append(f"{calc_s},{code},{stock},0,")

    suppliers = [
        "supplier_code,name,lead_time_days,min_order_amount,delivery_cost",
        "SUP-01,Алатау Дистрибьюшн,1,0,0",
        "SUP-02,Степь Логистик,2,0,0",
        "SUP-03,Каспий Опт,3,0,0",
    ]

    sales = ["date,sku_code,qty_sold"]
    daily_stocks = ["date,sku_code,available_qty"]
    for offset in range(30, 0, -1):
        dt_s = (calc - timedelta(days=offset)).isoformat()
        for code, _, _, _, active, stock, avg in sku_specs:
            if not active or avg == 0:
                daily_stocks.append(f"{dt_s},{code},{stock if stock > 0 else 0}")
                continue
            if code == "SKU-006":
                # Первые 15 дней товар отсутствовал (остаток 0, продаж 0), последние 15 дней в наличии
                if offset <= 15:
                    sales.append(f"{dt_s},{code},{avg}")
                    daily_stocks.append(f"{dt_s},{code},{avg * 2}")
                else:
                    daily_stocks.append(f"{dt_s},{code},0")
            else:
                sales.append(f"{dt_s},{code},{avg}")
                daily_stocks.append(f"{dt_s},{code},{max(1, stock + avg)}")

    offers = ["supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_from,valid_to,in_stock,source"]
    invoices = ["invoice_date,supplier_code,sku_code,unit_price,qty,invoice_no"]
    baseline = ["sku_code,baseline_price,price_date,source"]

    # Сценарий 1: неизбежный дефицит (SUP-01 L=1 дороже, SUP-03 L=3 дешевле)
    offers.append(f"SUP-03,SKU-001,100.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-01,SKU-001,115.00,1,{d_cur},{d_cur},{d_vto},1,прайс")

    # Сценарий 2: кратность 12 vs 1 (SUP-01 дешевле за штуку, M=12; SUP-02 дороже за штуку, M=1)
    offers.append(f"SUP-01,SKU-002,100.00,12,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-02,SKU-002,110.00,1,{d_cur},{d_cur},{d_vto},1,прайс")

    # Сценарий 3: равное покрытие 2 дня, разная дневная валовая прибыль
    offers.append(f"SUP-01,SKU-003,200.00,1,{d_cur},{d_cur},{d_vto},1,прайс")  # прибыль 50*10=500
    offers.append(f"SUP-01,SKU-004,350.00,1,{d_cur},{d_cur},{d_vto},1,прайс")  # прибыль 200*10=2000

    # Сценарий 4-5: SKU-005, SKU-006
    offers.append(f"SUP-01,SKU-005,190.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-01,SKU-006,280.00,6,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-02,SKU-006,275.00,6,{d_cur},{d_cur},{d_vto},1,прайс")

    # Сценарий 6: просроченный прайс у SUP-01, актуальный у SUP-02
    offers.append(f"SUP-01,SKU-007,400.00,1,{d_old},{d_old},{d_exp},1,старый прайс")
    offers.append(f"SUP-02,SKU-007,450.00,1,{d_cur},{d_cur},{d_vto},1,прайс")

    # Сценарий 7: in_stock = 0 у SUP-01, в наличии у SUP-02
    offers.append(f"SUP-01,SKU-008,310.00,1,{d_cur},{d_cur},{d_vto},0,прайс")
    offers.append(f"SUP-02,SKU-008,340.00,1,{d_cur},{d_cur},{d_vto},1,прайс")

    # Сценарий 8: SKU-009 — только просроченный/отсутствующий -> нет актуального предложения
    offers.append(f"SUP-01,SKU-009,750.00,1,{d_old},{d_old},{d_exp},1,старый прайс")

    # Сценарий 9: подорожание у самого дешёвого (500 -> 600), но всё равно дешевле конкурента (650)
    offers.append(f"SUP-01,SKU-010,500.00,1,{d_prev},{d_prev},{d_vto},1,прайс-1")
    offers.append(f"SUP-01,SKU-010,600.00,1,{d_cur},{d_cur},{d_vto},1,прайс-2")
    offers.append(f"SUP-02,SKU-010,650.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    invoices.append(f"{d_inv},SUP-01,SKU-010,510.00,20,НКЛ-101")

    # Сценарий 10: удешевление по новому прайсу и накладной (380 -> 340, накладная 370)
    offers.append(f"SUP-01,SKU-011,380.00,1,{d_prev},{d_prev},{d_vto},1,прайс-1")
    offers.append(f"SUP-01,SKU-011,340.00,1,{d_cur},{d_cur},{d_vto},1,прайс-2")
    offers.append(f"SUP-02,SKU-011,360.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    invoices.append(f"{d_inv},SUP-01,SKU-011,370.00,30,НКЛ-102")

    # Остальные SKU
    offers.append(f"SUP-01,SKU-012,110.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-01,SKU-013,220.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-01,SKU-014,310.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-01,SKU-015,170.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-01,SKU-016,410.00,6,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-02,SKU-016,405.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-01,SKU-017,230.00,12,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-02,SKU-017,240.00,6,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-01,SKU-018,140.00,20,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-03,SKU-018,135.00,20,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-01,SKU-019,1200.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-02,SKU-019,1150.00,1,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-02,SKU-020,520.00,6,{d_cur},{d_cur},{d_vto},1,прайс")
    offers.append(f"SUP-03,SKU-020,510.00,12,{d_cur},{d_cur},{d_vto},1,прайс")

    invoices.append(f"{d_inv},SUP-01,SKU-015,165.00,25,НКЛ-103")
    invoices.append(f"{d_inv},SUP-02,SKU-019,1180.00,10,НКЛ-104")

    for code, _, _, retail, active, _, _ in sku_specs[:16]:
        if active:
            baseline.append(f"{code},{round(retail * 0.78, 2):.2f},{d_base},базовый прайс")

    return {
        "products.csv": "\n".join(products),
        "sales.csv": "\n".join(sales),
        "stocks.csv": "\n".join(stocks),
        "suppliers.csv": "\n".join(suppliers),
        "supplier_offers.csv": "\n".join(offers),
        "daily_stocks.csv": "\n".join(daily_stocks),
        "baseline_prices.csv": "\n".join(baseline),
        "purchase_invoices.csv": "\n".join(invoices),
    }


def _build_demo_300() -> dict[str, str]:
    """Формирует реалистичный набор demo_300 (300 SKU, 10 поставщиков, 45 дней истории)."""
    rng = random.Random(20261130)
    calc = DEFAULT_CALC_DATE
    calc_s = calc.isoformat()
    vto_s = (calc + timedelta(days=14)).isoformat()
    d_base = (calc - timedelta(days=30)).isoformat()
    price_dates = [
        (calc - timedelta(days=35)).isoformat(),
        (calc - timedelta(days=18)).isoformat(),
        (calc - timedelta(days=4)).isoformat(),
    ]
    d_inv = (calc - timedelta(days=14)).isoformat()

    categories = [
        ("Молочные продукты", 260, 950, (1, 6, 12)),
        ("Хлебобулочные изделия", 180, 480, (1, 6)),
        ("Бакалея", 250, 1400, (1, 6, 12, 20)),
        ("Напитки", 200, 900, (6, 12, 24)),
        ("Снеки и кондитерские", 190, 1100, (1, 12, 20)),
        ("Бытовая химия", 450, 2600, (1, 6, 12)),
        ("Консервы", 380, 1500, (1, 6, 12)),
        ("Заморозка", 550, 2400, (1, 6, 12)),
    ]

    suppliers = ["supplier_code,name,lead_time_days,min_order_amount,delivery_cost"]
    sup_codes: list[str] = []
    for s_idx in range(1, 11):
        sc = f"SUP-{s_idx:02d}"
        sup_codes.append(sc)
        lead = 1 + ((s_idx - 1) % 5)
        suppliers.append(f"{sc},Поставщик {s_idx:02d} KZ,{lead},0,0")

    products = ["sku_code,name,category,unit,retail_price,is_active,safety_stock_days"]
    stocks = ["snapshot_date,sku_code,available_qty,in_transit_qty,expected_delivery_date"]
    offers = ["supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_from,valid_to,in_stock,source"]
    invoices = ["invoice_date,supplier_code,sku_code,unit_price,qty,invoice_no"]
    baseline = ["sku_code,baseline_price,price_date,source"]
    sales = ["date,sku_code,qty_sold"]
    daily_stocks = ["date,sku_code,available_qty"]

    # Коэффициенты дней недели: пн=0 .. вс=6 (пятница/суббота выше)
    weekday_mult = {0: 0.9, 1: 0.95, 2: 1.0, 3: 1.0, 4: 1.25, 5: 1.35, 6: 1.15}

    sku_profiles: list[tuple[str, float, float, int]] = []
    for i in range(1, 301):
        sku = f"SKU-{i:03d}"
        cat_name, min_p, max_p, packs = categories[(i - 1) % len(categories)]
        retail = round(rng.uniform(min_p, max_p), 2)
        is_active = 0 if i % 60 == 0 else 1
        products.append(f"{sku},Товар {cat_name.split()[0]} #{i:03d},{cat_name},шт,{retail:.2f},{is_active},0")

        if not is_active:
            avail = rng.randint(0, 10)
            stocks.append(f"{calc_s},{sku},{avail},0,")
            sku_profiles.append((sku, 0.0, retail, 0))
            continue

        if i % 45 == 0:
            base_demand = 0.0
            avail = rng.randint(0, 15)
        elif i % 35 == 0:
            base_demand = round(rng.uniform(1.0, 3.0), 1)
            avail = int(base_demand * rng.randint(35, 50))
        elif i % 15 == 0:
            base_demand = round(rng.uniform(6.0, 14.0), 1)
            avail = int(base_demand * 0.5)
        else:
            base_demand = round(rng.uniform(2.0, 15.0), 1)
            avail = int(round(base_demand * rng.uniform(1.0, 6.0)))

        stocks.append(f"{calc_s},{sku},{avail},0,")
        sku_profiles.append((sku, base_demand, retail, i))

        # 2-4 поставщика на товар (кроме редкого случая без поставщика: i == 299)
        if i == 299:
            offers.append(
                f"SUP-01,{sku},{round(retail * 0.72, 2):.2f},1,{price_dates[0]},{price_dates[0]},"
                f"{(calc - timedelta(days=2)).isoformat()},1,просроченный прайс"
            )
            continue

        chosen_sups = rng.sample(sup_codes, k=rng.randint(2, 4))
        for sup_idx, sc in enumerate(chosen_sups):
            pack = rng.choice(packs)
            base_cost = retail * rng.uniform(0.64, 0.78)
            p1 = round(base_cost, 2)
            p2 = round(p1 * rng.uniform(0.95, 1.06), 2)
            p3 = round(p2 * rng.uniform(0.94, 1.08), 2)
            in_stock = 0 if (i % 25 == 0 and sup_idx == 0) else 1
            offers.append(f"{sc},{sku},{p1:.2f},{pack},{price_dates[0]},{price_dates[0]},{vto_s},1,прайс-1")
            offers.append(f"{sc},{sku},{p2:.2f},{pack},{price_dates[1]},{price_dates[1]},{vto_s},1,прайс-2")
            offers.append(f"{sc},{sku},{p3:.2f},{pack},{price_dates[2]},{price_dates[2]},{vto_s},{in_stock},прайс-3")
            if sup_idx == 0 and i % 3 == 0:
                invoices.append(f"{d_inv},{sc},{sku},{p2:.2f},{pack * 2},НКЛ-{i:03d}")

        if i <= 250:
            baseline.append(f"{sku},{round(retail * 0.79, 2):.2f},{d_base},базовая цена")

    # 45 дней истории продаж и ежедневных остатков
    for offset in range(45, 0, -1):
        dt = calc - timedelta(days=offset)
        dt_s = dt.isoformat()
        mult = weekday_mult[dt.weekday()]
        for sku, base_demand, _, idx in sku_profiles:
            if base_demand <= 0.0:
                daily_stocks.append(f"{dt_s},{sku},0")
                continue
            # Для каждого 20-го SKU имитируем обнуление полки в нескольких днях
            if idx % 20 == 0 and (offset % 6 == 0):
                daily_stocks.append(f"{dt_s},{sku},0")
                continue
            qty = max(0, int(round(base_demand * mult * rng.uniform(0.75, 1.25))))
            if qty > 0:
                sales.append(f"{dt_s},{sku},{qty}")
            daily_stocks.append(f"{dt_s},{sku},{max(1, qty + rng.randint(2, 20))}")

    return {
        "products.csv": "\n".join(products),
        "sales.csv": "\n".join(sales),
        "stocks.csv": "\n".join(stocks),
        "suppliers.csv": "\n".join(suppliers),
        "supplier_offers.csv": "\n".join(offers),
        "daily_stocks.csv": "\n".join(daily_stocks),
        "baseline_prices.csv": "\n".join(baseline),
        "purchase_invoices.csv": "\n".join(invoices),
    }


def _build_scale_5000() -> dict[str, str]:
    """Формирует нагрузочный набор scale_5000 (5 000 SKU, 30 поставщиков, 30 дней)."""
    rng = random.Random(50002026)
    calc = DEFAULT_CALC_DATE
    calc_s = calc.isoformat()
    pdate_s = (calc - timedelta(days=3)).isoformat()
    vto_s = (calc + timedelta(days=15)).isoformat()
    d_base = (calc - timedelta(days=20)).isoformat()

    categories = ("Молочные", "Бакалея", "Напитки", "Снеки", "Хлеб", "Бытовая химия")
    packs = (1, 6, 12, 20, 24)

    suppliers = ["supplier_code,name,lead_time_days,min_order_amount,delivery_cost"]
    sup_codes = [f"SUP-{s:02d}" for s in range(1, 31)]
    for idx, sc in enumerate(sup_codes, start=1):
        suppliers.append(f"{sc},Поставщик {idx:02d},{1 + (idx % 5)},0,0")

    products = ["sku_code,name,category,unit,retail_price,is_active,safety_stock_days"]
    stocks = ["snapshot_date,sku_code,available_qty,in_transit_qty,expected_delivery_date"]
    offers = ["supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_from,valid_to,in_stock,source"]
    baseline = ["sku_code,baseline_price,price_date,source"]

    sku_demands: list[tuple[str, int]] = []
    for i in range(1, 5001):
        sku = f"SKU-{i:04d}"
        cat = categories[i % 6]
        retail = 200 + (i % 15) * 80
        is_active = 0 if i % 250 == 0 else 1
        products.append(f"{sku},Товар {i:04d},{cat},шт,{retail}.00,{is_active},0")

        daily = 0 if not is_active or i % 100 == 0 else (1 + (i % 12))
        avail = (daily * ((i % 7) + 1)) if daily > 0 else (i % 5)
        stocks.append(f"{calc_s},{sku},{avail},0,")
        sku_demands.append((sku, daily))

        # 3 предложения на товар от разных поставщиков
        base_s = (i * 3) % 30
        for j in range(3):
            sc = sup_codes[(base_s + j) % 30]
            price = round(retail * (0.66 + 0.04 * j), 2)
            pack = packs[(i + j) % 5]
            in_stock = 0 if (i % 40 == 0 and j == 0) else 1
            offers.append(f"{sc},{sku},{price:.2f},{pack},{pdate_s},{pdate_s},{vto_s},{in_stock},прайс")

        if i <= 4000:
            baseline.append(f"{sku},{round(retail * 0.78, 2):.2f},{d_base},база")

    date_strs = [(calc - timedelta(days=offset)).isoformat() for offset in range(30, 0, -1)]
    sales = ["date,sku_code,qty_sold"]
    sales_append = sales.append
    for dt_s in date_strs:
        for sku, daily in sku_demands:
            if daily > 0:
                qty = max(1, daily + rng.randint(-1, 1))
                sales_append(f"{dt_s},{sku},{qty}")

    return {
        "products.csv": "\n".join(products),
        "sales.csv": "\n".join(sales),
        "stocks.csv": "\n".join(stocks),
        "suppliers.csv": "\n".join(suppliers),
        "supplier_offers.csv": "\n".join(offers),
        "baseline_prices.csv": "\n".join(baseline),
    }


def generate_preset(name: str) -> tuple[PresetInfo, dict[str, str]]:
    """Генерирует метаданные и словарь CSV-файлов для одного из 4 встроенных наборов."""
    info = get_preset_info(name)
    if name == "control_3":
        files = _build_control_3()
    elif name == "verify_20":
        files = _build_verify_20()
    elif name == "demo_300":
        files = _build_demo_300()
    elif name == "scale_5000":
        files = _build_scale_5000()
    else:
        raise ValueError(f"Неизвестный набор '{name}'.")
    return info, files

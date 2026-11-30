"""Плоский модуль локализации SmartZakup KZ (RU / KZ) без внешних зависимостей."""

from __future__ import annotations

from typing import Any

DEFAULT_LANG = "ru"
SUPPORTED_LANGS: tuple[str, ...] = ("ru", "kz")

# Явные допущения первой версии (раздел 3 ТЗ v0.2) на русском и казахском языках
MVP_ASSUMPTIONS_BY_LANG: dict[str, tuple[str, ...]] = {
    "ru": (
        "Расчёт выполняется для одного магазина и штучных товаров (в базовых единицах измерения).",
        "Все суммы выражены в тенге (₸) и приведены к единой налоговой основе.",
        "Поставщики принимают заказы ежедневно; доставка бесплатна; минимальной суммы заказа, скидок за объём и отсрочек платежа нет.",
        "Страховой запас равен нулю, а товары, уже заказанные, но ещё не поступившие в магазин, равны нулю.",
        "Соответствия кодов товаров и поставщиков между загружаемыми таблицами подготовлены заранее; неоднозначные или неизвестные коды не сопоставляются автоматически, а отклоняются на этапе проверки.",
    ),
    "kz": (
        "Есептеу бір дүкен және данамен есептелетін тауарлар (базалық өлшем бірліктерінде) үшін орындалады.",
        "Барлық сомалар теңгемен (₸) көрсетілген және бірыңғай салықтық негізге келтірілген.",
        "Жеткізушілер тапсырыстарды күн сайын қабылдайды; жеткізу тегін; ең төменгі тапсырыс сомасы, көлем жеңілдіктері және төлем мерзімін кейінге қалдыру жоқ.",
        "Сақтандыру қоры нөлге тең, ал бұрын тапсырыс берілген, бірақ дүкенге әлі түспеген тауарлар нөлге тең.",
        "Жүктелетін кестелер арасындағы тауар мен жеткізуші кодтарының сәйкестігі алдын ала дайындалған; белгісіз немесе қайталанатын кодтар автоматты түрде сәйкестендірілмейді, тексеру кезеңінде қабылданбайды.",
    ),
}

# Статусы позиций плана закупок
STATUS_LABELS: dict[str, dict[str, str]] = {
    "inactive": {"ru": "Неактивен", "kz": "Белсенді емес"},
    "no_supplier": {"ru": "Нет поставщика", "kz": "Жеткізуші жоқ"},
    "no_sales_overstock": {"ru": "Неликвид (без продаж)", "kz": "Өтімсіз тауар (сатылымсыз)"},
    "no_sales": {"ru": "Нет продаж", "kz": "Сатылым жоқ"},
    "overstock": {"ru": "Избыточный запас", "kz": "Артық қор"},
    "no_order_needed": {"ru": "Заказ не требуется", "kz": "Тапсырыс қажет емес"},
    "unmet_budget": {"ru": "Не обеспечено бюджетом", "kz": "Бюджетпен қамтылмаған"},
    "partial_budget": {"ru": "Частично в бюджете", "kz": "Бюджетте ішінара"},
    "deficit_risk": {"ru": "Риск дефицита", "kz": "Тапшылық қаупі"},
    "ordered": {"ru": "К заказу", "kz": "Тапсырысқа"},
}

# Названия и описания встроенных синтетических наборов
PRESET_TEXTS: dict[str, dict[str, tuple[str, str]]] = {
    "control_3": {
        "ru": (
            "Контрольный пример (3 SKU)",
            "Базовый контрольный набор (Молоко, Хлеб, Макароны) для точной сверки формул ТЗ.",
        ),
        "kz": (
            "Бақылау мысалы (3 SKU)",
            "ТТ формулаларын дәл тексеруге арналған базалық бақылау жинағы (Сүт, Нан, Макарон).",
        ),
    },
    "verify_20": {
        "ru": (
            "Проверочный набор (20 SKU)",
            "20 SKU и 3 поставщика, покрывающие все 12 граничных сценариев и историю цен/остатков.",
        ),
        "kz": (
            "Тексеру жинағы (20 SKU)",
            "Барлық 12 шекті сценарийді және баға/қалдық тарихын қамтитын 20 SKU мен 3 жеткізуші.",
        ),
    },
    "demo_300": {
        "ru": (
            "Демо-магазин у дома (300 SKU)",
            "Реалистичный ассортимент из 300 товаров, 10 поставщиков и 45 дней истории с динамикой цен.",
        ),
        "kz": (
            "Үй жанындағы демо-дүкен (300 SKU)",
            "300 тауар, 10 жеткізуші және баға серпіні бар 45 күндік тарихы бар шынайы ассортимент.",
        ),
    },
    "scale_5000": {
        "ru": (
            "Нагрузочный набор (5 000 SKU)",
            "Крупный синтетический каталог из 5 000 SKU и 30 поставщиков для замера производительности.",
        ),
        "kz": (
            "Жүктеме жинағы (5 000 SKU)",
            "Өнімділікті өлшеуге арналған 5 000 SKU және 30 жеткізушіден тұратын ірі синтетикалық каталог.",
        ),
    },
}

# Заголовки экспортируемых CSV-файлов
_SUPPLIER_ORDER_HEADERS: dict[str, list[str]] = {
    "ru": ["Товар", "Код товара", "Единица измерения", "Количество", "Цена", "Сумма"],
    "kz": ["Тауар", "Тауар коды", "Өлшем бірлігі", "Саны", "Бағасы", "Сомасы"],
}

_SUMMARY_CSV_HEADERS: dict[str, list[str]] = {
    "ru": [
        "Код товара",
        "Товар",
        "Категория",
        "Поставщик",
        "Статус",
        "Рекомендуемое кол-во",
        "Утверждённое кол-во",
        "Необеспеченное кол-во",
        "Цена",
        "Сумма заказа",
        "Необеспеченная сумма",
    ],
    "kz": [
        "Тауар коды",
        "Тауар",
        "Санат",
        "Жеткізуші",
        "Мәртебе",
        "Ұсынылған саны",
        "Бекітілген саны",
        "Қамтылмаған саны",
        "Бағасы",
        "Тапсырыс сомасы",
        "Қамтылмаған сома",
    ],
}

# Плоский словарь локализуемых сообщений бэкенда
MESSAGES: dict[str, dict[str, str]] = {
    # Форматирование ValidationError
    "err.validation_header": {
        "ru": "Ошибки валидации данных:\n",
        "kz": "Деректерді тексеру қателері:\n",
    },
    "err.row_label": {
        "ru": "строка {row}",
        "kz": "{row}-жол",
    },
    "err.col_label": {
        "ru": "столбец '{column}'",
        "kz": "'{column}' бағаны",
    },
    "err.more_errors": {
        "ru": "... и ещё ошибок: {count}",
        "kz": "... және тағы {count} қате",
    },
    # Валидация параметров PlanParams
    "param.calc_date_type": {
        "ru": "Параметр calc_date должен быть объектом datetime.date.",
        "kz": "calc_date параметрі datetime.date нысаны болуы тиіс.",
    },
    "param.history_days_min": {
        "ru": "Окно истории history_days должно быть целым числом >= 1.",
        "kz": "Тарих терезесі history_days >= 1 болатын бүтін сан болуы тиіс.",
    },
    "param.coverage_period_min": {
        "ru": "Период покрытия coverage_period должен быть целым числом >= 1.",
        "kz": "Қамту кезеңі coverage_period >= 1 болатын бүтін сан болуы тиіс.",
    },
    "param.budget_negative": {
        "ru": "Бюджет закупки budget не может быть отрицательным.",
        "kz": "Сатып алу бюджеті budget теріс бола алмайды.",
    },
    "param.overstock_negative": {
        "ru": "Порог избыточного запаса overstock_days_threshold не может быть отрицательным.",
        "kz": "Артық қор шегі overstock_days_threshold теріс бола алмайды.",
    },
    # Ошибки валидации CSV в loaders.py
    "val.bom_decode": {
        "ru": "Не удалось декодировать файл с UTF-8 BOM.",
        "kz": "UTF-8 BOM кодтауындағы файлды декодтау мүмкін болмады.",
    },
    "val.encoding_unsupported": {
        "ru": "Неподдерживаемая кодировка файла (ожидается UTF-8, UTF-8 с BOM или Windows-1251).",
        "kz": "Файл кодтауына қолдау көрсетілмейді (UTF-8, UTF-8 BOM немесе Windows-1251 күтіледі).",
    },
    "val.empty_file": {
        "ru": "Файл пуст или не содержит строки заголовков.",
        "kz": "Файл бос немесе тақырып жолы жоқ.",
    },
    "val.missing_col": {
        "ru": "Отсутствует обязательный столбец '{col}'.",
        "kz": "Міндетті '{col}' бағаны жоқ.",
    },
    "val.duplicate_col": {
        "ru": "Дублирующийся обязательный столбец '{col}'.",
        "kz": "Міндетті '{col}' бағаны қайталанған.",
    },
    "val.empty_date": {
        "ru": "Пустое обязательное значение даты.",
        "kz": "Міндетті күн мәні бос.",
    },
    "val.invalid_date_format": {
        "ru": "Некорректный формат даты '{raw}' (ожидается строго YYYY-MM-DD).",
        "kz": "Күн пішімі қате '{raw}' (қатаң түрде YYYY-MM-DD күтіледі).",
    },
    "val.nonexistent_date": {
        "ru": "Несуществующая дата '{raw}'.",
        "kz": "Болмайтын күн '{raw}'.",
    },
    "val.empty_decimal": {
        "ru": "Пустое обязательное числовое значение.",
        "kz": "Міндетті сандық мән бос.",
    },
    "val.invalid_number": {
        "ru": "Некорректное число '{raw}'.",
        "kz": "Қате сан '{raw}'.",
    },
    "val.nonfinite_number": {
        "ru": "Недопустимое нефинитное число '{raw}'.",
        "kz": "Жарамсыз шексіз сан '{raw}'.",
    },
    "val.strict_positive": {
        "ru": "Значение должно быть > 0 (получено {raw}).",
        "kz": "Мән > 0 болуы тиіс (алынғаны: {raw}).",
    },
    "val.min_value_decimal": {
        "ru": "Значение должно быть >= {min_value} (получено {raw}).",
        "kz": "Мән >= {min_value} болуы тиіс (алынғаны: {raw}).",
    },
    "val.empty_int": {
        "ru": "Пустое обязательное целое значение.",
        "kz": "Міндетті бүтін мән бос.",
    },
    "val.expected_int": {
        "ru": "Ожидается целое число (получено '{raw}').",
        "kz": "Бүтін сан күтіледі (алынғаны: '{raw}').",
    },
    "val.min_value_int": {
        "ru": "Значение должно быть >= {min_value} (получено {value}).",
        "kz": "Мән >= {min_value} болуы тиіс (алынғаны: {value}).",
    },
    "val.invalid_bool": {
        "ru": "Некорректное логическое значение '{raw}' (допустимы 1/0, true/false, да/нет, иә/жоқ).",
        "kz": "Логикалық мән қате '{raw}' (рұқсат етілгендер: 1/0, true/false, да/нет, иә/жоқ).",
    },
    "val.missing_required_file": {
        "ru": "Отсутствует обязательный файл '{file}'.",
        "kz": "Міндетті '{file}' файлы жоқ.",
    },
    "val.empty_sku_code": {
        "ru": "Пустой код товара sku_code.",
        "kz": "Тауар коды sku_code бос.",
    },
    "val.duplicate_sku": {
        "ru": "Дубликат sku_code '{sku}'.",
        "kz": "sku_code '{sku}' қайталанған.",
    },
    "val.empty_product_name": {
        "ru": "Пустое название товара.",
        "kz": "Тауар атауы бос.",
    },
    "val.empty_category": {
        "ru": "Пустая категория товара.",
        "kz": "Тауар санаты бос.",
    },
    "val.empty_unit": {
        "ru": "Пустая единица измерения.",
        "kz": "Өлшем бірлігі бос.",
    },
    "val.empty_supplier_code": {
        "ru": "Пустой код поставщика.",
        "kz": "Жеткізуші коды бос.",
    },
    "val.duplicate_supplier": {
        "ru": "Дубликат supplier_code '{sup_code}'.",
        "kz": "supplier_code '{sup_code}' қайталанған.",
    },
    "val.empty_supplier_name": {
        "ru": "Пустое название поставщика.",
        "kz": "Жеткізуші атауы бос.",
    },
    "val.empty_stocks_table": {
        "ru": "Таблица остатков stocks.csv не содержит строк данных.",
        "kz": "Қалдықтар кестесі stocks.csv деректер жолдарын қамтымайды.",
    },
    "val.multiple_snapshot_dates": {
        "ru": "В stocks.csv обнаружено более одной даты снимка ({snapshot_date} и {snap_dt}).",
        "kz": "stocks.csv файлында бірден көп түсірілім күні табылды ({snapshot_date} және {snap_dt}).",
    },
    "val.empty_sku_short": {
        "ru": "Пустой sku_code.",
        "kz": "sku_code бос.",
    },
    "val.unknown_sku": {
        "ru": "Неизвестный sku_code '{sku}' (нет в products.csv).",
        "kz": "Белгісіз sku_code '{sku}' (products.csv файлында жоқ).",
    },
    "val.duplicate_sku_in_file": {
        "ru": "Дубликат sku_code '{sku}' в {filename}.",
        "kz": "{filename} файлында sku_code '{sku}' қайталанған.",
    },
    "val.snapshot_mismatch": {
        "ru": "Дата снимка остатков ({snapshot_date}) не совпадает с выбранной датой расчёта ({calc_date}).",
        "kz": "Қалдықтар түсірілімінің күні ({snapshot_date}) таңдалған есептеу күнімен ({calc_date}) сәйкес келмейді.",
    },
    "val.sale_date_ge_calc": {
        "ru": "Дата продажи {sale_dt} должна быть строго меньше даты расчёта {calc_date}.",
        "kz": "Сатылым күні {sale_dt} есептеу күнінен {calc_date} қатаң түрде кіші болуы тиіс.",
    },
    "val.empty_sup_short": {
        "ru": "Пустой supplier_code.",
        "kz": "supplier_code бос.",
    },
    "val.unknown_supplier": {
        "ru": "Неизвестный supplier_code '{sup_code}' (нет в suppliers.csv).",
        "kz": "Белгісіз supplier_code '{sup_code}' (suppliers.csv файлында жоқ).",
    },
    "val.valid_to_lt_from": {
        "ru": "Дата окончания действия ({valid_to}) меньше даты начала ({valid_from}).",
        "kz": "Қолданылу мерзімінің аяқталу күні ({valid_to}) басталу күнінен ({valid_from}) кіші.",
    },
    "val.duplicate_offer": {
        "ru": "Дубликат предложения ({sup_code}, {sku}, {price_dt}) в файле {filename}.",
        "kz": "{filename} файлында ({sup_code}, {sku}, {price_dt}) ұсынысы қайталанған.",
    },
    "val.offer_price_conflict": {
        "ru": "Конфликт цен для ({sup_code}, {sku}, {price_dt}) между прайс-файлами.",
        "kz": "Прайс файлдары арасында ({sup_code}, {sku}, {price_dt}) баға қайшылығы бар.",
    },
    "val.empty_baseline_source": {
        "ru": "Пустой источник базовой цены.",
        "kz": "Базалық баға дереккөзі бос.",
    },
    "val.dir_not_found": {
        "ru": "Каталог с датасетом не найден: {dir_path}",
        "kz": "Деректер жинағының каталогы табылмады: {dir_path}",
    },
    # Предупреждения (WarningMessage)
    "warn.missing_daily_stocks": {
        "ru": "Не загружена таблица daily_stocks.csv: среднедневные продажи считаются по календарным дням, что может занижать оценку спроса в дни отсутствия товара на полке.",
        "kz": "daily_stocks.csv кестесі жүктелмеген: орташа күндік сатылым күнтізбелік күндер бойынша есептеледі, бұл тауар сөреде болмаған күндері сұранысты төмен бағалауы мүмкін.",
    },
    "warn.missing_baseline_prices": {
        "ru": "Не загружена таблица baseline_prices.csv: сравнение стоимости сопоставимой корзины не рассчитывается.",
        "kz": "baseline_prices.csv кестесі жүктелмеген: салыстырмалы себет құнының айырмасы есептелмейді.",
    },
    "warn.missing_stock_row": {
        "ru": "Для активного товара '{sku}' нет строки в stocks.csv; остаток принят равным 0.",
        "kz": "Белсенді '{sku}' тауары үшін stocks.csv файлында жол жоқ; қалдық 0-ге тең деп алынды.",
    },
    "warn.sales_after_calc_date": {
        "ru": "В sales.csv присутствуют продажи с датой >= даты расчёта ({calc_date}); они игнорируются окном истории [{window_start} .. {window_end}].",
        "kz": "sales.csv файлында есептеу күнінен ({calc_date}) >= күндердегі сатылымдар бар; олар [{window_start} .. {window_end}] тарих терезесінде ескерілмейді.",
    },
    "warn.incomplete_history": {
        "ru": "Фактическая глубина истории продаж меньше окна {history_days} дн. (ожидалось начало с {window_start}, фактически с {min_date}).",
        "kz": "Сатылым тарихының нақты терезесі {history_days} күннен аз (басталуы {window_start} күтілді, нақты {min_date} бастап).",
    },
    "warn.no_data": {
        "ru": "нет данных",
        "kz": "дерек жоқ",
    },
    "warn.no_availability_in_window": {
        "ru": "Товар отсутствовал в наличии всё окно истории.",
        "kz": "Тауар бүкіл тарих терезесі бойы қоймада болмаған.",
    },
    "warn.no_supplier": {
        "ru": "Для товара '{name}' ({sku_code}) со спросом {avg} {unit}/дн. нет актуальных предложений поставщиков.",
        "kz": "Сұранысы {avg} {unit}/күн болатын '{name}' ({sku_code}) тауары үшін жеткізушілердің өзекті ұсыныстары жоқ.",
    },
    "warn.inevitable_deficit": {
        "ru": "Неизбежный дефицит по '{name}' ({sku_code}): поставщик {supplier_name} доставит за {lead_time_days} дн. при покрытии {coverage_days} дн. (дефицит {deficit_days} дн., возможные потерянные продажи {lost_sales_qty} {unit}).",
        "kz": "'{name}' ({sku_code}) бойынша болмай қоймайтын тапшылық: {supplier_name} жеткізушісі {coverage_days} күн қамту кезінде {lead_time_days} күнде жеткізеді (тапшылық {deficit_days} күн, ықтимал жоғалған сатылым {lost_sales_qty} {unit}).",
    },
    "warn.inevitable_deficit_manual": {
        "ru": "Неизбежный дефицит по '{name}' ({sku_code}) у выбранного поставщика {supplier_name}: доставка {lead_time_days} дн. при покрытии {coverage_days} дн. (дефицит {deficit_days} дн., возможные потерянные продажи {lost_sales_qty} {unit}).",
        "kz": "Таңдалған {supplier_name} жеткізушісінде '{name}' ({sku_code}) бойынша болмай қоймайтын тапшылық: {coverage_days} күн қамту кезінде жеткізу {lead_time_days} күн (тапшылық {deficit_days} күн, ықтимал жоғалған сатылым {lost_sales_qty} {unit}).",
    },
    "warn.budget_exceeded": {
        "ru": "Превышен бюджет закупки на {overrun} ₸ (план {planned_cost} ₸ при бюджете {budget} ₸).",
        "kz": "Сатып алу бюджеті {overrun} ₸ артып кетті ({budget} ₸ бюджетте жоспар {planned_cost} ₸).",
    },
    "warn.partial_baseline_coverage": {
        "ru": "Базовые цены найдены для {matched} из {total} заказанных позиций; разница стоимости одинаковой корзины рассчитана по сопоставимой части.",
        "kz": "Тапсырыс берілген {total} позицияның {matched}-і үшін базалық бағалар табылды; салыстырмалы себет құнының айырмасы сәйкес бөлігі бойынша есептелді.",
    },
    "warn.manual_edit_dropped_inactive": {
        "ru": "Ручная правка по '{sku_code}' сброшена: товар отсутствует или неактивен.",
        "kz": "'{sku_code}' бойынша қолмен енгізілген түзету жойылды: тауар жоқ немесе белсенді емес.",
    },
    "warn.manual_edit_dropped_recalc": {
        "ru": "Ручная правка по '{sku_code}' сброшена при пересчёте: {reason}",
        "kz": "Қайта есептеу кезінде '{sku_code}' бойынша қолмен енгізілген түзету жойылды: {reason}",
    },
    # Причины исключения предложений
    "excl.price_after_calc": {
        "ru": "Дата прайса ({price_date}) позже даты расчёта ({calc_date}).",
        "kz": "Прайс күні ({price_date}) есептеу күнінен ({calc_date}) кейін.",
    },
    "excl.expired": {
        "ru": "Предложение просрочено (действовало до {valid_to}).",
        "kz": "Ұсыныс мерзімі өтіп кеткен ({valid_to} дейін жарамды болған).",
    },
    "excl.not_started": {
        "ru": "Предложение ещё не действует (начало {valid_from}).",
        "kz": "Ұсыныс әлі күшіне енбеген (басталуы {valid_from}).",
    },
    "excl.superseded": {
        "ru": "Заменено более свежим прайсом от {latest_price_date}.",
        "kz": "{latest_price_date} күнгі жаңарақ прайспен алмастырылды.",
    },
    "excl.out_of_stock": {
        "ru": "Товар отсутствует в наличии у поставщика (in_stock = 0).",
        "kz": "Жеткізушіде тауар қоймада жоқ (in_stock = 0).",
    },
    # Причины рекомендаций
    "reason.inactive": {
        "ru": "Товар помечен как неактивный и исключён из расчёта заказа.",
        "kz": "Тауар белсенді емес деп белгіленген және тапсырыс есебінен шығарылды.",
    },
    "reason.no_supplier": {
        "ru": "Потребность не обеспечена поставщиком (нет актуальных предложений).",
        "kz": "Қажеттілік жеткізушімен қамтылмаған (өзекті ұсыныстар жоқ).",
    },
    "reason.no_sales_no_offers": {
        "ru": "Продаж в окне истории нет; актуальных предложений также нет.",
        "kz": "Тарих терезесінде сатылым жоқ; өзекті ұсыныстар да жоқ.",
    },
    "reason.no_sales_with_offer": {
        "ru": "Продаж в окне истории нет — заказ не требуется (поставщик показан справочно).",
        "kz": "Тарих терезесінде сатылым жоқ — тапсырыс қажет емес (жеткізуші анықтама ретінде көрсетілген).",
    },
    "reason.sufficient_stock": {
        "ru": "Текущего запаса ({coverage_days} дн.) достаточно на срок поставки и период покрытия — заказ не требуется.",
        "kz": "Ағымдағы қор ({coverage_days} күн) жеткізу мерзімі мен қамту кезеңіне жеткілікті — тапсырыс қажет емес.",
    },
    "reason.timely": {
        "ru": "Своевременная поставка (L={lead_time_days} дн. ≤ покрытия {coverage_days} дн.); минимальная итоговая стоимость заказа {order_cost} ₸ (кратность {pack_multiple}).",
        "kz": "Уақтылы жеткізу (L={lead_time_days} күн ≤ қамту {coverage_days} күн); ең төменгі тапсырыс құны {order_cost} ₸ (еселік {pack_multiple}).",
    },
    "reason.inevitable_deficit": {
        "ru": "Неизбежный дефицит до поставки ({deficit_days} дн.): выбран поставщик с минимальным сроком доставки L={lead_time_days} дн. (потенциально потерянные продажи {lost_sales_qty} {unit}).",
        "kz": "Жеткізуге дейінгі болмай қоймайтын тапшылық ({deficit_days} күн): ең қысқа жеткізу мерзімі L={lead_time_days} күн жеткізуші таңдалды (ықтимал жоғалған сатылым {lost_sales_qty} {unit}).",
    },
    "reason.manual": {
        "ru": "Изменено вручную: поставщик {supplier_name} ({supplier_code}), утверждено {planned_qty} {unit} на {planned_cost} ₸.",
        "kz": "Қолмен өзгертілді: жеткізуші {supplier_name} ({supplier_code}), {planned_cost} ₸ сомасына {planned_qty} {unit} бекітілді.",
    },
    # Ручные корректировки (apply_manual_override)
    "manual.sku_not_found": {
        "ru": "Товар '{sku_code}' не найден в текущем плане.",
        "kz": "'{sku_code}' тауары ағымдағы жоспардан табылмады.",
    },
    "manual.sku_inactive": {
        "ru": "Товар '{sku_code}' неактивен и не может быть изменён.",
        "kz": "'{sku_code}' тауары белсенді емес және өзгертілмейді.",
    },
    "manual.missing_fields": {
        "ru": "Необходимо указать supplier_code и/или planned_qty для ручной правки.",
        "kz": "Қолмен түзету үшін supplier_code және/немесе planned_qty көрсету қажет.",
    },
    "manual.invalid_qty": {
        "ru": "Количество planned_qty должно быть целым неотрицательным числом.",
        "kz": "planned_qty саны теріс емес бүтін сан болуы тиіс.",
    },
    "manual.supplier_no_offer": {
        "ru": "Поставщик '{supplier_code}' не имеет актуального предложения по '{sku_code}' на дату {calc_date}.",
        "kz": "'{supplier_code}' жеткізушісінде {calc_date} күніне '{sku_code}' бойынша өзекті ұсыныс жоқ.",
    },
    "manual.no_selected_supplier": {
        "ru": "Для товара '{sku_code}' нет выбранного поставщика.",
        "kz": "'{sku_code}' тауары үшін таңдалған жеткізуші жоқ.",
    },
    "manual.not_multiple": {
        "ru": "Количество {planned_qty} не кратно упаковке выбранного поставщика (pack_multiple = {pack_multiple}).",
        "kz": "{planned_qty} саны таңдалған жеткізушінің орама еселігіне еселік емес (pack_multiple = {pack_multiple}).",
    },
    # Справочные источники цен
    "ref.invoice": {
        "ru": "накладная",
        "kz": "жүкқұжат",
    },
    "ref.price": {
        "ru": "прайс",
        "kz": "прайс",
    },
    # Экспорт, хранилище, пресеты и HTTP API
    "export.no_items_for_supplier": {
        "ru": "По поставщику '{supplier_code}' нет позиций с количеством к заказу > 0.",
        "kz": "'{supplier_code}' жеткізушісі бойынша тапсырыс саны > 0 болатын позициялар жоқ.",
    },
    "storage.invalid_max_sessions": {
        "ru": "Лимит max_sessions должен быть >= 1.",
        "kz": "max_sessions шегі >= 1 болуы тиіс.",
    },
    "storage.session_not_found": {
        "ru": "Сессия '{session_id}' не найдена.",
        "kz": "'{session_id}' сессиясы табылмады.",
    },
    "api.unknown_preset": {
        "ru": "Неизвестный набор данных '{name}'. Доступны: {available}.",
        "kz": "Белгісіз деректер жинағы '{name}'. Қолжетімділері: {available}.",
    },
    "api.expected_multipart": {
        "ru": "Ожидается заголовок Content-Type: multipart/form-data.",
        "kz": "Content-Type: multipart/form-data тақырыбы күтіледі.",
    },
    "api.missing_boundary": {
        "ru": "В заголовке Content-Type отсутствует параметр boundary.",
        "kz": "Content-Type тақырыбында boundary параметрі жоқ.",
    },
    "api.invalid_multipart": {
        "ru": "Не удалось разобрать multipart/form-data сообщение.",
        "kz": "multipart/form-data хабарламасын талдау мүмкін болмады.",
    },
    "api.iso_date_required": {
        "ru": "Параметр '{field_name}' должен быть непустой строкой формата YYYY-MM-DD.",
        "kz": "'{field_name}' параметрі YYYY-MM-DD пішіміндегі бос емес жол болуы тиіс.",
    },
    "api.iso_date_format": {
        "ru": "Некорректный формат даты '{val}' для '{field_name}' (ожидается YYYY-MM-DD).",
        "kz": "'{field_name}' үшін '{val}' күн пішімі қате (YYYY-MM-DD күтіледі).",
    },
    "api.iso_date_invalid": {
        "ru": "Некорректная дата '{val}' для '{field_name}'.",
        "kz": "'{field_name}' үшін '{val}' күні жарамсыз.",
    },
    "api.int_param": {
        "ru": "Параметр '{field_name}' должен быть целым числом.",
        "kz": "'{field_name}' параметрі бүтін сан болуы тиіс.",
    },
    "api.float_param": {
        "ru": "Параметр '{field_name}' должен быть числом.",
        "kz": "'{field_name}' параметрі сан болуы тиіс.",
    },
    "api.finite_param": {
        "ru": "Параметр '{field_name}' должен быть конечным числом.",
        "kz": "'{field_name}' параметрі шекті сан болуы тиіс.",
    },
    "api.bool_param": {
        "ru": "Некорректное логическое значение '{raw}'.",
        "kz": "Логикалық мән қате '{raw}'.",
    },
    "api.missing_content_length": {
        "ru": "Отсутствует обязательный заголовок Content-Length.",
        "kz": "Міндетті Content-Length тақырыбы жоқ.",
    },
    "api.invalid_content_length": {
        "ru": "Некорректный заголовок Content-Length.",
        "kz": "Content-Length тақырыбы қате.",
    },
    "api.negative_content_length": {
        "ru": "Отрицательный заголовок Content-Length.",
        "kz": "Content-Length тақырыбы теріс.",
    },
    "api.payload_too_large": {
        "ru": "Размер запроса ({length} байт) превышает установленный лимит {limit} байт ({limit_mb} МБ).",
        "kz": "Сұраныс көлемі ({length} байт) белгіленген {limit} байт ({limit_mb} МБ) шегінен асып кетті.",
    },
    "api.incomplete_body": {
        "ru": "Тело запроса получено не полностью.",
        "kz": "Сұраныс денесі толық алынбады.",
    },
    "api.invalid_json": {
        "ru": "Некорректный JSON в теле запроса: {exc}",
        "kz": "Сұраныс денесіндегі JSON қате: {exc}",
    },
    "api.json_must_be_object": {
        "ru": "Тело запроса должно быть JSON-объектом.",
        "kz": "Сұраныс денесі JSON нысаны болуы тиіс.",
    },
    "api.session_not_found": {
        "ru": "Сессия '{session_id}' не найдена или была вытеснена из памяти.",
        "kz": "'{session_id}' сессиясы табылмады немесе жадтан ығыстырылды.",
    },
    "api.method_not_allowed_static": {
        "ru": "Метод не поддерживается для статики.",
        "kz": "Статикалық ресурстар үшін бұл әдіс қолданылмайды.",
    },
    "api.route_not_found": {
        "ru": "Маршрут API '{path}' не найден.",
        "kz": "'{path}' API бағыты табылмады.",
    },
    "api.internal_error": {
        "ru": "Внутренняя ошибка сервера: {exc}",
        "kz": "Ішкі сервер қатесі: {exc}",
    },
    "api.forbidden_static": {
        "ru": "Доступ за пределы каталога статики запрещён.",
        "kz": "Статика каталогынан тыс қол жеткізуге тыйым салынған.",
    },
    "api.static_not_found": {
        "ru": "Статический ресурс '{url_path}' не найден.",
        "kz": "'{url_path}' статикалық ресурсы табылмады.",
    },
    "api.preset_required": {
        "ru": "Поле 'preset' обязательно.",
        "kz": "'preset' өрісі міндетті.",
    },
    "api.upload_empty": {
        "ru": "Тело запроса загрузки пусто.",
        "kz": "Жүктеу сұранысының денесі бос.",
    },
    "api.upload_invalid_json": {
        "ru": "Некорректный JSON в запросе загрузки: {exc}",
        "kz": "Жүктеу сұранысындағы JSON қате: {exc}",
    },
    "api.upload_json_object": {
        "ru": "Тело запроса загрузки должно быть JSON-объектом.",
        "kz": "Жүктеу сұранысының денесі JSON нысаны болуы тиіс.",
    },
    "api.upload_files_required": {
        "ru": "Поле 'files' обязательно и должно содержать словарь {{имя_файла: содержимое}}.",
        "kz": "'files' өрісі міндетті және {{файл_атауы: мазмұны}} сөздігін қамтуы тиіс.",
    },
    "api.upload_files_str": {
        "ru": "Содержимое файлов в JSON-загрузке должно быть строками.",
        "kz": "JSON жүктеуіндегі файлдар мазмұны жол түрінде болуы тиіс.",
    },
    "api.upload_extra_str": {
        "ru": "Поля 'extra_offer_files' должны быть строками.",
        "kz": "'extra_offer_files' өрістері жол түрінде болуы тиіс.",
    },
    "api.upload_extra_format": {
        "ru": "Некорректный формат элемента в 'extra_offer_files'.",
        "kz": "'extra_offer_files' элементінің пішімі қате.",
    },
    "api.page_params_int": {
        "ru": "Параметры page и page_size должны быть целыми числами.",
        "kz": "page және page_size параметрлері бүтін сандар болуы тиіс.",
    },
    "api.patch_missing_fields": {
        "ru": "Необходимо передать 'supplier_code' и/или 'planned_qty'.",
        "kz": "'supplier_code' және/немесе 'planned_qty' беру қажет.",
    },
    "api.patch_supplier_str": {
        "ru": "Поле 'supplier_code' должно быть непустой строкой.",
        "kz": "'supplier_code' өрісі бос емес жол болуы тиіс.",
    },
    "api.price_filter_invalid": {
        "ru": "Некорректные параметры фильтрации анализа цен: {exc}",
        "kz": "Баға талдауын сүзу параметрлері қате: {exc}",
    },
    # Пошаговая расшифровка формул (build_formula_steps)
    "formula.inactive_title": {
        "ru": "Статус номенклатуры",
        "kz": "Номенклатура мәртебесі",
    },
    "formula.inactive_calc": {
        "ru": "Товар помечен неактивным в products.csv",
        "kz": "Тауар products.csv файлында белсенді емес деп белгіленген",
    },
    "formula.inactive_res": {
        "ru": "Исключён из расчёта заказа",
        "kz": "Тапсырыс есебінен шығарылды",
    },
    "formula.step1_daily_title": {
        "ru": "1. Среднедневные продажи (с учётом daily_stocks.csv)",
        "kz": "1. Орташа күндік сатылым (daily_stocks.csv ескеріліп)",
    },
    "formula.step1_daily_calc": {
        "ru": "{sales} / {days} дн. доступности",
        "kz": "{sales} / {days} қолжетімділік күні",
    },
    "formula.step1_daily_zero": {
        "ru": "0 дн. доступности в окне истории",
        "kz": "Тарих терезесінде 0 қолжетімділік күні",
    },
    "formula.step1_cal_title": {
        "ru": "1. Среднедневные продажи (календарное окно)",
        "kz": "1. Орташа күндік сатылым (күнтізбелік терезе)",
    },
    "formula.step1_cal_calc": {
        "ru": "{sales} / {days} дн.",
        "kz": "{sales} / {days} күн",
    },
    "formula.step1_res": {
        "ru": "{avg} {unit}/дн.",
        "kz": "{avg} {unit}/күн",
    },
    "formula.step2_title": {
        "ru": "2. Покрытие текущим запасом",
        "kz": "2. Ағымдағы қормен қамтылуы",
    },
    "formula.step2_res": {
        "ru": "{cov} дн.",
        "kz": "{cov} күн",
    },
    "formula.step2_zero_expr": {
        "ru": "avg_daily_sales = 0 -> деление не выполняется",
        "kz": "avg_daily_sales = 0 -> бөлу орындалмайды",
    },
    "formula.step2_zero_calc": {
        "ru": "Остаток {qty} {unit}",
        "kz": "Қалдық {qty} {unit}",
    },
    "formula.step3_title": {
        "ru": "3. Прогнозируемый остаток на дату поставки",
        "kz": "3. Жеткізу күніне болжамды қалдық",
    },
    "formula.step4_title": {
        "ru": "4. Расчётная потребность до округления",
        "kz": "4. Дөңгелектеуге дейінгі есептік қажеттілік",
    },
    "formula.step5_title": {
        "ru": "5. Потенциальный дефицит до поставки (справочно)",
        "kz": "5. Жеткізуге дейінгі ықтимал тапшылық (анықтама)",
    },
    "formula.step5_calc": {
        "ru": "max(0, {avg} × {lead} - {avail}); дефицит {deficit} дн.",
        "kz": "max(0, {avg} × {lead} - {avail}); тапшылық {deficit} күн",
    },
    "formula.step5_res": {
        "ru": "{lost} {unit} (не добавляется к заказу)",
        "kz": "{lost} {unit} (тапсырысқа қосылмайды)",
    },
    "formula.step6_title": {
        "ru": "6. Округление до кратности упаковки и стоимость потребности",
        "kz": "6. Орама еселігіне дейін дөңгелектеу және қажеттілік құны",
    },
    "formula.step6_calc": {
        "ru": "ceil({raw} / {pack}) × {pack} = {qty} {unit}; {qty} × {price} ₸ (излишек округления {overage} {unit})",
        "kz": "ceil({raw} / {pack}) × {pack} = {qty} {unit}; {qty} × {price} ₸ (дөңгелектеу артығы {overage} {unit})",
    },
    "formula.step7_title": {
        "ru": "7. Утверждённый план, бюджет и маржинальность",
        "kz": "7. Бекітілген жоспар, бюджет және маржалылық",
    },
    "formula.step7_calc": {
        "ru": "Утверждено {planned_qty} {unit} ({planned_cost} ₸), необеспечено {unmet_qty} {unit} ({unmet_cost} ₸); дневная валовая прибыль {profit} ₸/дн., маржа {margin}",
        "kz": "Бекітілгені {planned_qty} {unit} ({planned_cost} ₸), қамтылмағаны {unmet_qty} {unit} ({unmet_cost} ₸); күндік жалпы пайда {profit} ₸/күн, маржа {margin}",
    },
    "formula.step7_res": {
        "ru": "Покрытие после поставки: {post_cov}",
        "kz": "Жеткізуден кейінгі қамту: {post_cov}",
    },
    "formula.days_val": {
        "ru": "{val} дн.",
        "kz": "{val} күн",
    },
}


def normalize_lang(raw: str | None) -> str:
    """Приводит код языка к поддерживаемому значению ('ru' или 'kz')."""
    if not raw or not isinstance(raw, str):
        return DEFAULT_LANG
    cleaned = raw.strip().lower()
    if cleaned in {"kz", "kk"} or cleaned.startswith("kz-") or cleaned.startswith("kk-") or cleaned.startswith("kz_") or cleaned.startswith("kk_"):
        return "kz"
    return "ru"


def format_money_space(val: float) -> str:
    """Форматирует денежное значение с пробелом тысяч и двумя знаками после запятой."""
    return f"{val:,.2f}".replace(",", " ")


def t(key: str, lang: str = DEFAULT_LANG, **kwargs: Any) -> str:
    """Возвращает локализованную строку по ключу с подстановкой параметров."""
    norm = normalize_lang(lang)
    entry = MESSAGES.get(key)
    if entry is None:
        return key
    template = entry.get(norm) or entry.get(DEFAULT_LANG) or key
    if kwargs:
        return template.format(**kwargs)
    return template


def get_assumptions(lang: str = DEFAULT_LANG) -> tuple[str, ...]:
    """Возвращает 5 явных допущений MVP на выбранном языке."""
    norm = normalize_lang(lang)
    return MVP_ASSUMPTIONS_BY_LANG.get(norm, MVP_ASSUMPTIONS_BY_LANG[DEFAULT_LANG])


def get_status_label(status: str, lang: str = DEFAULT_LANG) -> str:
    """Возвращает локализованную подпись статуса строки плана."""
    norm = normalize_lang(lang)
    entry = STATUS_LABELS.get(status)
    if entry is None:
        return status
    return entry.get(norm) or entry.get(DEFAULT_LANG) or status


def get_preset_texts(name: str, lang: str = DEFAULT_LANG) -> tuple[str, str]:
    """Возвращает локализованные (title, description) для встроенного набора данных."""
    norm = normalize_lang(lang)
    entry = PRESET_TEXTS.get(name)
    if entry is None:
        return name, ""
    return entry.get(norm) or entry.get(DEFAULT_LANG) or (name, "")


def get_supplier_order_csv_headers(lang: str = DEFAULT_LANG) -> list[str]:
    """Возвращает заголовки CSV-заказа поставщика на выбранном языке."""
    norm = normalize_lang(lang)
    return list(_SUPPLIER_ORDER_HEADERS.get(norm, _SUPPLIER_ORDER_HEADERS[DEFAULT_LANG]))


def get_summary_csv_headers(lang: str = DEFAULT_LANG) -> list[str]:
    """Возвращает заголовки сводного CSV-файла summary_<date>.csv на выбранном языке."""
    norm = normalize_lang(lang)
    return list(_SUMMARY_CSV_HEADERS.get(norm, _SUMMARY_CSV_HEADERS[DEFAULT_LANG]))


def format_price_reference(reference: str, lang: str = DEFAULT_LANG) -> str:
    """Переводит служебное обозначение источника цены ('накладная', 'прайс'), сохраняя номера документов."""
    if not reference:
        return reference
    norm = normalize_lang(lang)
    if norm == "ru":
        return reference
    if reference == "накладная":
        return t("ref.invoice", norm)
    if reference == "прайс":
        return t("ref.price", norm)
    return reference


def format_warning(
    code: str,
    msg_key: str | None,
    params: tuple[tuple[str, Any], ...],
    fallback: str,
    lang: str = DEFAULT_LANG,
) -> str:
    """Форматирует предупреждение на нужном языке по ключу/коду и параметрам."""
    norm = normalize_lang(lang)
    if norm == "ru" and fallback:
        return fallback

    key = msg_key or f"warn.{code}"
    if key not in MESSAGES:
        return fallback

    ctx = dict(params)
    if key == "warn.incomplete_history" and not ctx.get("min_date"):
        ctx["min_date"] = t("warn.no_data", norm)
    if key == "warn.budget_exceeded":
        if isinstance(ctx.get("overrun"), (int, float)):
            ctx["overrun"] = format_money_space(float(ctx["overrun"]))
        if isinstance(ctx.get("planned_cost"), (int, float)):
            ctx["planned_cost"] = format_money_space(float(ctx["planned_cost"]))
        if isinstance(ctx.get("budget"), (int, float)):
            ctx["budget"] = format_money_space(float(ctx["budget"]))
    if key == "warn.manual_edit_dropped_recalc" and ctx.get("reason_key"):
        reason_params = dict(ctx.get("reason_params") or ())
        ctx["reason"] = t(str(ctx["reason_key"]), norm, **reason_params)

    return t(key, norm, **ctx)


def format_reason(
    reason_code: str,
    reason_params: dict[str, Any],
    fallback: str,
    lang: str = DEFAULT_LANG,
) -> str:
    """Форматирует причину рекомендации на нужном языке."""
    norm = normalize_lang(lang)
    if norm == "ru" and fallback:
        return fallback
    if not reason_code or reason_code not in MESSAGES:
        return fallback
    return t(reason_code, norm, **reason_params)


def format_exclusion(
    code: str | None,
    params: dict[str, Any],
    fallback: str | None,
    lang: str = DEFAULT_LANG,
) -> str | None:
    """Форматирует причину исключения предложения поставщика на нужном языке."""
    norm = normalize_lang(lang)
    if norm == "ru" and fallback is not None:
        return fallback
    if not code or code not in MESSAGES:
        return fallback
    return t(code, norm, **params)

/* Автономный клиентский контроллер SmartZakup KZ (Vanilla JS, без внешних зависимостей) */

(function () {
  "use strict";

  const REQUIRED_FILES = [
    "products.csv",
    "sales.csv",
    "stocks.csv",
    "suppliers.csv",
    "supplier_offers.csv",
  ];
  const OPTIONAL_FILES = [
    "daily_stocks.csv",
    "baseline_prices.csv",
    "purchase_invoices.csv",
  ];

  const LANG_STORAGE_KEY = "smartzakup_lang";

  const I18N = {
    ru: {
      "doc.title": "SmartZakup KZ — Планирование закупок и управление бюджетом",
      "aria.langSwitch": "Язык интерфейса",
      "aria.paramsPanel": "Параметры расчёта",
      "aria.kpiGrid": "Ключевые показатели плана",
      "aria.tabsNav": "Разделы анализа",
      "aria.skuDrawer": "Детальная карточка SKU",
      "aria.closeDrawer": "Закрыть карточку",
      "aria.closeUpload": "Закрыть окно",
      "brand.subtitle": "Аналитическое планирование закупок для розничного магазина",
      "controls.presetLabel": "Встроенный набор",
      "controls.presetTitle": "Выберите синтетический набор данных",
      "controls.loadPreset": "Загрузить набор",
      "controls.uploadCsv": "Загрузить свои CSV",
      "params.calcDate": "Дата расчёта",
      "params.historyDays": "Окно истории (дн.)",
      "params.coveragePeriod": "Покрытие (дн.)",
      "params.budget": "Бюджет закупки (₸)",
      "params.overstock": "Порог избытка (дн.)",
      "params.preserveManual": "Сохранять ручные правки",
      "params.manualCount": "Правок: {count}",
      "params.recalculate": "Пересчитать",
      "meta.notLoaded": "Набор не загружен",
      "meta.dataset": "Набор: {name}",
      "meta.snapshot": "Снимок: {date}",
      "meta.noDailyStocks": "Без daily_stocks.csv",
      "meta.noBaseline": "Без baseline_prices",
      "meta.noInvoices": "Без накладных",
      "meta.loadTime": "Загрузка",
      "meta.calcTime": "Расчёт",
      "meta.recalcTime": "Пересчёт",
      "meta.exportTime": "Экспорт",
      "meta.ms": "мс",
      "meta.assumptionsTitle": "Допущения расчёта MVP (нажмите, чтобы раскрыть)",
      "kpi.activeSkus": "Активные SKU",
      "kpi.totalSkusSub": "Всего SKU: {total} · Неактивных: {inactive}",
      "kpi.deficitRisk": "Риск дефицита",
      "kpi.deficitRiskSub": "Поставка позже обнуления запаса",
      "kpi.overstock": "Избыточный запас",
      "kpi.noSalesSub": "Без продаж в окне: {count}",
      "kpi.needCost": "Полная потребность",
      "kpi.needCostSub": "Расчётный заказ без лимита бюджета",
      "kpi.budget": "Бюджет закупки",
      "kpi.orderedSkusSub": "Позиций в плане: {ordered} · Ручных правок: {manual}",
      "kpi.plannedCost": "План закупки",
      "kpi.remainingBudget": "Свободный бюджет: {amount}",
      "kpi.budgetOverrunShort": "Превышение бюджета на {amount}",
      "kpi.budgetOverrunBanner":
        "Внимание: утверждённый план ({planned}) превышает бюджет ({budget}) на <strong>{overrun}</strong>. Ручные правки сохранены.",
      "kpi.unmetCost": "Необеспеченная потребность",
      "kpi.unmetDetails":
        "Штук: {qty} · Бюджетных ограничений: {budgetCount} · Без поставщика: {noSupCount}",
      "kpi.basketDiff": "Разница сопоставимой корзины",
      "kpi.basketSub": "База {base} vs план {planned} (покрытие {matched} из {total} SKU; не является подтверждённой экономией)",
      "kpi.basketNone": "Нет базовых цен для заказанных позиций",
      "tabs.planning": "Планирование закупок",
      "tabs.prices": "Анализ закупочных цен",
      "tabs.orders": "Черновики заказов",
      "tabs.warnings": "Предупреждения и качество данных",
      "plan.searchPlaceholder": "Поиск по коду или названию SKU...",
      "filters.allCategories": "Все категории",
      "filters.allSuppliers": "Все поставщики",
      "filters.reset": "Сбросить",
      "filters.supplierOption": "{name} ({code}, L={lead} дн.)",
      "statusFilter.all": "Все статусы",
      "statusFilter.ordered": "К заказу (план > 0)",
      "statusFilter.deficit_risk": "Риск дефицита",
      "statusFilter.unmet_budget": "Не обеспечено бюджетом",
      "statusFilter.no_supplier": "Нет поставщика",
      "statusFilter.overstock": "Избыточный запас",
      "statusFilter.manual": "Изменено вручную",
      "statusFilter.no_order_needed": "Заказ не требуется",
      "statusFilter.no_sales": "Нет продаж",
      "statusFilter.inactive": "Неактивные SKU",
      "plan.th.priority": "Приор.",
      "plan.th.product": "Товар",
      "plan.th.stock": "Остаток",
      "plan.th.avgSales": "Ср. прод./дн.",
      "plan.th.coverage": "Покрытие",
      "plan.th.need": "Потребность",
      "plan.th.supplier": "Поставщик и динамика цены",
      "plan.th.priceMargin": "Цена / Маржа",
      "plan.th.plannedQty": "План к заказу",
      "plan.th.costUnmet": "Сумма / Необесп.",
      "plan.th.statusReason": "Статус и причина",
      "plan.th.details": "Детали",
      "plan.empty": "По заданным фильтрам позиции не найдены.",
      "plan.totalInfo": "Показано {from}–{to} из {total} SKU",
      "plan.pageInfo": "Страница {page} из {totalPages} (по {pageSize} строк)",
      "pager.prev": "← Назад",
      "pager.next": "Вперёд →",
      "row.noOffers": "Нет предложений",
      "row.manualBadge": "Вручную",
      "row.deficitBadge": "Дефицит {days} дн.",
      "row.daysUnit": "дн.",
      "row.dayShort": "д",
      "row.postCov": "после: {days} дн.",
      "row.rawNeed": "расч.: {val}",
      "row.retailMargin": "розн: {retail} · маржа {margin}",
      "row.recPack": "рек: {rec} · шаг ×{pack}",
      "row.packTitle": "Кратно упаковке {pack} {unit}",
      "row.applyQtyTitle": "Применить количество",
      "row.unmetLine": "Необесп.: {qty} ({cost})",
      "row.detailsBtn": "Детали",
      "row.priceTag": "Прайс",
      "row.packHintErr": " (кратность ×{pack})",
      "row.errInt": "Введите целое число >= 0.",
      "row.errPack": "Должно быть кратно упаковке ×{pack}.",
      "drawer.defaultTitle": "Детали товара",
      "drawer.loadingTitle": "Загрузка...",
      "drawer.loadingBody": "Загружаем расшифровку формул и историю цен...",
      "drawer.secFormula": "Пошаговый расчёт и формулы",
      "drawer.secActive": "Актуальные предложения поставщиков ({count})",
      "drawer.secExcluded": "Отклонённые предложения ({count})",
      "drawer.secPriceHist": "История прайс-листов",
      "drawer.secInvHist": "История закупок по накладным",
      "drawer.th.supplier": "Поставщик",
      "drawer.th.lead": "Срок",
      "drawer.th.price": "Цена",
      "drawer.th.pack": "Кратн.",
      "drawer.th.recOrder": "Рек. заказ",
      "drawer.th.priceDate": "Дата прайса",
      "drawer.th.validTo": "Действует до",
      "drawer.th.source": "Источник",
      "drawer.th.date": "Дата",
      "drawer.th.qty": "Кол-во",
      "drawer.th.doc": "Документ",
      "drawer.noComparisons": "Сравнений нет",
      "drawer.late": "Опозд.",
      "drawer.selected": "Выбран",
      "drawer.selectBtn": "Выбрать",
      "drawer.noActiveOffers": "Актуальных предложений на дату расчёта нет.",
      "drawer.noExcludedOffers": "Исключённых предложений нет.",
      "drawer.excludedItem": "прайс {date}",
      "drawer.outOfStock": "Нет в нал.",
      "drawer.emptyPriceHist": "История прайсов пуста.",
      "drawer.afterCalc": "После расчёта",
      "drawer.emptyInvHist": "Приходных накладных по этому товару не загружено.",
      "drawer.tagPrice": "Прайс",
      "drawer.tagInvoice": "Накл.",
      "drawer.tagMarket": "Рынок",
      "prices.searchPlaceholder": "Поиск по SKU или поставщику...",
      "prices.mode.all": "Все актуальные предложения",
      "prices.mode.price_up": "Подорожание к прошлому прайсу",
      "prices.mode.price_down": "Удешевление к прошлому прайсу",
      "prices.mode.vs_invoice": "Сравнение с накладной",
      "prices.mode.spread": "Разброс между поставщиками",
      "prices.onlySelected": "Только выбранные",
      "prices.th.product": "Товар",
      "prices.th.supplier": "Поставщик",
      "prices.th.currentPrice": "Текущий прайс",
      "prices.th.vsPrev": "К прошлому прайсу",
      "prices.th.vsInvoice": "К последней накладной",
      "prices.th.vsBestOther": "К лучшему конкуренту",
      "prices.statsInfo":
        "Строк: {total} (всего {all}) · Рост: {up} · Снижение: {down} · С накладной: {inv}",
      "prices.empty": "Нет записей, подходящих под выбранные фильтры.",
      "prices.pricePrefix": "прайс {date}",
      "prices.basePrefix": "база: {price}",
      "prices.pageInfo": "Страница {page} из {totalPages}",
      "orders.loading": "Загрузка заказов...",
      "orders.downloadZip": "Скачать все заказы (ZIP)",
      "orders.summaryText":
        "Поставщиков к заказу: {suppliers} · Позиций: {items} · Штук: {qty} · Итого: {cost}",
      "orders.empty": "Нет позиций с утверждённым количеством > 0. Увеличьте бюджет или выберите товары вручную.",
      "orders.delivery": "доставка {days} дн.",
      "orders.cardMeta": "Позиций: {items} · Штук: {qty} · Сумма: <strong>{cost}</strong>",
      "orders.toggleBtn": "Состав заказа",
      "orders.downloadCsv": "Скачать CSV",
      "orders.th.sku": "Код товара",
      "orders.th.name": "Товар",
      "orders.th.qty": "Кол-во",
      "orders.th.price": "Цена",
      "orders.th.sum": "Сумма",
      "warnings.systemTitle": "Системные и расчётные предупреждения",
      "warnings.showMore": "Показать больше",
      "warnings.showMoreCount": "Показать больше (показано {shown} из {total})",
      "warnings.empty": "Предупреждений нет.",
      "warnings.qualityTitle": "Проблемные зоны каталога",
      "warnings.noSupplierTitle": "Нет актуального поставщика",
      "warnings.deficitTitle": "Неизбежный дефицит до поставки",
      "warnings.noSalesTitle": "Позиции без продаж / Неликвид",
      "warnings.qualityEmpty": "Позиций не обнаружено.",
      "warnings.qualityFirst": "Показаны первые {shown} из {total}",
      "warnings.level.dataset": "Набор данных",
      "warnings.level.sku": "Товар",
      "warnings.level.budget": "Бюджет",
      "warnings.level.manual": "Ручная правка",
      "upload.title": "Загрузка комплекта CSV-таблиц",
      "upload.dropTitle": "Перетащите CSV-файлы сюда или выберите с диска",
      "upload.dropSub": "Поддерживаются UTF-8, UTF-8 BOM и Windows-1251, разделитель «,» или «;»",
      "upload.strictDate": "Сверять дату снимка остатков с датой расчёта из верхней панели",
      "upload.strictDateHint": "Если галочка снята, дата расчёта автоматически берётся из snapshot_date в stocks.csv.",
      "upload.cancel": "Отмена",
      "upload.submit": "Проверить и рассчитать",
      "upload.reqBadge": "обяз.",
      "upload.optBadge": "опц.",
      "upload.extraBadge": "доп. прайс",
      "upload.errNoFiles": "Выберите хотя бы 5 обязательных CSV-файлов.",
      "upload.success": "Набор CSV успешно загружен и рассчитан ({skus} SKU).",
      "upload.errHeader": "Обнаружены ошибки валидации CSV ({count}):",
      "upload.errFile": "Файл",
      "upload.errRow": "Строка",
      "upload.errCol": "Столбец",
      "upload.errReason": "Причина",
      "upload.errMore": "Показаны первые 50 ошибок из {count}.",
      "err.http": "Ошибка HTTP {status}",
      "err.init": "Не удалось инициализировать приложение: {msg}",
      "err.loadPreset": "Ошибка загрузки пресета: {msg}",
      "err.recalc": "Ошибка пересчёта: {msg}",
    },
    kz: {
      "doc.title": "SmartZakup KZ — Сатып алуды жоспарлау және бюджетті басқару",
      "aria.langSwitch": "Интерфейс тілі",
      "aria.paramsPanel": "Есептеу параметрлері",
      "aria.kpiGrid": "Жоспардың негізгі көрсеткіштері",
      "aria.tabsNav": "Талдау бөлімдері",
      "aria.skuDrawer": "SKU егжей-тегжейлі карточкасы",
      "aria.closeDrawer": "Карточканы жабу",
      "aria.closeUpload": "Терезені жабу",
      "brand.subtitle": "Бөлшек сауда дүкеніне арналған сатып алуды талдамалық жоспарлау",
      "controls.presetLabel": "Дайын жинақ",
      "controls.presetTitle": "Синтетикалық деректер жинағын таңдаңыз",
      "controls.loadPreset": "Жинақты жүктеу",
      "controls.uploadCsv": "Өз CSV жүктеу",
      "params.calcDate": "Есептеу күні",
      "params.historyDays": "Тарих терезесі (күн)",
      "params.coveragePeriod": "Қамту кезеңі (күн)",
      "params.budget": "Сатып алу бюджеті (₸)",
      "params.overstock": "Артық қор шегі (күн)",
      "params.preserveManual": "Қолмен түзетулерді сақтау",
      "params.manualCount": "Түзетулер: {count}",
      "params.recalculate": "Қайта есептеу",
      "meta.notLoaded": "Жинақ жүктелмеген",
      "meta.dataset": "Жинақ: {name}",
      "meta.snapshot": "Түсірілім: {date}",
      "meta.noDailyStocks": "daily_stocks.csv жоқ",
      "meta.noBaseline": "baseline_prices жоқ",
      "meta.noInvoices": "Жүкқұжаттар жоқ",
      "meta.loadTime": "Жүктеу",
      "meta.calcTime": "Есептеу",
      "meta.recalcTime": "Қайта есептеу",
      "meta.exportTime": "Экспорт",
      "meta.ms": "мс",
      "meta.assumptionsTitle": "MVP есептеу шектеулері мен шарттары (ашу үшін басыңыз)",
      "kpi.activeSkus": "Белсенді SKU",
      "kpi.totalSkusSub": "Барлық SKU: {total} · Белсенді емес: {inactive}",
      "kpi.deficitRisk": "Тапшылық қаупі",
      "kpi.deficitRiskSub": "Жеткізу қор таусылғаннан кейін",
      "kpi.overstock": "Артық қор",
      "kpi.noSalesSub": "Терезеде сатылымсыз: {count}",
      "kpi.needCost": "Толық қажеттілік",
      "kpi.needCostSub": "Бюджет шегінсіз есептік тапсырыс",
      "kpi.budget": "Сатып алу бюджеті",
      "kpi.orderedSkusSub": "Жоспардағы SKU: {ordered} · Қолмен түзетулер: {manual}",
      "kpi.plannedCost": "Сатып алу жоспары",
      "kpi.remainingBudget": "Бос бюджет: {amount}",
      "kpi.budgetOverrunShort": "Бюджеттен асу: {amount}",
      "kpi.budgetOverrunBanner":
        "Назар аударыңыз: бекітілген жоспар ({planned}) бюджеттен ({budget}) <strong>{overrun}</strong> сомасына асып кетті. Қолмен енгізілген түзетулер сақталды.",
      "kpi.unmetCost": "Қамтылмаған қажеттілік",
      "kpi.unmetDetails":
        "Дана: {qty} · Бюджет шектеуі: {budgetCount} · Жеткізушісіз: {noSupCount}",
      "kpi.basketDiff": "Салыстырмалы себет айырмасы",
      "kpi.basketSub": "База {base} vs жоспар {planned} (қамту {total} SKU-дан {matched}; расталған үнем болып саналмайды)",
      "kpi.basketNone": "Тапсырыс берілген позициялар үшін базалық баға жоқ",
      "tabs.planning": "Сатып алуды жоспарлау",
      "tabs.prices": "Сатып алу бағаларын талдау",
      "tabs.orders": "Тапсырыс жобалары",
      "tabs.warnings": "Ескертулер және деректер сапасы",
      "plan.searchPlaceholder": "SKU коды немесе атауы бойынша іздеу...",
      "filters.allCategories": "Барлық санаттар",
      "filters.allSuppliers": "Барлық жеткізушілер",
      "filters.reset": "Тазарту",
      "filters.supplierOption": "{name} ({code}, L={lead} күн)",
      "statusFilter.all": "Барлық мәртебелер",
      "statusFilter.ordered": "Тапсырысқа (жоспар > 0)",
      "statusFilter.deficit_risk": "Тапшылық қаупі",
      "statusFilter.unmet_budget": "Бюджетпен қамтылмаған",
      "statusFilter.no_supplier": "Жеткізуші жоқ",
      "statusFilter.overstock": "Артық қор",
      "statusFilter.manual": "Қолмен өзгертілген",
      "statusFilter.no_order_needed": "Тапсырыс қажет емес",
      "statusFilter.no_sales": "Сатылым жоқ",
      "statusFilter.inactive": "Белсенді емес SKU",
      "plan.th.priority": "Басым.",
      "plan.th.product": "Тауар",
      "plan.th.stock": "Қалдық",
      "plan.th.avgSales": "Орт. сатылым/күн",
      "plan.th.coverage": "Қамту",
      "plan.th.need": "Қажеттілік",
      "plan.th.supplier": "Жеткізуші және баға серпіні",
      "plan.th.priceMargin": "Баға / Маржа",
      "plan.th.plannedQty": "Тапсырыс жоспары",
      "plan.th.costUnmet": "Сома / Қамтылмаған",
      "plan.th.statusReason": "Мәртебе және себеп",
      "plan.th.details": "Мәлімет",
      "plan.empty": "Берілген сүзгілер бойынша позициялар табылмады.",
      "plan.totalInfo": "{total} SKU ішінен {from}–{to} көрсетілді",
      "plan.pageInfo": "{totalPages} беттен {page}-бет ({pageSize} жолдан)",
      "pager.prev": "← Артқа",
      "pager.next": "Алға →",
      "row.noOffers": "Ұсыныстар жоқ",
      "row.manualBadge": "Қолмен",
      "row.deficitBadge": "Тапшылық {days} күн",
      "row.daysUnit": "күн",
      "row.dayShort": "к",
      "row.postCov": "кейін: {days} күн",
      "row.rawNeed": "есеп.: {val}",
      "row.retailMargin": "бөлш: {retail} · маржа {margin}",
      "row.recPack": "ұсын: {rec} · қадам ×{pack}",
      "row.packTitle": "Орама еселігі: {pack} {unit}",
      "row.applyQtyTitle": "Санын бекіту",
      "row.unmetLine": "Қамтылм.: {qty} ({cost})",
      "row.detailsBtn": "Толығырақ",
      "row.priceTag": "Прайс",
      "row.packHintErr": " (еселік ×{pack})",
      "row.errInt": ">= 0 бүтін сан енгізіңіз.",
      "row.errPack": "Орама еселігіне ×{pack} сәйкес болуы тиіс.",
      "drawer.defaultTitle": "Тауар мәліметтері",
      "drawer.loadingTitle": "Жүктелуде...",
      "drawer.loadingBody": "Формулалар тарқатылуы мен баға тарихы жүктелуде...",
      "drawer.secFormula": "Қадамдық есептеу және формулалар",
      "drawer.secActive": "Жеткізушілердің өзекті ұсыныстары ({count})",
      "drawer.secExcluded": "Қабылданбаған ұсыныстар ({count})",
      "drawer.secPriceHist": "Прайс-парақтар тарихы",
      "drawer.secInvHist": "Жүкқұжаттар бойынша сатып алу тарихы",
      "drawer.th.supplier": "Жеткізуші",
      "drawer.th.lead": "Мерзім",
      "drawer.th.price": "Бағасы",
      "drawer.th.pack": "Есел.",
      "drawer.th.recOrder": "Ұсын. тапсырыс",
      "drawer.th.priceDate": "Прайс күні",
      "drawer.th.validTo": "Жарамды мерзімі",
      "drawer.th.source": "Дереккөз",
      "drawer.th.date": "Күні",
      "drawer.th.qty": "Саны",
      "drawer.th.doc": "Құжат",
      "drawer.noComparisons": "Салыстыру жоқ",
      "drawer.late": "Кешігеді",
      "drawer.selected": "Таңдалды",
      "drawer.selectBtn": "Таңдау",
      "drawer.noActiveOffers": "Есептеу күніне өзекті ұсыныстар жоқ.",
      "drawer.noExcludedOffers": "Шығарылған ұсыныстар жоқ.",
      "drawer.excludedItem": "прайс {date}",
      "drawer.outOfStock": "Қоймада жоқ",
      "drawer.emptyPriceHist": "Прайс тарихы бос.",
      "drawer.afterCalc": "Есептеуден кейін",
      "drawer.emptyInvHist": "Бұл тауар бойынша кіріс жүкқұжаттары жүктелмеген.",
      "drawer.tagPrice": "Прайс",
      "drawer.tagInvoice": "Жүкқұжат",
      "drawer.tagMarket": "Нарық",
      "prices.searchPlaceholder": "SKU немесе жеткізуші бойынша іздеу...",
      "prices.mode.all": "Барлық өзекті ұсыныстар",
      "prices.mode.price_up": "Алдыңғы прайстан қымбаттау",
      "prices.mode.price_down": "Алдыңғы прайстан арзандау",
      "prices.mode.vs_invoice": "Жүкқұжатпен салыстыру",
      "prices.mode.spread": "Жеткізушілер арасындағы алшақтық",
      "prices.onlySelected": "Тек таңдалғандар",
      "prices.th.product": "Тауар",
      "prices.th.supplier": "Жеткізуші",
      "prices.th.currentPrice": "Ағымдағы прайс",
      "prices.th.vsPrev": "Алдыңғы прайсқа",
      "prices.th.vsInvoice": "Соңғы жүкқұжатқа",
      "prices.th.vsBestOther": "Үздік бәсекелеске",
      "prices.statsInfo":
        "Жолдар: {total} (барлығы {all}) · Өсу: {up} · Төмендеу: {down} · Жүкқұжатпен: {inv}",
      "prices.empty": "Таңдалған сүзгілерге сәйкес жазбалар жоқ.",
      "prices.pricePrefix": "прайс {date}",
      "prices.basePrefix": "база: {price}",
      "prices.pageInfo": "{totalPages} беттен {page}-бет",
      "orders.loading": "Тапсырыстар жүктелуде...",
      "orders.downloadZip": "Барлық тапсырысты жүктеу (ZIP)",
      "orders.summaryText":
        "Тапсырыс берілетін жеткізушілер: {suppliers} · Позициялар: {items} · Дана: {qty} · Барлығы: {cost}",
      "orders.empty": "Бекітілген саны > 0 болатын позициялар жоқ. Бюджетті көбейтіңіз немесе тауарларды қолмен таңдаңыз.",
      "orders.delivery": "жеткізу {days} күн",
      "orders.cardMeta": "Позициялар: {items} · Дана: {qty} · Сомасы: <strong>{cost}</strong>",
      "orders.toggleBtn": "Тапсырыс құрамы",
      "orders.downloadCsv": "CSV жүктеу",
      "orders.th.sku": "Тауар коды",
      "orders.th.name": "Тауар",
      "orders.th.qty": "Саны",
      "orders.th.price": "Бағасы",
      "orders.th.sum": "Сомасы",
      "warnings.systemTitle": "Жүйелік және есептік ескертулер",
      "warnings.showMore": "Тағы көрсету",
      "warnings.showMoreCount": "Тағы көрсету ({total} ішінен {shown} көрсетілді)",
      "warnings.empty": "Ескертулер жоқ.",
      "warnings.qualityTitle": "Каталогтың проблемалық аймақтары",
      "warnings.noSupplierTitle": "Өзекті жеткізуші жоқ",
      "warnings.deficitTitle": "Жеткізуге дейінгі болмай қоймайтын тапшылық",
      "warnings.noSalesTitle": "Сатылымсыз позициялар / Өтімсіз тауар",
      "warnings.qualityEmpty": "Позициялар табылмады.",
      "warnings.qualityFirst": "{total} ішінен алғашқы {shown} көрсетілді",
      "warnings.level.dataset": "Деректер жинағы",
      "warnings.level.sku": "Тауар",
      "warnings.level.budget": "Бюджет",
      "warnings.level.manual": "Қолмен түзету",
      "upload.title": "CSV кестелер жинағын жүктеу",
      "upload.dropTitle": "CSV файлдарын осында сүйреп әкеліңіз немесе дискіден таңдаңыз",
      "upload.dropSub": "UTF-8, UTF-8 BOM және Windows-1251 кодтаулары, «,» немесе «;» бөлгіші қолданылады",
      "upload.strictDate": "Қалдықтар түсірілімінің күнін жоғарғы панельдегі есептеу күнімен салыстыру",
      "upload.strictDateHint": "Белгі қойылмаса, есептеу күні stocks.csv ішіндегі snapshot_date өрісінен автоматты алынады.",
      "upload.cancel": "Бас тарту",
      "upload.submit": "Тексеру және есептеу",
      "upload.reqBadge": "міндетті",
      "upload.optBadge": "қосымша",
      "upload.extraBadge": "қос. прайс",
      "upload.errNoFiles": "Кемінде 5 міндетті CSV файлын таңдаңыз.",
      "upload.success": "CSV жинағы сәтті жүктелді және есептелді ({skus} SKU).",
      "upload.errHeader": "CSV тексеру қателері табылды ({count}):",
      "upload.errFile": "Файл",
      "upload.errRow": "Жол",
      "upload.errCol": "Баған",
      "upload.errReason": "Себебі",
      "upload.errMore": "{count} қатенің алғашқы 50-і көрсетілді.",
      "err.http": "HTTP {status} қатесі",
      "err.init": "Қосымшаны іске қосу мүмкін болмады: {msg}",
      "err.loadPreset": "Жинақты жүктеу қатесі: {msg}",
      "err.recalc": "Қайта есептеу қатесі: {msg}",
    },
  };

  function loadSavedLang() {
    try {
      const saved = window.localStorage.getItem(LANG_STORAGE_KEY);
      return saved === "kz" ? "kz" : "ru";
    } catch (_err) {
      return "ru";
    }
  }

  function saveLang(lang) {
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, lang);
    } catch (_err) {
      // Игнорируем ограничения приватного режима браузера
    }
  }

  const state = {
    lang: loadSavedLang(),
    presets: [],
    sessionId: null,
    overview: null,
    activeTab: "planning",
    openDrawerSku: null,
    bannerState: null,
    planning: {
      page: 1,
      pageSize: 50,
      search: "",
      category: "",
      supplier: "",
      status: "",
      sortBy: "priority_rank",
      sortDir: "asc",
      items: [],
      total: 0,
      totalPages: 1,
    },
    prices: {
      page: 1,
      pageSize: 50,
      search: "",
      filter: "all",
      supplier: "",
      onlySelected: false,
      sortBy: "sku_code",
      sortDir: "asc",
      loaded: false,
    },
    ordersLoaded: false,
    warningsLoaded: false,
    warningsLimit: 40,
    selectedFiles: new Map(),
  };

  // ------------------------------------------------------------------
  // Вспомогательные функции локализации, форматирования и DOM
  // ------------------------------------------------------------------

  function $(id) {
    return document.getElementById(id);
  }

  function tr(key, vars) {
    const dict = I18N[state.lang] || I18N.ru;
    let text = dict[key] ?? I18N.ru[key] ?? key;
    if (vars) {
      for (const [k, v] of Object.entries(vars)) {
        text = text.replaceAll(`{${k}}`, String(v ?? ""));
      }
    }
    return text;
  }

  function withLang(url) {
    const sep = url.includes("?") ? "&" : "?";
    return `${url}${sep}lang=${encodeURIComponent(state.lang)}`;
  }

  function numberLocale() {
    return state.lang === "kz" ? "kk-KZ" : "ru-RU";
  }

  function escapeHtml(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtMoney(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) {
      return "—";
    }
    return (
      Number(val).toLocaleString(numberLocale(), {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }) + " ₸"
    );
  }

  function fmtInt(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) {
      return "—";
    }
    return Number(val).toLocaleString(numberLocale());
  }

  function fmtNum(val, digits = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) {
      return "—";
    }
    return Number(val).toLocaleString(numberLocale(), {
      minimumFractionDigits: 0,
      maximumFractionDigits: digits,
    });
  }

  function fmtDeltaBadge(delta, label) {
    if (!delta) {
      return "";
    }
    const amt = Number(delta.delta_amount);
    const pct = Number(delta.delta_pct);
    const sign = amt > 0 ? "+" : "";
    let cls = "badge-neutral";
    if (amt > 0.005) {
      cls = "badge-danger";
    } else if (amt < -0.005) {
      cls = "badge-success";
    }
    return `<span class="badge ${cls}" title="${escapeHtml(label)}">${escapeHtml(label)}: ${sign}${fmtMoney(amt)} (${sign}${fmtNum(pct, 1)}%)</span>`;
  }

  function showBanner(kind, htmlMessage, i18nMeta = null) {
    const el = $("alert-banner");
    el.className = `alert-banner ${kind}`;
    el.innerHTML = htmlMessage;
    el.classList.remove("hidden");
    state.bannerState = i18nMeta ? { kind, ...i18nMeta } : null;
  }

  function hideBanner() {
    $("alert-banner").classList.add("hidden");
    state.bannerState = null;
  }

  function applyStaticTranslations() {
    document.documentElement.lang = state.lang === "kz" ? "kk" : "ru";
    document.title = tr("doc.title");

    document.querySelectorAll(".lang-btn").forEach((btn) => {
      const active = btn.dataset.lang === state.lang;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    document.querySelectorAll("[data-i18n]").forEach((el) => {
      el.textContent = tr(el.dataset.i18n);
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      el.setAttribute("placeholder", tr(el.dataset.i18nPlaceholder));
    });
    document.querySelectorAll("[data-i18n-title]").forEach((el) => {
      el.setAttribute("title", tr(el.dataset.i18nTitle));
    });
    document.querySelectorAll("[data-i18n-aria]").forEach((el) => {
      el.setAttribute("aria-label", tr(el.dataset.i18nAria));
    });
  }

  async function apiJson(url, options) {
    const resp = await fetch(url, options);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const err = new Error(data.error || tr("err.http", { status: resp.status }));
      err.status = resp.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  // ------------------------------------------------------------------
  // Инициализация, переключение языка и обновление общей сводки
  // ------------------------------------------------------------------

  async function refreshPresetsSelect(selectedName) {
    const data = await apiJson(withLang("/api/presets"));
    state.presets = data.presets || [];
    const select = $("preset-select");
    select.innerHTML = state.presets
      .map(
        (p) =>
          `<option value="${escapeHtml(p.name)}">${escapeHtml(p.title)}</option>`
      )
      .join("");

    if (selectedName && state.presets.some((p) => p.name === selectedName)) {
      select.value = selectedName;
    } else {
      const defaultPreset = state.presets.some((p) => p.name === "demo_300")
        ? "demo_300"
        : (state.presets[0] && state.presets[0].name) || "control_3";
      select.value = defaultPreset;
    }
    return select.value;
  }

  async function init() {
    bindEvents();
    applyStaticTranslations();
    renderUploadChecklist();

    try {
      const defaultPreset = await refreshPresetsSelect(null);
      await loadPresetSession(defaultPreset);
    } catch (err) {
      showBanner("danger", escapeHtml(tr("err.init", { msg: err.message })));
    }
  }

  async function switchLanguage(newLang) {
    const normalized = newLang === "kz" ? "kz" : "ru";
    if (normalized === state.lang) {
      return;
    }

    // Сохраняем текущие значения формы параметров (включая ещё не отправленные правки пользователя)
    const savedForm = {
      calcDate: $("param-calc-date").value,
      historyDays: $("param-history-days").value,
      coveragePeriod: $("param-coverage-period").value,
      budget: $("param-budget").value,
      overstock: $("param-overstock").value,
      preserveManual: $("param-preserve-manual").checked,
    };
    const savedPreset = $("preset-select").value;
    const savedBanner = state.bannerState;

    state.lang = normalized;
    saveLang(normalized);
    applyStaticTranslations();
    renderUploadChecklist();

    try {
      await refreshPresetsSelect(savedPreset);
    } catch (_err) {
      // Если запрос списка пресетов не удался, сохраняем существующий список
    }

    if (state.sessionId) {
      try {
        const overview = await apiJson(
          withLang(`/api/sessions/${encodeURIComponent(state.sessionId)}/summary`)
        );
        applySessionOverview(overview, { resetFilters: false });

        // Восстанавливаем несохранённые значения инпутов формы
        if (savedForm.calcDate) $("param-calc-date").value = savedForm.calcDate;
        if (savedForm.historyDays !== "") $("param-history-days").value = savedForm.historyDays;
        if (savedForm.coveragePeriod !== "") $("param-coverage-period").value = savedForm.coveragePeriod;
        if (savedForm.budget !== "") $("param-budget").value = savedForm.budget;
        if (savedForm.overstock !== "") $("param-overstock").value = savedForm.overstock;
        $("param-preserve-manual").checked = savedForm.preserveManual;

        if (!overview.summary.budget_exceeded && savedBanner && savedBanner.key) {
          showBanner(savedBanner.kind, escapeHtml(tr(savedBanner.key, savedBanner.vars)), savedBanner);
        }

        await refreshActiveTab(true);
        if (state.openDrawerSku && !$("sku-drawer").classList.contains("hidden")) {
          await openSkuDrawer(state.openDrawerSku);
        }
      } catch (err) {
        showBanner("danger", escapeHtml(err.message));
      }
    }
  }

  async function loadPresetSession(presetName) {
    hideBanner();
    $("btn-load-preset").disabled = true;
    try {
      const data = await apiJson(withLang("/api/sessions/preset"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preset: presetName, lang: state.lang }),
      });
      applySessionOverview(data, { resetFilters: true });
      await refreshActiveTab(true);
    } catch (err) {
      showBanner("danger", escapeHtml(tr("err.loadPreset", { msg: err.message })));
    } finally {
      $("btn-load-preset").disabled = false;
    }
  }

  function applySessionOverview(overview, { resetFilters = false } = {}) {
    state.sessionId = overview.session_id;
    state.overview = overview;
    state.prices.loaded = false;
    state.ordersLoaded = false;
    state.warningsLoaded = false;

    const params = overview.params;
    $("param-calc-date").value = params.calc_date;
    $("param-history-days").value = params.history_days;
    $("param-coverage-period").value = params.coverage_period;
    $("param-budget").value = params.budget;
    $("param-overstock").value = params.overstock_days_threshold;
    $("param-preserve-manual").checked = Boolean(params.preserve_manual_edits);

    const summary = overview.summary;
    $("manual-count-hint").textContent = tr("params.manualCount", {
      count: fmtInt(summary.manual_edited_skus),
    });

    // Бейджи набора и тайминги
    const badges = [
      `<span class="badge badge-primary">${escapeHtml(tr("meta.dataset", { name: overview.dataset_name }))}</span>`,
      `<span class="badge badge-neutral">${escapeHtml(tr("meta.snapshot", { date: overview.snapshot_date }))}</span>`,
      overview.has_daily_stocks
        ? `<span class="badge badge-success">daily_stocks.csv ✓</span>`
        : `<span class="badge badge-warning">${escapeHtml(tr("meta.noDailyStocks"))}</span>`,
      overview.has_baseline_prices
        ? `<span class="badge badge-success">baseline_prices.csv ✓</span>`
        : `<span class="badge badge-neutral">${escapeHtml(tr("meta.noBaseline"))}</span>`,
      overview.has_purchase_invoices
        ? `<span class="badge badge-success">purchase_invoices.csv ✓</span>`
        : `<span class="badge badge-neutral">${escapeHtml(tr("meta.noInvoices"))}</span>`,
    ];
    $("dataset-badges").innerHTML = badges.join("");

    const t = overview.timings;
    const ms = tr("meta.ms");
    $("timings-bar").innerHTML = [
      `<span>${escapeHtml(tr("meta.loadTime"))}: <strong>${fmtNum(t.load_ms, 1)} ${ms}</strong></span>`,
      `<span>${escapeHtml(tr("meta.calcTime"))}: <strong>${fmtNum(t.calc_ms, 1)} ${ms}</strong></span>`,
      `<span>${escapeHtml(tr("meta.recalcTime"))}: <strong>${t.recalc_ms > 0 ? fmtNum(t.recalc_ms, 1) + " " + ms : "—"}</strong></span>`,
      `<span>${escapeHtml(tr("meta.exportTime"))}: <strong>${t.export_ms > 0 ? fmtNum(t.export_ms, 1) + " " + ms : "—"}</strong></span>`,
    ].join("");

    // Допущения MVP
    $("assumptions-list").innerHTML = (summary.assumptions || [])
      .map((a) => `<li>${escapeHtml(a)}</li>`)
      .join("");

    // Фасеты для фильтров
    populateFacetSelects(overview.facets, resetFilters);

    // KPI и предупреждение о бюджете
    renderKpiSummary(summary);

    // Кнопка скачивания ZIP
    $("btn-download-zip").href = withLang(
      `/api/sessions/${encodeURIComponent(state.sessionId)}/export/all.zip`
    );
  }

  function populateFacetSelects(facets, resetFilters) {
    const categories = (facets && facets.categories) || [];
    const suppliers = (facets && facets.suppliers) || [];

    const catSel = $("plan-filter-category");
    const prevCat = resetFilters ? "" : catSel.value;
    catSel.innerHTML =
      `<option value="">${escapeHtml(tr("filters.allCategories"))}</option>` +
      categories.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
    catSel.value = categories.includes(prevCat) ? prevCat : "";

    const supOptions =
      `<option value="">${escapeHtml(tr("filters.allSuppliers"))}</option>` +
      suppliers
        .map(
          (s) =>
            `<option value="${escapeHtml(s.supplier_code)}">${escapeHtml(
              tr("filters.supplierOption", {
                name: s.name,
                code: s.supplier_code,
                lead: s.lead_time_days,
              })
            )}</option>`
        )
        .join("");

    const planSup = $("plan-filter-supplier");
    const prevPlanSup = resetFilters ? "" : planSup.value;
    planSup.innerHTML = supOptions;
    planSup.value = suppliers.some((s) => s.supplier_code === prevPlanSup) ? prevPlanSup : "";

    const priceSup = $("price-filter-supplier");
    const prevPriceSup = resetFilters ? "" : priceSup.value;
    priceSup.innerHTML = supOptions;
    priceSup.value = suppliers.some((s) => s.supplier_code === prevPriceSup) ? prevPriceSup : "";

    if (resetFilters) {
      state.planning.page = 1;
      state.planning.search = "";
      state.planning.category = "";
      state.planning.supplier = "";
      state.planning.status = "";
      $("plan-search").value = "";
      $("plan-filter-status").value = "";
    }
  }

  function renderKpiSummary(summary) {
    $("kpi-active-skus").textContent = fmtInt(summary.active_skus);
    $("kpi-total-skus").textContent = tr("kpi.totalSkusSub", {
      total: fmtInt(summary.total_skus),
      inactive: fmtInt(summary.inactive_skus),
    });
    $("kpi-deficit-skus").textContent = fmtInt(summary.deficit_risk_skus);
    $("kpi-overstock-skus").textContent = fmtInt(summary.overstock_skus);
    $("kpi-no-sales-sub").textContent = tr("kpi.noSalesSub", {
      count: fmtInt(summary.no_sales_skus),
    });

    $("kpi-need-cost").textContent = fmtMoney(summary.total_need_cost);
    $("kpi-budget").textContent = fmtMoney(summary.budget);
    $("kpi-ordered-skus").textContent = tr("kpi.orderedSkusSub", {
      ordered: fmtInt(summary.ordered_skus),
      manual: fmtInt(summary.manual_edited_skus),
    });
    $("kpi-planned-cost").textContent = fmtMoney(summary.total_planned_cost);

    if (summary.budget_exceeded) {
      $("kpi-remaining-budget").innerHTML = `<span style="color:var(--danger);font-weight:700;">${escapeHtml(
        tr("kpi.budgetOverrunShort", { amount: fmtMoney(summary.budget_overrun_amount) })
      )}</span>`;
      showBanner(
        "danger",
        tr("kpi.budgetOverrunBanner", {
          planned: escapeHtml(fmtMoney(summary.total_planned_cost)),
          budget: escapeHtml(fmtMoney(summary.budget)),
          overrun: escapeHtml(fmtMoney(summary.budget_overrun_amount)),
        })
      );
    } else {
      $("kpi-remaining-budget").textContent = tr("kpi.remainingBudget", {
        amount: fmtMoney(summary.remaining_budget),
      });
      hideBanner();
    }

    $("kpi-unmet-cost").textContent = fmtMoney(summary.total_unmet_cost);
    $("kpi-unmet-details").textContent = tr("kpi.unmetDetails", {
      qty: fmtInt(summary.total_unmet_qty),
      budgetCount: fmtInt(summary.unmet_budget_skus),
      noSupCount: fmtInt(summary.no_supplier_skus),
    });

    if (summary.basket_diff !== null && summary.basket_diff !== undefined) {
      const sign = summary.basket_diff > 0 ? "+" : "";
      $("kpi-basket-diff").textContent = `${sign}${fmtMoney(summary.basket_diff)}`;
      $("kpi-basket-sub").textContent = tr("kpi.basketSub", {
        base: fmtMoney(summary.baseline_basket_cost),
        planned: fmtMoney(summary.matched_planned_cost),
        matched: fmtInt(summary.baseline_matched_skus),
        total: fmtInt(summary.baseline_total_ordered_skus),
      });
    } else {
      $("kpi-basket-diff").textContent = "—";
      $("kpi-basket-sub").textContent = tr("kpi.basketNone");
    }

    $("warnings-tab-badge").textContent = fmtInt((summary.warnings || []).length);
    $("manual-count-hint").textContent = tr("params.manualCount", {
      count: fmtInt(summary.manual_edited_skus),
    });
  }

  // ------------------------------------------------------------------
  // Вкладка 1: Таблица планирования закупок
  // ------------------------------------------------------------------

  async function loadPlanningTable() {
    if (!state.sessionId) {
      return;
    }
    const p = state.planning;
    const qs = new URLSearchParams({
      page: String(p.page),
      page_size: String(p.pageSize),
      search: p.search,
      category: p.category,
      supplier: p.supplier,
      status: p.status,
      sort_by: p.sortBy,
      sort_dir: p.sortDir,
      lang: state.lang,
    });
    const data = await apiJson(
      `/api/sessions/${encodeURIComponent(state.sessionId)}/items?${qs.toString()}`
    );
    p.items = data.items;
    p.total = data.total;
    p.page = data.page;
    p.totalPages = data.total_pages;

    renderPlanningTable();
    updateSortHeaders();
  }

  function rowHighlightClass(item) {
    if (!item.is_active) return "row-inactive";
    if (item.is_no_supplier) return "row-no-supplier";
    if (item.has_deficit_risk) return "row-deficit";
    if (item.unmet_qty > 0) return "row-unmet";
    if (item.is_overstock) return "row-overstock";
    return "";
  }

  function statusBadgeHtml(item) {
    const map = {
      ordered: "badge-success",
      deficit_risk: "badge-danger",
      unmet_budget: "badge-warning",
      partial_budget: "badge-warning",
      no_supplier: "badge-orange",
      overstock: "badge-purple",
      no_sales_overstock: "badge-purple",
      no_sales: "badge-neutral",
      no_order_needed: "badge-neutral",
      inactive: "badge-neutral",
    };
    const cls = map[item.status] || "badge-neutral";
    let html = `<span class="badge ${cls}">${escapeHtml(item.status_label)}</span>`;
    if (item.is_manual) {
      html += ` <span class="badge badge-primary">${escapeHtml(tr("row.manualBadge"))}</span>`;
    }
    if (item.has_deficit_risk && item.status !== "deficit_risk") {
      html += ` <span class="badge badge-danger">${escapeHtml(
        tr("row.deficitBadge", { days: fmtNum(item.deficit_days) })
      )}</span>`;
    }
    return html;
  }

  function renderPlanningRowCells(item) {
    const daysUnit = tr("row.daysUnit");
    const dayShort = tr("row.dayShort");
    const covTxt = item.coverage_days !== null ? `${fmtNum(item.coverage_days)} ${daysUnit}` : "—";
    const postCovTxt =
      item.post_delivery_coverage !== null
        ? tr("row.postCov", { days: fmtNum(item.post_delivery_coverage) })
        : "";
    const marginTxt = item.gross_margin_pct !== null ? `${fmtNum(item.gross_margin_pct, 1)}%` : "—";

    let supplierControl = `<span class="sku-meta">${escapeHtml(tr("row.noOffers"))}</span>`;
    if (item.is_active && item.active_offers && item.active_offers.length > 0) {
      const options = item.active_offers
        .map((off) => {
          const sel = off.supplier_code === item.supplier_code ? "selected" : "";
          const timelyMark = off.is_timely ? "" : " ⚠";
          return `<option value="${escapeHtml(off.supplier_code)}" ${sel}>${escapeHtml(off.supplier_name)} (${fmtNum(off.unit_price)} ₸, L=${off.lead_time_days}${dayShort}, ×${off.pack_multiple}${timelyMark})</option>`;
        })
        .join("");
      const prevDelta = item.price_analysis
        ? fmtDeltaBadge(item.price_analysis.vs_prev_offer, tr("row.priceTag"))
        : "";
      supplierControl = `
        <select class="supplier-select" data-action="change-supplier" data-sku="${escapeHtml(item.sku_code)}">
          ${options}
        </select>
        <div class="price-delta-line">${prevDelta}</div>
      `;
    }

    let qtyControl = `<span class="sku-meta">—</span>`;
    if (item.is_active && item.supplier_code) {
      const pack = item.pack_multiple || 1;
      qtyControl = `
        <div class="qty-editor">
          <div class="qty-input-row">
            <input type="number" class="qty-input" min="0" step="${pack}"
              value="${item.planned_qty}"
              data-sku="${escapeHtml(item.sku_code)}"
              data-pack="${pack}"
              data-orig="${item.planned_qty}"
              title="${escapeHtml(tr("row.packTitle", { pack, unit: item.unit }))}">
            <button type="button" class="btn btn-secondary btn-sm" data-action="apply-qty" data-sku="${escapeHtml(item.sku_code)}" title="${escapeHtml(tr("row.applyQtyTitle"))}">✓</button>
          </div>
          <span class="hint-text">${escapeHtml(tr("row.recPack", { rec: fmtInt(item.order_qty), pack }))}</span>
          <span class="inline-error hidden" data-error-for="${escapeHtml(item.sku_code)}"></span>
        </div>
      `;
    }

    const unmetLine =
      item.unmet_qty > 0
        ? `<div class="sku-meta" style="color:var(--warning);font-weight:600;">${escapeHtml(
            tr("row.unmetLine", { qty: fmtInt(item.unmet_qty), cost: fmtMoney(item.unmet_cost) })
          )}</div>`
        : "";

    return `
      <td>${item.priority_rank !== null ? `#${item.priority_rank}` : "—"}</td>
      <td>
        <div class="sku-title">${escapeHtml(item.name)}</div>
        <div class="sku-meta">${escapeHtml(item.sku_code)} · ${escapeHtml(item.category)}</div>
      </td>
      <td class="num">${fmtNum(item.available_qty)} ${escapeHtml(item.unit)}</td>
      <td class="num">${fmtNum(item.avg_daily_sales, 2)}</td>
      <td class="num">
        <div>${covTxt}</div>
        <div class="sku-meta">${escapeHtml(postCovTxt)}</div>
      </td>
      <td class="num">
        <div><strong>${fmtInt(item.order_qty)}</strong> ${escapeHtml(item.unit)}</div>
        <div class="sku-meta">${escapeHtml(tr("row.rawNeed", { val: fmtNum(item.raw_need, 1) }))}</div>
      </td>
      <td>${supplierControl}</td>
      <td class="num">
        <div>${item.unit_price !== null ? fmtMoney(item.unit_price) : "—"}</div>
        <div class="sku-meta">${escapeHtml(tr("row.retailMargin", { retail: fmtMoney(item.retail_price), margin: marginTxt }))}</div>
      </td>
      <td class="num">${qtyControl}</td>
      <td class="num">
        <div><strong>${fmtMoney(item.planned_cost)}</strong></div>
        ${unmetLine}
      </td>
      <td class="reason-cell">
        <div>${statusBadgeHtml(item)}</div>
        <div style="margin-top:4px;">${escapeHtml(item.recommendation_reason)}</div>
      </td>
      <td>
        <button type="button" class="btn btn-secondary btn-sm" data-action="open-details" data-sku="${escapeHtml(item.sku_code)}">${escapeHtml(tr("row.detailsBtn"))}</button>
      </td>
    `;
  }

  function renderPlanningTable() {
    const p = state.planning;
    const tbody = $("planning-tbody");
    if (!p.items.length) {
      tbody.innerHTML = `<tr><td colspan="12" style="text-align:center;padding:24px;color:var(--text-muted);">${escapeHtml(tr("plan.empty"))}</td></tr>`;
    } else {
      tbody.innerHTML = p.items
        .map(
          (item) =>
            `<tr data-sku-row="${escapeHtml(item.sku_code)}" class="${rowHighlightClass(item)}">${renderPlanningRowCells(item)}</tr>`
        )
        .join("");
    }

    const fromIdx = p.total === 0 ? 0 : (p.page - 1) * p.pageSize + 1;
    const toIdx = Math.min(p.total, p.page * p.pageSize);
    $("plan-total-info").textContent = tr("plan.totalInfo", {
      from: fmtInt(fromIdx),
      to: fmtInt(toIdx),
      total: fmtInt(p.total),
    });

    $("plan-pagination").innerHTML = `
      <div class="hint-text">${escapeHtml(tr("plan.pageInfo", { page: p.page, totalPages: p.totalPages, pageSize: p.pageSize }))}</div>
      <div class="pagination-buttons">
        <button type="button" class="btn btn-secondary btn-sm" id="plan-prev-page" ${p.page <= 1 ? "disabled" : ""}>${escapeHtml(tr("pager.prev"))}</button>
        <button type="button" class="btn btn-secondary btn-sm" id="plan-next-page" ${p.page >= p.totalPages ? "disabled" : ""}>${escapeHtml(tr("pager.next"))}</button>
      </div>
    `;

    $("plan-prev-page").addEventListener("click", () => {
      if (state.planning.page > 1) {
        state.planning.page -= 1;
        loadPlanningTable();
      }
    });
    $("plan-next-page").addEventListener("click", () => {
      if (state.planning.page < state.planning.totalPages) {
        state.planning.page += 1;
        loadPlanningTable();
      }
    });
  }

  function updateSortHeaders() {
    document.querySelectorAll("#planning-table th[data-sort]").forEach((th) => {
      th.classList.remove("sort-asc", "sort-desc");
      if (th.dataset.sort === state.planning.sortBy) {
        th.classList.add(state.planning.sortDir === "desc" ? "sort-desc" : "sort-asc");
      }
    });
  }

  async function submitManualPatch(skuCode, payload, rowEl) {
    if (!state.sessionId) return;
    try {
      const resp = await apiJson(
        withLang(`/api/sessions/${encodeURIComponent(state.sessionId)}/items/${encodeURIComponent(skuCode)}`),
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...payload, lang: state.lang }),
        }
      );

      // Локально обновляем только затронутую строку и KPI-сводку (не трогаем остальные строки)
      const updatedItem = resp.item;
      const idx = state.planning.items.findIndex((x) => x.sku_code === skuCode);
      if (idx !== -1) {
        state.planning.items[idx] = updatedItem;
      }
      if (rowEl) {
        rowEl.className = rowHighlightClass(updatedItem);
        rowEl.innerHTML = renderPlanningRowCells(updatedItem);
      }

      state.overview = resp;
      state.ordersLoaded = false;
      state.warningsLoaded = false;
      state.prices.loaded = false;
      renderKpiSummary(resp.summary);
    } catch (err) {
      const errEl = rowEl ? rowEl.querySelector(`[data-error-for="${CSS.escape(skuCode)}"]`) : null;
      const packHint =
        err.data && err.data.pack_multiple
          ? tr("row.packHintErr", { pack: err.data.pack_multiple })
          : "";
      const msg = `${err.message}${packHint}`;
      if (errEl) {
        errEl.textContent = msg;
        errEl.classList.remove("hidden");
      } else {
        showBanner("danger", escapeHtml(msg));
      }
      if (rowEl) {
        const input = rowEl.querySelector(".qty-input");
        if (input) {
          input.classList.add("is-invalid");
        }
      }
    }
  }

  // ------------------------------------------------------------------
  // Карточка деталей SKU (Drawer)
  // ------------------------------------------------------------------

  async function openSkuDrawer(skuCode) {
    if (!state.sessionId) return;
    state.openDrawerSku = skuCode;
    $("drawer-sku-code").textContent = skuCode;
    $("drawer-sku-name").textContent = tr("drawer.loadingTitle");
    $("drawer-body").innerHTML = `<p class="hint-text">${escapeHtml(tr("drawer.loadingBody"))}</p>`;
    $("drawer-backdrop").classList.remove("hidden");
    $("sku-drawer").classList.remove("hidden");

    try {
      const data = await apiJson(
        withLang(`/api/sessions/${encodeURIComponent(state.sessionId)}/items/${encodeURIComponent(skuCode)}`)
      );
      renderSkuDrawer(data);
    } catch (err) {
      $("drawer-body").innerHTML = `<div class="alert-banner danger">${escapeHtml(err.message)}</div>`;
    }
  }

  function closeSkuDrawer() {
    state.openDrawerSku = null;
    $("drawer-backdrop").classList.add("hidden");
    $("sku-drawer").classList.add("hidden");
  }

  function renderSkuDrawer(data) {
    const item = data.item;
    const daysUnit = tr("row.daysUnit");
    $("drawer-sku-code").textContent = `${item.sku_code} · ${item.category}`;
    $("drawer-sku-name").textContent = item.name;

    const stepsHtml = (data.formula_steps || [])
      .map(
        (s) => `
        <div class="formula-step">
          <div class="formula-step-title">${escapeHtml(s.title)}</div>
          <div class="formula-step-expr">${escapeHtml(s.formula)}</div>
          <div class="sku-meta">${escapeHtml(s.calculation)}</div>
          <div class="formula-step-res">${escapeHtml(s.result)}</div>
        </div>`
      )
      .join("");

    const activeOffersHtml =
      data.active_offers && data.active_offers.length
        ? `<table class="data-table">
            <thead>
              <tr>
                <th>${escapeHtml(tr("drawer.th.supplier"))}</th>
                <th class="num">${escapeHtml(tr("drawer.th.lead"))}</th>
                <th class="num">${escapeHtml(tr("drawer.th.price"))}</th>
                <th class="num">${escapeHtml(tr("drawer.th.pack"))}</th>
                <th class="num">${escapeHtml(tr("drawer.th.recOrder"))}</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              ${data.active_offers
                .map((off) => {
                  const selected = off.supplier_code === item.supplier_code;
                  const badges = [
                    fmtDeltaBadge(off.price_analysis.vs_prev_offer, tr("drawer.tagPrice")),
                    fmtDeltaBadge(off.price_analysis.vs_last_invoice, tr("drawer.tagInvoice")),
                    fmtDeltaBadge(off.price_analysis.vs_best_other_supplier, tr("drawer.tagMarket")),
                  ]
                    .filter(Boolean)
                    .join(" ");
                  return `
                    <tr>
                      <td>
                        <div><strong>${escapeHtml(off.supplier_name)}</strong> (${escapeHtml(off.supplier_code)})</div>
                        <div class="price-delta-line">${badges || `<span class="sku-meta">${escapeHtml(tr("drawer.noComparisons"))}</span>`}</div>
                      </td>
                      <td class="num">${off.lead_time_days} ${daysUnit} ${off.is_timely ? "" : `<span class="badge badge-danger">${escapeHtml(tr("drawer.late"))}</span>`}</td>
                      <td class="num">${fmtMoney(off.unit_price)}</td>
                      <td class="num">×${off.pack_multiple}</td>
                      <td class="num">${fmtInt(off.order_qty)} (${fmtMoney(off.order_cost)})</td>
                      <td>
                        ${
                          selected
                            ? `<span class="badge badge-primary">${escapeHtml(tr("drawer.selected"))}</span>`
                            : `<button type="button" class="btn btn-secondary btn-sm" data-drawer-select-sup="${escapeHtml(off.supplier_code)}" data-drawer-sku="${escapeHtml(item.sku_code)}">${escapeHtml(tr("drawer.selectBtn"))}</button>`
                        }
                      </td>
                    </tr>`;
                })
                .join("")}
            </tbody>
          </table>`
        : `<p class="hint-text">${escapeHtml(tr("drawer.noActiveOffers"))}</p>`;

    const excludedHtml =
      data.excluded_offers && data.excluded_offers.length
        ? `<ul class="assumptions-list" style="margin-left:16px;">
            ${data.excluded_offers
              .map(
                (eo) =>
                  `<li><strong>${escapeHtml(eo.supplier_name)}</strong> (${fmtMoney(eo.unit_price)}, ${escapeHtml(
                    tr("drawer.excludedItem", { date: eo.price_date })
                  )}): ${escapeHtml(eo.exclusion_reason)}</li>`
              )
              .join("")}
          </ul>`
        : `<p class="hint-text">${escapeHtml(tr("drawer.noExcludedOffers"))}</p>`;

    const priceHistHtml =
      data.price_history && data.price_history.length
        ? `<table class="data-table">
            <thead>
              <tr>
                <th>${escapeHtml(tr("drawer.th.priceDate"))}</th>
                <th>${escapeHtml(tr("drawer.th.supplier"))}</th>
                <th class="num">${escapeHtml(tr("drawer.th.price"))}</th>
                <th>${escapeHtml(tr("drawer.th.validTo"))}</th>
                <th>${escapeHtml(tr("drawer.th.source"))}</th>
              </tr>
            </thead>
            <tbody>
              ${data.price_history
                .map(
                  (h) => `
                  <tr>
                    <td>${escapeHtml(h.price_date)}</td>
                    <td>${escapeHtml(h.supplier_name)}</td>
                    <td class="num">${fmtMoney(h.unit_price)}</td>
                    <td>${escapeHtml(h.valid_to)} ${h.in_stock ? "" : `<span class="badge badge-danger">${escapeHtml(tr("drawer.outOfStock"))}</span>`}</td>
                    <td>${escapeHtml(h.source)}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>`
        : `<p class="hint-text">${escapeHtml(tr("drawer.emptyPriceHist"))}</p>`;

    const invHistHtml =
      data.invoice_history && data.invoice_history.length
        ? `<table class="data-table">
            <thead>
              <tr>
                <th>${escapeHtml(tr("drawer.th.date"))}</th>
                <th>${escapeHtml(tr("drawer.th.supplier"))}</th>
                <th class="num">${escapeHtml(tr("drawer.th.price"))}</th>
                <th class="num">${escapeHtml(tr("drawer.th.qty"))}</th>
                <th>${escapeHtml(tr("drawer.th.doc"))}</th>
              </tr>
            </thead>
            <tbody>
              ${data.invoice_history
                .map(
                  (inv) => `
                  <tr>
                    <td>${escapeHtml(inv.invoice_date)}</td>
                    <td>${escapeHtml(inv.supplier_name)}</td>
                    <td class="num">${fmtMoney(inv.unit_price)}</td>
                    <td class="num">${inv.qty !== null ? fmtNum(inv.qty) : "—"}</td>
                    <td>${escapeHtml(inv.invoice_no || "—")} ${inv.used_in_calc ? "" : `<span class="badge badge-neutral">${escapeHtml(tr("drawer.afterCalc"))}</span>`}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>`
        : `<p class="hint-text">${escapeHtml(tr("drawer.emptyInvHist"))}</p>`;

    $("drawer-body").innerHTML = `
      <div class="drawer-section">
        <div style="margin-bottom:8px;">${statusBadgeHtml(item)}</div>
        <p style="margin:0;color:var(--text-muted);">${escapeHtml(item.recommendation_reason)}</p>
      </div>
      <div class="drawer-section">
        <h3>${escapeHtml(tr("drawer.secFormula"))}</h3>
        ${stepsHtml}
      </div>
      <div class="drawer-section">
        <h3>${escapeHtml(tr("drawer.secActive", { count: (data.active_offers || []).length }))}</h3>
        ${activeOffersHtml}
      </div>
      <div class="drawer-section">
        <h3>${escapeHtml(tr("drawer.secExcluded", { count: (data.excluded_offers || []).length }))}</h3>
        ${excludedHtml}
      </div>
      <div class="drawer-section">
        <h3>${escapeHtml(tr("drawer.secPriceHist"))}</h3>
        ${priceHistHtml}
      </div>
      <div class="drawer-section">
        <h3>${escapeHtml(tr("drawer.secInvHist"))}</h3>
        ${invHistHtml}
      </div>
    `;

    $("drawer-body").querySelectorAll("[data-drawer-select-sup]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const sup = btn.dataset.drawerSelectSup;
        const sku = btn.dataset.drawerSku;
        const rowEl = document.querySelector(`tr[data-sku-row="${CSS.escape(sku)}"]`);
        await submitManualPatch(sku, { supplier_code: sup }, rowEl);
        await openSkuDrawer(sku);
      });
    });
  }

  // ------------------------------------------------------------------
  // Вкладка 2: Анализ закупочных цен
  // ------------------------------------------------------------------

  async function loadPriceAnalysis() {
    if (!state.sessionId) return;
    const p = state.prices;
    const qs = new URLSearchParams({
      page: String(p.page),
      page_size: String(p.pageSize),
      search: p.search,
      filter: p.filter,
      supplier: p.supplier,
      only_selected: p.onlySelected ? "1" : "0",
      sort_by: p.sortBy,
      sort_dir: p.sortDir,
      lang: state.lang,
    });
    const data = await apiJson(
      `/api/sessions/${encodeURIComponent(state.sessionId)}/price-analysis?${qs.toString()}`
    );
    p.loaded = true;
    renderPriceAnalysis(data);
  }

  function renderPriceCell(basePrice, delta, pct, subtitle) {
    if (basePrice === null || basePrice === undefined || delta === null || delta === undefined) {
      return `<span class="sku-meta">—</span>`;
    }
    const sign = delta > 0 ? "+" : "";
    let cls = "badge-neutral";
    if (delta > 0.005) cls = "badge-danger";
    else if (delta < -0.005) cls = "badge-success";

    return `
      <div><span class="badge ${cls}">${sign}${fmtMoney(delta)} (${sign}${fmtNum(pct, 1)}%)</span></div>
      <div class="sku-meta">${escapeHtml(tr("prices.basePrefix", { price: fmtMoney(basePrice) }))}${subtitle ? " · " + escapeHtml(subtitle) : ""}</div>
    `;
  }

  function renderPriceAnalysis(data) {
    const st = data.stats || {};
    $("price-stats-info").textContent = tr("prices.statsInfo", {
      total: fmtInt(data.total),
      all: fmtInt(st.total_rows),
      up: fmtInt(st.price_up_count),
      down: fmtInt(st.price_down_count),
      inv: fmtInt(st.with_invoice_count),
    });

    const tbody = $("price-tbody");
    if (!data.items || !data.items.length) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:24px;color:var(--text-muted);">${escapeHtml(tr("prices.empty"))}</td></tr>`;
    } else {
      tbody.innerHTML = data.items
        .map(
          (r) => `
          <tr>
            <td>
              <div class="sku-title">${escapeHtml(r.sku_name)}</div>
              <div class="sku-meta">${escapeHtml(r.sku_code)} · ${escapeHtml(r.category)}</div>
            </td>
            <td>
              <div>${escapeHtml(r.supplier_name)} ${r.is_selected ? `<span class="badge badge-primary">${escapeHtml(tr("drawer.selected"))}</span>` : ""}</div>
              <div class="sku-meta">${escapeHtml(r.supplier_code)}</div>
            </td>
            <td class="num">
              <div><strong>${fmtMoney(r.unit_price)}</strong></div>
              <div class="sku-meta">${escapeHtml(tr("prices.pricePrefix", { date: r.price_date }))}</div>
            </td>
            <td class="num">${renderPriceCell(r.prev_offer_price, r.prev_offer_delta, r.prev_offer_delta_pct, "")}</td>
            <td class="num">${renderPriceCell(r.last_invoice_price, r.last_invoice_delta, r.last_invoice_delta_pct, "")}</td>
            <td class="num">${renderPriceCell(r.best_other_price, r.best_other_delta, r.best_other_delta_pct, r.best_other_supplier)}</td>
          </tr>`
        )
        .join("");
    }

    $("price-pagination").innerHTML = `
      <div class="hint-text">${escapeHtml(tr("prices.pageInfo", { page: data.page, totalPages: data.total_pages }))}</div>
      <div class="pagination-buttons">
        <button type="button" class="btn btn-secondary btn-sm" id="price-prev-page" ${data.page <= 1 ? "disabled" : ""}>${escapeHtml(tr("pager.prev"))}</button>
        <button type="button" class="btn btn-secondary btn-sm" id="price-next-page" ${data.page >= data.total_pages ? "disabled" : ""}>${escapeHtml(tr("pager.next"))}</button>
      </div>
    `;
    $("price-prev-page").addEventListener("click", () => {
      if (state.prices.page > 1) {
        state.prices.page -= 1;
        loadPriceAnalysis();
      }
    });
    $("price-next-page").addEventListener("click", () => {
      if (state.prices.page < data.total_pages) {
        state.prices.page += 1;
        loadPriceAnalysis();
      }
    });
  }

  // ------------------------------------------------------------------
  // Вкладка 3: Черновики заказов
  // ------------------------------------------------------------------

  async function loadOrdersTab() {
    if (!state.sessionId) return;
    const data = await apiJson(
      withLang(`/api/sessions/${encodeURIComponent(state.sessionId)}/orders`)
    );
    state.ordersLoaded = true;

    $("btn-download-zip").href = data.zip_url;
    $("orders-summary-text").textContent = tr("orders.summaryText", {
      suppliers: fmtInt(data.total_suppliers),
      items: fmtInt(data.total_items),
      qty: fmtInt(data.total_qty),
      cost: fmtMoney(data.total_cost),
    });

    const container = $("orders-list");
    if (!data.orders || !data.orders.length) {
      container.innerHTML = `<p class="hint-text">${escapeHtml(tr("orders.empty"))}</p>`;
      return;
    }

    container.innerHTML = data.orders
      .map(
        (ord, idx) => `
        <div class="order-card">
          <div class="order-card-head">
            <div>
              <strong>${escapeHtml(ord.supplier_name)}</strong>
              <span class="sku-meta">(${escapeHtml(ord.supplier_code)} · ${escapeHtml(
                tr("orders.delivery", { days: ord.lead_time_days })
              )})</span>
              <div class="sku-meta">${tr("orders.cardMeta", {
                items: escapeHtml(fmtInt(ord.items_count)),
                qty: escapeHtml(fmtInt(ord.total_qty)),
                cost: escapeHtml(fmtMoney(ord.total_cost)),
              })}</div>
            </div>
            <div class="order-card-actions">
              <button type="button" class="btn btn-secondary btn-sm" data-toggle-order="${idx}">${escapeHtml(tr("orders.toggleBtn"))}</button>
              <a class="btn btn-primary btn-sm" href="${escapeHtml(ord.csv_url)}" download>${escapeHtml(tr("orders.downloadCsv"))}</a>
            </div>
          </div>
          <div class="order-card-body ${idx === 0 ? "" : "hidden"}" id="order-body-${idx}">
            <table class="data-table">
              <thead>
                <tr>
                  <th>${escapeHtml(tr("orders.th.sku"))}</th>
                  <th>${escapeHtml(tr("orders.th.name"))}</th>
                  <th class="num">${escapeHtml(tr("orders.th.qty"))}</th>
                  <th class="num">${escapeHtml(tr("orders.th.price"))}</th>
                  <th class="num">${escapeHtml(tr("orders.th.sum"))}</th>
                </tr>
              </thead>
              <tbody>
                ${ord.items
                  .map(
                    (it) => `
                    <tr>
                      <td>${escapeHtml(it.sku_code)}</td>
                      <td>${escapeHtml(it.name)} ${it.is_manual ? `<span class="badge badge-primary">${escapeHtml(tr("row.manualBadge"))}</span>` : ""}</td>
                      <td class="num">${fmtInt(it.planned_qty)} ${escapeHtml(it.unit)}</td>
                      <td class="num">${fmtMoney(it.unit_price)}</td>
                      <td class="num"><strong>${fmtMoney(it.planned_cost)}</strong></td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>`
      )
      .join("");

    container.querySelectorAll("[data-toggle-order]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = btn.dataset.toggleOrder;
        const body = $(`order-body-${idx}`);
        if (body) body.classList.toggle("hidden");
      });
    });
  }

  // ------------------------------------------------------------------
  // Вкладка 4: Предупреждения и качество данных
  // ------------------------------------------------------------------

  async function loadWarningsTab() {
    if (!state.sessionId || !state.overview) return;
    state.warningsLoaded = true;
    renderWarningsList();

    const sid = encodeURIComponent(state.sessionId);
    const [noSup, deficit, noSales] = await Promise.all([
      apiJson(withLang(`/api/sessions/${sid}/items?status=no_supplier&page=1&page_size=25`)),
      apiJson(withLang(`/api/sessions/${sid}/items?status=deficit_risk&page=1&page_size=25`)),
      apiJson(withLang(`/api/sessions/${sid}/items?status=no_sales&page=1&page_size=25`)),
    ]);

    renderQualityList("quality-no-supplier", noSup.items, noSup.total);
    renderQualityList("quality-deficit", deficit.items, deficit.total);
    renderQualityList("quality-no-sales", noSales.items, noSales.total);
  }

  function renderWarningsList() {
    const warnings = (state.overview && state.overview.summary.warnings) || [];
    const container = $("warnings-list");
    if (!warnings.length) {
      container.innerHTML = `<p class="hint-text">${escapeHtml(tr("warnings.empty"))}</p>`;
      $("warnings-more-wrap").classList.add("hidden");
      return;
    }

    const slice = warnings.slice(0, state.warningsLimit);
    container.innerHTML = slice
      .map((w) => {
        const levelLabel = tr(`warnings.level.${w.level}`) || w.level;
        return `
        <div class="warning-item level-${escapeHtml(w.level)}">
          <div>
            <span class="badge badge-neutral">${escapeHtml(levelLabel)}</span>
            ${w.sku_code ? `<button type="button" class="btn btn-ghost btn-sm" data-open-sku="${escapeHtml(w.sku_code)}">${escapeHtml(w.sku_code)}</button>` : ""}
          </div>
          <div style="margin-top:4px;">${escapeHtml(w.message)}</div>
        </div>`;
      })
      .join("");

    container.querySelectorAll("[data-open-sku]").forEach((btn) => {
      btn.addEventListener("click", () => openSkuDrawer(btn.dataset.openSku));
    });

    if (warnings.length > state.warningsLimit) {
      $("warnings-more-wrap").classList.remove("hidden");
      $("btn-warnings-more").textContent = tr("warnings.showMoreCount", {
        shown: slice.length,
        total: warnings.length,
      });
    } else {
      $("warnings-more-wrap").classList.add("hidden");
    }
  }

  function renderQualityList(containerId, items, total) {
    const el = $(containerId);
    if (!items || !items.length) {
      el.innerHTML = `<div class="hint-text">${escapeHtml(tr("warnings.qualityEmpty"))}</div>`;
      return;
    }
    const rowsHtml = items
      .map(
        (it) => `
        <div class="quality-row">
          <div>
            <strong>${escapeHtml(it.name)}</strong>
            <div class="sku-meta">${escapeHtml(it.sku_code)} · ${escapeHtml(it.status_label)}</div>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-quality-sku="${escapeHtml(it.sku_code)}">${escapeHtml(tr("row.detailsBtn"))}</button>
        </div>`
      )
      .join("");
    const extra =
      total > items.length
        ? `<div class="hint-text">${escapeHtml(
            tr("warnings.qualityFirst", { shown: items.length, total })
          )}</div>`
        : "";
    el.innerHTML = rowsHtml + extra;
    el.querySelectorAll("[data-quality-sku]").forEach((btn) => {
      btn.addEventListener("click", () => openSkuDrawer(btn.dataset.qualitySku));
    });
  }

  // ------------------------------------------------------------------
  // Загрузка пользовательских CSV
  // ------------------------------------------------------------------

  function openUploadModal() {
    $("upload-errors").classList.add("hidden");
    $("upload-errors").innerHTML = "";
    $("upload-modal").classList.remove("hidden");
  }

  function closeUploadModal() {
    $("upload-modal").classList.add("hidden");
  }

  function addSelectedFiles(fileList) {
    for (const file of fileList) {
      state.selectedFiles.set(file.name.toLowerCase(), file);
    }
    renderUploadChecklist();
  }

  function renderUploadChecklist() {
    const el = $("upload-checklist");
    const items = [...REQUIRED_FILES, ...OPTIONAL_FILES].map((fname) => {
      const loaded = state.selectedFiles.has(fname);
      const isReq = REQUIRED_FILES.includes(fname);
      return `
        <div class="file-check-item ${loaded ? "loaded" : ""}">
          <span>${escapeHtml(fname)}</span>
          <span>${loaded ? "✓" : escapeHtml(isReq ? tr("upload.reqBadge") : tr("upload.optBadge"))}</span>
        </div>`;
    });
    const extraOffers = Array.from(state.selectedFiles.keys()).filter(
      (n) => n.startsWith("supplier_offers") && n !== "supplier_offers.csv"
    );
    for (const extra of extraOffers) {
      items.push(
        `<div class="file-check-item loaded"><span>${escapeHtml(extra)}</span><span>${escapeHtml(tr("upload.extraBadge"))}</span></div>`
      );
    }
    el.innerHTML = items.join("");
  }

  async function submitUploadForm(ev) {
    ev.preventDefault();
    if (state.selectedFiles.size === 0) {
      $("upload-errors").classList.remove("hidden");
      $("upload-errors").textContent = tr("upload.errNoFiles");
      return;
    }

    const formData = new FormData();
    for (const [, file] of state.selectedFiles.entries()) {
      formData.append(file.name, file, file.name);
    }
    if ($("upload-strict-date").checked && $("param-calc-date").value) {
      formData.append("calc_date", $("param-calc-date").value);
    }
    formData.append("history_days", $("param-history-days").value || "30");
    formData.append("coverage_period", $("param-coverage-period").value || "4");
    formData.append("budget", $("param-budget").value || "0");
    formData.append("overstock_days_threshold", $("param-overstock").value || "30");
    formData.append("lang", state.lang);

    $("btn-submit-upload").disabled = true;
    $("upload-errors").classList.add("hidden");

    try {
      const data = await apiJson(withLang("/api/sessions/upload"), {
        method: "POST",
        body: formData,
      });
      closeUploadModal();
      applySessionOverview(data, { resetFilters: true });
      await refreshActiveTab(true);
      const vars = { skus: fmtInt(data.summary.total_skus) };
      showBanner("success", escapeHtml(tr("upload.success", vars)), {
        key: "upload.success",
        vars,
      });
    } catch (err) {
      const box = $("upload-errors");
      box.classList.remove("hidden");
      if (err.data && Array.isArray(err.data.issues) && err.data.issues.length) {
        const rows = err.data.issues
          .slice(0, 50)
          .map(
            (iss) =>
              `<tr>
                <td>${escapeHtml(iss.file)}</td>
                <td>${iss.row !== null && iss.row !== undefined ? iss.row : "—"}</td>
                <td>${escapeHtml(iss.column || "—")}</td>
                <td>${escapeHtml(iss.message)}</td>
              </tr>`
          )
          .join("");
        const more =
          err.data.issues.length > 50
            ? `<div style="margin-top:6px;">${escapeHtml(tr("upload.errMore", { count: err.data.issues.length }))}</div>`
            : "";
        box.innerHTML = `
          <div><strong>${escapeHtml(tr("upload.errHeader", { count: err.data.issues.length }))}</strong></div>
          <table class="data-table" style="margin-top:6px;background:#fff;">
            <thead>
              <tr>
                <th>${escapeHtml(tr("upload.errFile"))}</th>
                <th>${escapeHtml(tr("upload.errRow"))}</th>
                <th>${escapeHtml(tr("upload.errCol"))}</th>
                <th>${escapeHtml(tr("upload.errReason"))}</th>
              </tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>
          ${more}
        `;
      } else {
        box.textContent = err.message;
      }
    } finally {
      $("btn-submit-upload").disabled = false;
    }
  }

  // ------------------------------------------------------------------
  // Переключение вкладок и обработчики событий
  // ------------------------------------------------------------------

  async function refreshActiveTab(force = false) {
    if (state.activeTab === "planning") {
      await loadPlanningTable();
    } else if (state.activeTab === "prices" && (force || !state.prices.loaded)) {
      await loadPriceAnalysis();
    } else if (state.activeTab === "orders" && (force || !state.ordersLoaded)) {
      await loadOrdersTab();
    } else if (state.activeTab === "warnings" && (force || !state.warningsLoaded)) {
      await loadWarningsTab();
    }
  }

  function bindEvents() {
    document.querySelectorAll(".lang-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchLanguage(btn.dataset.lang);
      });
    });

    $("btn-load-preset").addEventListener("click", () => {
      loadPresetSession($("preset-select").value);
    });
    $("preset-select").addEventListener("change", () => {
      loadPresetSession($("preset-select").value);
    });

    $("params-form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!state.sessionId) return;
      $("btn-recalculate").disabled = true;
      try {
        const data = await apiJson(
          withLang(`/api/sessions/${encodeURIComponent(state.sessionId)}/recalculate`),
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              calc_date: $("param-calc-date").value,
              history_days: Number($("param-history-days").value),
              coverage_period: Number($("param-coverage-period").value),
              budget: Number($("param-budget").value),
              overstock_days_threshold: Number($("param-overstock").value),
              preserve_manual_edits: $("param-preserve-manual").checked,
              lang: state.lang,
            }),
          }
        );
        applySessionOverview(data, { resetFilters: false });
        await refreshActiveTab(true);
      } catch (err) {
        showBanner("danger", escapeHtml(tr("err.recalc", { msg: err.message })));
      } finally {
        $("btn-recalculate").disabled = false;
      }
    });

    // Вкладки
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const tab = btn.dataset.tab;
        state.activeTab = tab;
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
        document.querySelectorAll(".tab-panel").forEach((panel) => {
          panel.classList.toggle("active", panel.id === `tab-${tab}`);
        });
        await refreshActiveTab(false);
      });
    });

    // Фильтры планирования
    let searchTimer = null;
    $("plan-search").addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.planning.search = $("plan-search").value.trim();
        state.planning.page = 1;
        loadPlanningTable();
      }, 220);
    });

    $("plan-filter-category").addEventListener("change", () => {
      state.planning.category = $("plan-filter-category").value;
      state.planning.page = 1;
      loadPlanningTable();
    });
    $("plan-filter-supplier").addEventListener("change", () => {
      state.planning.supplier = $("plan-filter-supplier").value;
      state.planning.page = 1;
      loadPlanningTable();
    });
    $("plan-filter-status").addEventListener("change", () => {
      state.planning.status = $("plan-filter-status").value;
      state.planning.page = 1;
      loadPlanningTable();
    });
    $("plan-reset-filters").addEventListener("click", () => {
      state.planning.search = "";
      state.planning.category = "";
      state.planning.supplier = "";
      state.planning.status = "";
      state.planning.page = 1;
      $("plan-search").value = "";
      $("plan-filter-category").value = "";
      $("plan-filter-supplier").value = "";
      $("plan-filter-status").value = "";
      loadPlanningTable();
    });

    // Сортировка таблицы планирования
    document.querySelectorAll("#planning-table th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const col = th.dataset.sort;
        if (state.planning.sortBy === col) {
          state.planning.sortDir = state.planning.sortDir === "asc" ? "desc" : "asc";
        } else {
          state.planning.sortBy = col;
          state.planning.sortDir = "asc";
        }
        state.planning.page = 1;
        loadPlanningTable();
      });
    });

    // Делегирование событий таблицы планирования
    const tbody = $("planning-tbody");
    tbody.addEventListener("change", (ev) => {
      const sel = ev.target.closest('select[data-action="change-supplier"]');
      if (sel) {
        const rowEl = sel.closest("tr");
        submitManualPatch(sel.dataset.sku, { supplier_code: sel.value }, rowEl);
      }
    });

    tbody.addEventListener("click", (ev) => {
      const detailBtn = ev.target.closest('button[data-action="open-details"]');
      if (detailBtn) {
        openSkuDrawer(detailBtn.dataset.sku);
        return;
      }
      const applyBtn = ev.target.closest('button[data-action="apply-qty"]');
      if (applyBtn) {
        const rowEl = applyBtn.closest("tr");
        const input = rowEl.querySelector(".qty-input");
        handleQtySubmit(input, rowEl);
      }
    });

    tbody.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" && ev.target.classList.contains("qty-input")) {
        ev.preventDefault();
        const rowEl = ev.target.closest("tr");
        handleQtySubmit(ev.target, rowEl);
      }
    });

    // Фильтры анализа цен
    let priceSearchTimer = null;
    $("price-search").addEventListener("input", () => {
      clearTimeout(priceSearchTimer);
      priceSearchTimer = setTimeout(() => {
        state.prices.search = $("price-search").value.trim();
        state.prices.page = 1;
        loadPriceAnalysis();
      }, 220);
    });
    $("price-filter-mode").addEventListener("change", () => {
      state.prices.filter = $("price-filter-mode").value;
      state.prices.page = 1;
      loadPriceAnalysis();
    });
    $("price-filter-supplier").addEventListener("change", () => {
      state.prices.supplier = $("price-filter-supplier").value;
      state.prices.page = 1;
      loadPriceAnalysis();
    });
    $("price-only-selected").addEventListener("change", () => {
      state.prices.onlySelected = $("price-only-selected").checked;
      state.prices.page = 1;
      loadPriceAnalysis();
    });

    document.querySelectorAll("#price-table th[data-price-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const col = th.dataset.priceSort;
        if (state.prices.sortBy === col) {
          state.prices.sortDir = state.prices.sortDir === "asc" ? "desc" : "asc";
        } else {
          state.prices.sortBy = col;
          state.prices.sortDir = "asc";
        }
        state.prices.page = 1;
        loadPriceAnalysis();
      });
    });

    // Кнопка расширения списка предупреждений
    $("btn-warnings-more").addEventListener("click", () => {
      state.warningsLimit += 50;
      renderWarningsList();
    });

    // Drawer
    $("btn-close-drawer").addEventListener("click", closeSkuDrawer);
    $("drawer-backdrop").addEventListener("click", closeSkuDrawer);
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        closeSkuDrawer();
        closeUploadModal();
      }
    });

    // Модальное окно загрузки CSV
    $("btn-open-upload").addEventListener("click", openUploadModal);
    $("btn-close-upload").addEventListener("click", closeUploadModal);
    $("btn-cancel-upload").addEventListener("click", closeUploadModal);
    $("upload-modal-backdrop").addEventListener("click", closeUploadModal);
    $("upload-file-input").addEventListener("change", (ev) => {
      addSelectedFiles(ev.target.files);
    });
    const dropZone = $("drop-zone");
    dropZone.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      dropZone.classList.add("drag-over");
    });
    dropZone.addEventListener("dragleave", () => {
      dropZone.classList.remove("drag-over");
    });
    dropZone.addEventListener("drop", (ev) => {
      ev.preventDefault();
      dropZone.classList.remove("drag-over");
      if (ev.dataTransfer && ev.dataTransfer.files) {
        addSelectedFiles(ev.dataTransfer.files);
      }
    });
    $("upload-form").addEventListener("submit", submitUploadForm);
  }

  function handleQtySubmit(input, rowEl) {
    if (!input || !rowEl) return;
    const sku = input.dataset.sku;
    const pack = Number(input.dataset.pack || 1);
    const errEl = rowEl.querySelector(`[data-error-for="${CSS.escape(sku)}"]`);
    const raw = input.value.trim();
    const parsed = Number(raw);

    if (raw === "" || !Number.isInteger(parsed) || parsed < 0) {
      input.classList.add("is-invalid");
      if (errEl) {
        errEl.textContent = tr("row.errInt");
        errEl.classList.remove("hidden");
      }
      return;
    }
    if (parsed % pack !== 0) {
      input.classList.add("is-invalid");
      if (errEl) {
        errEl.textContent = tr("row.errPack", { pack });
        errEl.classList.remove("hidden");
      }
      return;
    }

    input.classList.remove("is-invalid");
    if (errEl) errEl.classList.add("hidden");
    submitManualPatch(sku, { planned_qty: parsed }, rowEl);
  }

  document.addEventListener("DOMContentLoaded", init);
})();

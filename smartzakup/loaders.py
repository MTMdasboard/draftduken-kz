"""Чтение, нормализация и строгая валидация входных CSV-таблиц SmartZakup KZ."""

from __future__ import annotations

import csv
import io
import math
from datetime import date
from pathlib import Path
from typing import Mapping, Sequence

from .i18n import t
from .models import (
    BaselinePrice,
    DailyStockRecord,
    Dataset,
    Product,
    PurchaseInvoice,
    SaleRecord,
    StockRecord,
    Supplier,
    SupplierOffer,
    ValidationError,
    ValidationIssue,
    WarningMessage,
)

REQUIRED_FILES: tuple[str, ...] = (
    "products.csv",
    "sales.csv",
    "stocks.csv",
    "suppliers.csv",
    "supplier_offers.csv",
)

OPTIONAL_FILES: tuple[str, ...] = (
    "daily_stocks.csv",
    "baseline_prices.csv",
    "purchase_invoices.csv",
)

_TRUE_VALUES = {"1", "true", "да", "иә"}
_FALSE_VALUES = {"0", "false", "нет", "жоқ"}


def _normalize_filename(name: str) -> str:
    """Приводит имя файла к нижнему регистру и добавляет .csv при отсутствии."""
    base = Path(name).name.strip().lower()
    if base and not base.endswith(".csv"):
        base = f"{base}.csv"
    return base


def _decode_content(
    raw: bytes | str,
    filename: str,
    issues: list[ValidationIssue],
    *,
    lang: str = "ru",
) -> str | None:
    """Декодирует содержимое CSV с автоопределением UTF-8-BOM, UTF-8 и Windows-1251."""
    if isinstance(raw, str):
        return raw.lstrip("\ufeff")
    if raw.startswith(b"\xef\xbb\xbf"):
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            issues.append(
                ValidationIssue(
                    file=filename,
                    row=None,
                    column=None,
                    message=t("val.bom_decode", lang),
                )
            )
            return None
    for encoding in ("utf-8", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    issues.append(
        ValidationIssue(
            file=filename,
            row=None,
            column=None,
            message=t("val.encoding_unsupported", lang),
        )
    )
    return None


def _detect_delimiter(text: str) -> str:
    """Определяет разделитель столбцов (',' или ';') по первой непустой строке заголовка."""
    first_line = ""
    for line in text.splitlines():
        if line.strip():
            first_line = line
            break
    if not first_line:
        return ","

    # Подсчитываем запятые и точки с запятой вне кавычек
    in_quotes = False
    commas = 0
    semicolons = 0
    i = 0
    n = len(first_line)
    while i < n:
        ch = first_line[i]
        if ch == '"':
            if in_quotes and i + 1 < n and first_line[i + 1] == '"':
                i += 2
                continue
            in_quotes = not in_quotes
        elif not in_quotes:
            if ch == ",":
                commas += 1
            elif ch == ";":
                semicolons += 1
        i += 1
    return ";" if semicolons > commas else ","


def _read_csv_table(
    raw: bytes | str,
    filename: str,
    required_columns: tuple[str, ...],
    issues: list[ValidationIssue],
    *,
    lang: str = "ru",
) -> tuple[dict[str, int], list[tuple[int, list[str]]]] | None:
    """Парсит CSV-таблицу, проверяет заголовки и возвращает индекс столбцов и строки данных."""
    text = _decode_content(raw, filename, issues, lang=lang)
    if text is None:
        return None

    delimiter = _detect_delimiter(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)

    header_row: list[str] | None = None
    header_row_num = 1
    rows: list[tuple[int, list[str]]] = []

    for row_num, row in enumerate(reader, start=1):
        # Пропускаем полностью пустые строки
        if not row or all(cell.strip() == "" for cell in row):
            continue
        if header_row is None:
            header_row = row
            header_row_num = row_num
        else:
            rows.append((row_num, row))

    if header_row is None:
        issues.append(
            ValidationIssue(
                file=filename,
                row=1,
                column=None,
                message=t("val.empty_file", lang),
            )
        )
        return None

    col_index: dict[str, int] = {}
    duplicate_cols: set[str] = set()
    for idx, col_name in enumerate(header_row):
        norm = col_name.strip().lower()
        if not norm:
            continue
        if norm in col_index:
            duplicate_cols.add(norm)
        else:
            col_index[norm] = idx

    missing = [col for col in required_columns if col not in col_index]
    if missing:
        for col in missing:
            issues.append(
                ValidationIssue(
                    file=filename,
                    row=header_row_num,
                    column=col,
                    message=t("val.missing_col", lang, col=col),
                )
            )
        return None

    for dup_col in sorted(duplicate_cols):
        if dup_col in required_columns:
            issues.append(
                ValidationIssue(
                    file=filename,
                    row=header_row_num,
                    column=dup_col,
                    message=t("val.duplicate_col", lang, col=dup_col),
                )
            )
            return None

    return col_index, rows


def _get_cell(row: list[str], col_index: dict[str, int], col: str) -> str:
    """Безопасно извлекает строковое значение ячейки по имени столбца."""
    idx = col_index.get(col)
    if idx is None or idx >= len(row):
        return ""
    return row[idx].strip()


def _parse_date_cached(
    raw: str,
    cache: dict[str, date],
    filename: str,
    row_num: int,
    column: str,
    issues: list[ValidationIssue],
    *,
    required: bool = True,
    lang: str = "ru",
) -> date | None:
    """Парсит дату строго в формате YYYY-MM-DD с кэшированием уже проверенных строк."""
    if not raw:
        if required:
            issues.append(
                ValidationIssue(filename, row_num, column, t("val.empty_date", lang))
            )
        return None

    cached = cache.get(raw)
    if cached is not None:
        return cached

    if len(raw) != 10 or raw[4] != "-" or raw[7] != "-":
        issues.append(
            ValidationIssue(
                filename,
                row_num,
                column,
                t("val.invalid_date_format", lang, raw=raw),
            )
        )
        return None
    if not (raw[:4].isdigit() and raw[5:7].isdigit() and raw[8:10].isdigit()):
        issues.append(
            ValidationIssue(
                filename,
                row_num,
                column,
                t("val.invalid_date_format", lang, raw=raw),
            )
        )
        return None
    try:
        parsed = date.fromisoformat(raw)
    except ValueError:
        issues.append(
            ValidationIssue(
                filename,
                row_num,
                column,
                t("val.nonexistent_date", lang, raw=raw),
            )
        )
        return None

    cache[raw] = parsed
    return parsed


def _parse_decimal(
    raw: str,
    filename: str,
    row_num: int,
    column: str,
    issues: list[ValidationIssue],
    *,
    required: bool = True,
    default: float | None = 0.0,
    min_value: float | None = None,
    strict_positive: bool = False,
    lang: str = "ru",
) -> float | None:
    """Парсит десятичное число ('.' или одиночная ',') с проверкой ограничений."""
    if not raw:
        if required:
            issues.append(
                ValidationIssue(filename, row_num, column, t("val.empty_decimal", lang))
            )
            return None
        return default

    normalized = raw
    if "," in normalized and "." not in normalized and normalized.count(",") == 1:
        normalized = normalized.replace(",", ".")

    # Отклоняем подчёркивания, поддерживаемые float() в Python (например, '1_000')
    if "_" in normalized:
        issues.append(
            ValidationIssue(filename, row_num, column, t("val.invalid_number", lang, raw=raw))
        )
        return None

    try:
        value = float(normalized)
    except ValueError:
        issues.append(
            ValidationIssue(filename, row_num, column, t("val.invalid_number", lang, raw=raw))
        )
        return None

    if not math.isfinite(value):
        issues.append(
            ValidationIssue(filename, row_num, column, t("val.nonfinite_number", lang, raw=raw))
        )
        return None

    if strict_positive and value <= 0:
        issues.append(
            ValidationIssue(filename, row_num, column, t("val.strict_positive", lang, raw=raw))
        )
        return None
    if min_value is not None and value < min_value:
        issues.append(
            ValidationIssue(
                filename,
                row_num,
                column,
                t("val.min_value_decimal", lang, min_value=f"{min_value:g}", raw=raw),
            )
        )
        return None
    return value


def _parse_int(
    raw: str,
    filename: str,
    row_num: int,
    column: str,
    issues: list[ValidationIssue],
    *,
    required: bool = True,
    default: int = 0,
    min_value: int | None = None,
    lang: str = "ru",
) -> int | None:
    """Парсит строго целое число с проверкой нижней границы."""
    if not raw:
        if required:
            issues.append(
                ValidationIssue(filename, row_num, column, t("val.empty_int", lang))
            )
            return None
        return default

    # Проверяем, что строка состоит только из необязательного знака и цифр
    digits = raw[1:] if raw[0] in ("+", "-") else raw
    if not digits.isdigit() or not digits.isascii():
        issues.append(
            ValidationIssue(
                filename,
                row_num,
                column,
                t("val.expected_int", lang, raw=raw),
            )
        )
        return None

    value = int(raw)
    if min_value is not None and value < min_value:
        issues.append(
            ValidationIssue(
                filename,
                row_num,
                column,
                t("val.min_value_int", lang, min_value=min_value, value=value),
            )
        )
        return None
    return value


def _parse_bool(
    raw: str,
    filename: str,
    row_num: int,
    column: str,
    issues: list[ValidationIssue],
    *,
    default: bool = True,
    lang: str = "ru",
) -> bool:
    """Парсит логическое поле (1/0, true/false, да/нет, иә/жоқ)."""
    if not raw:
        return default
    low = raw.lower()
    if low in _TRUE_VALUES:
        return True
    if low in _FALSE_VALUES:
        return False
    issues.append(
        ValidationIssue(
            filename,
            row_num,
            column,
            t("val.invalid_bool", lang, raw=raw),
        )
    )
    return default


def load_dataset(
    files: Mapping[str, bytes | str],
    *,
    calc_date: date | None = None,
    extra_offer_files: Sequence[tuple[str, bytes | str]] | Mapping[str, bytes | str] | None = None,
    dataset_name: str = "uploaded",
    lang: str = "ru",
) -> Dataset:
    """Загружает, нормализует и валидирует комплект CSV-таблиц.

    При наличии критических ошибок выбрасывает ValidationError со списком
    всех обнаруженных проблем (файл, строка, столбец, причина).
    """
    normalized_files: dict[str, bytes | str] = {}
    for raw_name, content in files.items():
        norm_name = _normalize_filename(raw_name)
        normalized_files[norm_name] = content

    issues: list[ValidationIssue] = []
    warnings: list[WarningMessage] = []
    date_cache: dict[str, date] = {}

    for req_file in REQUIRED_FILES:
        if req_file not in normalized_files:
            issues.append(
                ValidationIssue(
                    file=req_file,
                    row=None,
                    column=None,
                    message=t("val.missing_required_file", lang, file=req_file),
                )
            )

    if issues:
        raise ValidationError(issues, lang=lang)

    # 1. products.csv
    products: dict[str, Product] = {}
    seen_product_skus: set[str] = set()
    parsed_products = _read_csv_table(
        normalized_files["products.csv"],
        "products.csv",
        ("sku_code", "name", "category", "unit", "retail_price"),
        issues,
        lang=lang,
    )
    if parsed_products is not None:
        cols, rows = parsed_products
        for row_num, row in rows:
            sku = _get_cell(row, cols, "sku_code")
            name = _get_cell(row, cols, "name")
            category = _get_cell(row, cols, "category")
            unit = _get_cell(row, cols, "unit")
            retail_raw = _get_cell(row, cols, "retail_price")
            active_raw = _get_cell(row, cols, "is_active")
            safety_raw = _get_cell(row, cols, "safety_stock_days")

            row_ok = True
            if not sku:
                issues.append(ValidationIssue("products.csv", row_num, "sku_code", t("val.empty_sku_code", lang)))
                row_ok = False
            elif sku in seen_product_skus:
                issues.append(
                    ValidationIssue("products.csv", row_num, "sku_code", t("val.duplicate_sku", lang, sku=sku))
                )
                row_ok = False
            else:
                seen_product_skus.add(sku)
            if not name:
                issues.append(ValidationIssue("products.csv", row_num, "name", t("val.empty_product_name", lang)))
                row_ok = False
            if not category:
                issues.append(ValidationIssue("products.csv", row_num, "category", t("val.empty_category", lang)))
                row_ok = False
            if not unit:
                issues.append(ValidationIssue("products.csv", row_num, "unit", t("val.empty_unit", lang)))
                row_ok = False

            retail_price = _parse_decimal(
                retail_raw, "products.csv", row_num, "retail_price", issues, required=True, min_value=0.0, lang=lang
            )
            is_active = _parse_bool(active_raw, "products.csv", row_num, "is_active", issues, default=True, lang=lang)
            safety_days = _parse_decimal(
                safety_raw,
                "products.csv",
                row_num,
                "safety_stock_days",
                issues,
                required=False,
                default=0.0,
                min_value=0.0,
                lang=lang,
            )

            if row_ok and retail_price is not None and safety_days is not None:
                products[sku] = Product(
                    sku_code=sku,
                    name=name,
                    category=category,
                    unit=unit,
                    retail_price=retail_price,
                    is_active=is_active,
                    safety_stock_days=safety_days,
                )

    # 2. suppliers.csv
    suppliers: dict[str, Supplier] = {}
    seen_supplier_codes: set[str] = set()
    parsed_suppliers = _read_csv_table(
        normalized_files["suppliers.csv"],
        "suppliers.csv",
        ("supplier_code", "name", "lead_time_days"),
        issues,
        lang=lang,
    )
    if parsed_suppliers is not None:
        cols, rows = parsed_suppliers
        for row_num, row in rows:
            sup_code = _get_cell(row, cols, "supplier_code")
            name = _get_cell(row, cols, "name")
            lead_raw = _get_cell(row, cols, "lead_time_days")
            min_order_raw = _get_cell(row, cols, "min_order_amount")
            delivery_raw = _get_cell(row, cols, "delivery_cost")

            row_ok = True
            if not sup_code:
                issues.append(
                    ValidationIssue("suppliers.csv", row_num, "supplier_code", t("val.empty_supplier_code", lang))
                )
                row_ok = False
            elif sup_code in seen_supplier_codes:
                issues.append(
                    ValidationIssue(
                        "suppliers.csv",
                        row_num,
                        "supplier_code",
                        t("val.duplicate_supplier", lang, sup_code=sup_code),
                    )
                )
                row_ok = False
            else:
                seen_supplier_codes.add(sup_code)
            if not name:
                issues.append(ValidationIssue("suppliers.csv", row_num, "name", t("val.empty_supplier_name", lang)))
                row_ok = False

            lead_days = _parse_int(
                lead_raw, "suppliers.csv", row_num, "lead_time_days", issues, required=True, min_value=0, lang=lang
            )
            min_order = _parse_decimal(
                min_order_raw,
                "suppliers.csv",
                row_num,
                "min_order_amount",
                issues,
                required=False,
                default=0.0,
                min_value=0.0,
                lang=lang,
            )
            delivery_cost = _parse_decimal(
                delivery_raw,
                "suppliers.csv",
                row_num,
                "delivery_cost",
                issues,
                required=False,
                default=0.0,
                min_value=0.0,
                lang=lang,
            )

            if row_ok and lead_days is not None and min_order is not None and delivery_cost is not None:
                suppliers[sup_code] = Supplier(
                    supplier_code=sup_code,
                    name=name,
                    lead_time_days=lead_days,
                    min_order_amount=min_order,
                    delivery_cost=delivery_cost,
                )

    # 3. stocks.csv
    stocks: dict[str, StockRecord] = {}
    seen_stock_skus: set[str] = set()
    snapshot_date: date | None = None
    parsed_stocks = _read_csv_table(
        normalized_files["stocks.csv"],
        "stocks.csv",
        ("snapshot_date", "sku_code", "available_qty"),
        issues,
        lang=lang,
    )
    if parsed_stocks is not None:
        cols, rows = parsed_stocks
        if not rows:
            issues.append(
                ValidationIssue(
                    "stocks.csv", None, "snapshot_date", t("val.empty_stocks_table", lang)
                )
            )
        for row_num, row in rows:
            snap_raw = _get_cell(row, cols, "snapshot_date")
            sku = _get_cell(row, cols, "sku_code")
            avail_raw = _get_cell(row, cols, "available_qty")
            transit_raw = _get_cell(row, cols, "in_transit_qty")
            exp_raw = _get_cell(row, cols, "expected_delivery_date")

            snap_dt = _parse_date_cached(
                snap_raw, date_cache, "stocks.csv", row_num, "snapshot_date", issues, lang=lang
            )
            if snap_dt is not None:
                if snapshot_date is None:
                    snapshot_date = snap_dt
                elif snap_dt != snapshot_date:
                    issues.append(
                        ValidationIssue(
                            "stocks.csv",
                            row_num,
                            "snapshot_date",
                            t("val.multiple_snapshot_dates", lang, snapshot_date=snapshot_date, snap_dt=snap_dt),
                        )
                    )

            row_ok = True
            if not sku:
                issues.append(ValidationIssue("stocks.csv", row_num, "sku_code", t("val.empty_sku_short", lang)))
                row_ok = False
            elif sku not in products:
                issues.append(
                    ValidationIssue(
                        "stocks.csv", row_num, "sku_code", t("val.unknown_sku", lang, sku=sku)
                    )
                )
                row_ok = False
            elif sku in seen_stock_skus:
                issues.append(
                    ValidationIssue(
                        "stocks.csv",
                        row_num,
                        "sku_code",
                        t("val.duplicate_sku_in_file", lang, sku=sku, filename="stocks.csv"),
                    )
                )
                row_ok = False
            else:
                seen_stock_skus.add(sku)

            avail_qty = _parse_decimal(
                avail_raw, "stocks.csv", row_num, "available_qty", issues, required=True, min_value=0.0, lang=lang
            )
            in_transit = _parse_decimal(
                transit_raw,
                "stocks.csv",
                row_num,
                "in_transit_qty",
                issues,
                required=False,
                default=0.0,
                min_value=0.0,
                lang=lang,
            )
            exp_date = _parse_date_cached(
                exp_raw,
                date_cache,
                "stocks.csv",
                row_num,
                "expected_delivery_date",
                issues,
                required=False,
                lang=lang,
            )

            if snap_dt is not None and row_ok and avail_qty is not None and in_transit is not None:
                stocks[sku] = StockRecord(
                    snapshot_date=snap_dt,
                    sku_code=sku,
                    available_qty=avail_qty,
                    in_transit_qty=in_transit,
                    expected_delivery_date=exp_date,
                )

    if calc_date is not None and snapshot_date is not None and calc_date != snapshot_date:
        issues.append(
            ValidationIssue(
                "stocks.csv",
                None,
                "snapshot_date",
                t("val.snapshot_mismatch", lang, snapshot_date=snapshot_date, calc_date=calc_date),
            )
        )

    effective_calc_date = calc_date if calc_date is not None else snapshot_date

    # 4. sales.csv
    sales: list[SaleRecord] = []
    sales_by_sku: dict[str, dict[date, float]] = {}
    sales_min_date: date | None = None
    sales_max_date: date | None = None
    parsed_sales = _read_csv_table(
        normalized_files["sales.csv"],
        "sales.csv",
        ("date", "sku_code", "qty_sold"),
        issues,
        lang=lang,
    )
    if parsed_sales is not None:
        cols, rows = parsed_sales
        for row_num, row in rows:
            date_raw = _get_cell(row, cols, "date")
            sku = _get_cell(row, cols, "sku_code")
            qty_raw = _get_cell(row, cols, "qty_sold")

            sale_dt = _parse_date_cached(date_raw, date_cache, "sales.csv", row_num, "date", issues, lang=lang)
            if sale_dt is not None and effective_calc_date is not None and sale_dt >= effective_calc_date:
                issues.append(
                    ValidationIssue(
                        "sales.csv",
                        row_num,
                        "date",
                        t("val.sale_date_ge_calc", lang, sale_dt=sale_dt, calc_date=effective_calc_date),
                    )
                )

            row_ok = True
            if not sku:
                issues.append(ValidationIssue("sales.csv", row_num, "sku_code", t("val.empty_sku_short", lang)))
                row_ok = False
            elif sku not in products:
                issues.append(
                    ValidationIssue(
                        "sales.csv", row_num, "sku_code", t("val.unknown_sku", lang, sku=sku)
                    )
                )
                row_ok = False

            qty_sold = _parse_decimal(
                qty_raw, "sales.csv", row_num, "qty_sold", issues, required=True, min_value=0.0, lang=lang
            )

            if sale_dt is not None and row_ok and qty_sold is not None:
                sales.append(SaleRecord(date=sale_dt, sku_code=sku, qty_sold=qty_sold))
                sku_map = sales_by_sku.get(sku)
                if sku_map is None:
                    sales_by_sku[sku] = {sale_dt: qty_sold}
                else:
                    sku_map[sale_dt] = sku_map.get(sale_dt, 0.0) + qty_sold
                if sales_min_date is None or sale_dt < sales_min_date:
                    sales_min_date = sale_dt
                if sales_max_date is None or sale_dt > sales_max_date:
                    sales_max_date = sale_dt

    # 5. supplier_offers.csv (+ дополнительные исторические файлы прайсов)
    offer_sources: list[tuple[str, bytes | str]] = [
        ("supplier_offers.csv", normalized_files["supplier_offers.csv"])
    ]
    if extra_offer_files:
        if isinstance(extra_offer_files, Mapping):
            for fname, fcontent in extra_offer_files.items():
                offer_sources.append((Path(fname).name.strip() or "extra_offers.csv", fcontent))
        else:
            for fname, fcontent in extra_offer_files:
                offer_sources.append((Path(fname).name.strip() or "extra_offers.csv", fcontent))

    offers: list[SupplierOffer] = []
    offers_by_sku: dict[str, list[SupplierOffer]] = {}
    global_offer_prices: dict[tuple[str, str, date], float] = {}

    for offer_filename, offer_content in offer_sources:
        parsed_offers = _read_csv_table(
            offer_content,
            offer_filename,
            ("supplier_code", "sku_code", "unit_price", "pack_multiple", "price_date", "valid_to"),
            issues,
            lang=lang,
        )
        if parsed_offers is None:
            continue
        cols, rows = parsed_offers
        seen_in_file: set[tuple[str, str, date]] = set()

        for row_num, row in rows:
            sup_code = _get_cell(row, cols, "supplier_code")
            sku = _get_cell(row, cols, "sku_code")
            price_raw = _get_cell(row, cols, "unit_price")
            pack_raw = _get_cell(row, cols, "pack_multiple")
            pdate_raw = _get_cell(row, cols, "price_date")
            vfrom_raw = _get_cell(row, cols, "valid_from")
            vto_raw = _get_cell(row, cols, "valid_to")
            instock_raw = _get_cell(row, cols, "in_stock")
            source_raw = _get_cell(row, cols, "source") or "прайс"

            row_ok = True
            if not sup_code:
                issues.append(
                    ValidationIssue(offer_filename, row_num, "supplier_code", t("val.empty_sup_short", lang))
                )
                row_ok = False
            elif sup_code not in suppliers:
                issues.append(
                    ValidationIssue(
                        offer_filename,
                        row_num,
                        "supplier_code",
                        t("val.unknown_supplier", lang, sup_code=sup_code),
                    )
                )
                row_ok = False

            if not sku:
                issues.append(ValidationIssue(offer_filename, row_num, "sku_code", t("val.empty_sku_short", lang)))
                row_ok = False
            elif sku not in products:
                issues.append(
                    ValidationIssue(
                        offer_filename,
                        row_num,
                        "sku_code",
                        t("val.unknown_sku", lang, sku=sku),
                    )
                )
                row_ok = False

            unit_price = _parse_decimal(
                price_raw, offer_filename, row_num, "unit_price", issues, required=True, strict_positive=True, lang=lang
            )
            pack_multiple = _parse_int(
                pack_raw, offer_filename, row_num, "pack_multiple", issues, required=True, min_value=1, lang=lang
            )
            price_dt = _parse_date_cached(
                pdate_raw, date_cache, offer_filename, row_num, "price_date", issues, required=True, lang=lang
            )
            valid_from_dt = _parse_date_cached(
                vfrom_raw, date_cache, offer_filename, row_num, "valid_from", issues, required=False, lang=lang
            )
            valid_to_dt = _parse_date_cached(
                vto_raw, date_cache, offer_filename, row_num, "valid_to", issues, required=True, lang=lang
            )
            in_stock = _parse_bool(instock_raw, offer_filename, row_num, "in_stock", issues, default=True, lang=lang)

            eff_valid_from = valid_from_dt if valid_from_dt is not None else price_dt
            if eff_valid_from is not None and valid_to_dt is not None and valid_to_dt < eff_valid_from:
                issues.append(
                    ValidationIssue(
                        offer_filename,
                        row_num,
                        "valid_to",
                        t("val.valid_to_lt_from", lang, valid_to=valid_to_dt, valid_from=eff_valid_from),
                    )
                )
                row_ok = False

            if row_ok and price_dt is not None and unit_price is not None:
                dup_key = (sup_code, sku, price_dt)
                if dup_key in seen_in_file:
                    issues.append(
                        ValidationIssue(
                            offer_filename,
                            row_num,
                            "price_date",
                            t("val.duplicate_offer", lang, sup_code=sup_code, sku=sku, price_dt=price_dt, filename=offer_filename),
                        )
                    )
                    row_ok = False
                elif dup_key in global_offer_prices and global_offer_prices[dup_key] != unit_price:
                    issues.append(
                        ValidationIssue(
                            offer_filename,
                            row_num,
                            "unit_price",
                            t("val.offer_price_conflict", lang, sup_code=sup_code, sku=sku, price_dt=price_dt),
                        )
                    )
                    row_ok = False
                else:
                    seen_in_file.add(dup_key)
                    global_offer_prices[dup_key] = unit_price

            if (
                row_ok
                and unit_price is not None
                and pack_multiple is not None
                and price_dt is not None
                and eff_valid_from is not None
                and valid_to_dt is not None
            ):
                offer = SupplierOffer(
                    supplier_code=sup_code,
                    sku_code=sku,
                    unit_price=unit_price,
                    pack_multiple=pack_multiple,
                    price_date=price_dt,
                    valid_from=eff_valid_from,
                    valid_to=valid_to_dt,
                    in_stock=in_stock,
                    source=source_raw,
                )
                offers.append(offer)
                offers_by_sku.setdefault(sku, []).append(offer)

    # 6. daily_stocks.csv (необязательная)
    daily_stocks: list[DailyStockRecord] = []
    daily_stocks_by_sku: dict[str, dict[date, float]] = {}
    has_daily_stocks = "daily_stocks.csv" in normalized_files
    if has_daily_stocks:
        parsed_daily = _read_csv_table(
            normalized_files["daily_stocks.csv"],
            "daily_stocks.csv",
            ("date", "sku_code", "available_qty"),
            issues,
            lang=lang,
        )
        if parsed_daily is not None:
            cols, rows = parsed_daily
            for row_num, row in rows:
                dt_raw = _get_cell(row, cols, "date")
                sku = _get_cell(row, cols, "sku_code")
                qty_raw = _get_cell(row, cols, "available_qty")

                dt_val = _parse_date_cached(dt_raw, date_cache, "daily_stocks.csv", row_num, "date", issues, lang=lang)
                row_ok = True
                if not sku:
                    issues.append(ValidationIssue("daily_stocks.csv", row_num, "sku_code", t("val.empty_sku_short", lang)))
                    row_ok = False
                elif sku not in products:
                    issues.append(
                        ValidationIssue(
                            "daily_stocks.csv",
                            row_num,
                            "sku_code",
                            t("val.unknown_sku", lang, sku=sku),
                        )
                    )
                    row_ok = False
                qty_val = _parse_decimal(
                    qty_raw, "daily_stocks.csv", row_num, "available_qty", issues, required=True, min_value=0.0, lang=lang
                )
                if dt_val is not None and row_ok and qty_val is not None:
                    daily_stocks.append(DailyStockRecord(date=dt_val, sku_code=sku, available_qty=qty_val))
                    sku_daily = daily_stocks_by_sku.get(sku)
                    if sku_daily is None:
                        daily_stocks_by_sku[sku] = {dt_val: qty_val}
                    else:
                        sku_daily[dt_val] = qty_val
    else:
        warnings.append(
            WarningMessage(
                code="missing_daily_stocks",
                level="dataset",
                message=t("warn.missing_daily_stocks", lang),
                msg_key="warn.missing_daily_stocks",
            )
        )

    # 7. baseline_prices.csv (необязательная)
    baseline_prices: dict[str, BaselinePrice] = {}
    seen_baseline_skus: set[str] = set()
    has_baseline_prices = "baseline_prices.csv" in normalized_files
    if has_baseline_prices:
        parsed_base = _read_csv_table(
            normalized_files["baseline_prices.csv"],
            "baseline_prices.csv",
            ("sku_code", "baseline_price", "price_date", "source"),
            issues,
            lang=lang,
        )
        if parsed_base is not None:
            cols, rows = parsed_base
            for row_num, row in rows:
                sku = _get_cell(row, cols, "sku_code")
                bprice_raw = _get_cell(row, cols, "baseline_price")
                pdate_raw = _get_cell(row, cols, "price_date")
                source_raw = _get_cell(row, cols, "source")

                row_ok = True
                if not sku:
                    issues.append(
                        ValidationIssue("baseline_prices.csv", row_num, "sku_code", t("val.empty_sku_short", lang))
                    )
                    row_ok = False
                elif sku not in products:
                    issues.append(
                        ValidationIssue(
                            "baseline_prices.csv",
                            row_num,
                            "sku_code",
                            t("val.unknown_sku", lang, sku=sku),
                        )
                    )
                    row_ok = False
                elif sku in seen_baseline_skus:
                    issues.append(
                        ValidationIssue(
                            "baseline_prices.csv",
                            row_num,
                            "sku_code",
                            t("val.duplicate_sku_in_file", lang, sku=sku, filename="baseline_prices.csv"),
                        )
                    )
                    row_ok = False
                else:
                    seen_baseline_skus.add(sku)
                if not source_raw:
                    issues.append(
                        ValidationIssue("baseline_prices.csv", row_num, "source", t("val.empty_baseline_source", lang))
                    )
                    row_ok = False

                bprice = _parse_decimal(
                    bprice_raw,
                    "baseline_prices.csv",
                    row_num,
                    "baseline_price",
                    issues,
                    required=True,
                    strict_positive=True,
                    lang=lang,
                )
                pdate = _parse_date_cached(
                    pdate_raw, date_cache, "baseline_prices.csv", row_num, "price_date", issues, required=True, lang=lang
                )

                if row_ok and bprice is not None and pdate is not None:
                    baseline_prices[sku] = BaselinePrice(
                        sku_code=sku,
                        baseline_price=bprice,
                        price_date=pdate,
                        source=source_raw,
                    )
    else:
        warnings.append(
            WarningMessage(
                code="missing_baseline_prices",
                level="dataset",
                message=t("warn.missing_baseline_prices", lang),
                msg_key="warn.missing_baseline_prices",
            )
        )

    # 8. purchase_invoices.csv (необязательная)
    purchase_invoices: list[PurchaseInvoice] = []
    invoices_by_pair: dict[tuple[str, str], list[PurchaseInvoice]] = {}
    has_purchase_invoices = "purchase_invoices.csv" in normalized_files
    if has_purchase_invoices:
        parsed_inv = _read_csv_table(
            normalized_files["purchase_invoices.csv"],
            "purchase_invoices.csv",
            ("invoice_date", "supplier_code", "sku_code", "unit_price"),
            issues,
            lang=lang,
        )
        if parsed_inv is not None:
            cols, rows = parsed_inv
            for row_num, row in rows:
                idate_raw = _get_cell(row, cols, "invoice_date")
                sup_code = _get_cell(row, cols, "supplier_code")
                sku = _get_cell(row, cols, "sku_code")
                price_raw = _get_cell(row, cols, "unit_price")
                qty_raw = _get_cell(row, cols, "qty")
                inv_no = _get_cell(row, cols, "invoice_no")

                idate = _parse_date_cached(
                    idate_raw, date_cache, "purchase_invoices.csv", row_num, "invoice_date", issues, lang=lang
                )
                row_ok = True
                if not sup_code:
                    issues.append(
                        ValidationIssue("purchase_invoices.csv", row_num, "supplier_code", t("val.empty_sup_short", lang))
                    )
                    row_ok = False
                elif sup_code not in suppliers:
                    issues.append(
                        ValidationIssue(
                            "purchase_invoices.csv",
                            row_num,
                            "supplier_code",
                            t("val.unknown_supplier", lang, sup_code=sup_code),
                        )
                    )
                    row_ok = False
                if not sku:
                    issues.append(
                        ValidationIssue("purchase_invoices.csv", row_num, "sku_code", t("val.empty_sku_short", lang))
                    )
                    row_ok = False
                elif sku not in products:
                    issues.append(
                        ValidationIssue(
                            "purchase_invoices.csv",
                            row_num,
                            "sku_code",
                            t("val.unknown_sku", lang, sku=sku),
                        )
                    )
                    row_ok = False

                unit_price = _parse_decimal(
                    price_raw,
                    "purchase_invoices.csv",
                    row_num,
                    "unit_price",
                    issues,
                    required=True,
                    strict_positive=True,
                    lang=lang,
                )
                qty_val = _parse_decimal(
                    qty_raw,
                    "purchase_invoices.csv",
                    row_num,
                    "qty",
                    issues,
                    required=False,
                    default=None,
                    strict_positive=True,
                    lang=lang,
                )

                if idate is not None and row_ok and unit_price is not None:
                    inv = PurchaseInvoice(
                        invoice_date=idate,
                        supplier_code=sup_code,
                        sku_code=sku,
                        unit_price=unit_price,
                        qty=qty_val,
                        invoice_no=inv_no,
                    )
                    purchase_invoices.append(inv)
                    invoices_by_pair.setdefault((sup_code, sku), []).append(inv)

    if issues or snapshot_date is None:
        raise ValidationError(issues, lang=lang)

    # Неблокирующее предупреждение для активных SKU без строки в stocks.csv
    for sku, product in products.items():
        if product.is_active and sku not in stocks:
            warnings.append(
                WarningMessage(
                    code="missing_stock_row",
                    level="sku",
                    sku_code=sku,
                    message=t("warn.missing_stock_row", lang, sku=sku),
                    msg_key="warn.missing_stock_row",
                    params=(("sku", sku),),
                )
            )

    return Dataset(
        products=products,
        sales=sales,
        sales_by_sku=sales_by_sku,
        stocks=stocks,
        snapshot_date=snapshot_date,
        suppliers=suppliers,
        offers=offers,
        offers_by_sku=offers_by_sku,
        daily_stocks=daily_stocks,
        daily_stocks_by_sku=daily_stocks_by_sku,
        has_daily_stocks=has_daily_stocks,
        baseline_prices=baseline_prices,
        has_baseline_prices=has_baseline_prices,
        purchase_invoices=purchase_invoices,
        invoices_by_pair=invoices_by_pair,
        has_purchase_invoices=has_purchase_invoices,
        sales_min_date=sales_min_date,
        sales_max_date=sales_max_date,
        load_warnings=warnings,
        dataset_name=dataset_name,
    )


def load_dataset_from_dir(
    directory: str | Path,
    *,
    calc_date: date | None = None,
    lang: str = "ru",
) -> Dataset:
    """Читает все CSV-файлы из указанной директории и передаёт их в load_dataset."""
    dir_path = Path(directory)
    if not dir_path.is_dir():
        raise FileNotFoundError(t("val.dir_not_found", lang, dir_path=dir_path))

    files: dict[str, bytes] = {}
    extra_offers: list[tuple[str, bytes]] = []
    known = set(REQUIRED_FILES) | set(OPTIONAL_FILES)

    for csv_path in sorted(dir_path.glob("*.csv")):
        lname = csv_path.name.lower()
        content = csv_path.read_bytes()
        if lname in known:
            files[lname] = content
        elif lname.startswith("supplier_offers") and lname != "supplier_offers.csv":
            extra_offers.append((csv_path.name, content))

    return load_dataset(
        files,
        calc_date=calc_date,
        extra_offer_files=extra_offers or None,
        dataset_name=dir_path.name,
        lang=lang,
    )

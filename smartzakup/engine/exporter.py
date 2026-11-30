"""Экспорт черновиков заказов по поставщикам в CSV и единый ZIP-архив."""

from __future__ import annotations

import csv
import io
import zipfile
from typing import Any

from ..models import PlanItem, PlanResult


def build_supplier_orders(result: PlanResult) -> list[dict[str, Any]]:
    """Группирует утверждённые позиции (planned_qty > 0) по поставщикам."""
    grouped: dict[str, list[PlanItem]] = {}
    for item in result.items:
        if item.planned_qty > 0 and item.supplier_code is not None:
            grouped.setdefault(item.supplier_code, []).append(item)

    orders: list[dict[str, Any]] = []
    for sup_code in sorted(grouped):
        sup_items = sorted(grouped[sup_code], key=lambda it: it.sku_code)
        first = sup_items[0]
        orders.append(
            {
                "supplier_code": sup_code,
                "supplier_name": first.supplier_name or sup_code,
                "lead_time_days": first.lead_time_days or 0,
                "items_count": len(sup_items),
                "total_qty": sum(it.planned_qty for it in sup_items),
                "total_cost": sum(it.planned_cost for it in sup_items),
                "items": sup_items,
            }
        )
    return orders


def _render_csv_bom(headers: list[str], rows: list[list[str]]) -> bytes:
    """Формирует CSV в кодировке UTF-8 с BOM и разделителем ';' для Excel."""
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def export_supplier_order_csv(result: PlanResult, supplier_code: str) -> tuple[str, bytes]:
    """Генерирует CSV-черновик заказа для одного поставщика по разделу 4.1 data_format.md."""
    sup_items = [
        item
        for item in result.items
        if item.planned_qty > 0 and item.supplier_code == supplier_code
    ]
    if not sup_items:
        raise ValueError(f"По поставщику '{supplier_code}' нет позиций с количеством к заказу > 0.")

    sup_items.sort(key=lambda it: it.sku_code)
    headers = ["Товар", "Код товара", "Единица измерения", "Количество", "Цена", "Сумма"]
    rows = [
        [
            item.name,
            item.sku_code,
            item.unit,
            str(item.planned_qty),
            f"{(item.unit_price or 0.0):.2f}",
            f"{item.planned_cost:.2f}",
        ]
        for item in sup_items
    ]
    filename = f"order_{supplier_code}_{result.params.calc_date.isoformat()}.csv"
    return filename, _render_csv_bom(headers, rows)


def export_summary_csv(result: PlanResult) -> tuple[str, bytes]:
    """Генерирует сводный CSV по заказанным и необеспеченным SKU для ZIP-архива."""
    headers = [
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
    ]
    summary_items = [
        item
        for item in result.items
        if item.is_active and (item.planned_qty > 0 or item.unmet_qty > 0 or item.is_no_supplier)
    ]
    rows = [
        [
            item.sku_code,
            item.name,
            item.category,
            item.supplier_name or "—",
            item.status_label,
            str(item.order_qty),
            str(item.planned_qty),
            str(item.unmet_qty),
            f"{item.unit_price:.2f}" if item.unit_price is not None else "—",
            f"{item.planned_cost:.2f}",
            f"{item.unmet_cost:.2f}",
        ]
        for item in summary_items
    ]
    filename = f"summary_{result.params.calc_date.isoformat()}.csv"
    return filename, _render_csv_bom(headers, rows)


def export_all_orders_zip(result: PlanResult) -> tuple[str, bytes]:
    """Упаковывает черновики заказов по всем поставщикам и сводный summary CSV в ZIP-архив."""
    orders = build_supplier_orders(result)
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for order in orders:
            fname, content = export_supplier_order_csv(result, order["supplier_code"])
            zf.writestr(fname, content)
        summary_name, summary_content = export_summary_csv(result)
        zf.writestr(summary_name, summary_content)

    zip_filename = f"orders_{result.params.calc_date.isoformat()}.zip"
    return zip_filename, zip_buf.getvalue()

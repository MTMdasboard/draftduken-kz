"""Тесты полной двуязычности RU / KZ: загрузчик CSV, API, ошибки 422, детали SKU и экспорт."""

from __future__ import annotations

import csv
import io
import json
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from typing import Any

from smartzakup import ValidationError, load_dataset
from smartzakup.demo_generator import generate_preset
from smartzakup.server import create_server


class I18nTestCase(unittest.TestCase):
    """Проверка локализации RU / KZ на уровне загрузчика, HTTP API и экспорта."""

    server: Any
    thread: threading.Thread
    base_url: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server("127.0.0.1", 0, max_sessions=16, quiet=True)
        host, port = cls.server.server_address[:2]
        cls.base_url = f"http://{host}:{port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5.0)

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers=headers or {},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.status, dict(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as err:
            try:
                return err.code, dict(err.headers.items()), err.read()
            finally:
                err.close()

    def _request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        status, _, raw = self._request(method, path, body=data, headers=headers)
        return status, json.loads(raw.decode("utf-8"))

    def test_loaders_kazakh_booleans_and_kz_validation_errors(self) -> None:
        files = {
            "products.csv": (
                "sku_code,name,category,unit,retail_price,is_active\n"
                "SKU-1,Сүт 2.5%,Сүт өнімдері,шт,320.00,ИӘ\n"
                "SKU-2,Маусымдық сусын,Сусындар,шт,250.00,Жоқ"
            ),
            "sales.csv": "date,sku_code,qty_sold\n2026-11-29,SKU-1,10",
            "stocks.csv": "snapshot_date,sku_code,available_qty\n2026-11-30,SKU-1,20\n2026-11-30,SKU-2,5",
            "suppliers.csv": "supplier_code,name,lead_time_days\nSUP-1,Алатау Опт,1",
            "supplier_offers.csv": (
                "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to,in_stock\n"
                "SUP-1,SKU-1,200.00,1,2026-11-25,2026-12-10,иә\n"
                "SUP-1,SKU-2,150.00,1,2026-11-25,2026-12-10,жоқ"
            ),
        }
        ds = load_dataset(files, lang="kz")
        self.assertTrue(ds.products["SKU-1"].is_active)
        self.assertFalse(ds.products["SKU-2"].is_active)
        self.assertTrue(ds.offers[0].in_stock)
        self.assertFalse(ds.offers[1].in_stock)
        # Предупреждение о нехвате daily_stocks должно быть на казахском
        missing_daily = next(w for w in ds.load_warnings if w.code == "missing_daily_stocks")
        self.assertIn("жүктелмеген", missing_daily.message)

        # Ошибка валидации с lang="kz"
        broken = dict(files)
        broken["stocks.csv"] = "snapshot_date,sku_code,available_qty\n2026-11-30,SKU-1,-5"
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(broken, lang="kz")
        self.assertIn("Деректерді тексеру қателері", str(ctx.exception))
        issue = ctx.exception.issues[0]
        self.assertEqual((issue.file, issue.row, issue.column), ("stocks.csv", 2, "available_qty"))
        self.assertIn("Мән >= 0", issue.message)

    def test_presets_and_summary_ru_and_kz(self) -> None:
        st_ru, presets_ru = self._request_json("GET", "/api/presets?lang=ru")
        st_kz, presets_kz = self._request_json("GET", "/api/presets?lang=kz")
        self.assertEqual(st_ru, 200)
        self.assertEqual(st_kz, 200)

        ru_demo = next(p for p in presets_ru["presets"] if p["name"] == "demo_300")
        kz_demo = next(p for p in presets_kz["presets"] if p["name"] == "demo_300")
        self.assertNotEqual(ru_demo["title"], kz_demo["title"])
        self.assertIn("300 SKU", kz_demo["title"])
        self.assertIn("дүкен", kz_demo["title"])

        status, created = self._request_json(
            "POST", "/api/sessions/preset?lang=kz", {"preset": "control_3"}
        )
        self.assertEqual(status, 201)
        self.assertEqual(created["lang"], "kz")
        self.assertEqual(len(created["summary"]["assumptions"]), 5)
        self.assertIn("теңгемен", created["summary"]["assumptions"][1])
        self.assertTrue(any("daily_stocks.csv" in w["message"] and "жүктелмеген" in w["message"] for w in created["summary"]["warnings"]))

    def test_language_switch_preserves_manual_edits_and_localizes_details(self) -> None:
        # Создаём сессию на русском
        status, created = self._request_json(
            "POST", "/api/sessions/preset", {"preset": "verify_20"}
        )
        self.assertEqual(status, 201)
        sid = created["session_id"]

        # Применяем ручную правку (SKU-002, поставщик SUP-01, кратность 12 -> 24 шт.)
        status_p, patched = self._request_json(
            "PATCH",
            f"/api/sessions/{sid}/items/SKU-002",
            {"supplier_code": "SUP-01", "planned_qty": 24},
        )
        self.assertEqual(status_p, 200)
        self.assertTrue(patched["item"]["is_manual"])
        self.assertEqual(patched["item"]["planned_qty"], 24)
        self.assertEqual(patched["item"]["status_label"], "К заказу")

        # Переключаем запросы на казахский язык без пересоздания сессии
        st_sum, sum_kz = self._request_json("GET", f"/api/sessions/{sid}/summary?lang=kz")
        self.assertEqual(st_sum, 200)
        self.assertEqual(sum_kz["lang"], "kz")
        self.assertEqual(sum_kz["summary"]["manual_edited_skus"], 1)
        self.assertIn("дүкен", sum_kz["summary"]["assumptions"][0])

        st_items, items_kz = self._request_json("GET", f"/api/sessions/{sid}/items?search=SKU-002&lang=kz")
        self.assertEqual(st_items, 200)
        sku2 = items_kz["items"][0]
        self.assertTrue(sku2["is_manual"])
        self.assertEqual(sku2["supplier_code"], "SUP-01")
        self.assertEqual(sku2["planned_qty"], 24)
        self.assertEqual(sku2["status_label"], "Тапсырысқа")
        self.assertIn("Қолмен өзгертілді", sku2["recommendation_reason"])

        # Карточка SKU-001 (неизбежный дефицит): 7 шагов формул и предупреждения на казахском
        st_d1, det1_kz = self._request_json("GET", f"/api/sessions/{sid}/items/SKU-001?lang=kz")
        self.assertEqual(st_d1, 200)
        self.assertEqual(len(det1_kz["formula_steps"]), 7)
        self.assertIn("Орташа күндік сатылым", det1_kz["formula_steps"][0]["title"])
        self.assertIn("Бекітілген жоспар", det1_kz["formula_steps"][6]["title"])
        self.assertEqual(det1_kz["item"]["status_label"], "Тапшылық қаупі")
        self.assertTrue(any("тапшылық" in w["message"] for w in det1_kz["item"]["warnings"]))

        # Карточка SKU-007: отклонённый просроченный оффер SUP-01 на казахском
        st_d7, det7_kz = self._request_json("GET", f"/api/sessions/{sid}/items/SKU-007?lang=kz")
        self.assertEqual(st_d7, 200)
        self.assertTrue(
            any(
                eo["supplier_code"] == "SUP-01" and "мерзімі өтіп кеткен" in (eo["exclusion_reason"] or "")
                for eo in det7_kz["excluded_offers"]
            )
        )

        # Возврат на русский — правка сохранена, тексты снова русские
        _, items_ru = self._request_json("GET", f"/api/sessions/{sid}/items?search=SKU-002&lang=ru")
        sku2_ru = items_ru["items"][0]
        self.assertEqual(sku2_ru["planned_qty"], 24)
        self.assertEqual(sku2_ru["status_label"], "К заказу")
        self.assertIn("Изменено вручную", sku2_ru["recommendation_reason"])

    def test_api_422_errors_in_kazakh(self) -> None:
        _, files = generate_preset("control_3")
        broken = dict(files)
        broken["stocks.csv"] = "snapshot_date,sku_code,available_qty\n2026-11-30,SKU-001,-10"

        st_up, err_up = self._request_json(
            "POST",
            "/api/sessions/upload?lang=kz",
            {"files": broken, "lang": "kz"},
        )
        self.assertEqual(st_up, 422)
        self.assertIn("Деректерді тексеру қателері", err_up["error"])
        self.assertIn("Мән >= 0", err_up["issues"][0]["message"])

        # Ошибка 422 при некратном planned_qty в PATCH
        _, created = self._request_json("POST", "/api/sessions/preset", {"preset": "verify_20"})
        sid = created["session_id"]
        st_patch, err_patch = self._request_json(
            "PATCH",
            f"/api/sessions/{sid}/items/SKU-002?lang=kz",
            {"supplier_code": "SUP-01", "planned_qty": 5, "lang": "kz"},
        )
        self.assertEqual(st_patch, 422)
        self.assertEqual(err_patch.get("pack_multiple"), 12)
        self.assertIn("еселік емес", err_patch["error"])

    def test_export_csv_and_zip_in_ru_and_kz(self) -> None:
        _, created = self._request_json("POST", "/api/sessions/preset", {"preset": "control_3"})
        sid = created["session_id"]

        st_ru, _, bytes_ru = self._request("GET", f"/api/sessions/{sid}/export/supplier/SUP-01.csv?lang=ru")
        st_kz, _, bytes_kz = self._request("GET", f"/api/sessions/{sid}/export/supplier/SUP-01.csv?lang=kz")
        self.assertEqual(st_ru, 200)
        self.assertEqual(st_kz, 200)

        rows_ru = list(csv.reader(io.StringIO(bytes_ru.decode("utf-8-sig")), delimiter=";"))
        rows_kz = list(csv.reader(io.StringIO(bytes_kz.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(rows_ru[0], ["Товар", "Код товара", "Единица измерения", "Количество", "Цена", "Сумма"])
        self.assertEqual(rows_kz[0], ["Тауар", "Тауар коды", "Өлшем бірлігі", "Саны", "Бағасы", "Сомасы"])
        # Числа и SKU идентичны в обоих экспортах
        self.assertEqual(rows_ru[1:], rows_kz[1:])

        # ZIP-архив на казахском языке
        st_zip, _, zip_bytes = self._request("GET", f"/api/sessions/{sid}/export/all.zip?lang=kz")
        self.assertEqual(st_zip, 200)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), mode="r") as zf:
            self.assertEqual(zf.read("order_SUP-01_2026-11-30.csv"), bytes_kz)
            summary_rows = list(
                csv.reader(io.StringIO(zf.read("summary_2026-11-30.csv").decode("utf-8-sig")), delimiter=";")
            )
            self.assertEqual(summary_rows[0][0], "Тауар коды")
            self.assertEqual(summary_rows[0][4], "Мәртебе")
            statuses = {r[0]: r[4] for r in summary_rows[1:]}
            self.assertEqual(statuses["SKU-002"], "Тапсырысқа")
            self.assertEqual(statuses["SKU-001"], "Бюджетте ішінара")

    def test_orders_endpoint_links_include_lang_kz(self) -> None:
        _, created = self._request_json("POST", "/api/sessions/preset", {"preset": "control_3"})
        sid = created["session_id"]

        _, ord_ru = self._request_json("GET", f"/api/sessions/{sid}/orders?lang=ru")
        self.assertFalse(ord_ru["zip_url"].endswith("lang=kz"))
        self.assertFalse(ord_ru["orders"][0]["csv_url"].endswith("lang=kz"))

        _, ord_kz = self._request_json("GET", f"/api/sessions/{sid}/orders?lang=kz")
        self.assertTrue(ord_kz["zip_url"].endswith("?lang=kz"))
        self.assertTrue(ord_kz["orders"][0]["csv_url"].endswith("?lang=kz"))


if __name__ == "__main__":
    unittest.main()

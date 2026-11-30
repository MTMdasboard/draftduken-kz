"""Интеграционные тесты HTTP API, статики, загрузки CSV, экспорта и конфигурации."""

from __future__ import annotations

import csv
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any

from smartzakup.__main__ import load_env_file, resolve_config
from smartzakup.demo_generator import generate_preset
from smartzakup.server import create_server


def _encode_multipart(
    fields: dict[str, str],
    files: dict[str, bytes | str],
) -> tuple[str, bytes]:
    """Формирует корректное тело multipart/form-data для тестовых HTTP-запросов."""
    boundary = f"----SmartZakupBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []

    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("ascii"))
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        chunks.append(value.encode("utf-8"))
        chunks.append(b"\r\n")

    for filename, content in files.items():
        raw = content.encode("utf-8") if isinstance(content, str) else content
        chunks.append(f"--{boundary}\r\n".encode("ascii"))
        chunks.append(
            f'Content-Disposition: form-data; name="{filename}"; filename="{filename}"\r\n'.encode("utf-8")
        )
        chunks.append(b"Content-Type: text/csv; charset=utf-8\r\n\r\n")
        chunks.append(raw)
        chunks.append(b"\r\n")

    chunks.append(f"--{boundary}--\r\n".encode("ascii"))
    return f"multipart/form-data; boundary={boundary}", b"".join(chunks)


class ServerApiTestCase(unittest.TestCase):
    """Сквозные интеграционные тесты HTTP-сервера SmartZakup KZ."""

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

    def test_static_files_and_path_traversal_protection(self) -> None:
        for path, expected_ct in (
            ("/", "text/html"),
            ("/styles.css", "text/css"),
            ("/app.js", "application/javascript"),
        ):
            status, headers, body = self._request("GET", path)
            self.assertEqual(status, 200)
            self.assertIn(expected_ct, headers.get("Content-Type", ""))
            self.assertGreater(len(body), 50)

        status_bad, _, _ = self._request("GET", "/../models.py")
        self.assertIn(status_bad, (403, 404))

    def test_presets_and_control_3_end_to_end(self) -> None:
        status, presets_data = self._request_json("GET", "/api/presets")
        self.assertEqual(status, 200)
        names = [p["name"] for p in presets_data["presets"]]
        self.assertEqual(names, ["control_3", "verify_20", "demo_300", "scale_5000"])

        status, created = self._request_json("POST", "/api/sessions/preset", {"preset": "control_3"})
        self.assertEqual(status, 201)
        sid = created["session_id"]
        self.assertEqual(created["preset"], "control_3")
        self.assertAlmostEqual(created["summary"]["total_planned_cost"], 9000.0, places=2)
        self.assertAlmostEqual(created["summary"]["basket_diff"], 700.0, places=2)
        self.assertGreater(created["timings"]["load_ms"], 0.0)

        status_sum, sum_data = self._request_json("GET", f"/api/sessions/{sid}/summary")
        self.assertEqual(status_sum, 200)
        self.assertEqual(sum_data["summary"]["ordered_skus"], 2)

        status_items, items_data = self._request_json("GET", f"/api/sessions/{sid}/items?page=1&page_size=50")
        self.assertEqual(status_items, 200)
        self.assertEqual(items_data["total"], 3)
        by_sku = {it["sku_code"]: it for it in items_data["items"]}
        self.assertEqual(by_sku["SKU-001"]["planned_qty"], 15)
        self.assertEqual(by_sku["SKU-002"]["planned_qty"], 20)
        self.assertEqual(by_sku["SKU-003"]["planned_qty"], 0)

    def test_upload_json_multipart_validation_422_and_limit_413(self) -> None:
        _, files = generate_preset("control_3")

        # 1. Загрузка через JSON-payload с автоопределением calc_date из snapshot_date
        status_json, uploaded_json = self._request_json(
            "POST",
            "/api/sessions/upload",
            {"files": files, "budget": 9000, "dataset_name": "json_test"},
        )
        self.assertEqual(status_json, 201)
        self.assertEqual(uploaded_json["dataset_name"], "json_test")
        self.assertEqual(uploaded_json["params"]["calc_date"], "2026-11-30")
        self.assertAlmostEqual(uploaded_json["summary"]["total_planned_cost"], 9000.0, places=2)

        # 2. Загрузка через multipart/form-data с дополнительным историческим прайсом
        mp_files = dict(files)
        mp_files["supplier_offers_old.csv"] = (
            "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
            "SUP-01,SKU-001,180.00,1,2026-11-10,2026-12-10"
        )
        ct, mp_body = _encode_multipart(
            {"budget": "9000", "coverage_period": "4", "dataset_name": "mp_test"},
            mp_files,
        )
        status_mp, _, raw_mp = self._request(
            "POST",
            "/api/sessions/upload",
            body=mp_body,
            headers={"Content-Type": ct, "Content-Length": str(len(mp_body))},
        )
        self.assertEqual(status_mp, 201)
        mp_data = json.loads(raw_mp.decode("utf-8"))
        mp_sid = mp_data["session_id"]

        _, sku1_detail = self._request_json("GET", f"/api/sessions/{mp_sid}/items/SKU-001")
        self.assertEqual(len(sku1_detail["price_history"]), 2)
        self.assertAlmostEqual(
            sku1_detail["item"]["price_analysis"]["vs_prev_offer"]["delta_amount"],
            20.0,
            places=2,
        )

        # 3. Ошибка валидации (отрицательный остаток и неизвестный sku_code) -> 422 со списком issues
        broken_files = dict(files)
        broken_files["stocks.csv"] = (
            "snapshot_date,sku_code,available_qty\n"
            "2026-11-30,SKU-001,-5\n"
            "2026-11-30,SKU-999,10"
        )
        status_err, err_data = self._request_json(
            "POST",
            "/api/sessions/upload",
            {"files": broken_files},
        )
        self.assertEqual(status_err, 422)
        self.assertIn("issues", err_data)
        self.assertGreaterEqual(len(err_data["issues"]), 2)
        issue_cols = {(iss["file"], iss["row"], iss["column"]) for iss in err_data["issues"]}
        self.assertIn(("stocks.csv", 2, "available_qty"), issue_cols)
        self.assertIn(("stocks.csv", 3, "sku_code"), issue_cols)

        # 4. Проверка ограничения SMARTZAKUP_MAX_UPLOAD_BYTES -> HTTP 413
        small_srv = create_server("127.0.0.1", 0, max_upload_bytes=1024, quiet=True)
        small_thread = threading.Thread(target=small_srv.serve_forever, daemon=True)
        small_thread.start()
        try:
            shost, sport = small_srv.server_address[:2]
            big_payload = json.dumps({"files": files}).encode("utf-8")
            self.assertGreater(len(big_payload), 1024)
            req = urllib.request.Request(
                f"http://{shost}:{sport}/api/sessions/upload",
                data=big_payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=10)
            try:
                self.assertEqual(ctx.exception.code, 413)
            finally:
                ctx.exception.close()
        finally:
            small_srv.shutdown()
            small_srv.server_close()
            small_thread.join(timeout=5.0)

    def test_recalculate_and_preserve_manual_edits(self) -> None:
        _, created = self._request_json("POST", "/api/sessions/preset", {"preset": "control_3"})
        sid = created["session_id"]

        # Ручная правка SKU-001: 22 шт.
        status_patch, patched = self._request_json(
            "PATCH", f"/api/sessions/{sid}/items/SKU-001", {"planned_qty": 22}
        )
        self.assertEqual(status_patch, 200)
        self.assertTrue(patched["item"]["is_manual"])

        # Пересчёт с preserve_manual_edits=True сохраняет правку 22
        status_re1, re1 = self._request_json(
            "POST",
            f"/api/sessions/{sid}/recalculate",
            {"budget": 15000, "preserve_manual_edits": True},
        )
        self.assertEqual(status_re1, 200)
        self.assertEqual(re1["summary"]["manual_edited_skus"], 1)
        _, det1 = self._request_json("GET", f"/api/sessions/{sid}/items/SKU-001")
        self.assertEqual(det1["item"]["planned_qty"], 22)

        # Пересчёт с preserve_manual_edits=False сбрасывает ручные правки
        status_re2, re2 = self._request_json(
            "POST",
            f"/api/sessions/{sid}/recalculate",
            {"budget": 9000, "preserve_manual_edits": False},
        )
        self.assertEqual(status_re2, 200)
        self.assertEqual(re2["summary"]["manual_edited_skus"], 0)
        _, det2 = self._request_json("GET", f"/api/sessions/{sid}/items/SKU-001")
        self.assertEqual(det2["item"]["planned_qty"], 15)

    def test_scale_5000_pagination_filtering_and_sorting(self) -> None:
        status, created = self._request_json("POST", "/api/sessions/preset", {"preset": "scale_5000"})
        self.assertEqual(status, 201)
        sid = created["session_id"]
        self.assertEqual(created["summary"]["total_skus"], 5000)

        _, page1 = self._request_json("GET", f"/api/sessions/{sid}/items?page=1&page_size=50")
        self.assertEqual(page1["total"], 5000)
        self.assertEqual(page1["total_pages"], 100)
        self.assertEqual(len(page1["items"]), 50)

        _, page2 = self._request_json("GET", f"/api/sessions/{sid}/items?page=2&page_size=50")
        self.assertEqual(len(page2["items"]), 50)
        self.assertNotEqual(page1["items"][0]["sku_code"], page2["items"][0]["sku_code"])

        _, filtered = self._request_json(
            "GET",
            f"/api/sessions/{sid}/items?search=SKU-0123&sort_by=sku_code&sort_dir=desc",
        )
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["items"][0]["sku_code"], "SKU-0123")

        qs_ordered = urllib.parse.urlencode(
            {
                "status": "ordered",
                "category": "Молочные",
                "sort_by": "planned_cost",
                "sort_dir": "desc",
            }
        )
        _, ordered_page = self._request_json(
            "GET",
            f"/api/sessions/{sid}/items?{qs_ordered}",
        )
        self.assertGreater(ordered_page["total"], 0)
        self.assertTrue(all(it["category"] == "Молочные" and it["planned_qty"] > 0 for it in ordered_page["items"]))
        costs = [it["planned_cost"] for it in ordered_page["items"]]
        self.assertEqual(costs, sorted(costs, reverse=True))

    def test_item_details_formulas_offers_and_history_on_verify_20(self) -> None:
        _, created = self._request_json("POST", "/api/sessions/preset", {"preset": "verify_20"})
        sid = created["session_id"]

        # SKU-007: просроченный прайс SUP-01 в excluded_offers
        status7, det7 = self._request_json("GET", f"/api/sessions/{sid}/items/SKU-007")
        self.assertEqual(status7, 200)
        self.assertEqual(det7["item"]["supplier_code"], "SUP-02")
        self.assertTrue(any(o["supplier_code"] == "SUP-01" for o in det7["excluded_offers"]))

        # SKU-010: формулы, история прайсов (2 даты) и накладная
        status10, det10 = self._request_json("GET", f"/api/sessions/{sid}/items/SKU-010")
        self.assertEqual(status10, 200)
        self.assertGreaterEqual(len(det10["formula_steps"]), 6)
        self.assertGreaterEqual(len(det10["price_history"]), 3)
        self.assertEqual(len(det10["invoice_history"]), 1)
        self.assertTrue(det10["invoice_history"][0]["used_in_calc"])

    def test_patch_manual_override_pack_error_422_and_budget_overrun(self) -> None:
        _, created = self._request_json("POST", "/api/sessions/preset", {"preset": "verify_20"})
        sid = created["session_id"]

        # SKU-002: у SUP-01 кратность pack_multiple = 12; попытка задать 5 шт. -> 422
        status_bad, err_bad = self._request_json(
            "PATCH",
            f"/api/sessions/{sid}/items/SKU-002",
            {"supplier_code": "SUP-01", "planned_qty": 5},
        )
        self.assertEqual(status_bad, 422)
        self.assertEqual(err_bad.get("pack_multiple"), 12)

        # Корректная смена на SUP-01 с кратным количеством 600 шт. (превышает бюджет 55 000)
        status_ok, ok_data = self._request_json(
            "PATCH",
            f"/api/sessions/{sid}/items/SKU-002",
            {"supplier_code": "SUP-01", "planned_qty": 600},
        )
        self.assertEqual(status_ok, 200)
        self.assertEqual(ok_data["item"]["supplier_code"], "SUP-01")
        self.assertEqual(ok_data["item"]["planned_qty"], 600)
        self.assertTrue(ok_data["summary"]["budget_exceeded"])
        self.assertGreater(ok_data["summary"]["budget_overrun_amount"], 0.0)

    def test_price_analysis_filters_and_pagination(self) -> None:
        _, created = self._request_json("POST", "/api/sessions/preset", {"preset": "verify_20"})
        sid = created["session_id"]

        _, up = self._request_json("GET", f"/api/sessions/{sid}/price-analysis?filter=price_up")
        self.assertTrue(any(r["sku_code"] == "SKU-010" for r in up["items"]))

        _, down = self._request_json("GET", f"/api/sessions/{sid}/price-analysis?filter=price_down")
        self.assertTrue(any(r["sku_code"] == "SKU-011" for r in down["items"]))

        _, inv = self._request_json("GET", f"/api/sessions/{sid}/price-analysis?filter=vs_invoice")
        self.assertGreaterEqual(inv["total"], 4)

        _, spread = self._request_json("GET", f"/api/sessions/{sid}/price-analysis?filter=spread&only_selected=1")
        self.assertGreater(spread["total"], 0)
        self.assertTrue(all(r["is_selected"] for r in spread["items"]))

    def test_export_csv_and_zip_matches_orders_after_patch(self) -> None:
        _, created = self._request_json("POST", "/api/sessions/preset", {"preset": "control_3"})
        sid = created["session_id"]

        # Изменяем количество вручную до экспорта
        status_p, _ = self._request_json(
            "PATCH", f"/api/sessions/{sid}/items/SKU-001", {"planned_qty": 25}
        )
        self.assertEqual(status_p, 200)

        status_ord, orders_data = self._request_json("GET", f"/api/sessions/{sid}/orders")
        self.assertEqual(status_ord, 200)
        self.assertEqual(orders_data["total_suppliers"], 1)
        sup_order = orders_data["orders"][0]
        self.assertEqual(sup_order["total_qty"], 45)
        self.assertAlmostEqual(sup_order["total_cost"], 25 * 200.0 + 20 * 300.0, places=2)

        status_csv, csv_headers, csv_bytes = self._request(
            "GET", f"/api/sessions/{sid}/export/supplier/SUP-01.csv"
        )
        self.assertEqual(status_csv, 200)
        self.assertIn("text/csv", csv_headers.get("Content-Type", ""))
        self.assertTrue(csv_bytes.startswith(b"\xef\xbb\xbf"))

        rows = list(csv.reader(io.StringIO(csv_bytes.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(rows[0], ["Товар", "Код товара", "Единица измерения", "Количество", "Цена", "Сумма"])
        csv_total_qty = sum(int(r[3]) for r in rows[1:])
        csv_total_cost = sum(float(r[5]) for r in rows[1:])
        self.assertEqual(csv_total_qty, sup_order["total_qty"])
        self.assertAlmostEqual(csv_total_cost, sup_order["total_cost"], places=2)

        status_zip, zip_headers, zip_bytes = self._request("GET", f"/api/sessions/{sid}/export/all.zip")
        self.assertEqual(status_zip, 200)
        self.assertIn("application/zip", zip_headers.get("Content-Type", ""))
        with zipfile.ZipFile(io.BytesIO(zip_bytes), mode="r") as zf:
            self.assertIn("order_SUP-01_2026-11-30.csv", zf.namelist())
            self.assertIn("summary_2026-11-30.csv", zf.namelist())
            self.assertEqual(zf.read("order_SUP-01_2026-11-30.csv"), csv_bytes)

    def test_env_loader_and_cli_config_priority(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            env_path.write_text(
                "# Тестовый конфиг\n"
                "SMARTZAKUP_HOST=0.0.0.0\n"
                'SMARTZAKUP_PORT="9091"\n'
                "SMARTZAKUP_MAX_SESSIONS=64\n"
                "SMARTZAKUP_MAX_UPLOAD_BYTES=10485760\n",
                encoding="utf-8",
            )

            keys = (
                "SMARTZAKUP_HOST",
                "SMARTZAKUP_PORT",
                "SMARTZAKUP_MAX_SESSIONS",
                "SMARTZAKUP_MAX_UPLOAD_BYTES",
            )
            saved = {k: os.environ.get(k) for k in keys}
            try:
                for k in keys:
                    os.environ.pop(k, None)
                # Системная переменная SMARTZAKUP_PORT не должна перезаписываться из .env
                os.environ["SMARTZAKUP_PORT"] = "9100"

                loaded = load_env_file(env_path)
                self.assertEqual(loaded["SMARTZAKUP_PORT"], "9091")
                self.assertEqual(os.environ["SMARTZAKUP_PORT"], "9100")
                self.assertEqual(os.environ["SMARTZAKUP_HOST"], "0.0.0.0")

                cfg_env = resolve_config([], env_path=env_path)
                self.assertEqual(cfg_env.host, "0.0.0.0")
                self.assertEqual(cfg_env.port, 9100)
                self.assertEqual(cfg_env.max_sessions, 64)
                self.assertEqual(cfg_env.max_upload_bytes, 10485760)

                # CLI-флаги перекрывают env и .env
                cfg_cli = resolve_config(
                    ["--host", "127.0.0.1", "--port", "8080", "--max-sessions", "8"],
                    env_path=env_path,
                )
                self.assertEqual(cfg_cli.host, "127.0.0.1")
                self.assertEqual(cfg_cli.port, 8080)
                self.assertEqual(cfg_cli.max_sessions, 8)
            finally:
                for k, v in saved.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


if __name__ == "__main__":
    unittest.main()

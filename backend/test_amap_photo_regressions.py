import types
import sys
import importlib.util
from pathlib import Path


def install_amap_service_import_stubs():
    sys.modules.pop("app.services.amap_service", None)
    sys.modules.pop("app.services", None)
    sys.modules.pop("app.config", None)

    config = types.ModuleType("app.config")
    config.get_settings = lambda: types.SimpleNamespace(amap_api_key="test-key")
    sys.modules["app.config"] = config


def load_amap_service_module():
    module_name = "app.services.amap_service"
    module_path = Path(__file__).resolve().parent / "app" / "services" / "amap_service.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def test_get_poi_photos_passes_city_to_amap_text_search(monkeypatch):
    install_amap_service_import_stubs()
    amap_service_module = load_amap_service_module()

    captured = {}

    class DummyResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "pois": [
                    {
                        "photos": [
                            {"url": "https://example.com/jingshan.jpg"}
                        ]
                    }
                ]
            }

    def fake_get(url, params=None, timeout=None):
        captured["url"] = url
        captured["params"] = params
        return DummyResponse()

    monkeypatch.setattr(amap_service_module.requests, "get", fake_get)

    service = object.__new__(amap_service_module.AmapService)
    photos = service.get_poi_photos(poi_name="景山公园", city="北京")

    assert photos == ["https://example.com/jingshan.jpg"]
    assert captured["params"]["region"] == "北京"
    assert captured["params"]["city_limit"] == "true"


def test_get_poi_photos_uses_poi_id_detail_endpoint_first(monkeypatch):
    install_amap_service_import_stubs()
    amap_service_module = load_amap_service_module()

    calls = []

    class DummyResponse:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    def fake_get(url, params=None, timeout=None):
        calls.append((url, params))
        if "place/detail" in url:
            return DummyResponse(
                {
                    "pois": [
                        {
                            "photos": [
                                {"url": "https://example.com/forbidden-city.jpg"}
                            ]
                        }
                    ]
                }
            )
        raise AssertionError("text search fallback should not run when detail returns photos")

    monkeypatch.setattr(amap_service_module.requests, "get", fake_get)

    service = object.__new__(amap_service_module.AmapService)
    photos = service.get_poi_photos(poi_id="B000A8UIN8", poi_name="故宫博物院", city="北京")

    assert photos == ["https://example.com/forbidden-city.jpg"]
    assert any("place/detail" in url for url, _ in calls)

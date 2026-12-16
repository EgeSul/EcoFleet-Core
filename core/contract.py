"""API sözleşmesi: uygulamanın açık yüzeyi (yollar ve HTTP yöntemleri) ve arayüzün çağırdığı uçlar."""
import re
from typing import Dict, List

HTTP_METHODS = ("get", "post", "put", "patch", "delete")


def api_surface(app=None) -> Dict[str, List[str]]:
    """{yol: [yöntemler]} — OpenAPI şemasından (kimlik doğrulama gerektirmeyen ve gerektiren tüm uçlar)."""
    if app is None:
        from main import app as application  # gecikmeli: yalnızca sözleşme denetiminde
        app = application
    schema = app.openapi()
    surface = {}
    for path, operations in schema.get("paths", {}).items():
        methods = sorted(method.upper() for method in operations if method in HTTP_METHODS)
        if methods:
            surface[path] = methods
    return dict(sorted(surface.items()))


def path_matches(ui_path: str, api_paths: List[str]) -> bool:
    """Arayüz yolu (ör. /vehicles/{id}) API şablonlarından birine uyuyor mu? Parametre adları önemsizdir."""
    candidate = "/api" + ui_path.split("?", 1)[0]
    for template in api_paths:
        pattern = "^" + re.sub(r"\{[^}]+\}", r"[^/]+", template) + "$"
        if re.match(pattern, candidate):
            return True
    return False

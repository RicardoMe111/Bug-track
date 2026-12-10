import importlib
import warnings


def test_testclient_uses_httpx2_backend():
    """Starlette TestClient 必须加载 httpx2，而不是旧 httpx。"""
    import starlette.testclient as testclient

    assert testclient.httpx.__name__ == "httpx2"


def test_importing_testclient_emits_no_starlette_deprecation_warning():
    """重新导入 TestClient 时不应再产生 Starlette 弃用告警。"""
    from starlette.exceptions import StarletteDeprecationWarning

    import starlette.testclient as testclient

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        importlib.reload(testclient)

    offenders = [
        warning
        for warning in caught
        if issubclass(warning.category, StarletteDeprecationWarning)
    ]
    assert offenders == [], [str(warning.message) for warning in offenders]

"""Los valores por defecto del código deben coincidir con `.env.example`.

`.env` está en `.gitignore`: en el CI y en un despliegue solo cuentan los valores por defecto del
código, así que si divergen de `.env.example` las mediciones locales no son reproducibles.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def code_defaults() -> dict[str, str]:
    source = (ROOT / "app" / "config.py").read_text("utf-8")
    return dict(re.findall(r'os\.getenv\("(\w+)",\s*"([^"]*)"\)', source))


def example_values() -> dict[str, str]:
    lines = (ROOT / ".env.example").read_text("utf-8").splitlines()
    pairs = [line.split("=", 1) for line in lines if "=" in line and not line.startswith("#")]
    return {key.strip(): value.strip() for key, value in pairs}


def test_env_example_matches_the_defaults_in_code():
    defaults = code_defaults()
    assert defaults, "no se encontraron valores por defecto en app/config.py"
    for key, value in example_values().items():
        assert key in defaults, f"{key} está en .env.example pero no en app/config.py"
        assert defaults[key] == value, f"{key}: .env.example={value!r}, código={defaults[key]!r}"


def test_every_tunable_default_is_documented_in_env_example():
    documented = set(example_values())
    missing = set(code_defaults()) - documented - {"DATA_DIR"}
    assert not missing, f"faltan en .env.example: {sorted(missing)}"

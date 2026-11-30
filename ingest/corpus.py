"""Definición del corpus. Textos oficiales de EUR-Lex."""

CORPUS = {
    "ai-act": {
        "celex": "32024R1689",
        "short": "AI Act",
        "official": "Reglamento (UE) 2024/1689",
        "expected_articles": 113,
        "expected_annexes": 13,
    },
    "rgpd": {
        "celex": "32016R0679",
        "short": "RGPD",
        "official": "Reglamento (UE) 2016/679",
        "expected_articles": 99,
        "expected_annexes": 0,
    },
}


def eurlex_url(celex: str, lang: str) -> str:
    return f"https://eur-lex.europa.eu/legal-content/{lang}/TXT/HTML/?uri=CELEX:{celex}"


def raw_filename(key: str, lang: str) -> str:
    return f"{key}_{lang.lower()}.html"

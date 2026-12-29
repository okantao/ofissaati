from pydantic import AfterValidator


def _reject_nul(value: str) -> str:
    # PostgreSQL metin alanı NUL karakteri saklayamaz; denetlenmezse 500 hatasına dönüşür.
    if "\x00" in value:
        raise ValueError("Metin geçersiz karakter içeriyor.")
    return value


NoNul = AfterValidator(_reject_nul)

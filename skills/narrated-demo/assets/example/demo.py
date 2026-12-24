"""Example demo: coupon field in a shopping cart."""

from pathlib import Path

# pylint: disable=import-error
from playwright.sync_api import Page  # type: ignore[import-not-found]


def setup(page: Page) -> None:
    """Open the cart off camera.

    Args:
        page: Browser page.
    """
    page.goto(Path(__file__).with_name("index.html").as_uri())


def _apply(page: Page, code: str) -> None:
    field = page.get_by_label("Cupom")
    field.click()
    field.clear()
    field.press_sequentially(code, delay=110)
    page.get_by_role("button", name="Aplicar").click()


def invalid_coupon(page: Page) -> None:
    """Try a coupon that does not exist.

    Args:
        page: Browser page.
    """
    _apply(page, "VERAO10")
    page.get_by_text("Cupom inválido").wait_for()


def valid_coupon(page: Page) -> None:
    """Apply a valid coupon.

    Args:
        page: Browser page.
    """
    _apply(page, "NATAL20")
    page.get_by_text("Cupom aplicado").wait_for()


def show_total(page: Page) -> None:
    """Point at the new total.

    Args:
        page: Browser page.
    """
    page.locator("#total").hover()


STEPS = [
    (
        "Novo campo de cupom",
        "Agora o carrinho aceita cupons de desconto. O campo fica no resumo da compra, "
        "logo acima do total.",
        None,
    ),
    (
        "Cupom inválido",
        "Se o código não existe ou já expirou, a loja avisa na hora, "
        "e o total não muda.",
        invalid_coupon,
    ),
    (
        "Cupom válido",
        "Com um código válido, basta digitar e clicar em aplicar. "
        "O desconto aparece no resumo.",
        valid_coupon,
    ),
    (
        "Total atualizado",
        "O total cai de quinhentos para quatrocentos reais, sem recarregar a página. "
        "É só seguir com a compra.",
        show_total,
    ),
]

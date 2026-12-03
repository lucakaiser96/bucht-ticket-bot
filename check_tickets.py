import os
import sys
import requests
from playwright.sync_api import sync_playwright

URL = "https://tixforgigs.shop/de/events/75574"
BOT_TOKEN = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
CHAT_ID = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()

IGNORED_KEYWORDS = ("parkticket", "caravan", "kuschelmuschel")
SECTION_HEADERS = {
    "tickets",
    "parken",
    "caravan",
    "zelte buchen",
    "wiederverkauf",
    "wiederverkäufe",
    "resale",
}


def send_telegram(message: str) -> None:
    if not BOT_TOKEN or not CHAT_ID:
        print("FEHLER: TELEGRAM_BOT_TOKEN oder TELEGRAM_CHAT_ID fehlt.")
        sys.exit(1)

    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": message,
        "disable_web_page_preview": False,
    }
    resp = requests.post(api_url, json=payload, timeout=15)
    resp.raise_for_status()
    print("Telegram-Nachricht erfolgreich gesendet.")


def check_tickets() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            locale="de-DE",
            extra_http_headers={"Accept-Language": "de-DE,de;q=0.9"},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()
        page.goto(URL, wait_until="networkidle", timeout=45000)
        page.wait_for_selector("text=Stammgast Special", timeout=30000)
        page.wait_for_timeout(2000)

        cards = page.evaluate("""
            (sectionHeaders) => {
                const countAdds = (el) => Array.from(el.querySelectorAll('*'))
                    .filter(n => n.children.length === 0 && n.textContent.trim() === 'add').length;

                const icons = Array.from(document.querySelectorAll('*'))
                    .filter(el => el.children.length === 0 && el.textContent.trim() === 'add');

                return icons.map(icon => {
                    const btn = icon.closest('button, [role="button"], a') || icon.parentElement;
                    const style = window.getComputedStyle(btn);
                    const disabled = Boolean(
                        btn.disabled ||
                        btn.getAttribute('aria-disabled') === 'true' ||
                        btn.classList.contains('disabled') ||
                        style.pointerEvents === 'none' ||
                        parseFloat(style.opacity) < 0.9
                    );

                    // So weit nach oben wandern, wie der Container noch genau zu DIESEM einen '+'-Button gehört
                    let card = btn;
                    while (
                        card.parentElement &&
                        card.parentElement !== document.body &&
                        countAdds(card.parentElement) === 1 &&
                        card.parentElement.innerText.length < 700
                    ) {
                        card = card.parentElement;
                    }

                    const rawText = (card ? card.innerText : '').trim();
                    const lines = rawText
                        .split('\\n')
                        .map(s => s.trim())
                        .filter(s => s && !sectionHeaders.includes(s.toLowerCase()));

                    return {
                        title: lines[0] || 'Unbekanntes Ticket',
                        fullText: rawText.toLowerCase(),
                        enabled: !disabled
                    };
                });
            }
        """, list(SECTION_HEADERS))

        browser.close()

    available_festival_tickets = []
    ignored_available = []

    for card in cards:
        if not card["enabled"]:
            continue

        if any(kw in card["fullText"] for kw in IGNORED_KEYWORDS):
            ignored_available.append(card["title"])
        else:
            available_festival_tickets.append(card["title"])

    print(
        f"Geprüfte Karten: {len(cards)} | "
        f"Kaufbare Festivaltickets: {len(available_festival_tickets)} | "
        f"Ignoriert: {ignored_available}"
    )

    if available_festival_tickets:
        ticket_list = "\n".join(f"• {name}" for name in available_festival_tickets)
        msg = (
            "🎟️ BUCHT DER TRÄUMER 2027 ALARM!\n\n"
            f"Folgende Ticket(s) sind jetzt kaufbar:\n{ticket_list}\n\n"
            f"Direktlink:\n{URL}"
        )
        send_telegram(msg)
    else:
        print("Keine Festivaltickets verfügbar (nur Parkticket/Caravan/Zelt oder ausverkauft).")


if __name__ == "__main__":
    check_tickets()

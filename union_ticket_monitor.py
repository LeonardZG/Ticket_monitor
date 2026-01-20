import argparse
import hashlib
import os
import random
import time
import requests
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeoutError
from dotenv import load_dotenv
load_dotenv()



TG_TOKEN = os.environ.get("TG_BOT_TOKEN")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID")


def tg_send(text: str) -> None:
    if not TG_TOKEN or not TG_CHAT_ID:
        raise RuntimeError("Setze TG_BOT_TOKEN und TG_CHAT_ID als Umgebungsvariablen.")
    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
    r = requests.post(url, data={
        "chat_id": TG_CHAT_ID,
        "text": text,
        "disable_web_page_preview": True,
    }, timeout=20)
    r.raise_for_status()


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def check_page(page, url: str) -> dict:
    page.goto(url, wait_until="domcontentloaded", timeout=45_000)
    page.wait_for_timeout(6000)

    content = page.content()
    title = page.title()

    a_count = page.locator("a").count()
    btn_count = page.locator("button").count()
    tr_count = page.locator("tr").count()
    li_count = page.locator("li").count()
    card_count = page.locator("[role='row'], [role='listitem'], table, tbody").count()

    cta_hits = []
    button_like = page.locator("button, a, input[type='submit']")
    try:
        n = min(button_like.count(), 80)
        for i in range(n):
            t = (button_like.nth(i).inner_text() or "").strip().lower()
            if any(k in t for k in ["ticket", "warenkorb", "kaufen", "weiter", "auswählen", "angebot"]):
                cta_hits.append(t)
    except Exception:
        pass

    dom_hash = sha(content)

    return {
        "url": url,
        "title": title,
        "dom_hash": dom_hash,
        "a_count": a_count,
        "btn_count": btn_count,
        "tr_count": tr_count,
        "li_count": li_count,
        "card_count": card_count,
        "cta_hits": list(dict.fromkeys(cta_hits))[:10],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="URL der Zweitmarkt/Spiel-Seite (nach Login)")
    ap.add_argument("--profile-dir", default=os.path.expanduser("~/union-monitor-profile"),
                    help="Ordner für persistenten Browser-Login (wird angelegt)")
    ap.add_argument("--interval", type=int, default=90, help="Sekunden zwischen Checks")
    ap.add_argument("--jitter", type=int, default=20, help="Zufalls-Plus/Minus Sekunden")
    ap.add_argument("--headful", action="store_true", help="Browser sichtbar starten (für Login)")
    args = ap.parse_args()

    os.makedirs(args.profile_dir, exist_ok=True)
    baseline = None

    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            user_data_dir=args.profile_dir,
            headless=not args.headful,
        )
        page = browser.new_page()

        tg_send("🟡 Union Monitor gestartet.")

        while True:
            try:
                result = check_page(page, args.url)

                score_now = (
                    result["a_count"]
                    + result["btn_count"]
                    + result["tr_count"]
                    + result["li_count"]
                    + 3 * result["card_count"]
                )

                if baseline is None:
                    baseline = result
                    score_base = score_now
                    print(f"[BASELINE] {result['title']} | score={score_base}")
                    tg_send(f"✅ Baseline gesetzt.\n{result['title']}\nScore: {score_base}")
                else:
                    score_base = (
                        baseline["a_count"]
                        + baseline["btn_count"]
                        + baseline["tr_count"]
                        + baseline["li_count"]
                        + 3 * baseline["card_count"]
                    )

                    changed = result["dom_hash"] != baseline["dom_hash"]
                    bigger = score_now > score_base + 10

                    if bigger or (changed and result["cta_hits"]):
                        msg = (
                            f"🎟️ MÖGLICHE TICKETS / ÄNDERUNG!\n"
                            f"{result['title']}\n{args.url}\n\n"
                            f"Score: {score_base} → {score_now}\n"
                            f"a {baseline['a_count']}→{result['a_count']} | "
                            f"btn {baseline['btn_count']}→{result['btn_count']} | "
                            f"tr {baseline['tr_count']}→{result['tr_count']} | "
                            f"li {baseline['li_count']}→{result['li_count']}"
                        )
                        if result["cta_hits"]:
                            msg += f"\nSignale: {', '.join(result['cta_hits'][:5])}"
                        tg_send(msg)

                        # baseline aktualisieren, um Spam zu vermeiden
                        baseline = result

                    print(f"[OK] {result['title']} | score {score_base}->{score_now} changed={changed}")

            except PWTimeoutError:
                print("[TIMEOUT] Seite hat zu lange gebraucht.")
            except Exception as e:
                print(f"[ERROR] {e}")

            sleep_for = max(20, args.interval + random.randint(-args.jitter, args.jitter))
            time.sleep(sleep_for)


if __name__ == "__main__":
    main()


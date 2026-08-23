import os
import time
import random
import re
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from fake_useragent import UserAgent
import cloudscraper
import requests
from urllib.parse import urljoin
import urllib3
import ssl
import certifi # Hinzugefügt für Ihre neuen Funktionen

# --- Konfiguration ---
doi_url = "https://arxiv.org/abs/2503.21705"
download_dir = os.path.abspath("downloads")
WAIT_TIMEOUT = 20
# --- Ende Konfiguration ---

# Sicherstellen, dass das Download-Verzeichnis existiert
os.makedirs(download_dir, exist_ok=True)

# Zufälliger User-Agent für Stealth (wird für Selenium verwendet)
ua = UserAgent()
selenium_user_agent = ua.random

# Chrome Optionen (Download-spezifische Prefs sind nicht mehr nötig)
options = Options()
options.add_argument(f"user-agent={selenium_user_agent}")
options.add_argument("--window-size=1920,1080")
options.add_argument("--disable-blink-features=AutomationControlled")
options.add_experimental_option("excludeSwitches", ["enable-automation"])
options.add_experimental_option('useAutomationExtension', False)
# options.add_argument("--headless=new")

# Starte Chrome mit WebDriver Manager
service = Service(ChromeDriverManager().install())
driver = webdriver.Chrome(service=service, options=options)
wait = WebDriverWait(driver, WAIT_TIMEOUT)

# --- Hilfsfunktionen ---
def sanitize_filename(filename):
    """Entfernt ungültige Zeichen aus einem Dateinamen."""
    filename = filename.replace('/', '_').replace('%', '_')
    filename = re.sub(r'[<>:"\\|?*]', '', filename)
    return filename

def extract_pdf_url_from_element(element, base_url):
    """Extrahiert die PDF-URL aus einem gefundenen Element."""
    try:
        # Priorität: href Attribut
        href = element.get_attribute('href')
        if href:
            # Relative URLs in absolute umwandeln
            return urljoin(base_url, href)

        # Fallback: onclick Attribut
        onclick = element.get_attribute('onclick')
        if onclick and 'window.open' in onclick:
            url_match = re.search(r"window\.open\(['\"](.*?)['\"]", onclick)
            if url_match:
                url = url_match.group(1)
                return urljoin(base_url, url)
        return None
    except Exception as e:
        print(f"[!] Fehler beim Extrahieren der PDF-URL: {e}")
        return None

# ==============================================================================
# --- Download-Funktionen (GARANTIERT UNVERÄNDERT, 1:1 AUS IHRER VORLAGE) ---
# ==============================================================================
SAFARI_USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36"

COMMON_HEADERS = {
    'User-Agent': SAFARI_USER_AGENT,
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'de-DE,de;q=0.9',
    'Accept-Encoding': 'gzip, deflate, br',
    'Sec-Fetch-Dest': 'document',
    'Sec-Fetch-Mode': 'navigate',
    'Sec-Fetch-Site': 'none',
    'Connection': 'keep-alive',
}

def download_pdf_with_cloudscraper(pdf_url, verify_ssl=True):
    print(f"  Versuche PDF von: {pdf_url} (Cloudscraper, SSL verify: {verify_ssl})")
    
    try:
        scraper = cloudscraper.create_scraper(
            browser={ 
                'browser': 'safari',
                'platform': 'darwin',
                'mobile': False,
                'custom': SAFARI_USER_AGENT
            },
            delay=10
        )

        if verify_ssl:
            scraper.verify = certifi.where()
        else:
            scraper.verify = False
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        
        response = scraper.get(pdf_url, headers=COMMON_HEADERS, timeout=60)
        print(f"    Status Code: {response.status_code}")
        response.raise_for_status()
        
        content_type = response.headers.get('Content-Type', '').lower()
        if 'application/pdf' not in content_type and \
           not ('application/octet-stream' in content_type and pdf_url.lower().endswith('.pdf')):
            print(f"    Warnung: Content-Type ist nicht PDF: '{content_type}' für {pdf_url}.")
            return None 
            
        if not response.content.startswith(b'%PDF'):
            print(f"    Warnung: Der heruntergeladene Inhalt von {pdf_url} scheint kein PDF zu sein (fehlender %PDF-Header).")
            return None

        print(f"    PDF erfolgreich heruntergeladen von {pdf_url} ({len(response.content)} bytes).")
        return response.content
        
    except requests.exceptions.SSLError as e:
        print(f"    SSL-Fehler mit cloudscraper für {pdf_url}: {e}")
        if verify_ssl:
            print("    Fallback: Versuche ohne SSL-Verifikation mit cloudscraper...")
            return download_pdf_with_cloudscraper(pdf_url, verify_ssl=False)
        
    except requests.exceptions.HTTPError as e:
        print(f"    HTTP Fehler mit cloudscraper für {pdf_url}: {e.response.status_code} - {e}")
    except cloudscraper.exceptions.CloudflareChallengeError as e:
        print(f"    Cloudflare Challenge fehlgeschlagen für {pdf_url}: {e}")
    except requests.exceptions.ConnectionError as e:
        print(f"    Verbindungsfehler mit cloudscraper bei {pdf_url}: {e}")
    except requests.exceptions.Timeout:
        print(f"    Timeout mit cloudscraper beim Versuch, {pdf_url} herunterzuladen.")
    except Exception as e: 
        print(f"    Allgemeiner Fehler mit cloudscraper für {pdf_url}: {type(e).__name__} - {e}")
    
    print(f"  Fallback zu standard requests für {pdf_url}...")
    return download_pdf_with_requests(pdf_url, verify_ssl=True)

def download_pdf_with_requests(pdf_url, verify_ssl=True):
    """Fallback-Methode mit standard requests."""
    print(f"    Versuche PDF von: {pdf_url} (Requests, SSL verify: {verify_ssl})")
    try:
        session = requests.Session()
        session.headers.update(COMMON_HEADERS)
        
        if verify_ssl:
            session.verify = certifi.where()
        else:
            session.verify = False
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        
        response = session.get(pdf_url, timeout=60)
        print(f"      Status Code: {response.status_code}")
        response.raise_for_status()
        
        content_type = response.headers.get('Content-Type', '').lower()
        if 'application/pdf' not in content_type and \
           not ('application/octet-stream' in content_type and pdf_url.lower().endswith('.pdf')):
            print(f"      Warnung: Content-Type ist nicht PDF: '{content_type}'")
            return None
        
        if not response.content.startswith(b'%PDF'):
            print(f"      Warnung: Inhalt von {pdf_url} (requests) scheint kein PDF zu sein.")
            return None
            
        print(f"      PDF erfolgreich via requests heruntergeladen ({len(response.content)} Bytes).")
        return response.content
        
    except requests.exceptions.SSLError as e:
        print(f"      SSL-Fehler auch mit standard requests für {pdf_url}: {e}")
        if verify_ssl:
            print("      Letzter Versuch ohne SSL-Verifikation mit requests...")
            return download_pdf_with_requests(pdf_url, verify_ssl=False)
    except requests.exceptions.HTTPError as e:
        print(f"      HTTP Fehler mit requests für {pdf_url}: {e.response.status_code} - {e}")
    except Exception as e:
        print(f"      Allgemeiner Fehler mit standard requests für {pdf_url}: {type(e).__name__} - {e}")
    
    return None
# --- Ende der unveränderten Download-Funktionen ---
# ==============================================================================


# +++ HAUPTPROGRAMM +++
downloaded_file_path = None
try:
    print(f"[+] Öffne Ziel-URL: {doi_url}")
    driver.get(doi_url)

    # --- Cookie-Banner behandeln ---
    try:
        cookie_xpath = "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'accept') or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'zustimmen') or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'allow') or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'agree')]"
        cookie_btn = wait.until(EC.element_to_be_clickable((By.XPATH, cookie_xpath)))
        driver.execute_script("arguments[0].scrollIntoView(true);", cookie_btn)
        time.sleep(0.5)
        cookie_btn.click()
        print("[✓] Generischer Cookie-Banner geklickt.")
        time.sleep(random.uniform(1.0, 2.0))
    except (TimeoutException, NoSuchElementException):
        print("[*] Kein üblicher Cookie-Banner gefunden.")
    except Exception as e:
        print(f"[!] Fehler beim Klicken des Cookie-Banners: {e}")

    # --- PDF-Link-Suche (unverändert) ---
    print("[*] Suche PDF-Button/Link mit mehreren Strategien...")
    pdf_button = None
    pdf_url = None
    search_xpaths = [
        "//a[contains(@href, '.pdf')]",
        "//a[normalize-space(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'))='pdf']",
        "//a[contains(normalize-space(.), 'PDF')]",
        "//a[contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'pdf')]",
        "//button[contains(normalize-space(.), 'PDF')]",
        "//a[contains(@href, '/doi/pdf/')]",
    ]

    for i, xpath in enumerate(search_xpaths):
        try:
            elements = driver.find_elements(By.XPATH, xpath)
            for element in elements:
                if element.is_displayed() and element.is_enabled():
                    pdf_url = extract_pdf_url_from_element(element, driver.current_url)
                    if pdf_url:
                        print(f"[✓] PDF-URL gefunden mit Strategie {i+1}: {pdf_url}")
                        pdf_button = element
                        break
            if pdf_button:
                break
        except Exception:
            continue
    
    if not pdf_url:
        raise NoSuchElementException("Keine gültige PDF-URL auf der Seite gefunden.")

    # --- Download ---
    print(f"\n[*] Starte Download-Versuch für: {pdf_url}")
    
    pdf_content = download_pdf_with_cloudscraper(pdf_url)

    if pdf_content:
        # Erstelle einen sauberen Dateinamen
        try:
            filename_base = urlparse(doi_url).path.strip('/')
            if not filename_base:
                filename_base = urlparse(pdf_url).path.strip('/')
            
            # Nehmen Sie den letzten Teil des Pfades
            filename_base = filename_base.split('/')[-1]
            clean_filename = f"{sanitize_filename(filename_base)}.pdf"
        except Exception:
            clean_filename = "downloaded_article.pdf"

        # Speichere den Inhalt in einer Datei
        downloaded_file_path = os.path.join(download_dir, clean_filename)
        with open(downloaded_file_path, 'wb') as f:
            f.write(pdf_content)
        
        print(f"\n[✓][✓] PDF ERFOLGREICH GESPEICHERT UNTER: {downloaded_file_path}")
    else:
        print("\n[!!!] Alle Download-Versuche (Cloudscraper und Requests) sind fehlgeschlagen.")
        raise Exception("PDF konnte nicht heruntergeladen werden.")


except (TimeoutException, NoSuchElementException) as e:
    print(f"\n[!] FEHLER bei der Seitennavigation: {e}")
except Exception as e:
    print(f"\n[!] EIN UNERWARTETER FEHLER ist aufgetreten: {e}")
finally:
    print("\n[*] Schließe den WebDriver.")
    if 'driver' in locals() and driver:
        driver.quit()

    if downloaded_file_path and os.path.exists(downloaded_file_path):
        print(f"[*] Endgültiger Status: Datei '{os.path.basename(downloaded_file_path)}' existiert im Download-Verzeichnis.")
    else:
        print("[*] Endgültiger Status: Download war nicht erfolgreich.")
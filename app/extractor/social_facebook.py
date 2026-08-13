import os
import re
import time
import random
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

ABOUT_TAB_URLS = {
    "intro": "directory_intro",
    "kategori": "directory_category",
    "detail_pribadi": "directory_personal_details",
    "pekerjaan": "directory_work",
    "pendidikan": "directory_education",
    "info_kontak": "directory_contact_info",
    "privasi_dan_info_hukum": "directory_privacy_and_legal_info",
    "nama": "directory_names",
}

NOISE_PATTERNS = [re.compile(r"^Dibagikan kepada"), re.compile(r"^Edit ")]

def parse_netscape_cookies(file_path):
    cookies = []
    if not os.path.exists(file_path):
        return cookies
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.strip().split("\t")
            if len(parts) < 7:
                continue
            cookie = {
                "domain": parts[0],
                "path": parts[2],
                "secure": parts[3].upper() == "TRUE",
                "name": parts[5],
                "value": parts[6],
            }
            expires = int(parts[4])
            if expires > 0:
                cookie["expires"] = expires
            cookies.append(cookie)
    return cookies

def is_noise(text):
    return any(p.search(text) for p in NOISE_PATTERNS)

def extract_profile_name(page):
    try:
        dom_result = page.evaluate('''() => {
            const followersA = document.querySelector('a[href*="/followers/"]');
            if (!followersA) return null;
            let container = followersA.closest('div');
            for (let i = 0; i < 6 && container; i++) {
                container = container.parentElement;
            }
            if (!container) return null;
            const skip = new Set(['Bagikan pendapat...', 'Dasbor', 'Edit', 'Edit profil', 'Lihat rekomendasi']);
            const lines = container.innerText.split('\\n').map(s => s.trim()).filter(Boolean);
            for (const line of lines) {
                if (line.includes('pengikut') || line.includes('mengikuti')) continue;
                if (skip.has(line)) continue;
                if (line.length < 2 || line.length > 60) continue;
                return line;
            }
            return null;
        }''')
        if dom_result: return dom_result
    except Exception: pass

    try:
        og_title = page.evaluate("() => document.querySelector('meta[property=\"og:title\"]')?.content || null")
        if og_title and og_title.strip().lower() != "facebook":
            return og_title.replace(" | Facebook", "").strip()
    except Exception: pass
    return None

def extract_follow_counts(page):
    try:
        return page.evaluate('''() => {
            function parseCount(selector) {
                const a = document.querySelector(selector);
                if (!a) return null;
                const strong = a.querySelector('strong');
                return strong ? strong.innerText.trim() : null;
            }
            return {
                followers: parseCount('a[href*="/followers/"]'),
                following: parseCount('a[href*="/following/"]')
            };
        }''')
    except Exception:
        return {"followers": None, "following": None}

def extract_profile_photo_url(page):
    try:
        url = page.evaluate('''() => {
            const labeledSvg = document.querySelector('svg[aria-label*="foto profil" i], svg[aria-label*="profile picture" i]');
            if (labeledSvg) {
                const img = labeledSvg.querySelector('image');
                if (img) return img.getAttribute('xlink:href') || img.getAttribute('href');
            }
            const ogImage = document.querySelector('meta[property="og:image"]');
            return ogImage ? ogImage.content : null;
        }''')
        if url: return url
    except Exception: pass
    return None

def extract_sections(page):
    raw = page.evaluate('''() => {
        const sections = document.querySelectorAll('section[aria-labelledby]');
        const result = [];
        sections.forEach(sec => {
            const h2span = sec.querySelector('h2 span');
            const h2 = sec.querySelector('h2');
            const title = h2span ? h2span.innerText : (h2 ? h2.innerText : null);
            if (!title) return;
            let seen = new Set();
            let values = [];
            sec.querySelectorAll('span[dir="auto"]').forEach(span => {
                const t = (span.innerText || '').trim();
                if (!t || t === title.trim() || seen.has(t)) return;
                seen.add(t);
                values.push(t);
            });
            result.push({ title: title.trim(), values });
        });
        return result;
    }''')
    return [
        {"title": s["title"], "values": [v for v in s["values"] if not is_noise(v)]}
        for s in raw
    ]

def scrape_facebook_profile_sync(target_url: str, cookie_file: str, proxies: list, tipe: str = "profile", limit_count: int = 50, headless: bool = True):
    cookies = parse_netscape_cookies(cookie_file)
    if not cookies:
        return None, "Failed to load cookies or cookie file not found."

    base_profile_url = target_url.rstrip("/")

    def run_attempt(use_proxy):
        proxy = random.choice(proxies) if (use_proxy and proxies) else None
        
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=headless)
                context_kwargs = {"user_agent": USER_AGENT, "viewport": {"width": 1280, "height": 900}}
                if proxy:
                    context_kwargs["proxy"] = proxy
                
                context = browser.new_context(**context_kwargs)

                try:
                    context.add_cookies(cookies)
                except Exception as e:
                    browser.close()
                    return None, f"Cookie error: {e}"

                page = context.new_page()

                def route_intercept(route):
                    if route.request.resource_type in ["image", "media", "font", "stylesheet"]:
                        route.abort()
                    else:
                        route.continue_()
                page.route("**/*", route_intercept)

                try:
                    # ===== PROFILE =====
                    if tipe == "profile":
                        page.goto(target_url, wait_until="domcontentloaded", timeout=20000)
                        time.sleep(1.5)

                        if "login" in page.url:
                            browser.close()
                            return None, "blocked_or_invalid_cookie"

                        profile_data = {
                            "url": base_profile_url,
                            "name": extract_profile_name(page),
                            "profile_photo_url": extract_profile_photo_url(page),
                            **extract_follow_counts(page),
                            "about_sections": {},
                        }

                        for tab_label, url_suffix in ABOUT_TAB_URLS.items():
                            tab_url = f"{base_profile_url}/{url_suffix}"
                            try:
                                page.goto(tab_url, wait_until="domcontentloaded", timeout=10000)
                                try:
                                    page.wait_for_selector("section[aria-labelledby]", timeout=1500)
                                except Exception:
                                    pass
                                
                                time.sleep(0.3) 
                                profile_data["about_sections"][tab_label] = extract_sections(page)
                            except Exception:
                                profile_data["about_sections"][tab_label] = []

                        browser.close()
                        return profile_data, None

                    # ===== FRIEND =====
                    elif tipe == "friend":
                        target_friends_url = f"{base_profile_url}/friends"
                        page.goto(target_friends_url, wait_until="domcontentloaded", timeout=20000)
                        time.sleep(2)

                        if "login" in page.url:
                            browser.close()
                            return None, "blocked_or_invalid_cookie"

                        profile_name = None
                        try:
                            page.wait_for_selector("h1", timeout=5000)
                            profile_name = page.locator("h1").first.inner_text()
                        except Exception:
                            pass
                        
                        friends_data = []
                        seen_urls = set()
                        
                        max_scrolls = min((limit_count // 10) + 3, 100) 

                        for _ in range(max_scrolls):
                            current_friends = page.evaluate('''() => {
                                let extracted = [];
                                let links = document.querySelectorAll('a[role="link"], a[href*="facebook.com/"], a[href*="profile.php?id="]');
                                
                                links.forEach(link => {
                                    let name = link.innerText.trim();
                                    let url = link.href;
                                    
                                    if (name.length > 2 && name.length < 50 && !name.includes('\\n')) {
                                        let invalidUrls = ['/friends', '/about', '/photos', '/videos', '/groups', 'support', 'help'];
                                        let isInvalid = invalidUrls.some(invalid => url.includes(invalid));
                                        
                                        if (!isInvalid) {
                                            extracted.push({ name: name, url: url });
                                        }
                                    }
                                });
                                return extracted;
                            }''')
                            
                            for f in current_friends:
                                clean_url = f['url'].split('?')[0] # Hapus parameter tracker URL
                                if clean_url not in seen_urls:
                                    seen_urls.add(clean_url)
                                    friends_data.append({"name": f['name'], "url": clean_url})
                            
                            if len(friends_data) >= limit_count:
                                break
                            
                            page.keyboard.press("End")
                            time.sleep(2.0)
                        
                        friends_data = friends_data[:limit_count]

                        result_data = {
                            "url": base_profile_url,
                            "type": "friend",
                            "limit_requested": limit_count,
                            "total_scraped": len(friends_data),
                            "friends": friends_data
                        }

                        browser.close()
                        return result_data, None

                except Exception as e:
                    browser.close()
                    return None, f"Extraction exception: {str(e)}"
                    
        except Exception as crash_err:
            import traceback
            print("\n" + "="*60)
            print("PLAYWRIGHT CRASH")
            traceback.print_exc()
            print("="*60 + "\n")
            return None, f"Playwright Crash (Has 'playwright install' been run?): {str(crash_err)}"

    profile_data, error = run_attempt(use_proxy=False)
    if profile_data is None and error == "blocked_or_invalid_cookie" and proxies:
        profile_data, error = run_attempt(use_proxy=True)

    if profile_data is None:
        return None, error

    return profile_data, None
import os
import re
import time
import random
from playwright.sync_api import sync_playwright

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

NOT_FOUND_MARKERS = ["This account doesn't exist", "doesn't exist", "page doesn't exist"]
SUSPENDED_MARKERS = ["Account suspended"]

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

def detect_page_status(page):
    try:
        body_text = page.evaluate("() => document.body.innerText || ''")
    except Exception:
        return None
    for marker in SUSPENDED_MARKERS:
        if marker in body_text:
            return "suspended"
    for marker in NOT_FOUND_MARKERS:
        if marker in body_text:
            return "not_found"
    return None

def extract_profile_info(page, username):
    data = page.evaluate('''(username) => {
        function textOf(sel) {
            const el = document.querySelector(sel);
            return el ? el.innerText.trim() : null;
        }

        let name = null;
        const nameBlock = document.querySelector('[data-testid="UserName"]');
        if (nameBlock) {
            const lines = nameBlock.innerText.split('\\n').map(s => s.trim()).filter(Boolean);
            if (lines.length > 0) name = lines[0];
        }

        const bio = textOf('[data-testid="UserDescription"]');

        function followCount(hrefSuffixes) {
            for (const suffix of hrefSuffixes) {
                const a = document.querySelector(`a[href$="${suffix}"]`);
                if (a) {
                    const text = a.innerText.trim();
                    const match = text.match(/^([\\d,.]+[KMB]?)/i);
                    if (match) return match[1];
                }
            }
            return null;
        }

        const following = followCount(['/following']);
        const followers = followCount(['/verified_followers', '/followers']);
        const joinDate = textOf('[data-testid="UserJoinDate"]');

        let postsCount = null;
        const candidates = Array.from(document.querySelectorAll('div'))
            .filter(el => el.children.length === 0 && /^[\\d.,]+[KMB]?\\s*posts?$/i.test((el.innerText || '').trim()));
        if (candidates.length > 0) {
            postsCount = candidates[0].innerText.trim();
        }

        return { name, bio, following, followers, joinDate, postsCount };
    }''', username)

    if not data.get("name"):
        try:
            title = page.title()
            match = re.match(r"^(.*?)\s*\(@", title)
            if match:
                data["name"] = match.group(1).strip()
        except Exception:
            pass
    return data

def extract_about_page(page):
    return page.evaluate('''() => {
        const pivots = document.querySelectorAll('[data-testid="pivot"]');
        const items = [];
        pivots.forEach(pivot => {
            const lines = pivot.innerText.split('\\n').map(s => s.trim()).filter(Boolean);
            if (lines.length === 0) return;
            const label = lines[0];
            const value = lines.length > 1 ? lines.slice(1).join(' ') : null;
            items.push({ label, value });
        });
        return items;
    }''')

def extract_visible_user_cells(page):
    return page.evaluate('''() => {
        const sidebarColumn = document.querySelector('[data-testid="sidebarColumn"]');
        const cells = document.querySelectorAll('[data-testid="UserCell"]');
        const result = [];

        cells.forEach(cell => {
            if (sidebarColumn && sidebarColumn.contains(cell)) return;

            const link = cell.querySelector('a[href^="/"]');
            const profilePath = link ? link.getAttribute('href').replace(/^\\//, '') : null;
            const profileUrl = profilePath ? `https://x.com/${profilePath}` : null;
            const verified = !!cell.querySelector('[data-testid="icon-verified"]');
            const lines = cell.innerText.split('\\n').map(s => s.trim()).filter(Boolean);
            const name = lines.length > 0 ? lines[0] : null;
            const handleLine = lines.find(l => l.startsWith('@'));

            let bio = null;
            if (handleLine) {
                const idx = lines.indexOf(handleLine);
                const bioLines = lines.slice(idx + 1).filter(l => l !== 'Follow' && l !== 'Following');
                if (bioLines.length > 0) bio = bioLines.join(' ');
            }

            if (!name || !handleLine) return;

            result.push({
                name,
                handle: handleLine || null,
                profile_url: profileUrl,
                verified,
                bio,
            });
        });

        return result;
    }''')

def scrape_x_profile_sync(target_url: str, cookie_file: str, proxies: list, tipe: str = "profile", limit_count: int = 50, headless: bool = True):
    cookies = parse_netscape_cookies(cookie_file)
    if not cookies:
        return None, "Failed to load cookies or cookie file not found."

    base_profile_url = target_url.rstrip("/")
    target_username = base_profile_url.split("/")[-1].split("?")[0].lower()

    def run_attempt(use_proxy):
        proxy = random.choice(proxies) if (use_proxy and proxies) else None
        
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=headless,
                    args=["--disable-blink-features=AutomationControlled"]
                )
                
                context_kwargs = {"user_agent": USER_AGENT, "viewport": {"width": 1280, "height": 900}}
                if proxy:
                    context_kwargs["proxy"] = proxy
                
                context = browser.new_context(**context_kwargs)

                context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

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
                    if tipe == "profile":
                        page.goto(target_url, wait_until="domcontentloaded", timeout=20000)
                        time.sleep(3)

                        if "login" in page.url or "flow/login" in page.url:
                            browser.close()
                            return None, "blocked_or_invalid_cookie"

                        status = detect_page_status(page)
                        if status:
                            browser.close()
                            return None, f"Account is {status}"

                        try:
                            page.wait_for_selector('[data-testid="UserName"]', timeout=10000)
                        except Exception:
                            pass

                        profile_info = extract_profile_info(page, target_username)
                        result_data = {
                            "url": base_profile_url,
                            "type": tipe,
                            "profile": profile_info,
                            "about": []
                        }

                        about_url = f"{base_profile_url}/about"
                        try:
                            page.goto(about_url, wait_until="domcontentloaded", timeout=10000)
                            time.sleep(2)
                            result_data["about"] = extract_about_page(page)
                        except Exception:
                            pass 

                        browser.close()
                        return result_data, None

                    elif tipe in ["following", "followers"]:
                        list_url = f"{base_profile_url}/{tipe}"
                        page.goto(list_url, wait_until="domcontentloaded", timeout=20000)
                        time.sleep(3)

                        if "login" in page.url or "flow/login" in page.url:
                            browser.close()
                            return None, "blocked_or_invalid_cookie"
                        
                        status = detect_page_status(page)
                        if status:
                            browser.close()
                            return None, f"Account is {status}"

                        try:
                            page.wait_for_selector('[data-testid="UserCell"]', timeout=10000)
                        except Exception:
                            pass 

                        extracted_users = []
                        seen_handles = set()
                        stale_rounds = 0
                        max_scrolls = min((limit_count // 10) + 5, 100)

                        for _ in range(max_scrolls):
                            cells = extract_visible_user_cells(page)
                            new_count = 0
                            
                            for u in cells:
                                key = u.get("handle")
                                if key and key not in seen_handles:
                                    seen_handles.add(key)
                                    extracted_users.append(u)
                                    new_count += 1
                                    
                            if len(extracted_users) >= limit_count:
                                break

                            if new_count == 0:
                                stale_rounds += 1
                                if stale_rounds >= 3:
                                    break
                            else:
                                stale_rounds = 0

                            page.keyboard.press("End")
                            time.sleep(random.uniform(1.5, 2.5))

                        extracted_users = extracted_users[:limit_count]

                        result_data = {
                            "url": base_profile_url,
                            "type": tipe,
                            "limit_requested": limit_count,
                            "total_scraped": len(extracted_users),
                            "data": extracted_users
                        }

                        browser.close()
                        return result_data, None

                    else:
                        browser.close()
                        return None, f"Tipe '{tipe}' belum didukung untuk platform X"

                except Exception as e:
                    browser.close()
                    return None, f"Extraction exception: {str(e)}"
                    
        except Exception as crash_err:
            import traceback
            print("\n" + "="*60)
            print("PLAYWRIGHT CRASH (X)")
            traceback.print_exc()
            print("="*60 + "\n")
            return None, f"Playwright Crash: {str(crash_err)}"

    profile_data, error = run_attempt(use_proxy=False)
    if profile_data is None and error == "blocked_or_invalid_cookie" and proxies:
        profile_data, error = run_attempt(use_proxy=True)

    if profile_data is None:
        return None, error

    return profile_data, None
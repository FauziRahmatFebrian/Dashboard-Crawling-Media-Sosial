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

# --- TAMBAHAN UNTUK POSTS / TWEETS ---
def parse_engagement_label(label):
    result = {"replies": None, "reposts": None, "likes": None, "bookmarks": None, "views": None}
    if not label:
        return result
    patterns = {
        "replies": r"([\d,]+)\s+repl",
        "reposts": r"([\d,]+)\s+repost",
        "likes": r"([\d,]+)\s+like",
        "bookmarks": r"([\d,]+)\s+bookmark",
        "views": r"([\d,]+)\s+view",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, label, re.IGNORECASE)
        if match:
            result[key] = match.group(1).replace(",", "")
    return result

def extract_visible_tweets(page):
    return page.evaluate('''() => {
        const sidebarColumn = document.querySelector('[data-testid="sidebarColumn"]');
        const articles = document.querySelectorAll('article[data-testid="tweet"]');
        const result = [];

        articles.forEach(article => {
            if (sidebarColumn && sidebarColumn.contains(article)) return;

            const textEl = article.querySelector('[data-testid="tweetText"]');
            const text = textEl ? textEl.innerText.trim() : null;

            const timeEl = article.querySelector('time');
            const datetime = timeEl ? timeEl.getAttribute('datetime') : null;

            let permalink = null;
            if (timeEl) {
                const link = timeEl.closest('a');
                if (link) permalink = link.href;
            }

            const groupEl = article.querySelector('[role="group"][aria-label]');
            const engagementLabel = groupEl ? groupEl.getAttribute('aria-label') : null;

            const isRepost = /reposted$/i.test(
                (article.querySelector('[data-testid="socialContext"]')?.innerText || '').trim()
            );

            const avatarImg = article.querySelector('[data-testid^="UserAvatar-Container-"] img');
            const avatarUrl = avatarImg ? avatarImg.src : null;

            if (text || permalink) {
                result.push({ text, datetime, permalink, engagementLabel, isRepost, avatarUrl });
            }
        });

        return result;
    }''')
# ------------------------------------

def scrape_x_profile_sync(target_url: str, cookie_file: str, proxies: list, tipe: str = "profile", limit_count: int = 50, headless: bool = True):
    cookies = parse_netscape_cookies(cookie_file)
    if not cookies:
        return None, "Failed to load cookies or cookie file not found."

    base_profile_url = target_url.rstrip("/")
    target_username = base_profile_url.split("/")[-1].split("?")[0].lower()

    def run_attempt(use_proxy):
        proxy = random.choice(proxies) if (use_proxy and proxies) else None
        
        try:
            os.makedirs("/tmp", exist_ok=True)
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

                    elif tipe == "posts":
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
                            page.wait_for_selector('article[data-testid="tweet"]', timeout=10000)
                        except Exception:
                            pass 

                        extracted_posts = []
                        seen_keys = set()
                        stale_rounds = 0
                        scroll_count = 0
                        
                        scroll_batch_size = 6
                        max_scrolls_safety = max(10, (limit_count // scroll_batch_size) * 3)

                        while len(extracted_posts) < limit_count and scroll_count < max_scrolls_safety:
                            tweets = extract_visible_tweets(page)
                            new_count = 0
                            
                            for t in tweets:
                                if len(extracted_posts) >= limit_count:
                                    break
                                
                                key = t.get("permalink") or t.get("text")
                                if key and key not in seen_keys:
                                    seen_keys.add(key)
                                    engagement = parse_engagement_label(t.get("engagementLabel"))
                                    post_data = {
                                        "text": t.get("text"),
                                        "datetime": t.get("datetime"),
                                        "permalink": t.get("permalink"),
                                        "is_repost": t.get("isRepost"),
                                        "avatar_url": t.get("avatarUrl"),
                                        **engagement,
                                    }
                                    extracted_posts.append(post_data)
                                    new_count += 1
                                    
                            if new_count == 0:
                                stale_rounds += 1
                                if stale_rounds >= 3:
                                    break
                            else:
                                stale_rounds = 0

                            if len(extracted_posts) >= limit_count:
                                break

                            page.keyboard.press("End")
                            time.sleep(random.uniform(2.0, 3.5))
                            scroll_count += 1

                        extracted_posts = extracted_posts[:limit_count]
                        result_data = {
                            "url": base_profile_url,
                            "type": tipe,
                            "limit_requested": limit_count,
                            "total_scraped": len(extracted_posts),
                            "scrolls_used": scroll_count,
                            "data": extracted_posts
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
    if profile_data is None and proxies:
        print("[X Scraper] Direct request failed, retrying with proxy fallback...")
        profile_data, error = run_attempt(use_proxy=True)

    if profile_data is None:
        return None, error

    return profile_data, None
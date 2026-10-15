import os
import re
import time
import random
from playwright.sync_api import sync_playwright

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

STOP_WORDS_AFTER_BIO = {"Follow", "Following", "Message", "Edit profile", "Requested"}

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


def extract_profile_via_meta(page):
    data = page.evaluate('''() => {
        function metaContent(prop) {
            const el = document.querySelector(`meta[property="${prop}"]`);
            return el ? el.content : null;
        }
        return {
            ogTitle: metaContent('og:title'),
            ogDescription: metaContent('og:description'),
            ogImage: metaContent('og:image'),
        };
    }''')

    result = {"name": None, "avatar_url": data.get("ogImage"),
               "followers": None, "following": None, "posts": None}

    if data.get("ogTitle"):
        match = re.match(r"^(.*?)\s*\(@", data["ogTitle"])
        if match:
            result["name"] = match.group(1).strip()

    desc = data.get("ogDescription") or ""
    for key, pattern in [("followers", r"([\d.,]+[KMB]?)\s+Followers"),
                          ("following", r"([\d.,]+[KMB]?)\s+Following"),
                          ("posts", r"([\d.,]+[KMB]?)\s+Posts")]:
        m = re.search(pattern, desc, re.IGNORECASE)
        if m:
            result[key] = m.group(1)

    return result


def extract_profile_via_header(page, username):
    data = page.evaluate('''(args) => {
        const username = args.username;
        const stopWords = args.stopWords;

        const header = document.querySelector('header');
        if (!header) return null;

        const avatarImg = header.querySelector(`img[alt="${username}'s profile picture"]`)
            || header.querySelector('img[alt$="profile picture"]');
        const avatarUrl = avatarImg ? avatarImg.src : null;

        const lines = header.innerText.split('\\n').map(s => s.trim()).filter(Boolean);

        const statRegex = /^([\\d.,]+[KMBkm]*)\\s+(posts|followers|following)$/i;
        const statIdxList = [];
        const stats = {};

        lines.forEach((line, idx) => {
            const m = line.match(statRegex);
            if (m) {
                statIdxList.push(idx);
                stats[m[2].toLowerCase()] = m[1];
            }
        });

        const firstStatIdx = statIdxList.length > 0 ? statIdxList[0] : -1;
        const lastStatIdx = statIdxList.length > 0 ? statIdxList[statIdxList.length - 1] : -1;

        let fullName = null;
        if (firstStatIdx > 1) {
            fullName = lines.slice(1, firstStatIdx).join(' ');
        }

        let extraLines = [];
        if (lastStatIdx >= 0) {
            for (let i = lastStatIdx + 1; i < lines.length; i++) {
                if (stopWords.includes(lines[i])) break;
                extraLines.push(lines[i]);
            }
        }

        return {
            username: lines[0] || null,
            fullName,
            avatarUrl,
            stats,
            extraLines,
        };
    }''', {"username": username, "stopWords": list(STOP_WORDS_AFTER_BIO)})

    return data


def scroll_dialog(page):
    return page.evaluate('''() => {
        const dialog = document.querySelector('div[role="dialog"]');
        if (!dialog) return false;

        const candidates = Array.from(dialog.querySelectorAll('div'));
        const scrollEl = candidates.find(
            el => el.scrollHeight > el.clientHeight + 10 && el.clientHeight > 100
        );
        if (!scrollEl) return false;

        scrollEl.scrollTop = scrollEl.scrollHeight;
        return true;
    }''')


def extract_visible_rows(page):
    return page.evaluate('''() => {
        const dialog = document.querySelector('div[role="dialog"]');
        if (!dialog) return [];

        const imgs = dialog.querySelectorAll('img[alt$="profile picture"]');
        const result = [];
        const seen = new Set();
        const buttonLabels = ['Follow', 'Following', 'Remove', 'Requested'];

        imgs.forEach(img => {
            const alt = img.alt || '';
            const match = alt.match(/^(.*)'s profile picture$/);
            const username = match ? match[1] : null;
            if (!username || seen.has(username)) return;
            seen.add(username);

            const row = img.closest('li') || img.closest('div[role="none"]') || img.parentElement;
            let fullName = null;

            if (row) {
                const lines = row.innerText.split('\\n').map(s => s.trim()).filter(Boolean);
                const uIdx = lines.indexOf(username);
                if (uIdx >= 0 && lines.length > uIdx + 1) {
                    const next = lines[uIdx + 1];
                    if (!buttonLabels.includes(next)) fullName = next;
                }
            }

            result.push({
                username,
                full_name: fullName,
                avatar_url: img.src,
                profile_url: `https://www.instagram.com/${username}/`,
            });
        });

        return result;
    }''')


# --- TAMBAHAN UNTUK POSTS ---
def extract_grid_links(page):
    return page.evaluate('''() => {
        const anchors = document.querySelectorAll('main a[href*="/p/"], main a[href*="/reel/"]');
        const result = [];
        const seen = new Set();

        anchors.forEach(a => {
            const href = a.getAttribute('href');
            if (!href || seen.has(href)) return;
            seen.add(href);

            const img = a.querySelector('img');
            result.push({
                post_url: `https://www.instagram.com${href}`,
                thumbnail_url: img ? img.src : null,
                caption_from_thumbnail: img ? img.alt : null,
                is_reel: href.includes('/reel/'),
            });
        });

        return result;
    }''')


def extract_post_detail_via_meta(page):
    data = page.evaluate('''() => {
        function metaContent(prop) {
            const el = document.querySelector(`meta[property="${prop}"]`)
                || document.querySelector(`meta[name="${prop}"]`);
            return el ? el.content : null;
        }
        return {
            ogTitle: metaContent('og:title'),
            ogDescription: metaContent('og:description'),
            ogImage: metaContent('og:image'),
            ogVideo: metaContent('og:video'),
        };
    }''')

    desc = data.get("ogDescription") or ""

    likes_match = re.search(r"([\d.,]+[KMB]?)\s+likes", desc, re.IGNORECASE)
    comments_match = re.search(r"([\d.,]+[KMB]?)\s+comments", desc, re.IGNORECASE)
    date_match = re.search(r"on (\w+ \d{1,2}, \d{4})", desc)
    caption_match = re.search(r':\s*"(.+)"\s*$', desc)

    return {
        "likes": likes_match.group(1) if likes_match else None,
        "comments": comments_match.group(1) if comments_match else None,
        "posted_date": date_match.group(1) if date_match else None,
        "caption": caption_match.group(1) if caption_match else None,
        "media_url": data.get("ogVideo") or data.get("ogImage"),
        "is_video": bool(data.get("ogVideo")),
        "raw_description": desc or None,
    }
# -----------------------------


def scrape_instagram_profile_sync(target_url: str, cookie_file: str, proxies: list, tipe: str = "profile", limit_count: int = 50, headless: bool = True):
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
                    if route.request.resource_type in ["image", "media", "font"]:
                        route.abort()
                    else:
                        route.continue_()
                page.route("**/*", route_intercept)

                try:
                    if tipe == "profile":
                        page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
                        time.sleep(4)

                        if "accounts/login" in page.url:
                            browser.close()
                            return None, "blocked_or_invalid_cookie"

                        body_text = page.evaluate("() => document.body.innerText || ''")
                        is_private = "This Account is Private" in body_text

                        if "Sorry, this page isn't available" in body_text or "Maaf, halaman ini tidak tersedia" in body_text:
                            browser.close()
                            return None, "not_found"

                        profile_result = {}
                        header_data = extract_profile_via_header(page, target_username)

                        if header_data and header_data.get("stats"):
                            stats = header_data["stats"]
                            extra = header_data.get("extraLines", [])
                            bio_lines, external_link, threads_handle = [], None, None
                            
                            for line in extra:
                                if re.search(r"\.[a-z]{2,}(/|$)", line, re.IGNORECASE) and not external_link:
                                    external_link = line
                                elif external_link and not threads_handle and not bio_lines:
                                    threads_handle = line
                                else:
                                    bio_lines.append(line)

                            profile_result = {
                                "username": header_data.get("username") or target_username,
                                "name": header_data.get("fullName"),
                                "avatar_url": header_data.get("avatarUrl"),
                                "posts": stats.get("posts"),
                                "followers": stats.get("followers"),
                                "following": stats.get("following"),
                                "bio": " ".join(bio_lines) if bio_lines else None,
                                "external_link": external_link,
                                "threads_handle": threads_handle,
                                "is_private": is_private,
                                "source": "dom_header"
                            }
                        else:
                            meta_profile = extract_profile_via_meta(page)
                            meta_profile["is_private"] = is_private
                            meta_profile["source"] = "meta_fallback"
                            meta_profile["username"] = target_username
                            profile_result = meta_profile

                        result_data = {
                            "url": target_url,
                            "type": tipe,
                            "profile": profile_result
                        }

                        browser.close()
                        return result_data, None

                    elif tipe in ["following", "followers"]:
                        page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
                        time.sleep(3)

                        if "accounts/login" in page.url:
                            browser.close()
                            return None, "blocked_or_invalid_cookie"

                        body_text = page.evaluate("() => document.body.innerText || ''")
                        if "Sorry, this page isn't available" in body_text or "Maaf, halaman ini tidak tersedia" in body_text:
                            browser.close()
                            return None, "not_found"

                        is_private = "This Account is Private" in body_text

                        try:
                            stat_link = page.locator(f'header a[role="link"]:has-text("{tipe}")').first
                            stat_link.click(timeout=8000)
                        except Exception:
                            browser.close()
                            if is_private:
                                return None, "private_no_access"
                            return None, f"link_{tipe}_not_found_or_private"

                        time.sleep(2)

                        try:
                            page.wait_for_selector('div[role="dialog"]', timeout=10000)
                        except Exception:
                            browser.close()
                            if is_private:
                                return None, "private_no_access"
                            return None, "no_dialog_found"

                        time.sleep(1.5)

                        seen_usernames = set()
                        extracted_users = []
                        stale_rounds = 0
                        scroll_count = 0
                        
                        scroll_batch_size = 8
                        max_scrolls_safety = max(10, (limit_count // scroll_batch_size) * 3)

                        while len(extracted_users) < limit_count and scroll_count < max_scrolls_safety:
                            rows = extract_visible_rows(page)
                            new_count = 0
                            for r in rows:
                                if len(extracted_users) >= limit_count:
                                    break
                                if r["username"] not in seen_usernames:
                                    seen_usernames.add(r["username"])
                                    extracted_users.append(r)
                                    new_count += 1

                            if new_count == 0:
                                stale_rounds += 1
                                if stale_rounds >= 3:
                                    break
                            else:
                                stale_rounds = 0

                            if len(extracted_users) >= limit_count:
                                break

                            scrolled = scroll_dialog(page)
                            if not scrolled:
                                break
                            
                            time.sleep(random.uniform(1.5, 2.5))
                            scroll_count += 1

                        extracted_users = extracted_users[:limit_count]
                        result_data = {
                            "url": target_url,
                            "type": tipe,
                            "is_private": is_private,
                            "limit_requested": limit_count,
                            "total_scraped": len(extracted_users),
                            "scrolls_used": scroll_count,
                            "data": extracted_users
                        }

                        browser.close()
                        return result_data, None

                    elif tipe == "posts":
                        page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
                        time.sleep(3)

                        if "accounts/login" in page.url:
                            browser.close()
                            return None, "blocked_or_invalid_cookie"

                        body_text = page.evaluate("() => document.body.innerText || ''")
                        if "Sorry, this page isn't available" in body_text or "Maaf, halaman ini tidak tersedia" in body_text:
                            browser.close()
                            return None, "not_found"

                        is_private = "This Account is Private" in body_text
                        if is_private:
                            browser.close()
                            return None, "private_no_access"

                        try:
                            page.wait_for_selector('main a[href*="/p/"], main a[href*="/reel/"]', timeout=10000)
                        except Exception:
                            browser.close()
                            return None, "no_posts_found"

                        seen_urls = set()
                        collected = []
                        stale_rounds = 0
                        scroll_count = 0
                        
                        scroll_batch_size = 6
                        max_scrolls_safety = max(10, (limit_count // scroll_batch_size) * 3)

                        while len(collected) < limit_count and scroll_count < max_scrolls_safety:
                            links = extract_grid_links(page)
                            new_count = 0
                            for link in links:
                                if len(collected) >= limit_count:
                                    break
                                if link["post_url"] not in seen_urls:
                                    seen_urls.add(link["post_url"])
                                    collected.append(link)
                                    new_count += 1

                            if new_count == 0:
                                stale_rounds += 1
                                if stale_rounds >= 3:
                                    break
                            else:
                                stale_rounds = 0

                            if len(collected) >= limit_count:
                                break

                            page.keyboard.press("End")
                            time.sleep(random.uniform(1.5, 2.5))
                            scroll_count += 1

                        collected = collected[:limit_count]

                        for item in collected:
                            try:
                                page.goto(item["post_url"], wait_until="domcontentloaded", timeout=20000)
                                time.sleep(random.uniform(1.5, 2.5))
                                detail = extract_post_detail_via_meta(page)
                                if not detail.get("caption") and item.get("caption_from_thumbnail"):
                                    detail["caption"] = item.get("caption_from_thumbnail")
                                item.update(detail)
                            except Exception:
                                item["detail_error"] = True

                        result_data = {
                            "url": target_url,
                            "type": tipe,
                            "is_private": is_private,
                            "limit_requested": limit_count,
                            "total_scraped": len(collected),
                            "scrolls_used": scroll_count,
                            "data": collected
                        }

                        browser.close()
                        return result_data, None

                    else:
                        browser.close()
                        return None, f"Tipe '{tipe}' belum didukung untuk platform Instagram."

                except Exception as e:
                    browser.close()
                    return None, f"Extraction exception: {str(e)}"
                    
        except Exception as crash_err:
            import traceback
            print("\n" + "="*60)
            print("PLAYWRIGHT CRASH (INSTAGRAM)")
            traceback.print_exc()
            print("="*60 + "\n")
            return None, f"Playwright Crash: {str(crash_err)}"

    profile_data, error = run_attempt(use_proxy=False)
    
    if profile_data is None and proxies:
        print("[Instagram Scraper] Direct request failed, retrying with proxy fallback...")
        profile_data, error = run_attempt(use_proxy=True)

    if profile_data is None:
        return None, error

    return profile_data, None
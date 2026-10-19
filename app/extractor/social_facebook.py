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

from app.services.cookie_utils import parse_social_cookies

def parse_netscape_cookies(file_path):
    cookies, _ = parse_social_cookies(file_path, "facebook")
    return cookies

def is_noise(text):
    return any(p.search(text) for p in NOISE_PATTERNS)

def extract_profile_name(page):
    try:
        name = page.evaluate('''() => {
            // 1. Direct h1 tag (standard for modern FB pages and personal profiles)
            const h1 = document.querySelector('div[role="main"] h1, div[data-pagelet="ProfileTilesFeed"] h1, h1');
            if (h1 && h1.innerText.trim()) {
                const text = h1.innerText.trim().split('\\n')[0].trim();
                if (text && text.length >= 2 && text.length <= 80 && !text.toLowerCase().includes('facebook')) {
                    return text;
                }
            }
            // 2. OpenGraph title
            const ogTitle = document.querySelector('meta[property="og:title"]')?.content;
            if (ogTitle && ogTitle.trim().toLowerCase() !== "facebook") {
                const clean = ogTitle.replace(/\\s*\\|\\s*Facebook/gi, "").replace(/\\s*-\\s*Beranda\\s*\\|\\s*Facebook/gi, "").trim();
                if (clean && clean.length >= 2) return clean;
            }
            // 3. Fallback to followers anchor container
            const followersA = document.querySelector('a[href*="/followers/"]');
            if (followersA) {
                let container = followersA.closest('div');
                for (let i = 0; i < 6 && container; i++) {
                    container = container.parentElement;
                }
                if (container) {
                    const skip = new Set(['Bagikan pendapat...', 'Dasbor', 'Edit', 'Edit profil', 'Lihat rekomendasi']);
                    const lines = container.innerText.split('\\n').map(s => s.trim()).filter(Boolean);
                    for (const line of lines) {
                        if (line.includes('pengikut') || line.includes('mengikuti')) continue;
                        if (skip.has(line)) continue;
                        if (line.length >= 2 && line.length <= 60) return line;
                    }
                }
            }
            // 4. Page document title
            if (document.title && !document.title.toLowerCase().startsWith("log in") && !document.title.toLowerCase().startsWith("masuk")) {
                const parts = document.title.split('|')[0].split('-')[0].trim();
                if (parts && parts.length >= 2 && !parts.toLowerCase().includes('facebook')) return parts;
            }
            return null;
        }''')
        if name: return name
    except Exception: pass
    return None

def extract_follow_counts(page):
    try:
        return page.evaluate('''() => {
            function parseCount(selector) {
                const a = document.querySelector(selector);
                if (!a) return null;
                const strong = a.querySelector('strong');
                return strong ? strong.innerText.trim() : a.innerText.trim();
            }
            // Also search in general text for followers/following count on Pages
            let followers = parseCount('a[href*="/followers/"]');
            let following = parseCount('a[href*="/following/"]');
            
            if (!followers || !following) {
                const allLinks = Array.from(document.querySelectorAll('a, div[role="main"] span'));
                for (const el of allLinks) {
                    const txt = el.innerText || '';
                    if (!followers && (txt.includes('pengikut') || txt.toLowerCase().includes('followers'))) {
                        const m = txt.match(/([\\d.,]+[\\s]*(?:rb|jt|k|m|b)?)\\s*(?:pengikut|followers)/i);
                        if (m) followers = m[1].trim();
                    }
                    if (!following && (txt.includes('mengikuti') || txt.toLowerCase().includes('following'))) {
                        const m = txt.match(/([\\d.,]+[\\s]*(?:rb|jt|k|m|b)?)\\s*(?:mengikuti|following)/i);
                        if (m) following = m[1].trim();
                    }
                }
            }

            return {
                followers: followers,
                following: following
            };
        }''')
    except Exception:
        return {"followers": None, "following": None}

def extract_profile_photo_url(page):
    try:
        url = page.evaluate('''() => {
            const selectors = [
                'svg[aria-label*="foto profil" i] image',
                'svg[aria-label*="profile picture" i] image',
                'div[aria-label*="foto profil" i] img',
                'div[aria-label*="profile picture" i] img',
                'div[role="main"] img[alt*="foto profil" i]',
                'div[role="main"] img[alt*="profile picture" i]',
                'div[data-pagelet="ProfileTilesFeed"] img',
                'div[data-pagelet="ProfileHeader"] img',
            ];
            for (const sel of selectors) {
                const el = document.querySelector(sel);
                if (el) {
                    const src = el.getAttribute('xlink:href') || el.getAttribute('href') || el.src;
                    if (src && !src.startsWith('data:') && !src.includes('blank.gif')) return src;
                }
            }
            const ogImage = document.querySelector('meta[property="og:image"]');
            if (ogImage && ogImage.content) return ogImage.content;
            return null;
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
            os.makedirs("/tmp", exist_ok=True)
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
                    # Jika tipe posts, jangan abort stylesheet atau image agar layout feed dan thumbnail termuat wajar
                    if tipe in ["posts", "posting", "post"]:
                        if route.request.resource_type in ["media", "font"]:
                            route.abort()
                        else:
                            route.continue_()
                    else:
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

                        # Extract About: visit main about page first
                        about_url = f"{base_profile_url}/about"
                        try:
                            page.goto(about_url, wait_until="domcontentloaded", timeout=12000)
                            time.sleep(1.0)
                            if "login" not in page.url:
                                all_about_sections = extract_sections(page)
                                profile_data["about_overview"] = all_about_sections
                                # Map into about_sections keys if found
                                for sec in all_about_sections:
                                    sec_title = sec.get("title", "").lower()
                                    matched_key = "intro"
                                    for k in ABOUT_TAB_URLS.keys():
                                        if k in sec_title:
                                            matched_key = k
                                            break
                                    if matched_key not in profile_data["about_sections"]:
                                        profile_data["about_sections"][matched_key] = []
                                    profile_data["about_sections"][matched_key].append(sec)
                        except Exception:
                            profile_data["about_overview"] = []

                        # If empty, try top 2 essential tabs only (intro and contact info)
                        if not profile_data.get("about_overview"):
                            for tab_label in ["intro", "info_kontak"]:
                                url_suffix = ABOUT_TAB_URLS.get(tab_label)
                                if not url_suffix: continue
                                tab_url = f"{base_profile_url}/{url_suffix}"
                                try:
                                    page.goto(tab_url, wait_until="domcontentloaded", timeout=8000)
                                    time.sleep(0.5)
                                    profile_data["about_sections"][tab_label] = extract_sections(page)
                                except Exception:
                                    profile_data["about_sections"][tab_label] = []

                        browser.close()
                        return profile_data, None

                    # ===== POSTS / POSTING =====
                    elif tipe in ["posts", "posting", "post"]:
                        page.goto(base_profile_url, wait_until="domcontentloaded", timeout=25000)
                        time.sleep(2)

                        if "login" in page.url:
                            browser.close()
                            return None, "blocked_or_invalid_cookie"

                        # Dismiss popups/modal if any
                        try:
                            page.keyboard.press("Escape")
                            close_btn = page.query_selector('div[aria-label="Tutup"], div[aria-label="Close"]')
                            if close_btn:
                                close_btn.click()
                        except Exception:
                            pass

                        # Extract structured posts during scrolling (incremental collection to handle DOM virtualization)
                        posts_data = []
                        seen_items = set()

                        def extract_batch():
                            try:
                                return page.evaluate('''() => {
                                    const results = [];
                                    const msgEls = document.querySelectorAll('div[data-ad-preview="message"], div[data-ad-comet-preview="message"], [data-ad-rendering-role="story_message"]');

                                    function resolveSvgText(elem) {
                                        if (!elem) return null;
                                        const uses = elem.querySelectorAll('use');
                                        for (const use of uses) {
                                            let href = use.getAttribute('xlink:href') || use.getAttribute('href');
                                            if (href && href.startsWith('#')) {
                                                let target = document.getElementById(href.slice(1));
                                                let depth = 0;
                                                while (target && target.tagName.toLowerCase() !== 'text' && depth < 10) {
                                                    const nestedUse = target.querySelector('use');
                                                    if (nestedUse) {
                                                        const nHref = nestedUse.getAttribute('xlink:href') || nestedUse.getAttribute('href');
                                                        if (nHref && nHref.startsWith('#')) {
                                                            target = document.getElementById(nHref.slice(1));
                                                        } else {
                                                            break;
                                                        }
                                                    } else {
                                                        break;
                                                    }
                                                    depth++;
                                                }
                                                if (target && target.tagName.toLowerCase() === 'text') {
                                                    return (target.textContent || '').trim();
                                                }
                                            }
                                        }
                                        return null;
                                    }

                                    msgEls.forEach(msgEl => {
                                        // Find container card
                                        let card = msgEl;
                                        for (let i = 0; i < 6; i++) {
                                            if (card.parentElement) card = card.parentElement;
                                        }

                                        // 1. Author
                                        let author = null;
                                        const authorLinks = card.querySelectorAll('a[role="link"], a[href*="facebook.com/"]');
                                        for (const a of authorLinks) {
                                            const txt = (a.innerText || '').trim();
                                            const aria = a.getAttribute('aria-label');
                                            if (txt && !txt.startsWith('#') && txt !== 'Lihat terjemahan' && !a.getAttribute('rel')) {
                                                author = txt;
                                                break;
                                            } else if (aria && !a.getAttribute('rel')) {
                                                author = aria;
                                                break;
                                            }
                                        }

                                        // 2. Clean post text
                                        let text = (msgEl.innerText || '').trim();
                                        text = text.replace(/\\s*(Tampilkan lebih sedikit|See less)\\s*$/i, '').trim();

                                        // 3. Post Time
                                        let postTime = resolveSvgText(card);
                                        if (!postTime) {
                                            const links = Array.from(card.querySelectorAll('a[role="link"], a[href]'));
                                            for (const a of links) {
                                                const t = (a.innerText || '').trim();
                                                if (author && t.toLowerCase() === author.toLowerCase()) continue;
                                                if (t.toLowerCase().includes('terjemahan') || t.toLowerCase().includes('translation')) continue;
                                                if (/(?:hari|jam|mnt|detik|hr|min|sec|d|h|m|s|kemarin|yesterday|[0-9]{1,2}\\s+[A-Za-z]+|\\b[0-9]{1,2}\\s+(?:Jan|Feb|Mar|Apr|Mei|May|Jun|Jul|Ags|Agu|Aug|Sep|Okt|Oct|Nov|Des|Dec)\\b)/i.test(t) && t.length < 35) {
                                                    postTime = t;
                                                    break;
                                                }
                                            }
                                        }

                                        // 4. Permalink
                                        let permalink = null;
                                        const timeA = card.querySelector('a:has(span > svg > use)');
                                        if (timeA && timeA.href) {
                                            let h = timeA.href;
                                            if (h.startsWith('?') || h.includes('#?')) {
                                                h = 'https://www.facebook.com/' + (h.startsWith('?') ? h : h.slice(h.indexOf('?')));
                                            }
                                            permalink = h;
                                        }
                                        if (!permalink) {
                                            const allA = card.querySelectorAll('a[href]');
                                            for (const a of allA) {
                                                const href = a.href || '';
                                                if (href.includes('/posts/') || href.includes('/reel/') || href.includes('/videos/') || href.includes('permalink.php') || href.includes('/story.php') || href.includes('/photo')) {
                                                    permalink = href.split('?')[0];
                                                    break;
                                                }
                                            }
                                        }

                                        // 5. Reactions, Comments, Shares
                                        let reactions = null;
                                        const likeBtn = card.querySelector('div[aria-label="Suka"], div[aria-label="Like"]');
                                        if (likeBtn) {
                                            const lText = (likeBtn.innerText || '').trim();
                                            if (lText) reactions = lText;
                                        }

                                        let shares = null;
                                        const shareBtn = card.querySelector('div[aria-label*="Kirim ini ke teman"], div[aria-label*="bagikan" i], div[aria-label*="share" i]');
                                        if (shareBtn) {
                                            const sText = (shareBtn.innerText || '').trim();
                                            if (sText) shares = sText;
                                        }

                                        let comments = null;
                                        const commBtn = card.querySelector('div[aria-label*="komentari" i], div[aria-label*="comment" i]');
                                        if (commBtn) {
                                            const cText = (commBtn.innerText || '').trim();
                                            if (cText) comments = cText;
                                        }
                                        if (!comments) {
                                            const cardText = card.innerText || '';
                                            const mComm = cardText.match(/([0-9.,]+[KMB]?)\\s+(?:komentar|comments?)/i);
                                            if (mComm) comments = mComm[1];
                                        }

                                        // 6. Media
                                        const hasVideo = !!card.querySelector('video, div[aria-label*="video" i]');
                                        const images = [];
                                        card.querySelectorAll('img').forEach(img => {
                                            const src = img.src || '';
                                            if (src && !src.includes('rsrc.php') && !src.includes('emoji.php') && !src.includes('static.xx') && img.width > 100) {
                                                images.push(src);
                                            }
                                        });

                                        if (text || images.length > 0 || hasVideo) {
                                            results.push({
                                                author,
                                                time: postTime,
                                                text,
                                                reactions,
                                                comments,
                                                shares,
                                                has_video: hasVideo,
                                                images,
                                                permalink: permalink ? permalink.split('?')[0] : null
                                            });
                                        }
                                    });

                                    return results;
                                }''')
                            except Exception:
                                return []

                        # Expand 'Lihat selengkapnya' helper
                        def expand_see_more():
                            try:
                                page.evaluate('''() => {
                                    const buttons = Array.from(document.querySelectorAll('div[role="button"]'));
                                    buttons.forEach(b => {
                                        const txt = (b.innerText || '').trim().toLowerCase();
                                        if (txt === 'lihat selengkapnya' || txt === 'see more') {
                                            try { b.click(); } catch(e) {}
                                        }
                                    });
                                }''')
                            except Exception:
                                pass

                        # Initial harvest
                        expand_see_more()
                        for p_item in extract_batch():
                            key = p_item.get("text")[:60] if p_item.get("text") else p_item.get("permalink")
                            if key and key not in seen_items:
                                seen_items.add(key)
                                posts_data.append(p_item)

                        # Progressive scroll and continuous harvest
                        max_scrolls = min(max(limit_count * 3, 10), 40)
                        no_new_rounds = 0
                        for s in range(max_scrolls):
                            if len(posts_data) >= limit_count:
                                break

                            page.evaluate("window.scrollBy(0, 1000)")
                            time.sleep(1.2)
                            expand_see_more()

                            before_len = len(posts_data)
                            for p_item in extract_batch():
                                key = p_item.get("text")[:60] if p_item.get("text") else p_item.get("permalink")
                                if key and key not in seen_items:
                                    seen_items.add(key)
                                    posts_data.append(p_item)

                            if len(posts_data) == before_len:
                                no_new_rounds += 1
                                if no_new_rounds >= 5:
                                    # Fallback kick scroll down
                                    page.keyboard.press("PageDown")
                                    time.sleep(1.5)
                            else:
                                no_new_rounds = 0

                        posts_data = posts_data[:limit_count]

                        result_data = {
                            "url": base_profile_url,
                            "platform": "facebook",
                            "type": "posts",
                            "limit_requested": limit_count,
                            "total_scraped": len(posts_data),
                            "posts": posts_data
                        }

                        browser.close()
                        return result_data, None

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
    if profile_data is None and proxies:
        print("[Facebook Scraper] Direct request failed, retrying with proxy fallback...")
        profile_data, error = run_attempt(use_proxy=True)

    if profile_data is None:
        return None, error

    return profile_data, None
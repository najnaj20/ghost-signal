"""M5 demo take: drives the LIVE dashboard in kiosk Chromium on Xvfb and records it with ffmpeg x11grab.

Run: xvfb-run -a -s "-screen 0 1920x1080x24" python docs/m5/record.py OUT_DIR [SECONDS]
Writes OUT_DIR/raw.mp4 (sync flash at T0) and OUT_DIR/rects.json (zoom targets, seconds from T0).
Timeline = docs/m5/captions.py cue times. Needs playwright + its chromium.
"""
import asyncio, json, os, subprocess, sys, time
from playwright.async_api import async_playwright

OUT = sys.argv[1]
LIMIT = float(sys.argv[2]) if len(sys.argv) > 2 else 999
DASH = "http://localhost:8501/"
GH = "https://github.com/najnaj20/ghost-signal"
ARXIV = "http://arxiv.org/abs/2611.26420v1"  # robotics evidence step 4, paper
CURSOR = """(() => { if (window.top !== window) return; const add = () => { if (document.getElementById('kc')) return;
 const c = document.createElement('div'); c.id = 'kc';
 c.innerHTML = '<svg width="44" height="60" viewBox="0 0 22 30"><path d="M1 1 L1 24 L7 18 L11 28 L15 26 L11 17 L19 17 Z" fill="white" stroke="black" stroke-width="1.6"/></svg>';
 c.style.cssText = 'position:fixed;left:-100px;top:-100px;z-index:2147483647;pointer-events:none;filter:drop-shadow(1px 2px 2px #000)';
 const r = document.createElement('div'); r.id = 'kr';
 r.style.cssText = 'position:fixed;width:56px;height:56px;margin:-28px 0 0 -28px;border:4px solid #ff8c1a;border-radius:50%;opacity:0;z-index:2147483646;pointer-events:none;transition:opacity .4s';
 document.documentElement.append(c, r);
 addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
 addEventListener('mousedown', e => { r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'; r.style.opacity = 1;
   setTimeout(() => r.style.opacity = 0, 350); }, true);
 const s = document.createElement('style');  // hide Streamlit dev toolbar (Deploy button) only
 s.textContent = '[data-testid="stToolbar"],[data-testid="stDecoration"]{display:none!important}';
 document.documentElement.append(s); };
 document.readyState === 'loading' ? addEventListener('DOMContentLoaded', add) : add(); })()"""
SCROLLER = "(()=>{for(const e of document.querySelectorAll('*')){const s=getComputedStyle(e);if(/(auto|scroll)/.test(s.overflowY)&&e.scrollHeight>e.clientHeight+50&&e.clientHeight>500)return e}return document.scrollingElement})()"
SELECT = """t => { const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
 while (w.nextNode()) { const n = w.currentNode, i = n.data.indexOf(t); if (i < 0) continue;
  const p = n.parentElement; if (!p.offsetParent || p.closest('textarea,script,[hidden]')) continue;  // GitHub keeps hidden raw copies
  const b0 = p.getBoundingClientRect(); if (b0.top < 80 || b0.bottom > innerHeight - 260) p.scrollIntoView({block: 'center'});
  const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + t.length);
  getSelection().removeAllRanges(); getSelection().addRange(r);
  const b = r.getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; } return null; }"""
REVEAL = """t => { const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
 while (w.nextNode()) if (w.currentNode.data.includes(t) && w.currentNode.parentElement.offsetParent && !w.currentNode.parentElement.closest('textarea,script')) { w.currentNode.parentElement.scrollIntoView({block: 'center'}); return true; }
 return false; }"""

rects, pos = {}, [960, 540]


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=False, ignore_default_args=["--enable-automation"],
                                    args=["--window-position=0,0", "--window-size=1920,1080",
                                          "--no-first-run", "--disable-infobars", "--hide-scrollbars"])
        ctx = await b.new_context(no_viewport=True, locale="en-US")
        await ctx.add_init_script(CURSOR)

        first = await ctx.new_page()  # fullscreen hides tabs + address bar for every tab in this window
        cdp = await ctx.new_cdp_session(first)
        win = (await cdp.send("Browser.getWindowForTarget"))["windowId"]
        await cdp.send("Browser.setWindowBounds", {"windowId": win, "bounds": {"windowState": "fullscreen"}})

        async def opn(url, ready=None):
            pg = await ctx.new_page()
            if "github.com" in url:
                await asyncio.sleep(6)  # ponytail: fixed gap dodges GitHub anon rate limit; raise if Unicorn persists
            for i in range(6):  # GitHub answers "Unicorn!" when pages load too fast
                await pg.goto(url, wait_until="load", timeout=60000)
                if "Unicorn" not in await pg.title():
                    break
                await pg.wait_for_timeout(5000 * (i + 1))
            else:
                raise SystemExit("GitHub keeps failing: " + url)
            if ready:
                await pg.wait_for_selector(ready, timeout=60000)
            await pg.wait_for_timeout(1500)
            return pg

        arx = await opn(ARXIV, "blockquote.abstract")
        await arx.evaluate(REVEAL, "A central goal of humanoid")
        specs = await opn(GH + "/tree/main/.kiro/specs")
        m2 = await opn(GH + "/tree/main/.kiro/specs/m2-extract-graph-score")
        steer = await opn(GH + "/tree/main/.kiro/steering")
        prod = await opn(GH + "/blob/main/.kiro/steering/product.md")
        readme = await opn(GH + "/blob/main/README.md")
        await readme.evaluate(REVEAL, "Data after the refresh")
        dash = await opn(DASH, '[data-testid="stDataFrame"]')
        await first.close()
        await dash.wait_for_timeout(2500)
        await dash.bring_to_front()

        async def scroll(pg, top, ms=1200):
            await pg.evaluate("([t,ms])=>{const e=" + SCROLLER + ";const a=e.scrollTop,s=performance.now();"
                              "const f=n=>{const k=Math.min(1,(n-s)/ms),q=k<.5?2*k*k:1-(-2*k+2)**2/2;e.scrollTop=a+(t-a)*q;"
                              "if(k<1)requestAnimationFrame(f)};requestAnimationFrame(f)}", [top, ms])

        async def move(pg, x, y, steps=30):
            await pg.mouse.move(x, y, steps=steps)
            pos[:] = [x, y]

        async def to(pg, loc, steps=30, dx=0.5):
            bb = await loc.bounding_box()
            await move(pg, bb["x"] + bb["width"] * dx, bb["y"] + bb["height"] / 2, steps)

        async def front(pg):
            await pg.bring_to_front()
            await pg.mouse.move(*pos)

        async def rect(name, pg, js=None, box=None):
            rects[name] = box or await pg.evaluate(js)

        async def el(pg, text):
            return await pg.evaluate("t=>{const e=[...document.querySelectorAll('h1,h2,h3,p,li,div,span,a,td')].reverse()"
                                     ".find(e=>e.children.length<4&&e.textContent.trim().startsWith(t));if(!e)return null;"
                                     "const b=e.getBoundingClientRect();return [b.x,b.y,b.width,b.height]}", text)

        tab = lambda name: dash.get_by_role("tab", name=name)

        # T0 + sync flash
        rec = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0",
                                "-framerate", "25", "-video_size", "1920x1080", "-i", os.environ["DISPLAY"],
                                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
                                os.path.join(OUT, "raw.mp4")], stdin=subprocess.PIPE)
        await asyncio.sleep(2)
        await dash.evaluate("()=>{const f=document.createElement('div');f.style.cssText='position:fixed;inset:0;background:#fff;z-index:2147483647';"
                            "document.documentElement.append(f);setTimeout(()=>f.remove(),200)}")
        T0 = time.monotonic()

        async def at(t):
            if t > LIMIT:
                raise TimeoutError
            d = T0 + t - time.monotonic()
            if d < -0.3:
                print(f"late {-d:.2f}s at {t}", flush=True)
            await asyncio.sleep(max(0, d))

        try:
            g = await dash.locator('[data-testid="stDataFrame"]').bounding_box()
            # Beat 1 0-20: Feed, cursor drifts
            await at(0.3); await move(dash, 700, 600, 5)
            await at(3); await move(dash, 1150, 640, 120)
            await at(12); await move(dash, 900, 520, 120)
            # Beat 2 20-42: About, then Feed header scroll
            await at(19.2); await to(dash, tab("About"), 25)
            await at(20.0); await tab("About").click()
            await at(21.5); await move(dash, 600, 520, 60)
            await at(26); await move(dash, 1000, 760, 80)
            await at(30.4); await to(dash, tab("Feed"), 25)
            await at(31.2); await tab("Feed").click()
            await at(32.5); await move(dash, 700, 330, 50)
            await at(34.5); await scroll(dash, 160, 6000)
            # Beat 3 42-78: score
            await at(42.0); await move(dash, g["x"] + 120, g["y"] - 160 + 18, 40)  # Ghost Score header
            await at(43.5); await move(dash, g["x"] + 120, g["y"] - 160 + 300, 60)
            await at(46.0)
            await rect("weights", dash, box=await el(dash, "First seen"))
            await rect("cards", dash, box=await dash.evaluate(
                "()=>{const m=[...document.querySelectorAll('[data-testid=\"stMetric\"]')].map(e=>e.getBoundingClientRect());"
                "return [m[0].x,m[0].y,m.at(-1).right-m[0].x,m[0].height]}"))
            w = rects["weights"]
            await move(dash, w[0] + w[2] * 0.62, w[1] + w[3] / 2 + 6, 50)
            await at(50); await move(dash, w[0] + w[2] * 0.80, w[1] + w[3] / 2 + 6, 120)
            gy = g["y"] - 160
            rects["rows"] = [g["x"], gy, 850, 35 * 3]          # header + robotics + GPT-6, Ghost Score..Type
            rects["comps"] = [g["x"] + 805, gy, 650, 35 * 3]    # Novelty..Weirdness
            await at(56.0); await move(dash, g["x"] + 120, gy + 52, 40)
            await at(58.5); await move(dash, g["x"] + 400, gy + 52, 50)
            await at(61.5); await move(dash, g["x"] + 1035, gy + 52, 30)  # Velocity 100.0
            await at(66.0); c = rects["cards"]; await move(dash, c[0] + 170, c[1] + 50, 40)
            # 674 / 324 come from the README status line (dashboard has no totals)
            await at(69.0); await front(readme)
            rects["readme"] = await readme.evaluate(SELECT, "674 documents, 324\nentities") or \
                await readme.evaluate(SELECT, "674 documents, 324")
            await readme.evaluate(SELECT, "674 documents, 324")
            r = rects["readme"]; await move(readme, r[0] + 40, r[1] + r[3] + 22, 30)
            await at(72.5); await move(readme, r[0] + 160, r[1] + r[3] + 22, 50)
            # Beat 4 78-110: evidence
            await at(77.4); await front(dash)
            await move(dash, g["x"] + 18, gy + 52, 20)
            await at(78.4); await dash.mouse.click(g["x"] + 18, gy + 52)
            await at(80.2); ev = await el(dash, "Evidence chain"); sc = await dash.evaluate(SCROLLER + ".scrollTop")
            await scroll(dash, sc + ev[1] - 150, 1800)
            await at(82.3); ev = await el(dash, "Evidence chain"); await move(dash, ev[0] + 120, ev[1] + ev[3] / 2, 30)
            lnk = dash.locator(".ev a")
            await at(85.8); await to(dash, dash.locator(".ev small").first, 30, 0.3)
            await at(88.5); await to(dash, dash.locator(".ev").first, 30, 0.6)
            await at(90.5); await to(dash, lnk.first, 30)
            await at(93.0); await to(dash, lnk.nth(1), 40)
            await at(96.5); await to(dash, lnk.nth(2), 40)
            await at(99.8); await to(dash, lnk.nth(3), 30)        # Awaken-HI, arXiv
            await at(101.0); await dash.mouse.down(); await dash.mouse.up()  # no navigation: tab pre-opened
            await at(101.3); await front(arx)
            q = await arx.evaluate(SELECT, "A central goal of humanoid robotics is for robots to perform the everyday work people do in homes and workplaces.")
            await move(arx, q[0] + 200, q[1] + q[3] + 20, 30)
            await at(104.2); await arx.close(); await front(dash)
            add = dash.get_by_role("button", name="Add to watchlist")
            await add.scroll_into_view_if_needed()
            await to(dash, add, 25)
            await at(105.6); await add.click()
            await at(106.9); wt = dash.get_by_role("tab", name="Watchlist (1)"); await to(dash, wt, 25)
            await at(107.6); await wt.click()
            await at(108.3); await move(dash, 500, 420, 40)
            # Beat 5 110-147: Kiro, GitHub
            await at(109.8); await front(specs); await move(specs, 700, 500, 10)
            for t, name, pg in [(113.0, "collector", specs), (116.0, "m2-extract-graph-score", specs)]:
                await at(t); await to(pg, pg.locator("table a").filter(has_text=name).filter(visible=True).first, 35)
            await at(119.0); await front(m2)
            for t, name in [(119.6, "requirements.md"), (120.8, "design.md"), (121.9, "tasks.md")]:
                await at(t); await to(m2, m2.locator("table a").filter(has_text=name).filter(visible=True).first, 20)
            await at(122.4); await front(steer)
            for t, name in [(122.9, "product.md"), (123.8, "structure.md"), (124.7, "tech.md")]:
                await at(t); await to(steer, steer.locator("table a").filter(has_text=name).filter(visible=True).first, 20)
            await at(125.5); await front(prod)
            await prod.evaluate(REVEAL, "It is not a trading tool")
            await at(126.5); s = await prod.evaluate(SELECT, "It is not a trading tool. No prices, no forecasts, no TradingView.")
            rects["product"] = s; await move(prod, s[0] + 60, s[1] + s[3] + 20, 40)
            await at(129); await move(prod, s[0] + s[2] - 60, s[1] + s[3] + 20, 100)
            await at(133.6); await front(readme)
            await readme.evaluate("()=>{getSelection().removeAllRanges();document.querySelector('[id$=\"how-kiro-was-used\"], #user-content-how-kiro-was-used')?.scrollIntoView({block:'start'});}")
            await readme.evaluate(REVEAL, "This section only lists what actually happened")
            await at(134.5); h = await el(readme, "How Kiro was used"); await move(readme, h[0] + 100, h[1] + h[3] / 2, 30)
            await at(137.0); s = await el(readme, "used as the model backend"); 
            if s: await move(readme, s[0] + 300, s[1] + 12, 40)
            await at(139.8); await readme.evaluate(REVEAL, "Custom agents.")
            await at(140.6); s = await readme.evaluate(SELECT, "Custom agents."); await move(readme, s[0] + 40, s[1] + s[3] + 15, 25)
            await at(142.0); s = await readme.evaluate(SELECT, "Agent hooks."); await move(readme, s[0] + 40, s[1] + s[3] + 15, 25)
            await at(143.4); s = await readme.evaluate(SELECT, "MCP."); await move(readme, s[0] + 20, s[1] + s[3] + 15, 25)
            # Beat 6 147-165: back to live Feed
            await at(146.2); await front(dash)
            await to(dash, tab("Feed"), 20)
            await at(146.8); await tab("Feed").click()
            await scroll(dash, 0, 600)
            await at(149); await move(dash, g["x"] + 300, g["y"] + 52, 60)
            await at(165.5)
        except TimeoutError:
            pass
        finally:
            rec.communicate(b"q", timeout=30)
            json.dump(rects, open(os.path.join(OUT, "rects.json"), "w"), indent=1)
            print(json.dumps(rects))
            await b.close()

asyncio.run(main())

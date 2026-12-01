# Live Web & Mobile Publishing Guide — *Chains of the Abyssal Choir*

Your project now includes a **ready-to-publish WebAssembly (`pygbag`) build** plus built-in **Mobile Touch Controls** and browser `localStorage` persistence.

---

## 1. What Was Added for Web & Mobile
- **Async Browser Loop & Web Storage**: [main.py](main.py) (`IS_WEB`, `run_async`, `main_async`) + [core/web_storage.py](core/web_storage.py) let the Python/`pygame-ce` engine run in browsers via `pygbag` and mirror settings, Ascension shards, and leaderboard data to `window.localStorage`.
- **Mobile Touch Controls** (works on phones, tablets, and desktop):
  - Automatically enabled in browser (`[TOUCH]` toggle button in the top-right corner at `x=1204, y=48`) or on any finger tap (`FINGERDOWN`).
  - Tap menu items, party setup rows, skill cards, combat grid cells, and enemy cards directly.
  - On-screen **Touch D-Pad** (`< ^ v >`), **`OK` / `HIT!` / `BACK`**, **`CARDS`**, and **`INFO`** buttons appear for menus, targeting, and QTEs.
  - **Typing QTEs (Manacles / Calibration)** display a clickable **on-screen letter bar** above the QTE box so mobile users never need a hardware keyboard.
- **Lean Web Build Pipeline**: [tools/build_web.py](tools/build_web.py) builds `build/web/` (44.93 MiB, excluding heavy non-runtime `Assets/Art/overhaul/` boards) and patches `index.html` with mobile viewport & `touch-action: none` rules.

---

## 2. Test Locally Right Now (PC or Phone on Same Wi-Fi)
```powershell
python -m http.server 8000 --directory build/web
```
Then open **`http://localhost:8000`** in Chrome/Edge/Firefox/Safari (note: `pygbag` requires HTTP/HTTPS serving rather than opening `index.html` via `file://`).

---

## 3. Publish Live for Free (Playable Anywhere, Anytime)

### Option A — itch.io (Fastest, 1 Minute, Zero Git Needed)
1. Create a free account at **https://itch.io** -> **Dashboard -> Create new project**.
2. Set **Kind of project** to **`HTML`**.
3. Upload **`ChainsOfTheAbyssalChoir_Web_Publishable.zip`** (in the project root).
4. Check:
   - **"This file will be played in the browser"**
   - **Viewport dimensions**: `1280` x `720`
   - **Mobile friendly** + **Fullscreen button** enabled
5. Save & Publish -> share your `https://<yourname>.itch.io/...` link!

### Option B — GitHub Pages (Free, Auto-Builds on Push)
1. Create a GitHub repository and push this project folder.
2. Go to **Repository -> Settings -> Pages -> Build and deployment -> Source: GitHub Actions**.
3. The included workflow [`.github/workflows/deploy-pages.yml`](.github/workflows/deploy-pages.yml) automatically builds `build/web` and deploys it to `https://<username>.github.io/<repo>/`.

### Option C — Cloudflare Pages / Netlify Drop (Drag & Drop)
- Open **https://app.netlify.com/drop** (or Cloudflare Pages direct upload) and drag the **`build/web/`** folder onto the page for an instant free `https://...` URL.

---

## 4. Mobile Play Tips
- Rotate phone to **Landscape** for the full `1280x720` battlefield layout.
- Tap once on the game canvas after loading to unlock WebAudio sound effects in mobile Chrome/Safari.
- Use the top-right **`TOUCH`** pill anytime to toggle the on-screen D-Pad/buttons on or off.

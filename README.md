# Notion Podcast Library → Kindle KOReader (GitHub Pages + OPDS)

將 Notion 嘅 **Huberman Lab Summaries** 同 **All-In Podcast Summaries** 自動轉成 **E-Ink 專屬 EPUB3（含節目封面、章節目錄、引文框、霞鶩文楷適配）**，並透過 **GitHub Pages + OPDS 1.2** 免插線同步到越獄 Kindle 嘅 KOReader。

---

## 每週自動更新流程（駁入你現有嘅 Antigravity Automation）

喺你原本負責每週寫入 Notion 嘅 Antigravity Automation prompt 尾段，直接加上呢幾句就完事：

```text
完成寫入 Notion 後，請順手同步新集數去 Kindle 書庫：
1. 用 notion-fetch 讀取剛剛新增嘅 Notion 頁面，或者將剛剛生成嘅完整 Markdown 儲存成暫存檔。
2. 執行：
   python3 /Users/zipfung/.gemini/antigravity/scratch/kindle-podcast-library/build_book.py \
     --md /tmp/new_episode.md --show huberman \
     --title "<集數標題>" --date "<YYYY-MM-DD>" --duration "<時長>" \
     --guest "<嘉賓/主持>" --summary "<核心提要>" --topics "<主題1,主題2>" \
     --docs /Users/zipfung/.gemini/antigravity/scratch/kindle-podcast-library/docs
   （All-In Podcast 用 `--show allin`）
3. 執行 `bash /Users/zipfung/.gemini/antigravity/scratch/kindle-podcast-library/publish.sh` 推送上 GitHub Pages。
```

15 秒後，新集數就會自動出現喺你部 Kindle 嘅 KOReader OPDS 書庫！

---

## Kindle KOReader 設定（一次過）

### 方式 A：KOReader 原生 OPDS 書庫（零安裝、隨時揀集數下載）
1. 開 KOReader → 頂欄 🔍（搜尋）→ **OPDS 書庫（OPDS catalog）** → 右上角 `+`。
2. 名稱填 `Notion Podcasts`，URL 填：
   ```text
   https://<你的GitHub用戶名>.github.io/kindle-podcast-library/opds.xml
   ```
3. 入面會自動分 3 個書架：**最新更新**、**Huberman Lab Summaries**、**All-In Podcast Summaries**，撳邊集即下載睇。

### 方式 B：一鍵拉齊全部新集數（Kindle Scriptlet）
將 `kindle/SyncPodcasts.sh`（確認 `BASE_URL` 係你嘅 GitHub Pages 網址）抄落 Kindle 嘅 `/mnt/us/documents/SyncPodcasts.sh`：
* 連 Wi-Fi 喺 Kindle 書庫撳一下 **同步 Notion Podcast**，佢就會自動對比 `manifest.json` 嘅 sha256，只下載本地仲未有嘅新 `.epub` 到 `/mnt/us/documents/Podcasts/Huberman Lab/` 同 `/All-In Podcast/`。

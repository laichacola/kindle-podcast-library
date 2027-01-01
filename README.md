# Notion Podcast Library → Kindle KOReader (GitHub Pages + OPDS)

將 Notion 嘅 **Huberman Lab Summaries** 同 **All-In Podcast Summaries** 自動轉成 **E-Ink 專屬 EPUB3（含節目封面、章節目錄、引文框、霞鶩文楷適配）**，並透過 **GitHub Actions + GitHub Pages OPDS 1.2** 雲端全自動同步到越獄 Kindle 嘅 KOReader（**完全唔使開住 MacBook Pro，亦唔扣 AI 配額**）。

---

## 雲端全自動設定（GitHub Actions，一次過 1 分鐘）

Workflow（[`.github/workflows/sync.yml`](.github/workflows/sync.yml)）已設為逢 **星期日及星期二 09:00 HKT（01:00 UTC）** 自動喺 GitHub 雲端執行，增量檢查兩個 Notion Database，有新集數先轉 EPUB 並自動 push 更新 GitHub Pages：

1. 去 https://www.notion.so/profile/integrations → **New integration** → 複製條 `ntn_...` Token。
2. 喺 Notion 打開 **`Huberman Lab Summaries`** 同 **`All-In Podcast Summaries`** 兩個 Database → 右上角 `…` → **Connections** → 連落你個 Integration。
3. 去 GitHub Repo **Settings → Secrets and variables → Actions** → **New repository secret**：
   * Name：`NOTION_TOKEN`
   * Secret：貼入你嘅 `ntn_...` Token
4. 去 **Actions → Sync Notion Podcasts to Kindle OPDS → Run workflow** 試跑一次即完成。

---

## Kindle KOReader 使用方式

### 方式 A：KOReader 原生 OPDS 書庫
1. 開 KOReader → 頂欄 🔍（搜尋）→ **OPDS 書庫（OPDS catalog）** → 右上角 `+`。
2. 名稱填 `Notion Podcasts`，URL 填：
   ```text
   https://laichacola.github.io/kindle-podcast-library/opds.xml
   ```
3. 入面自動分 3 個書架：**最新更新**、**Huberman Lab Summaries**、**All-In Podcast Summaries**。

### 方式 B：一鍵拉齊全部新集數（Kindle Scriptlet）
連 Wi-Fi 喺 Kindle 原生書庫撳 **`Sync Notion Podcasts`**（`/mnt/us/documents/SyncPodcasts.sh`），自動對比 `manifest.json` 只下載本地仲未有嘅新集數到 `/mnt/us/documents/Podcasts/`。

import { useState } from "react";

import { FeedTab } from "./components/FeedTab";
import { UploadTab } from "./components/UploadTab";

export default function App() {
  const [tab, setTab] = useState("feed");
  // 声音开关放在 App 层：切换视频、切换 Tab 都保持用户选择
  const [soundOn, setSoundOn] = useState(false);

  return (
    <div className="app">
      <main className={tab === "feed" ? "main feed-main" : "main upload-main"}>
        {tab === "feed" ? (
          <FeedTab
            soundOn={soundOn}
            onToggleSound={() => setSoundOn((value) => !value)}
          />
        ) : (
          <UploadTab />
        )}
      </main>

      <nav className="bottom-nav">
        <button
          type="button"
          className={tab === "feed" ? "active" : ""}
          onClick={() => setTab("feed")}
        >
          <span className="nav-icon">🏠</span>
          <span className="nav-label">首页</span>
        </button>

        <button type="button" title="演示版未接入">
          <span className="nav-icon">👥</span>
          <span className="nav-label">朋友</span>
        </button>

        <button
          type="button"
          className={`nav-create ${tab === "upload" ? "active" : ""}`}
          aria-label="上传视频"
          onClick={() => setTab("upload")}
        >
          <span className="nav-plus">+</span>
        </button>

        <button type="button" title="演示版未接入">
          <span className="nav-icon">💬</span>
          <span className="nav-label">消息</span>
        </button>

        <button type="button" title="演示版未接入">
          <span className="nav-icon">👤</span>
          <span className="nav-label">我</span>
        </button>
      </nav>
    </div>
  );
}

import { useState } from "react";

import { FeedTab } from "./components/FeedTab";
import { UploadTab } from "./components/UploadTab";

export default function App() {
  const [tab, setTab] = useState("feed");
  // 声音开关放在 App 层：切换视频、切换 Tab 都保持用户选择
  const [soundOn, setSoundOn] = useState(false);

  return (
    <div className="app">
      <nav className="tabs">
        <button
          className={tab === "feed" ? "active" : ""}
          onClick={() => setTab("feed")}
        >
          刷视频
        </button>
        <button
          className={tab === "upload" ? "active" : ""}
          onClick={() => setTab("upload")}
        >
          上传视频
        </button>
      </nav>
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
    </div>
  );
}

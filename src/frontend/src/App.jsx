import { useState } from "react";

import { FeedTab } from "./components/FeedTab";
import { UploadTab } from "./components/UploadTab";

export default function App() {
  const [tab, setTab] = useState("feed");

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
        {tab === "feed" ? <FeedTab /> : <UploadTab />}
      </main>
    </div>
  );
}

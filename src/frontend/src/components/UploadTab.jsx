import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { useVideoStatus } from "../hooks/useVideoStatus";
import { hashFile } from "../lib/hash";
import { uploadPart, uploadPartToUrl } from "../lib/uploader";

const PHASE_LABEL = {
  idle: "等待选择文件",
  hashing: "计算哈希",
  checking: "秒传检查",
  uploading: "上传分片",
  merging: "服务端合并",
  transcoding: "等待转码",
  done: "完成",
  error: "失败",
};

const VIDEO_STATUS_LABEL = {
  uploaded: "已上传",
  transcoding: "转码中",
  ready: "可播放",
  failed: "转码失败",
};

export function UploadTab() {
  const [phase, setPhase] = useState("idle");
  const [progress, setProgress] = useState(0);
  const [message, setMessage] = useState("");
  const [fileName, setFileName] = useState("");
  const [videoId, setVideoId] = useState(null);
  const [dragOver, setDragOver] = useState(false);

  const abortRef = useRef(null);
  const { video, error: statusError } = useVideoStatus(videoId);

  // 后端转码完成/失败后同步界面状态
  useEffect(() => {
    if (!video) return;
    if (video.status === "ready") {
      setPhase("done");
      setMessage((previous) =>
        previous.includes("秒传")
          ? previous
          : "转码完成，可以去 Feed 播放了"
      );
    } else if (video.status === "failed") {
      setPhase("error");
      setMessage("转码失败，请查看后端日志");
    }
  }, [video]);

  async function handleFile(file) {
    if (!file) return;

    setFileName(file.name);
    setVideoId(null);
    setProgress(0);
    setMessage("");
    setPhase("hashing");

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      setMessage("正在计算文件 SHA-256…");
      const hash = await hashFile(file, {
        signal: controller.signal,
        onProgress: (loaded, total) => {
          const percent = total ? Math.round((loaded / total) * 100) : 0;
          setProgress(Math.min(99, percent));
          setMessage(`正在流式计算 SHA-256… ${percent}%`);
        },
      });

      setPhase("checking");
      setMessage("正在检查秒传/续传…");
      const check = await api.checkUpload({
        file_hash: hash,
        file_name: file.name,
        file_size: file.size,
      });

      if (check.mode === "instant") {
        setProgress(100);
        setPhase("done");
        setMessage("秒传命中：服务端已有相同文件，无需上传");
        setVideoId(check.video_id);
        return;
      }

      const isR2 = check.storage === "r2";
      const uploaded = new Set(check.uploaded_parts ?? []);
      const uploadedParts = [];
      setProgress(
        Math.min(99, Math.round((uploaded.size / check.total_chunks) * 100))
      );

      setPhase("uploading");
      setMessage(
        check.mode === "resume"
          ? `断点续传：已有 ${uploaded.size}/${check.total_chunks} 片${
              isR2 ? "（R2 直传）" : ""
            }`
          : isR2
            ? `R2 直传：按 ${(check.chunk_size / 1024 / 1024).toFixed(0)} MB 分片`
            : `按 ${(check.chunk_size / 1024 / 1024).toFixed(0)} MB 分片上传`
      );

      for (let partNumber = 1; partNumber <= check.total_chunks; partNumber += 1) {
        if (controller.signal.aborted) {
          throw new DOMException("aborted", "AbortError");
        }
        if (uploaded.has(partNumber)) continue;

        const start = (partNumber - 1) * check.chunk_size;
        const blob = file.slice(
          start,
          Math.min(start + check.chunk_size, file.size)
        );

        const onLoaded = (loaded) => {
          const bytes = (partNumber - 1) * check.chunk_size + loaded;
          setProgress(Math.min(99, Math.round((bytes / file.size) * 100)));
        };

        if (isR2) {
          const presigned = await api.presignPart(
            check.upload_id,
            partNumber
          );
          const etag = await uploadPartToUrl(
            presigned.url,
            blob,
            onLoaded,
            controller.signal
          );
          uploadedParts.push({ part_number: partNumber, etag });
        } else {
          await uploadPart(
            check.upload_id,
            partNumber,
            blob,
            onLoaded,
            controller.signal
          );
        }
      }

      setPhase("merging");
      setMessage(
        isR2
          ? "分片齐全，服务端完成 R2 Multipart 并校验整体哈希…"
          : "分片齐全，服务端合并并校验整体哈希…"
      );
      const completed = await api.completeUpload(
        check.upload_id,
        isR2 ? uploadedParts : undefined
      );

      setProgress(100);
      setVideoId(completed.video_id);
      setPhase("transcoding");
      setMessage("上传完成，等待 Celery 转码…");
    } catch (error) {
      if (error.name === "AbortError") {
        setPhase("idle");
        setMessage("已取消上传，服务端分片保留，下次可续传");
      } else {
        setPhase("error");
        setMessage(error.message);
      }
    }
  }

  function reset() {
    abortRef.current?.abort();
    abortRef.current = null;
    setPhase("idle");
    setProgress(0);
    setMessage("");
    setFileName("");
    setVideoId(null);
  }

  const busy =
    phase === "hashing" || phase === "uploading" || phase === "merging";

  return (
    <div className="upload-card">
      <h1>上传短视频</h1>
      <p className="upload-subtitle">
        秒传校验 → 分片上传 → 服务端合并校验 → 异步转码
      </p>

      <label
        className={`dropzone ${dragOver ? "drag-over" : ""}`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragOver(false);
          handleFile(event.dataTransfer.files?.[0]);
        }}
      >
        <input
          type="file"
          accept="video/*"
          hidden
          onChange={(event) => {
            handleFile(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
        <span className="dropzone-icon">⬆️</span>
        <span>{fileName || "点击选择或拖拽视频文件"}</span>
        <small>默认 5 MB 分片；相同文件会自动秒传</small>
      </label>

      {phase !== "idle" && (
        <div className="upload-progress">
          <div className="progress">
            <div style={{ width: `${progress}%` }} />
          </div>
          <div className="progress-meta">
            <span>{PHASE_LABEL[phase]}</span>
            <span>{progress}%</span>
          </div>
          {message && <p className="upload-message">{message}</p>}
        </div>
      )}

      <div className="upload-actions">
        {busy && (
          <button
            type="button"
            className="ghost-btn"
            onClick={() => abortRef.current?.abort()}
          >
            取消上传
          </button>
        )}
        {(phase === "done" || phase === "error") && (
          <button type="button" className="primary-btn" onClick={reset}>
            换一个视频
          </button>
        )}
      </div>

      {statusError && <p className="upload-message error">{statusError}</p>}

      {video && (
        <div className="status-card">
          <div className="status-row">
            <span>视频状态</span>
            <strong>{VIDEO_STATUS_LABEL[video.status] ?? video.status}</strong>
          </div>
          <div className="status-row">
            <span>元数据</span>
            <span>
              {video.width ?? "-"}×{video.height ?? "-"} ·{" "}
              {((video.duration_ms ?? 0) / 1000).toFixed(1)}s
            </span>
          </div>
          {video.renditions.length > 0 && (
            <div className="rendition-list">
              {video.renditions.map((rendition) => (
                <div className="rendition" key={rendition.quality}>
                  <span>{rendition.quality}</span>
                  <span>
                    {rendition.status === "ready"
                      ? `${(rendition.file_size / 1024 / 1024).toFixed(2)} MB`
                      : `${rendition.progress}%`}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

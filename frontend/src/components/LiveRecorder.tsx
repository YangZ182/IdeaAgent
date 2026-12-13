export function LiveRecorder({ disabled, starting, recording, pending, message, error, onStart, onStop, onRetry, downloadUrl, onReturn }: {
  disabled: boolean;
  starting: boolean;
  recording: boolean;
  pending: boolean;
  message: string;
  error: string;
  onStart: () => void;
  onStop: () => void;
  onRetry: () => void;
  downloadUrl?: string;
  onReturn?: () => void;
}) {
  return <div className="live-recorder">
    <div className="recording-buttons">
      <button type="button" disabled={disabled || starting || pending} onClick={onStart}>
        {starting ? "准备录音…" : "开始录音"}
      </button>
      <button type="button" className="danger" disabled={!recording} onClick={onStop}>结束录音</button>
    </div>
    <p role="status">{message}</p>
    {onReturn && <button type="button" className="text-button" onClick={onReturn}>返回当前录音</button>}
    {error && <p className="error" role="alert">{error}</p>}
    {downloadUrl && <div className="action-row">
      <button type="button" disabled={disabled} onClick={onRetry}>重试保存</button>
      <a download="recording.webm" href={downloadUrl}>下载录音</a>
    </div>}
  </div>;
}

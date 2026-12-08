import { Button, Card, Tag } from "antd";
import dayjs from "dayjs";
import { ASSET_CLASS_LABEL, type Source } from "../api/sources";

const STATUS: Record<string, { label: string; color: string }> = {
  ok: { label: "正常", color: "success" },
  failed: { label: "失败", color: "error" },
  unknown: { label: "未检测", color: "default" },
  off: { label: "未启用", color: "default" },
};

interface Props {
  source: Source;
  testing: boolean;
  onEdit: () => void;
  onTest: () => void;
}

export default function SourceCard({ source, testing, onEdit, onTest }: Props) {
  const key = source.enabled ? source.status : "off";
  const status = STATUS[key] ?? STATUS.unknown;
  return (
    <Card className={`src-card ${key}`} size="small">
      <div className="src-top">
        <span className="src-name">{source.name}</span>
        <Tag color={status.color}>
          {status.label}
        </Tag>
      </div>
      <div className="src-tags">
        <Tag>{source.type_name}</Tag>
        {source.asset_classes.map((a) => (
          <Tag key={a} color="blue">
            {ASSET_CLASS_LABEL[a] ?? a}
          </Tag>
        ))}
      </div>
      <div className="src-meta">
        <span>每 {source.poll_interval_sec} 秒刷新</span>
        <span>
          {source.last_checked_at ? `${dayjs(source.last_checked_at).fromNow()}检测` : "还没检测过"}
        </span>
        {source.latency_ms != null && <span>响应 {source.latency_ms} ms</span>}
        {source.proxy && <span>走代理</span>}
      </div>
      {source.last_error && <div className="src-error">{source.last_error}</div>}
      <div className="src-actions">
        <Button size="small" loading={testing} onClick={onTest}>
          测试连接
        </Button>
        <Button size="small" onClick={onEdit}>
          编辑
        </Button>
      </div>
    </Card>
  );
}

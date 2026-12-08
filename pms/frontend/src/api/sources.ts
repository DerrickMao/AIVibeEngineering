import { api } from "./client";

export type FieldKind = "text" | "password" | "number" | "select" | "switch" | "textarea";

export interface FormField {
  name: string;
  label: string;
  kind: FieldKind;
  required: boolean;
  help: string | null;
  default: unknown;
  options: { value: string | number; label: string }[] | null;
}

export interface SourceType {
  type: string;
  name: string;
  description: string;
  group: string;
  key_hint: string;
  asset_classes: string[];
  capabilities: string[];
  fields: FormField[];
}

export interface Source {
  id: number;
  name: string;
  type: string;
  type_name: string;
  asset_classes: string[];
  config: Record<string, unknown>;
  secrets_set: string[];
  enabled: boolean;
  poll_interval_sec: number;
  market_hours_only: boolean;
  proxy: string | null;
  status: "unknown" | "ok" | "failed";
  last_error: string | null;
  latency_ms: number | null;
  last_checked_at: string | null;
}

export interface SourceInput {
  name: string;
  config: Record<string, unknown>;
  enabled: boolean;
  poll_interval_sec: number;
  market_hours_only: boolean;
  proxy: string | null;
}

export interface HealthResult {
  ok: boolean;
  latency_ms: number | null;
  message: string;
  sample: Record<string, unknown> | null;
}

const json = (body: unknown) => JSON.stringify(body);

export const sourcesApi = {
  types: () => api<SourceType[]>("/api/sources/types"),
  list: () => api<Source[]>("/api/sources"),
  create: (type: string, input: SourceInput) =>
    api<Source>("/api/sources", { method: "POST", body: json({ type, ...input }) }),
  update: (id: number, input: SourceInput) =>
    api<Source>(`/api/sources/${id}`, { method: "PUT", body: json(input) }),
  remove: (id: number) => api<void>(`/api/sources/${id}`, { method: "DELETE" }),
  testSaved: (id: number) => api<HealthResult>(`/api/sources/${id}/test`, { method: "POST" }),
  testUnsaved: (body: {
    type: string;
    config: Record<string, unknown>;
    proxy: string | null;
    source_id?: number;
  }) => api<HealthResult>("/api/sources/test", { method: "POST", body: json(body) }),
};

export const ASSET_CLASS_LABEL: Record<string, string> = {
  stock_cn: "A 股",
  stock_hk: "港股",
  stock_us: "美股",
  crypto: "加密货币",
  prediction: "预测市场",
  custom: "自定义",
};

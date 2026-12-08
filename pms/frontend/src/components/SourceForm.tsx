import { useMutation } from "@tanstack/react-query";
import { Alert, Button, Form, Input, InputNumber, Popconfirm, Select, Switch } from "antd";
import { useState } from "react";
import {
  type FormField,
  type HealthResult,
  type Source,
  type SourceInput,
  type SourceType,
  sourcesApi,
} from "../api/sources";

interface Props {
  sourceType: SourceType;
  source?: Source; // 有值表示编辑
  saving: boolean;
  deleting: boolean;
  error: string | null;
  onSubmit: (input: SourceInput) => void;
  onDelete: () => void;
  onCancel: () => void;
}

type Values = Omit<SourceInput, "proxy"> & { proxy?: string };

function ConfigField({ field, saved }: { field: FormField; saved: boolean }) {
  const name = ["config", field.name];
  const rules = [{ required: field.required && !saved, message: `请填写${field.label}` }];
  const common = { name, label: field.label, extra: field.help ?? undefined, rules };
  switch (field.kind) {
    case "switch":
      return (
        <Form.Item {...common} valuePropName="checked">
          <Switch />
        </Form.Item>
      );
    case "select":
      return (
        <Form.Item {...common}>
          <Select options={field.options ?? []} allowClear={!field.required && field.default == null} />
        </Form.Item>
      );
    case "number":
      return (
        <Form.Item {...common}>
          <InputNumber style={{ width: "100%" }} />
        </Form.Item>
      );
    case "password":
      return (
        <Form.Item {...common}>
          <Input.Password
            autoComplete="new-password"
            placeholder={saved ? "已保存，留空则不修改" : "加密保存，保存后不再显示"}
          />
        </Form.Item>
      );
    case "textarea":
      return (
        <Form.Item {...common}>
          <Input.TextArea autoSize={{ minRows: 2 }} />
        </Form.Item>
      );
    default:
      return (
        <Form.Item {...common}>
          <Input />
        </Form.Item>
      );
  }
}

export default function SourceForm(props: Props) {
  const { sourceType, source } = props;
  const [form] = Form.useForm<Values>();
  const [result, setResult] = useState<HealthResult | null>(null);

  const defaults = Object.fromEntries(
    sourceType.fields.filter((f) => f.default != null).map((f) => [f.name, f.default]),
  );
  const initialValues: Values = {
    name: source?.name ?? sourceType.name,
    config: { ...defaults, ...source?.config },
    enabled: source?.enabled ?? true,
    poll_interval_sec: source?.poll_interval_sec ?? 10,
    market_hours_only: source?.market_hours_only ?? true,
    proxy: source?.proxy ?? "",
  };

  const test = useMutation({
    mutationFn: (v: Values) =>
      sourcesApi.testUnsaved({
        type: sourceType.type,
        config: v.config ?? {},
        proxy: v.proxy?.trim() || null,
        source_id: source?.id,
      }),
    onSuccess: setResult,
    onError: (e) => setResult({ ok: false, latency_ms: null, message: e.message, sample: null }),
  });

  const runTest = async () => {
    setResult(null);
    try {
      test.mutate(await form.validateFields());
    } catch {
      /* 表单校验没过，字段下方已有提示 */
    }
  };

  return (
    <Form
      form={form}
      layout="vertical"
      initialValues={initialValues}
      onFinish={(v) => props.onSubmit({ ...v, config: v.config ?? {}, proxy: v.proxy?.trim() || null })}
    >
      <div className="section-title">基本信息</div>
      <Form.Item
        name="name"
        label="名称"
        extra="显示在列表和行情页上，自己认得就行。"
        rules={[{ required: true, whitespace: true, message: "请填写名称" }]}
      >
        <Input maxLength={100} />
      </Form.Item>

      <div className="section-title">{sourceType.name} 的连接配置</div>
      {sourceType.fields.length === 0 && <p className="muted">这个数据源不需要任何配置。</p>}
      {sourceType.fields.map((f) => (
        <ConfigField key={f.name} field={f} saved={source?.secrets_set.includes(f.name) ?? false} />
      ))}

      <div className="section-title">采集设置</div>
      <Form.Item
        name="poll_interval_sec"
        label="刷新间隔（秒）"
        extra="每隔多久取一次最新价。"
        rules={[{ required: true, message: "请填写刷新间隔" }]}
      >
        <InputNumber min={1} max={86400} precision={0} style={{ width: "100%" }} />
      </Form.Item>
      <Form.Item
        name="proxy"
        label="代理地址"
        extra="可选，只对这个数据源生效。例如 http://127.0.0.1:7890"
        rules={[
          {
            pattern: /^\s*((https?|socks5h?|socks4):\/\/\S+)?\s*$/,
            message: "要以 http://、https:// 或 socks5:// 开头",
          },
        ]}
      >
        <Input placeholder="不用代理就留空" autoCapitalize="off" autoCorrect="off" />
      </Form.Item>
      <Form.Item
        name="market_hours_only"
        label="只在交易时段采集"
        extra="休市时自动暂停，节省请求额度。"
        valuePropName="checked"
      >
        <Switch />
      </Form.Item>
      <Form.Item
        name="enabled"
        label="启用"
        extra="关闭后保留配置但停止采集。"
        valuePropName="checked"
      >
        <Switch />
      </Form.Item>

      <div className="section-title">测试</div>
      <p className="muted" style={{ marginBottom: 12 }}>
        保存前先试取一条行情，确认配置正确。
      </p>
      <Button block onClick={runTest} loading={test.isPending}>
        {result ? "重新测试" : "测试连接"}
      </Button>
      {result && (
        <Alert
          style={{ marginTop: 12 }}
          type={result.ok ? "success" : "error"}
          showIcon
          title={
            result.ok && result.latency_ms != null
              ? `${result.message}（${result.latency_ms} ms）`
              : result.message
          }
          description={
            result.sample && <pre className="sample">{JSON.stringify(result.sample, null, 2)}</pre>
          }
        />
      )}

      {props.error && <Alert style={{ marginTop: 16 }} type="error" showIcon title={props.error} />}

      <div style={{ display: "flex", gap: 8, marginTop: 24 }}>
        {source && (
          <Popconfirm
            title="删除这个数据源？"
            description="配置和已保存的密钥会一起删除。"
            okText="删除"
            okButtonProps={{ danger: true }}
            cancelText="取消"
            onConfirm={props.onDelete}
          >
            <Button danger loading={props.deleting}>
              删除
            </Button>
          </Popconfirm>
        )}
        <span style={{ flex: 1 }} />
        <Button onClick={props.onCancel}>取消</Button>
        <Button type="primary" htmlType="submit" loading={props.saving}>
          保存
        </Button>
      </div>
    </Form>
  );
}

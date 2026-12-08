import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, App, Button, Drawer, Empty, Skeleton } from "antd";
import { useState } from "react";
import { type Source, type SourceInput, type SourceType, sourcesApi } from "../api/sources";
import SourceCard from "../components/SourceCard";
import SourceForm from "../components/SourceForm";
import TypePicker from "../components/TypePicker";

type Panel =
  | { mode: "closed" }
  | { mode: "pick" }
  | { mode: "form"; sourceType: SourceType; source?: Source };

export default function SourcesPage() {
  const { message } = App.useApp();
  const qc = useQueryClient();
  const [panel, setPanel] = useState<Panel>({ mode: "closed" });
  const [testingId, setTestingId] = useState<number | null>(null);

  const types = useQuery({ queryKey: ["source-types"], queryFn: sourcesApi.types });
  const sources = useQuery({ queryKey: ["sources"], queryFn: sourcesApi.list });
  const refresh = () => qc.invalidateQueries({ queryKey: ["sources"] });
  const close = () => {
    setPanel({ mode: "closed" });
    save.reset();
  };

  const testSaved = useMutation({
    mutationFn: (id: number) => {
      setTestingId(id);
      return sourcesApi.testSaved(id);
    },
    onSettled: () => {
      setTestingId(null);
      refresh();
    },
  });

  const save = useMutation({
    mutationFn: (input: SourceInput) => {
      if (panel.mode !== "form") throw new Error("表单已关闭");
      return panel.source
        ? sourcesApi.update(panel.source.id, input)
        : sourcesApi.create(panel.sourceType.type, input);
    },
    onSuccess: (saved) => {
      message.success("已保存");
      close();
      refresh();
      // 保存后顺手检测一次，让列表上的状态是真实的
      if (saved.enabled && saved.status === "unknown") testSaved.mutate(saved.id);
    },
  });

  const remove = useMutation({
    mutationFn: (id: number) => sourcesApi.remove(id),
    onSuccess: () => {
      message.success("已删除");
      close();
      refresh();
    },
    onError: (e) => message.error(e.message),
  });

  const edit = (source: Source) => {
    const sourceType = types.data?.find((t) => t.type === source.type);
    if (!sourceType) {
      message.error(`当前版本不支持「${source.type}」类型，无法编辑。`);
      return;
    }
    setPanel({ mode: "form", sourceType, source });
  };

  const list = sources.data ?? [];
  const okCount = list.filter((s) => s.enabled && s.status === "ok").length;
  const loadError = sources.error ?? types.error;

  return (
    <div className="page">
      <header className="page-header">
        <h1>数据源</h1>
        <Button type="primary" disabled={!types.data} onClick={() => setPanel({ mode: "pick" })}>
          添加
        </Button>
      </header>

      <main className="page-body">
        {loadError && (
          <Alert
            type="error"
            showIcon
            title={loadError.message}
            action={
              <Button size="small" onClick={() => { sources.refetch(); types.refetch(); }}>
                重试
              </Button>
            }
          />
        )}
        {sources.isLoading && <Skeleton active />}
        {sources.data && list.length === 0 && (
          <Empty description="还没有数据源。点右上角「添加」接入第一个行情接口。" />
        )}
        {list.length > 0 && (
          <p className="muted">
            已接入 {list.length} 个，{okCount} 个正常。
          </p>
        )}
        {list.map((s) => (
          <SourceCard
            key={s.id}
            source={s}
            testing={testingId === s.id}
            onEdit={() => edit(s)}
            onTest={() => testSaved.mutate(s.id)}
          />
        ))}
      </main>

      <Drawer
        open={panel.mode !== "closed"}
        onClose={close}
        size="min(100vw, 480px)"
        destroyOnHidden
        title={
          panel.mode === "form"
            ? `${panel.source ? "编辑" : "添加"} · ${panel.sourceType.name}`
            : "选择数据源类型"
        }
      >
        {panel.mode === "pick" && (
          <TypePicker
            types={types.data ?? []}
            onPick={(sourceType) => setPanel({ mode: "form", sourceType })}
          />
        )}
        {panel.mode === "form" && (
          <SourceForm
            key={panel.source?.id ?? `new-${panel.sourceType.type}`}
            sourceType={panel.sourceType}
            source={panel.source}
            saving={save.isPending}
            deleting={remove.isPending}
            error={save.error?.message ?? null}
            onSubmit={(input) => save.mutate(input)}
            onDelete={() => panel.source && remove.mutate(panel.source.id)}
            onCancel={close}
          />
        )}
      </Drawer>
    </div>
  );
}

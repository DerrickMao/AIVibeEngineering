import type { SourceType } from "../api/sources";

interface Props {
  types: SourceType[];
  onPick: (t: SourceType) => void;
}

export default function TypePicker({ types, onPick }: Props) {
  const groups = new Map<string, SourceType[]>();
  for (const t of types) groups.set(t.group, [...(groups.get(t.group) ?? []), t]);
  return (
    <div>
      {[...groups].map(([group, items]) => (
        <div key={group}>
          <div className="type-group">{group}</div>
          {items.map((t) => (
            <button key={t.type} type="button" className="type-btn" onClick={() => onPick(t)}>
              <span className="body">
                <span className="t">{t.name}</span>
                <br />
                <span className="d">{t.description}</span>
              </span>
              <span className="k">{t.key_hint}</span>
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}

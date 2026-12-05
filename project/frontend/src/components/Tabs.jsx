import { useId, useState } from "react";

export function Tabs({ tabs, label }) {
  const [current, setCurrent] = useState(tabs[0]?.id);
  const base = useId();
  return (
    <div>
      <div className="tabs" role="tablist" aria-label={label}>
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            id={`${base}-${tab.id}`}
            aria-selected={current === tab.id}
            aria-controls={`${base}-panel-${tab.id}`}
            className="min-h-11 px-3"
            onClick={() => setCurrent(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>
      {tabs.map((tab) => (
        <div
          key={tab.id}
          role="tabpanel"
          id={`${base}-panel-${tab.id}`}
          aria-labelledby={`${base}-${tab.id}`}
          hidden={current !== tab.id}
          className="pt-4"
        >
          {tab.body}
        </div>
      ))}
    </div>
  );
}

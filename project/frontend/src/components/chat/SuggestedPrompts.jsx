const PROMPT_KEYS = [
  "ux.chat.prompt_1",
  "ux.chat.prompt_2",
  "ux.chat.prompt_3",
  "ux.chat.prompt_4",
  "ux.chat.prompt_5",
];

export default function SuggestedPrompts({ onPick, disabled, t, promptKeys = PROMPT_KEYS }) {
  return (
    <div className="space-y-2.5 border-t border-line/15 bg-surface/40 px-4 py-4 sm:px-6">
      <p className="text-xs font-semibold uppercase tracking-wider text-muted">
        {t("ux.chat.suggested_heading")}
      </p>
      <div className="flex flex-wrap gap-2">
        {promptKeys.map((key) => {
          const text = t(key);
          return (
            <button
              key={key}
              type="button"
              disabled={disabled}
              onClick={() => onPick(text, key)}
              className="max-w-full whitespace-normal break-words rounded-xl border border-line/30 bg-raised px-3.5 py-2 text-left font-sans text-sm font-medium leading-relaxed text-ink transition hover:border-line hover:bg-surface disabled:opacity-50"
            >
              {text}
            </button>
          );
        })}
      </div>
    </div>
  );
}

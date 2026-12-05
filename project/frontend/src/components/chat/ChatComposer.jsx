import { useEffect, useState } from "react";
import { MAX_CHAT_CHARS } from "../../services/chatApi";
import { ArrowRightIcon } from "../Icons";

export default function ChatComposer({
  onSend,
  disabled,
  resetKey,
  t,
  inputId = "chat-message-input",
  inputRef,
}) {
  const [value, setValue] = useState("");
  const [validationError, setValidationError] = useState("");

  useEffect(() => {
    setValidationError("");
  }, [resetKey]);

  async function handleSubmit(event) {
    event.preventDefault();
    if (disabled) return;
    const trimmed = value.trim();
    if (!trimmed) {
      setValidationError("ux.chat.empty_error");
      return;
    }
    if (trimmed.length > MAX_CHAT_CHARS) {
      setValidationError("ux.chat.too_long_error");
      return;
    }
    setValidationError("");
    setValue("");
    const ok = await onSend(trimmed);
    if (!ok) {
      setValue(trimmed);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-2 border-t border-line/20 bg-raised p-4">
      <div className="flex flex-col gap-2 sm:flex-row">
        <label htmlFor={inputId} className="sr-only">
          {t("ux.chat.input_label")}
        </label>
        <input
          ref={inputRef}
          id={inputId}
          type="text"
          autoComplete="off"
          maxLength={MAX_CHAT_CHARS}
          disabled={disabled}
          value={value}
          onChange={(e) => {
            setValue(e.target.value);
            if (validationError) setValidationError("");
          }}
          placeholder={t("ux.chat.placeholder")}
          className="field flex-1"
        />
        <button
          type="submit"
          disabled={disabled}
          className="btn btn-primary shrink-0"
        >
          <span>{t("ux.chat.send")}</span>
          <ArrowRightIcon size={16} />
        </button>
      </div>
      {validationError && (
        <p role="alert" className="text-xs text-muted">
          {t(validationError)}
        </p>
      )}
    </form>
  );
}

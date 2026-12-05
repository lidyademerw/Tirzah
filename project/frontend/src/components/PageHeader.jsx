import { Link, useNavigate } from "react-router-dom";
import { ArrowLeftIcon } from "./Icons";

export default function PageHeader({ t, title, subtitle, onBack, backLabel }) {
  const navigate = useNavigate();

  function handleBack() {
    if (onBack) {
      onBack();
    } else if (typeof window.history.state?.idx === "number" && window.history.state.idx > 0) {
      navigate(-1);
    } else {
      navigate("/home");
    }
  }

  return (
    <header className="mb-8 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
        <button
          type="button"
          onClick={handleBack}
          className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg px-2 py-1 font-medium text-muted hover:bg-surface hover:text-ink"
        >
          <ArrowLeftIcon size={16} />
          <span>{backLabel || t("action.back")}</span>
        </button>
        <Link
          to="/home"
          className="inline-flex min-h-[40px] items-center rounded-lg px-2 py-1 font-medium text-muted no-underline hover:bg-surface hover:text-ink"
        >
          {t("action.home")}
        </Link>
      </div>
      <div className="space-y-2">
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="measure text-base text-muted sm:text-lg">{subtitle}</p>}
      </div>
    </header>
  );
}

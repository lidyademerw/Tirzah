import { useSearchParams } from "react-router-dom";
import Directory from "./Directory";
import { useTirzah } from "./App";
import PageHeader from "./components/PageHeader";

export default function FindHelp() {
  const { t, lang } = useTirzah();
  const [params] = useSearchParams();
  const initialNeed = params.get("need") || "";

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        t={t}
        title={t("ux.page.find_title")}
        subtitle={t("ux.page.find_subtitle")}
      />
      <Directory t={t} lang={lang} initialNeed={initialNeed} />
    </div>
  );
}

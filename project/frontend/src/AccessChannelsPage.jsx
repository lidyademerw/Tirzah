import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import { Banner } from "./components/Banner";
import { ArrowRightIcon, MessageCircle, Phone } from "./components/Icons";
import PageHeader from "./components/PageHeader";

export default function AccessChannelsPage() {
  const { t } = useTirzah();

  const channels = [
    { to: "/ussd", title: t("channel.ussd"), description: t("channels.ussd_description"), Icon: Phone },
    { to: "/sms", title: t("channel.sms"), description: t("channels.sms_description"), Icon: MessageCircle },
  ];

  return (
    <div className="mx-auto max-w-3xl space-y-7">
      <PageHeader t={t} title={t("channels.title")} subtitle={t("channels.subtitle")} />
      <Banner kind="info">{t("channels.notice")}</Banner>
      <section className="grid gap-4 sm:grid-cols-2" aria-label={t("channels.title")}>
        {channels.map(({ to, title, description, Icon }) => (
          <article key={to} className="card flex flex-col gap-5 p-5 sm:p-6">
            <div className="flex items-start justify-between gap-4">
              <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-accent-soft text-accent">
                <Icon size={20} />
              </span>
              <span className="rounded-full border border-line/30 px-2.5 py-1 text-xs font-medium text-muted">
                {t("channels.simulated")}
              </span>
            </div>
            <div className="space-y-2">
              <h2 className="text-lg font-semibold text-ink">{title}</h2>
              <p className="text-sm leading-relaxed text-muted">{description}</p>
            </div>
            <Link to={to} className="btn btn-ghost mt-auto inline-flex items-center justify-between gap-3">
              <span>{t("channels.open")}</span>
              <ArrowRightIcon size={16} />
            </Link>
          </article>
        ))}
      </section>
    </div>
  );
}

import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import { Banner } from "./components/Banner";
import { ArrowRightIcon, Phone, TelegramIcon } from "./components/Icons";
import PageHeader from "./components/PageHeader";

export default function AccessChannelsPage() {
  const { t } = useTirzah();

  const channels = [
    {
      key: "ussd",
      to: "/ussd",
      title: t("channel.ussd"),
      badge: "*333#",
      description: t("channels.ussd_description"),
      cta: t("channels.open"),
      Icon: Phone,
    },
    {
      key: "telegram",
      href: "https://t.me/tirzahher_bot",
      title: "Telegram @tirzahher_bot",
      badge: "Telegram",
      description: t("channels.telegram_body"),
      cta: "Open @tirzahher_bot",
      Icon: TelegramIcon,
    },
  ];

  return (
    <div className="mx-auto max-w-3xl space-y-7">
      <PageHeader t={t} title={t("channels.title")} subtitle={t("channels.subtitle")} />
      <Banner kind="info">{t("quick_exit.note")}</Banner>
      <section className="grid gap-4 sm:grid-cols-2" aria-label={t("channels.title")}>
        {channels.map(({ key, to, href, title, badge, description, cta, Icon }) => (
          <article key={key} className="card flex flex-col gap-5 p-5 sm:p-6">
            <div className="flex items-start justify-between gap-4">
              <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-accent-soft text-accent">
                <Icon size={20} />
              </span>
              <span className="rounded-full border border-line/30 px-2.5 py-1 text-xs font-medium text-muted">
                {badge}
              </span>
            </div>
            <div className="space-y-2">
              <h2 className="text-lg font-semibold text-ink">{title}</h2>
              <p className="text-sm leading-relaxed text-muted">{description}</p>
            </div>
            {href ? (
              <a
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn-ghost mt-auto inline-flex items-center justify-between gap-3"
              >
                <span>{cta}</span>
                <ArrowRightIcon size={16} />
              </a>
            ) : (
              <Link to={to} className="btn btn-ghost mt-auto inline-flex items-center justify-between gap-3">
                <span>{cta}</span>
                <ArrowRightIcon size={16} />
              </Link>
            )}
          </article>
        ))}
      </section>
    </div>
  );
}

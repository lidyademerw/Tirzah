import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import heroLilyImg from "./assets/hero-lily.jpg";
import { useTirzah } from "./App";
import { roleDemoEnter } from "./api";
import { ArrowRightIcon, HeartIcon, LockIcon, People, Phone, Scales, ShieldIcon } from "./components/Icons";
import { TibebBorder, TibebDivider, TibebFrame } from "./components/Tibeb";
import { saveRole } from "./roleSession";

export default function Home() {
  const { t } = useTirzah();
  const navigate = useNavigate();
  const [roleNotice, setRoleNotice] = useState("");
  const [enteringRole, setEnteringRole] = useState(false);

  async function enterAs(kind) {
    if (enteringRole) return;
    setRoleNotice("");
    setEnteringRole(true);
    try {
      const body = await roleDemoEnter(kind);
      saveRole(body.token, body.role);
      navigate(body.role === "admin" ? "/admin" : "/me");
    } catch {
      setRoleNotice(t("enter.closed"));
    } finally {
      setEnteringRole(false);
    }
  }

  const journeys = [
    {
      key: "urgent",
      to: "/help",
      icon: Phone,
      title: t("ux.home.card1_title"),
      desc: t("ux.home.card1_desc"),
      cta: t("ux.home.card1_cta"),
      urgent: true,
    },
    {
      key: "online",
      to: "/online-abuse",
      icon: ShieldIcon,
      title: t("ux.home.card2_title"),
      desc: t("ux.home.card2_desc"),
      cta: t("ux.home.card2_cta"),
    },
    {
      key: "talk",
      to: "/assistant",
      icon: HeartIcon,
      title: t("ux.home.talk_title"),
      desc: t("ux.home.talk_desc"),
      cta: t("ux.home.talk_cta"),
    },
    {
      key: "helper",
      to: "/helping-someone",
      icon: People,
      title: t("ux.home.card3_title"),
      desc: t("ux.home.card3_desc"),
      cta: t("ux.home.card3_cta"),
    },
  ];

  const quickTools = [
    { to: "/find", label: t("ux.page.find_title"), note: t("pathway.find") },
    { to: "/legal", label: t("flow.legal"), note: t("pathway.legal") },
    { to: "/evidence", label: t("ux.page.evidence_title"), note: t("pathway.evidence") },
    { to: "/referral", label: t("flow.referral"), note: t("ux.referral.intro_body") },
  ];

  const pillars = [
    {
      key: "protection",
      icon: ShieldIcon,
      title: t("pillar.protection"),
      desc: t("ux.pillar.protection_short"),
    },
    {
      key: "justice",
      icon: Scales,
      title: t("pillar.justice"),
      desc: t("ux.pillar.justice_short"),
    },
    {
      key: "recovery",
      icon: HeartIcon,
      title: t("pillar.recovery"),
      desc: t("ux.pillar.recovery_short"),
    },
  ];

  const steps = [
    { num: "01", text: t("ux.how.step1") },
    { num: "02", text: t("ux.how.step2") },
    { num: "03", text: t("ux.how.step3") },
  ];

  const roleChoices = [
    {
      key: "user",
      icon: HeartIcon,
      label: t("enter.user"),
      description: t("enter.user_description"),
    },
    {
      key: "volunteer",
      icon: People,
      label: t("enter.volunteer"),
      description: t("enter.volunteer_description"),
      to: "/volunteer",
    },
    {
      key: "admin",
      icon: ShieldIcon,
      label: t("enter.admin"),
      description: t("enter.admin_description"),
    },
  ];

  return (
    <div className="space-y-12 sm:space-y-14">
      {/* Balanced Two-Column Welcome & Direct Tools */}
      <section className="grid gap-6 lg:grid-cols-12 lg:items-stretch">
        <div className="card flex flex-col justify-between p-6 sm:p-9 lg:col-span-7">
          <div className="space-y-5">
            <div className="flex items-center gap-3">
              <TibebBorder className="w-12 shrink-0" />
              <p className="meta">{t("home.meta")}</p>
            </div>
            <h1 className="hero-title">{t("ux.home.title")}</h1>
            <p className="measure text-base leading-relaxed text-muted sm:text-lg">
              {t("ux.home.subtitle")}
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link to="/help" className="btn btn-primary">
                <span>{t("flow.help_now")}</span>
                <ArrowRightIcon size={16} />
              </Link>
              <Link to="/assistant" className="btn btn-ghost">
                <span>{t("ux.chat.title")}</span>
              </Link>
            </div>
          </div>

          <div className="mt-8 flex items-center gap-2.5 border-t border-line/15 pt-5 text-xs text-muted">
            <LockIcon size={14} className="shrink-0" />
            <span>{t("home.trust")}</span>
          </div>
        </div>

        <aside className="card flex flex-col justify-between overflow-hidden lg:col-span-5" aria-label={t("ux.home.more_title")}>
          <div className="home-botanical-band relative h-24 overflow-hidden border-b border-line/15 sm:h-28">
            <img
              src={heroLilyImg}
              alt=""
              aria-hidden="true"
              className="h-full w-full object-cover object-[50%_28%]"
            />
          </div>

          <div className="flex-1 p-6 sm:p-7">
            <p className="meta">{t("ux.home.more_title")}</p>
            <nav className="mt-3 divide-y divide-line/15" aria-label={t("ux.home.more_title")}>
              {quickTools.map((tool) => (
                <Link
                  key={tool.to}
                  to={tool.to}
                  className="group flex items-center justify-between gap-3 py-3 text-ink no-underline transition-colors hover:text-link"
                >
                  <span className="min-w-0">
                    <span className="block text-sm font-semibold">{tool.label}</span>
                    <span className="mt-0.5 block truncate text-xs text-muted">{tool.note}</span>
                  </span>
                  <ArrowRightIcon size={15} className="shrink-0 text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-ink" />
                </Link>
              ))}
            </nav>
          </div>
        </aside>
      </section>

      <section id="choose-role" className="space-y-4 scroll-mt-24" aria-labelledby="home-choose-role">
        <div className="space-y-1">
          <p className="meta">{t("ux.footer.more")}</p>
          <h2 id="home-choose-role" className="section-title">{t("enter.title")}</h2>
          <p className="max-w-2xl text-sm leading-relaxed text-muted">{t("enter.choose_role_body")}</p>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {roleChoices.map((choice) => {
            const Icon = choice.icon;
            const className = "card-interactive group flex min-h-full w-full flex-col items-start p-5 text-left text-ink no-underline";
            const content = (
              <>
                <span className="flex w-full items-center justify-between">
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-[10px] bg-surface text-ink" aria-hidden="true">
                    <Icon size={19} />
                  </span>
                  <ArrowRightIcon size={16} className="text-muted transition-transform group-hover:translate-x-0.5" />
                </span>
                <span className="mt-4 block font-display text-xl">{choice.label}</span>
                <span className="mt-1 block text-sm leading-relaxed text-muted">{choice.description}</span>
              </>
            );
            return choice.to ? (
              <Link key={choice.key} to={choice.to} className={className}>
                {content}
              </Link>
            ) : (
              <button
                key={choice.key}
                type="button"
                className={className}
                onClick={() => enterAs(choice.key)}
                disabled={enteringRole}
              >
                {content}
              </button>
            );
          })}
        </div>
        {roleNotice ? <p className="text-sm text-muted" role="alert">{roleNotice}</p> : null}
      </section>

      {/* Balanced 2x2 Support Pathways */}
      <section className="space-y-5" aria-labelledby="user-home-actions">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="space-y-1">
            <p className="meta">{t("ux.footer.support")}</p>
            <h2 id="user-home-actions" className="section-title">{t("ux.home.actions_title")}</h2>
          </div>
          <p className="max-w-md text-sm text-muted">{t("ux.home.more_desc")}</p>
        </div>

        <div className="grid gap-5 md:grid-cols-2">
          {journeys.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.key}
                to={item.to}
                className={`card-interactive group flex flex-col justify-between p-6 text-ink no-underline sm:p-7 ${
                  item.urgent ? "home-card-urgent" : ""
                }`}
              >
                <div className="space-y-4">
                  <div className="flex items-center justify-between gap-3">
                    <span
                      className={`inline-flex h-11 w-11 items-center justify-center rounded-[10px] ${
                        item.urgent ? "bg-accent-soft text-ink" : "bg-surface text-ink"
                      }`}
                      aria-hidden="true"
                    >
                      <Icon size={20} />
                    </span>
                    {item.urgent && (
                      <span className="seal">{t("flow.help_now")}</span>
                    )}
                  </div>
                  <div className="space-y-1.5">
                    <h3 className="font-display text-2xl leading-snug text-ink">{item.title}</h3>
                    <p className="text-sm leading-relaxed text-muted">{item.desc}</p>
                  </div>
                </div>

                <div className="mt-6 flex items-center gap-2 border-t border-line/15 pt-4 text-sm font-semibold text-link">
                  <span>{item.cta}</span>
                  <ArrowRightIcon size={15} className="transition-transform group-hover:translate-x-0.5" />
                </div>
              </Link>
            );
          })}
        </div>
      </section>

      <TibebDivider />

      {/* Three Pillars & How TIRZAH Works */}
      <section className="grid gap-6 lg:grid-cols-12">
        <div className="card space-y-6 p-6 sm:p-8 lg:col-span-7">
          <div className="space-y-1">
            <p className="meta">{t("nav.about")}</p>
            <h2 className="section-title">{t("ux.pillars.heading")}</h2>
          </div>

          <div className="divide-y divide-line/15">
            {pillars.map((pillar) => {
              const Icon = pillar.icon;
              return (
                <div key={pillar.key} className="flex items-start gap-4 py-4 first:pt-0 last:pb-0">
                  <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-surface text-ink">
                    <Icon size={17} />
                  </span>
                  <div className="space-y-1">
                    <h3 className="text-base font-semibold text-ink">{pillar.title}</h3>
                    <p className="text-sm leading-relaxed text-muted">{pillar.desc}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="home-info-panel rounded-[14px] border border-line/15 p-6 sm:p-8 lg:col-span-5">
          <div className="space-y-1">
            <p className="meta">{t("ux.footer.more")}</p>
            <h2 className="section-title">{t("speed.how")}</h2>
          </div>

          <ol className="mt-6 space-y-5">
            {steps.map((step) => (
              <li key={step.num} className="flex items-start gap-4">
                <span className="font-display text-2xl leading-none text-muted">{step.num}</span>
                <p className="text-sm leading-relaxed text-ink">{step.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* Privacy & Access Options */}
      <section aria-label={t("speed.privacy_title")}>
        <TibebFrame>
          <div className="flex flex-col justify-between gap-6 md:flex-row md:items-center">
            <div className="max-w-xl space-y-2">
              <div className="flex items-center gap-2 font-semibold text-ink">
                <LockIcon size={17} />
                <h2>{t("speed.privacy_title")}</h2>
              </div>
              <p className="text-sm leading-relaxed text-muted">{t("ux.privacy.summary")}</p>
            </div>

            <div className="flex flex-wrap gap-2.5">
              <Link to="/connect" className="btn btn-ghost text-sm">
                {t("connect.title")}
              </Link>
              <Link to="/channels" className="btn btn-ghost text-sm">
                {t("channels.title")}
              </Link>
              <Link to="/about" className="btn btn-ghost text-sm">
                {t("nav.about")}
              </Link>
            </div>
          </div>
        </TibebFrame>
      </section>
    </div>
  );
}

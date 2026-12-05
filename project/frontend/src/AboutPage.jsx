import { Link, useLocation } from "react-router-dom";
import { useTirzah } from "./App";
import { HeartIcon, LockIcon, Scales, ShieldIcon } from "./components/Icons";
import PageHeader from "./components/PageHeader";
import { TibebDivider, TibebFrame } from "./components/Tibeb";

export default function AboutPage() {
  const { t } = useTirzah();
  const { pathname } = useLocation();

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <PageHeader
        t={t}
        title={pathname === "/privacy" ? t("privacy.title") : t("nav.about")}
        subtitle={t("slogan")}
      />

      <TibebFrame>
        <div className="space-y-4">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <LockIcon size={18} />
            <h2 className="text-lg">{t("privacy.title")}</h2>
          </div>
          <p className="text-sm leading-relaxed text-muted">{t("limits.body")}</p>
          <p className="text-sm leading-relaxed text-muted">{t("wipe.note")}</p>
          <p className="text-sm leading-relaxed text-muted">{t("quick_exit.note")}</p>
        </div>
      </TibebFrame>

      <TibebDivider />

      <section className="grid gap-4 sm:grid-cols-3">
        <div className="card space-y-2 p-5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <ShieldIcon size={17} />
            <h3 className="text-sm">{t("pillar.protection")}</h3>
          </div>
          <p className="text-xs leading-relaxed text-muted">{t("ux.pillar.protection_short")}</p>
        </div>
        <div className="card space-y-2 p-5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <Scales size={17} />
            <h3 className="text-sm">{t("pillar.justice")}</h3>
          </div>
          <p className="text-xs leading-relaxed text-muted">{t("ux.pillar.justice_short")}</p>
        </div>
        <div className="card space-y-2 p-5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <HeartIcon size={17} />
            <h3 className="text-sm">{t("pillar.recovery")}</h3>
          </div>
          <p className="text-xs leading-relaxed text-muted">{t("ux.pillar.recovery_short")}</p>
        </div>
      </section>

      <section className="card space-y-3 p-6 text-sm text-muted">
        <h2 className="text-base font-semibold text-ink">{t("ux.about.map_data_title")}</h2>
        <p>{t("privacy.tiles")}</p>
        <p>{t("map.osm_attribution")}</p>
        <p>{t("footer.partners")}</p>
      </section>

      <section className="flex flex-wrap items-center gap-3 text-sm">
        <Link to="/help" className="btn btn-primary">{t("flow.help_now")}</Link>
        <Link to="/channels" className="btn btn-ghost">{t("channels.title")}</Link>
      </section>
    </div>
  );
}

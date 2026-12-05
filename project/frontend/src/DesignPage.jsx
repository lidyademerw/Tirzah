import { useState } from "react";
import { useTirzah } from "./App";
import { Badge } from "./components/Badge";
import { Banner, EmergencyBanner } from "./components/Banner";
import { Button } from "./components/Button";
import { Lotus } from "./components/Botanicals";
import { Field, Switch } from "./components/Fields";
import { ServiceCard } from "./components/ServiceCard";
import { Tabs } from "./components/Tabs";
import { Toast, useToast } from "./components/Toast";
import { TibebBorder, TibebDivider, TibebFrame, TirzahEmblem } from "./components/Tibeb";
import { themes } from "./theme/themes";

const SAMPLE = {
  id: "sample",
  name: "FICTIONAL Sample Desk",
  category: "counseling",
  sub_city: "Bole",
  verification_status: "verified",
  last_verified_at: "2026-12-01",
  open_now: "unknown",
  contact: "DEMO-NOT-A-REAL-LINE",
  partner_label: null,
  stale: false,
};

export default function DesignPage() {
  const { t, lang } = useTirzah();
  const toast = useToast();
  const [on, setOn] = useState(true);

  return (
    <div className="space-y-12">
      <header>
        <p className="meta-latin text-muted">Design</p>
        <h1 className="display">{t("design.title")}</h1>
        <p className="measure mt-4 text-muted">{t("design.note")}</p>
        <p className="mt-2 text-sm text-muted">{t(`lang.${lang}`)}</p>
      </header>

      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {Object.entries(themes).map(([id, theme]) => (
          <div key={id} data-theme={id} className="atmosphere rounded-ctl p-4 text-ink">
            <p className="meta-latin">{id}</p>
            <p className="mt-3 font-display text-4xl leading-none">
              {t("home.hero_before")}
              <em>{t("home.hero_em")}</em>
            </p>
            <p className="mt-3 text-sm text-muted">{t("home.trust")}</p>
            <div className="mt-3 flex gap-2">
              <span className="btn btn-primary">{t("flow.help_now")}</span>
              <span className="btn btn-ghost">{t("home.explore")}</span>
            </div>
            <div className="mt-3 flex gap-1">
              {theme.swatch.map((color) => (
                <span key={color} className="swatch" style={{ background: color }} />
              ))}
            </div>
          </div>
        ))}
      </section>

      <section className="grid gap-4 md:grid-cols-12">
        <div className="space-y-3 md:col-span-6">
          <Button>{t("flow.help_now")}</Button>
          <Button variant="ghost">{t("home.explore")}</Button>
          <Button variant="accent">{t("directory.call")}</Button>
          <Badge>{t("verify.verified")}</Badge>
          <Badge quiet>{t("verify.potential_partner")}</Badge>
        </div>
        <div className="md:col-span-6">
          <Lotus />
        </div>
      </section>

      <Banner kind="draft">{t("banner.draft")}</Banner>
      <Banner kind="info">{t("map.tiles_note")}</Banner>
      <EmergencyBanner t={t} />

      <section className="space-y-4">
        <div className="flex items-center gap-3">
          <TirzahEmblem size={32} />
          <TibebBorder className="flex-1" />
        </div>
        <TibebDivider />
        <TibebFrame>
          <p className="text-sm text-muted">Habesha tibeb geometric border, diamond divider, and cotton-weave frame.</p>
        </TibebFrame>
      </section>

      <Field id="design-field" label={t("staff.code")} value="" readOnly />
      <Switch label={t("settings.lite")} checked={on} onChange={(event) => setOn(event.target.checked)} />

      <Tabs
        label={t("settings.title")}
        tabs={[
          { id: "one", label: t("pillar.protection"), body: <p>{t("pillar.protection.body")}</p> },
          { id: "two", label: t("pillar.justice"), body: <p>{t("pillar.justice.body")}</p> },
        ]}
      />

      <ul>
        <ServiceCard row={SAMPLE} t={t} />
      </ul>

      <Button
        onClick={() => toast.show(t("banner.draft"))}
      >
        {t("design.toast")}
      </Button>
      <Toast message={toast.message} onDone={toast.clear} />
    </div>
  );
}

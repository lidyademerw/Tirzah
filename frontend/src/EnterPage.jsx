import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTirzah } from "./App";
import { roleDemo, roleDemoEnter } from "./api";
import PageHeader from "./components/PageHeader";
import { saveRole } from "./roleSession";

function destination(role) {
  if (role === "admin") return "/admin";
  if (role === "volunteer") return "/volunteer";
  return "/me";
}

export default function EnterPage() {
  const { t } = useTirzah();
  const navigate = useNavigate();
  const [demo, setDemo] = useState(null);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let gone = false;
    roleDemo()
      .then((body) => {
        if (!gone) setDemo(body);
      })
      .catch(() => {
        if (!gone) setDemo({ demo: false });
      });
    return () => {
      gone = true;
    };
  }, []);

  async function enterAs(kind) {
    setNotice("");
    try {
      const body = await roleDemoEnter(kind);
      saveRole(body.token, body.role);
      navigate(destination(body.role));
    } catch {
      setNotice(t("enter.closed"));
    }
  }

  return (
    <div className="space-y-8">
      <PageHeader t={t} title={t("enter.title")} subtitle={t("enter.choose_role_body")} />
      {demo?.demo ? <p className="banner">{t("enter.demo")}</p> : null}
      <p className="text-sm text-muted">{t("enter.admin_note")}</p>
      <div className="flex flex-wrap gap-3">
        <button type="button" className="btn btn-primary" onClick={() => enterAs("user")}>{t("enter.user")}</button>
        <button type="button" className="btn btn-primary" onClick={() => navigate("/volunteer")}>{t("enter.volunteer")}</button>
        <button type="button" className="btn btn-primary" onClick={() => enterAs("admin")}>{t("enter.admin")}</button>
      </div>
      {notice ? <p role="status">{notice}</p> : null}
    </div>
  );
}

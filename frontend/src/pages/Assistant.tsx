import { AssistantChat } from "../components/AssistantChat";
import { ModeBadge } from "../components/ui";
import { useApp } from "../lib/app";

export default function AssistantPage() {
  const { t, meta } = useApp();
  return (
    <div className="page analyst">
      <header className="page__head">
        <div>
          <h1>{t("assistant_title")}</h1>
          <p className="lede">{t("assistant_lede")}</p>
        </div>
        {meta ? <ModeBadge mode={meta.ai.mode} model={meta.ai.model} /> : null}
      </header>
      <AssistantChat context={{ page: "assistant" }} />
    </div>
  );
}

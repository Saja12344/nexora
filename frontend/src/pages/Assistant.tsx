import { AssistantChat } from "../components/AssistantChat";
import { useApp } from "../lib/app";

export default function AssistantPage() {
  const { t } = useApp();
  return (
    <div className="page analyst">
      <header className="page__head">
        <div>
          <h1>{t("assistant_title")}</h1>
          <p className="lede">{t("assistant_lede")}</p>
        </div>
      </header>
      <AssistantChat context={{ page: "assistant" }} />
    </div>
  );
}

import { createContext, useContext, useEffect } from "react";
import { t } from "@/lib/i18n";

/** Every page tells the frame its title. The header and the browser tab show it. */
export const PageTitleContext = createContext<(title: string) => void>(() => {});

export function usePageTitle(title: string) {
  const setTitle = useContext(PageTitleContext);
  useEffect(() => {
    document.title = `${title} · ${t("Fursa")}`;
    setTitle(title);
  }, [title, setTitle]);
}

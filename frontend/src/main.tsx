/** The start of the app: language, colours, the frame, and which page to show. */
import { ThemeProvider } from "next-themes";
import { MotionConfig, motion } from "motion/react";
import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { AppHeader } from "@/components/shell/app-header";
import { AppSidebar } from "@/components/shell/app-sidebar";
import { PageTitleContext } from "@/components/shell/page-title";
import { LoadingPage } from "@/components/shared/feedback";
import { PageHeader } from "@/components/shared/page";
import { Button } from "@/components/ui/button";
import { DirectionProvider } from "@/components/ui/direction";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useData, type Settings } from "@/lib/api";
import { getLang, setLang, t } from "@/lib/i18n";
import "./index.css";

// Each page loads when somebody opens it, so the first page is fast
const TendersPage = lazy(() => import("@/pages/tenders"));
const TenderPage = lazy(() => import("@/pages/tender"));
const EvaluationPage = lazy(() => import("@/pages/evaluation"));
const HistoryPage = lazy(() => import("@/pages/history"));
const CompanyPage = lazy(() => import("@/pages/company"));
const HowItWorksPage = lazy(() => import("@/pages/how-it-works"));

/** "#/runs/12/result" becomes ["runs", "12", "result"] */
const readAddress = () => location.hash.replace(/^#\/?/, "").split("/");

function App() {
  const [[page = "", id = "", tab = ""], setAddress] = useState(readAddress);
  const [language, setLanguage] = useState(getLang());
  const [title, setTitle] = useState("");
  const { data: settings } = useData<Settings>("/settings");
  const content = useRef<HTMLDivElement>(null);
  const isFirstPage = useRef(true);

  useEffect(() => {
    const onMove = () => setAddress(readAddress());
    addEventListener("hashchange", onMove);
    return () => removeEventListener("hashchange", onMove);
  }, []);

  useEffect(() => {
    // a new page starts at the top, and screen readers hear it
    if (!isFirstPage.current) {
      scrollTo(0, 0);
      content.current?.focus({ preventScroll: true });
    }
    isFirstPage.current = false;
  }, [page, id, tab]);

  const pages: Record<string, () => ReactNode> = {
    "": () => <TendersPage settings={settings} />,
    tenders: () => <TenderPage key={id} id={id} settings={settings} />,
    runs: () => <EvaluationPage key={id} id={id} tab={tab} settings={settings} />,
    history: () => <HistoryPage settings={settings} />,
    company: () => <CompanyPage />,
    how: () => <HowItWorksPage settings={settings} />,
  };

  function changeLanguage() {
    const next = language === "en" ? "ar" : "en";
    setLang(next);
    setLanguage(next);
  }

  return (
    <DirectionProvider dir={language === "ar" ? "rtl" : "ltr"}>
      <PageTitleContext value={setTitle}>
        <SidebarProvider defaultOpen={innerWidth >= 1200}>
          <a
            href="#main"
            className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:absolute focus:start-3 focus:top-3"
            onClick={(event) => {
              event.preventDefault();
              content.current?.focus();
            }}
          >
            {t("Skip to the content")}
          </a>
          <AppSidebar page={page} settings={settings} side={language === "ar" ? "right" : "left"} />
          <SidebarInset className="min-w-0">
            <AppHeader page={page} title={title} language={language} changeLanguage={changeLanguage} />
            <div id="main" ref={content} tabIndex={-1} className="flex flex-1 flex-col outline-none">
              <motion.div
                key={`${page}/${id}/${language}`}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.22, ease: "easeOut" }}
                className="mx-auto flex w-full max-w-[84rem] flex-1 flex-col px-4 py-6 md:px-8 md:py-8"
              >
                <Suspense fallback={<LoadingPage />}>{pages[page] ? pages[page]() : <NotFound />}</Suspense>
              </motion.div>
            </div>
          </SidebarInset>
        </SidebarProvider>
      </PageTitleContext>
      <Toaster position="bottom-center" />
    </DirectionProvider>
  );
}

const NotFound = () => (
  <PageHeader
    title={t("Page not found")}
    description={t("This link does not lead anywhere.")}
    actions={
      <Button asChild>
        <a href="#/">{t("Go to the tenders")}</a>
      </Button>
    }
  />
);

createRoot(document.getElementById("root")!).render(
  <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
    <MotionConfig reducedMotion="user">
      <TooltipProvider delayDuration={250}>
        <App />
      </TooltipProvider>
    </MotionConfig>
  </ThemeProvider>,
);

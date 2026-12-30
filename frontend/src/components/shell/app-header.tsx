/** The line at the top: where you are, search, language and colours. */
import { Languages, Monitor, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Separator } from "@/components/ui/separator";
import { SidebarTrigger } from "@/components/ui/sidebar";
import { SearchMenu } from "@/components/shell/search-menu";
import { t } from "@/lib/i18n";

type Props = { page: string; title: string; language: "en" | "ar"; changeLanguage: () => void };

export function AppHeader({ page, title, language, changeLanguage }: Props) {
  const parent = { tenders: ["#/", t("Tenders")], runs: ["#/history", t("Evaluations")] }[page];
  const otherLanguage = language === "en" ? "ar" : "en";
  return (
    <header className="no-print sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2 border-b bg-background/85 px-4 backdrop-blur-md">
      <SidebarTrigger aria-label={t("Show or hide the menu")} />
      <Separator orientation="vertical" className="me-1 data-vertical:h-4 data-vertical:self-center" />
      <Breadcrumb className="min-w-0 flex-1">
        <BreadcrumbList className="flex-nowrap">
          {parent && (
            <>
              <BreadcrumbItem className="max-sm:hidden">
                <BreadcrumbLink href={parent[0]}>{parent[1]}</BreadcrumbLink>
              </BreadcrumbItem>
              <BreadcrumbSeparator className="max-sm:hidden" />
            </>
          )}
          <BreadcrumbItem className="min-w-0">
            <BreadcrumbPage className="truncate">{title}</BreadcrumbPage>
          </BreadcrumbItem>
        </BreadcrumbList>
      </Breadcrumb>
      <SearchMenu />
      <Button variant="ghost" size="sm" lang={otherLanguage} onClick={changeLanguage}>
        <Languages data-icon="inline-start" aria-hidden />
        {otherLanguage === "ar" ? "العربية" : "English"}
      </Button>
      <ThemeMenu />
    </header>
  );
}

function ThemeMenu() {
  const { theme, setTheme } = useTheme();
  const themes = [
    { value: "light", name: t("Light"), Icon: Sun },
    { value: "dark", name: t("Dark"), Icon: Moon },
    { value: "system", name: t("Same as the computer"), Icon: Monitor },
  ];
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={t("Colours")}>
          <Sun className="dark:hidden" aria-hidden />
          <Moon className="hidden dark:block" aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-auto min-w-44">
        <DropdownMenuRadioGroup value={theme} onValueChange={setTheme}>
          {themes.map(({ value, name, Icon }) => (
            <DropdownMenuRadioItem key={value} value={value}>
              <Icon aria-hidden /> {name}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** The menu at the side. */
import { Building2, ExternalLink, FileText, History, Workflow, type LucideIcon } from "lucide-react";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from "@/components/ui/sidebar";
import type { Settings } from "@/lib/api";
import { getLang, t } from "@/lib/i18n";

type Props = { page: string; settings: Settings | null; side: "left" | "right" };

export function AppSidebar({ page, settings, side }: Props) {
  const { setOpenMobile } = useSidebar();
  const links: { address: string; name: string; Icon: LucideIcon; pages: string[] }[] = [
    { address: "", name: t("Tenders"), Icon: FileText, pages: ["", "tenders"] },
    { address: "history", name: t("Evaluations"), Icon: History, pages: ["history", "runs"] },
    { address: "company", name: t("Our company"), Icon: Building2, pages: ["company"] },
    { address: "how", name: t("How it works"), Icon: Workflow, pages: ["how"] },
  ];
  return (
    <Sidebar collapsible="icon" side={side}>
      <SidebarHeader className="h-14 justify-center">
        <a
          href="#/"
          className="flex items-center gap-2.5 rounded-md px-1.5 text-sidebar-accent-foreground outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring group-data-[collapsible=icon]:px-0.5"
        >
          <FursaMark />
          <span className="text-[0.9375rem] font-semibold tracking-[-0.015em] group-data-[collapsible=icon]:hidden">
            {t("Fursa")}
          </span>
        </a>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupContent>
            <nav aria-label={t("Main menu")}>
              <SidebarMenu>
                {links.map(({ address, name, Icon, pages }) => (
                  <SidebarMenuItem key={address}>
                    <SidebarMenuButton
                      asChild
                      isActive={pages.includes(page)}
                      tooltip={{ children: name, side: getLang() === "ar" ? "left" : "right" }}
                    >
                      <a
                        href={`#/${address}`}
                        aria-current={pages.includes(page) ? "page" : undefined}
                        onClick={() => setOpenMobile(false)}
                      >
                        <Icon aria-hidden />
                        <span>{name}</span>
                      </a>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                ))}
              </SidebarMenu>
            </nav>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter className="gap-3 p-3">
        {settings?.langfuse && (
          <a
            href={settings.langfuse}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-md px-1 text-[0.8125rem] group-data-[collapsible=icon]:hidden hover:text-sidebar-accent-foreground"
          >
            {t("Open Langfuse")} <ExternalLink className="size-3.5" aria-hidden />
          </a>
        )}
        <p className="border-t px-1 pt-3 text-xs leading-relaxed text-muted-foreground group-data-[collapsible=icon]:hidden">
          {t("Real tenders are public documents. Our company and the rules are invented for this demo.")}
        </p>
        <DataRobotLogo />
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}

const FursaMark = () => (
  <svg viewBox="0 0 32 32" className="size-7 shrink-0" aria-hidden>
    <rect width="32" height="32" rx="8" className="fill-primary" />
    <path
      d="M9 17l5 5 9-12"
      fill="none"
      strokeWidth="3.25"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="stroke-primary-foreground"
    />
  </svg>
);

/** The full logo. When the side bar is closed, only the icon at its left end stays visible. */
const DataRobotLogo = () => (
  <img
    src="/logos/datarobot.png"
    alt="DataRobot"
    className="mx-1 my-1 h-5 w-auto self-start object-cover object-left group-data-[collapsible=icon]:mx-0 group-data-[collapsible=icon]:w-[1.35rem] group-data-[collapsible=icon]:self-center dark:invert"
  />
);

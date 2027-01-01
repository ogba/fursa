/** The menu at the side. */
import { Building2, ExternalLink, FileText, History, Workflow, type LucideIcon } from "lucide-react";
import { AppMark, DATAROBOT_SHAPE } from "@/components/shared/app-mark";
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
      <SidebarHeader className="h-16 justify-center">
        <a
          href="#/"
          className="flex items-center gap-2.5 rounded-md px-1.5 text-sidebar-accent-foreground outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring group-data-[collapsible=icon]:px-0.5"
        >
          <AppMark className="size-8 group-data-[collapsible=icon]:size-7" />
          <span className="grid group-data-[collapsible=icon]:hidden">
            <span className="text-[0.9375rem] leading-5 font-medium tracking-[-0.015em]">{t("Fursa")}</span>
            <span className="text-[0.6875rem] leading-3.5 text-sidebar-foreground" lang="en">
              DataRobot
            </span>
          </span>
        </a>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupContent>
            <nav aria-label={t("Main menu")}>
              <SidebarMenu className="gap-1">
                {links.map(({ address, name, Icon, pages }) => (
                  <SidebarMenuItem key={address}>
                    <SidebarMenuButton
                      asChild
                      isActive={pages.includes(page)}
                      className="h-9 text-[0.9375rem] data-active:font-normal data-active:[&_svg]:text-sidebar-primary"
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
      <SidebarFooter className="gap-3 p-3 group-data-[collapsible=icon]:p-2">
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
        <p className="border-t border-sidebar-border px-1 pt-3 text-xs leading-relaxed text-sidebar-foreground group-data-[collapsible=icon]:hidden">
          {t(
            "The example tenders, our company and its rules are made for this demo. The organisations did not write them.",
          )}
        </p>
        <DataRobotLogo />
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}

/** The icon in the colours of DataRobot, and the name. When the side bar is closed, only the icon stays. */
const DataRobotLogo = () => (
  <div
    role="img"
    aria-label="DataRobot"
    className="flex items-center gap-2.5 px-1 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:px-0"
  >
    <svg viewBox="0 0 32 32" className="size-7 shrink-0" aria-hidden>
      <defs>
        <linearGradient id="datarobot-colours" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="var(--logo-start)" />
          <stop offset="0.5" stopColor="var(--logo-middle)" />
          <stop offset="1" stopColor="var(--logo-end)" />
        </linearGradient>
      </defs>
      <path transform="translate(7.1 7.45) scale(1.9)" d={DATAROBOT_SHAPE} fill="url(#datarobot-colours)" />
    </svg>
    {/* The picture has the icon and the name. We only show its end: the name */}
    <img
      src="/logos/datarobot.png"
      alt=""
      className="h-4 w-[5.1rem] object-cover object-right group-data-[collapsible=icon]:hidden invert"
    />
  </div>
);

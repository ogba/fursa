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
          <DataRobotMark />
          <span className="grid group-data-[collapsible=icon]:hidden">
            <span className="text-[0.9375rem] leading-5 font-semibold tracking-[-0.015em]">{t("Fursa")}</span>
            <span className="text-[0.6875rem] leading-3.5 text-muted-foreground" lang="en">
              DataRobot
            </span>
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
        <p className="border-t px-1 pt-3 text-xs leading-relaxed text-muted-foreground group-data-[collapsible=icon]:hidden">
          {t("Real tenders are public documents. Our company and the rules are invented for this demo.")}
        </p>
        <DataRobotLogo />
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}

/** The shape of the DataRobot icon. index.html has the same one for the browser tab. */
const DATAROBOT_SHAPE =
  "M0 0h4.7v1H0zM4.7 1H7v1H4.7zM0 2h4.7v1H0zM7 3h2.4v1H7zM0 4h7v1H0zM7 5h2.4v1H7zM0 6h4.7v1H0zM4.7 7H7v1H4.7zM0 8h4.7v1H0z";

/** The icon of the app, at the top. */
const DataRobotMark = () => (
  <svg viewBox="0 0 32 32" className="size-8 shrink-0 group-data-[collapsible=icon]:size-7" aria-hidden>
    <rect width="32" height="32" rx="8" className="fill-primary" />
    <path transform="translate(7.1 7.45) scale(1.9)" d={DATAROBOT_SHAPE} className="fill-primary-foreground" />
  </svg>
);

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
          <stop offset="0" stopColor="#746afc" />
          <stop offset="0.5" stopColor="#44bffc" />
          <stop offset="1" stopColor="#81fba5" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="8" fill="#0b0b0b" />
      <path transform="translate(7.1 7.45) scale(1.9)" d={DATAROBOT_SHAPE} fill="url(#datarobot-colours)" />
    </svg>
    {/* The picture has the icon and the name. We only show its end: the name */}
    <img
      src="/logos/datarobot.png"
      alt=""
      className="h-4 w-[5.1rem] object-cover object-right group-data-[collapsible=icon]:hidden dark:invert"
    />
  </div>
);

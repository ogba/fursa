/** Search for a tender or a page. It opens with the button, Ctrl+K or ⌘K. */
import { Building2, History, Search, Workflow } from "lucide-react";
import { useEffect, useState } from "react";
import { OrganizationLogo } from "@/components/shared/organization-logo";
import { Button } from "@/components/ui/button";
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { Kbd } from "@/components/ui/kbd";
import { api, type Tender } from "@/lib/api";
import { both, t } from "@/lib/i18n";

export function SearchMenu() {
  const [isOpen, setIsOpen] = useState(false);
  const [tenders, setTenders] = useState<Tender[]>([]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        setIsOpen((open) => !open);
      }
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (isOpen) api<Tender[]>("/tenders").then(setTenders, () => setTenders([]));
  }, [isOpen]);

  function goTo(address: string) {
    setIsOpen(false);
    location.hash = address;
  }

  return (
    <>
      <Button
        variant="outline"
        size="sm"
        className="text-muted-foreground max-md:size-8 max-md:px-0 md:w-52 md:justify-start"
        onClick={() => setIsOpen(true)}
        aria-label={t("Search")}
      >
        <Search aria-hidden />
        <span className="flex-1 text-start font-normal max-md:hidden">{t("Search")}</span>
        <Kbd className="max-md:hidden" dir="ltr">
          ⌘K
        </Kbd>
      </Button>
      <CommandDialog
        open={isOpen}
        onOpenChange={setIsOpen}
        title={t("Search")}
        description={t("Search for a tender or a page")}
      >
        <Command>
          <CommandInput placeholder={t("Search for a tender or a page")} />
          <CommandList>
            <CommandEmpty>{t("Nothing found")}</CommandEmpty>
            <CommandGroup heading={t("Tenders")}>
              {tenders.map((tender) => (
                <CommandItem
                  key={tender.id}
                  value={`${tender.id} ${tender.title} ${tender.title_ar} ${tender.agency}`}
                  onSelect={() => goTo(`#/tenders/${tender.id}`)}
                >
                  <OrganizationLogo of={tender} className="size-6 rounded-md p-0.5" />
                  <span className="truncate">{both(tender, "title")}</span>
                </CommandItem>
              ))}
            </CommandGroup>
            <CommandGroup heading={t("Pages")}>
              <CommandItem onSelect={() => goTo("#/history")}>
                <History aria-hidden /> {t("Evaluations")}
              </CommandItem>
              <CommandItem onSelect={() => goTo("#/company")}>
                <Building2 aria-hidden /> {t("Our company")}
              </CommandItem>
              <CommandItem onSelect={() => goTo("#/how")}>
                <Workflow aria-hidden /> {t("How it works")}
              </CommandItem>
            </CommandGroup>
          </CommandList>
        </Command>
      </CommandDialog>
    </>
  );
}

/** The same button starts the first evaluation and every later one. */
import { Play, RotateCw } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { analyse, useAction, type Settings } from "@/lib/api";
import { t, tx } from "@/lib/i18n";
import type { ComponentProps } from "react";

type Props = { tenderId: string; settings: Settings | null; again?: boolean } & ComponentProps<typeof Button>;

export function StartAgentButton({ tenderId, settings, again, ...buttonProps }: Props) {
  const { busy, run } = useAction((message) => toast.error(tx(message)));
  const Icon = busy ? Spinner : again ? RotateCw : Play;
  return (
    <Button
      variant={again ? "outline" : "default"}
      disabled={busy || !settings}
      onClick={() => run(() => analyse(tenderId, settings?.live_ready ? "live" : "offline"))}
      {...buttonProps}
    >
      <Icon data-icon="inline-start" className={again ? undefined : "rtl:rotate-180"} aria-hidden />
      {again ? t("Analyse again") : t("Start the agent")}
    </Button>
  );
}

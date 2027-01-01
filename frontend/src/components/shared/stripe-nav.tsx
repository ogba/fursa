/** A row of stripes, one part for each item. The open item is a full block. */
import { motion } from "motion/react";
import { cn } from "@/lib/utils";

export type StripeItem = { key: string; name: string; color: string };
type Props = { items: StripeItem[]; index: number; goTo: (index: number) => void; label: string };

export const StripeNav = ({ items, index, goTo, label }: Props) => (
  <nav className="px-4 pt-4 @2xl:px-6 @2xl:pt-6 @5xl:px-8" aria-label={label}>
    <ol className="flex gap-1 @2xl:gap-1.5">
      {items.map((item, i) => (
        <li
          key={item.key}
          className={cn(
            "min-w-0 basis-0 transition-[flex-grow] duration-300 ease-out",
            i === index ? "grow-[1.6]" : "grow",
          )}
        >
          <button
            onClick={() => goTo(i)}
            aria-current={i === index ? "step" : undefined}
            aria-label={item.name}
            className="group grid w-full gap-2 rounded-sm text-start outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-4 focus-visible:ring-offset-background"
          >
            <motion.span
              initial={{ scaleY: 0 }}
              animate={{ scaleY: 1 }}
              transition={{ delay: i * 0.05, duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
              className="block origin-bottom"
            >
              <span
                className={cn(
                  "block h-7 transition-opacity duration-300 @2xl:h-9",
                  item.color,
                  i === index ? "rounded-[3px] bg-current" : "stripes group-hover:opacity-100",
                )}
              />
            </motion.span>
            <span
              className={cn(
                "truncate text-[0.8125rem] @max-3xl:hidden",
                i === index ? "text-foreground" : "text-muted-foreground group-hover:text-foreground",
              )}
            >
              {item.name}
            </span>
          </button>
        </li>
      ))}
    </ol>
    <p className="mt-2.5 flex justify-between gap-3 text-[0.8125rem] @3xl:hidden">
      <span className="truncate">{items[index].name}</span>
      <span className="text-muted-foreground tabular-nums" dir="ltr">
        {index + 1} / {items.length}
      </span>
    </p>
  </nav>
);

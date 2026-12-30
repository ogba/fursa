/** What the agent knows about our mock company. Switch people off to see the advice change. */
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { ErrorMessage, LoadingPage } from "@/components/shared/feedback";
import { PageHeader, Section } from "@/components/shared/page";
import { Button } from "@/components/ui/button";
import { Field, FieldContent, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { InputGroup, InputGroupAddon, InputGroupInput, InputGroupText } from "@/components/ui/input-group";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, useAction, useData } from "@/lib/api";
import { day, daysUntil, list, pct, t, tx } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export default function CompanyPage() {
  const { data: company, error, setData: setCompany } = useData("/company");
  const { busy, run } = useAction((message) => toast.error(tx(message)));
  if (!company) return error ? <ErrorMessage text={error} /> : <LoadingPage />;

  const changeAvailability = (kind: "employees" | "partners", id: string, available: boolean) =>
    run(async () => setCompany(await api(`/company/${kind}/${id}`, "PUT", { available })));
  const freeSwitch = (kind: "employees" | "partners", person: any) => (
    <label className="inline-flex items-center gap-2.5">
      <Switch
        checked={person.available}
        disabled={busy}
        aria-label={person.name}
        onCheckedChange={(isFree) => changeAvailability(kind, person.id, isFree)}
      />
      <span className={cn("w-14 text-start text-sm", !person.available && "text-muted-foreground")}>
        {person.available ? t("Free") : t("Busy")}
      </span>
    </label>
  );

  return (
    <div className="grid grid-cols-1 gap-6">
      <PageHeader
        title={company.profile.name}
        description={t("A made-up company. The agent compares each tender with this information.")}
      />
      <Tabs defaultValue="people" className="min-w-0 gap-6">
        <TabsList variant="line" className="w-full justify-start gap-5 px-0 overflow-x-auto border-b">
          <TabsTrigger value="people" className="flex-none px-0">
            {t("People")}
          </TabsTrigger>
          <TabsTrigger value="money" className="flex-none px-0">
            {t("Money rules")}
          </TabsTrigger>
          <TabsTrigger value="partners" className="flex-none px-0">
            {t("Partners")}
          </TabsTrigger>
          <TabsTrigger value="records" className="flex-none px-0">
            {t("Certificates and projects")}
          </TabsTrigger>
        </TabsList>

        <TabsContent value="people">
          <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_18rem] lg:gap-10">
            <SimpleTable
              heads={[t("Name"), t("Role"), t("Skills"), t("Free for new work")]}
              hiddenOnPhones={[1, 2]}
              rows={company.employees.map((employee: any) => ({
                id: employee.id,
                cells: [
                  <>
                    <bdi className="font-medium">{employee.name}</bdi>
                    <span className="block text-[0.8125rem] text-muted-foreground md:hidden">{tx(employee.role)}</span>
                  </>,
                  tx(employee.role),
                  <span className="text-muted-foreground" lang="en">
                    <bdi>{employee.skills.join(", ")}</bdi>
                  </span>,
                  freeSwitch("employees", employee),
                ],
              }))}
            />
            <aside className="grid content-start gap-6 max-lg:order-first">
              <Section title={t("Free people by role")}>
                <RoleCounts employees={company.employees} />
              </Section>
              <p className="border-t pt-5 text-sm text-pretty text-muted-foreground max-lg:hidden">
                {t(
                  "Try it: make two AI Engineers busy, then analyse “AI assistant for city services” again. The advice changes.",
                )}
              </p>
            </aside>
          </div>
        </TabsContent>

        <TabsContent value="money">
          <MoneyRules rules={company.finance} onSaved={setCompany} />
        </TabsContent>

        <TabsContent value="partners">
          <SimpleTable
            heads={[t("Name"), t("Can supply"), t("Certificates"), t("Share of the contract"), t("Free for new work")]}
            hiddenOnPhones={[1, 2]}
            rows={company.partners.map((partner: any) => ({
              id: partner.id,
              cells: [
                <bdi className="font-medium">{partner.name}</bdi>,
                list(Object.entries(partner.team).map(([role, people]) => `${people} × ${tx(role)}`)),
                <span className="text-muted-foreground">{list(partner.certifications.map(tx))}</span>,
                pct(partner.share_pct),
                freeSwitch("partners", partner),
              ],
            }))}
          />
        </TabsContent>

        <TabsContent value="records" className="grid items-start gap-8 lg:grid-cols-2">
          <Section title={t("Our certificates")}>
            <SimpleTable
              heads={[t("Name"), t("Valid until")]}
              rows={company.certifications.map((certificate: any) => ({
                id: certificate.id,
                cells: [
                  <span className="font-medium">{tx(certificate.name)}</span>,
                  <span className={cn(daysUntil(certificate.valid_until) < 0 && "text-danger")}>
                    {day(certificate.valid_until)}
                  </span>,
                ],
              }))}
            />
          </Section>
          <Section title={t("Finished projects")}>
            <SimpleTable
              heads={[t("Name"), t("Year")]}
              rows={company.projects
                .filter((project: any) => project.completed)
                .map((project: any) => ({
                  id: project.id,
                  cells: [<bdi className="font-medium">{project.name}</bdi>, project.year],
                }))}
            />
          </Section>
        </TabsContent>
      </Tabs>
    </div>
  );
}

type SimpleTableProps = {
  heads: string[];
  rows: { id: string; cells: React.ReactNode[] }[];
  hiddenOnPhones?: number[]; // the numbers of the columns that phones leave out
};

function SimpleTable({ heads, rows, hiddenOnPhones = [] }: SimpleTableProps) {
  const cellClass = (column: number) =>
    cn("first:ps-4 last:pe-4", hiddenOnPhones.includes(column) && "hidden md:table-cell");
  return (
    <div className="overflow-hidden rounded-xl border">
      <Table>
        <TableHeader>
          <TableRow className="bg-muted/40 hover:bg-muted/40">
            {heads.map((head, column) => (
              <TableHead key={head} className={cellClass(column)}>
                {head}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.id}>
              {row.cells.map((cell, column) => (
                <TableCell key={column} className={cn("py-2.5 whitespace-normal tabular-nums", cellClass(column))}>
                  {cell}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

/** One small bar for each role: how many of its people are free. */
function RoleCounts({ employees }: { employees: { role: string; available: boolean }[] }) {
  const roles = [...new Set(employees.map((employee) => employee.role))];
  return (
    <ul className="grid gap-3">
      {roles.map((role) => {
        const people = employees.filter((employee) => employee.role === role);
        const freeCount = people.filter((person) => person.available).length;
        return (
          <li key={role} className="grid gap-1.5 text-[0.8125rem]">
            <span className="flex justify-between">
              {tx(role)}
              <span className="text-muted-foreground tabular-nums">
                {t("{n} of {all}", { n: freeCount, all: people.length })}
              </span>
            </span>
            <span className="flex gap-1" aria-hidden>
              {people.map((_, i) => (
                <span
                  key={i}
                  className={cn(
                    "h-1.5 flex-1 rounded-full transition-colors",
                    i < freeCount ? "bg-brand" : "bg-border",
                  )}
                />
              ))}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** The percentages behind every price. */
function MoneyRules({ rules, onSaved }: { rules: Record<string, number>; onSaved: (company: any) => void }) {
  const [isChanged, setIsChanged] = useState(false);
  const { busy, error, run } = useAction();
  const fields = [
    { key: "overhead_pct", name: t("Overhead"), hint: t("added to the cost of the team"), max: 100 },
    {
      key: "contingency_pct",
      name: t("Money kept for surprises"),
      hint: t("added to the team and other costs"),
      max: 50,
    },
    { key: "guarantee_pct", name: t("Bank guarantee"), hint: t("of the price"), max: 10 },
    {
      key: "min_margin_pct",
      name: t("Lowest margin we accept"),
      hint: t("below this, the agent can't say bid"),
      max: 45,
    },
    {
      key: "target_margin_pct",
      name: t("Margin we aim for"),
      hint: t("sets our price when a tender gives no budget"),
      max: 45,
    },
  ];
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    run(async () => {
      const newRules = Object.fromEntries(fields.map(({ key }) => [key, Number(form.get(key))]));
      onSaved(await api("/company/finance", "PUT", newRules));
      setIsChanged(false);
      toast.success(t("Saved. The next analysis uses these numbers."));
    });
  }
  return (
    <form className="max-w-2xl" onSubmit={save} onChange={() => setIsChanged(true)}>
      <FieldGroup className="gap-0 divide-y rounded-xl border">
        {fields.map(({ key, name, hint, max }) => (
          <Field key={key} orientation="horizontal" className="px-4 py-3.5">
            <FieldContent>
              <FieldLabel htmlFor={key}>{name}</FieldLabel>
              <FieldDescription>{hint}</FieldDescription>
            </FieldContent>
            <InputGroup className="w-24" dir="ltr">
              <InputGroupInput
                id={key}
                name={key}
                type="number"
                inputMode="decimal"
                min={0}
                max={max}
                step="any"
                required
                defaultValue={rules[key]}
                className="[appearance:textfield] text-end tabular-nums [&::-webkit-inner-spin-button]:appearance-none"
              />
              <InputGroupAddon align="inline-end">
                <InputGroupText>%</InputGroupText>
              </InputGroupAddon>
            </InputGroup>
          </Field>
        ))}
      </FieldGroup>
      <div className="mt-4 grid justify-items-start gap-3">
        <ErrorMessage text={error} />
        <Button type="submit" disabled={busy || !isChanged}>
          {busy && <Spinner data-icon="inline-start" />}
          {t("Save")}
        </Button>
      </div>
    </form>
  );
}

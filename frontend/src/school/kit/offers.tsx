import type { ComponentType, ReactNode } from "react";

/**
 * A part of a page that another module makes: `<Offered name="access.Captions" text={said} otherwise={<p>{said}</p>} />`.
 * The other module exports it from modules/access/offers.tsx. Until it is there, `otherwise` is shown. The list of all of them: docs/school/CONTRACTS.md.
 */
const files = import.meta.glob<Record<string, ComponentType<Record<string, unknown>>>>("../modules/*/offers.tsx", { eager: true });

export function Offered({ name, otherwise = null, ...props }: { name: string; otherwise?: ReactNode } & Record<string, unknown>) {
  const [module, part] = name.split(".");
  const Part = files[`../modules/${module}/offers.tsx`]?.[part];
  return Part ? <Part {...props} /> : <>{otherwise}</>;
}

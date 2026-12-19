export type Role = "customer" | "restaurant" | "rider";
export type Fact = {
  field: string;
  value: string;
  source: string;
  story_time: string;
  stale: boolean;
};
export type Option = {
  choice: string;
  eta_local: string | null;
  refund_paise: number;
  retained_paise: number;
  eligible: boolean;
  reason_codes: string[];
};
export type Offer = {
  offer_id: string;
  number: number;
  options: Option[];
  expires_at_s: number;
};
export type Receipt = Option & { receipt_id: string; offer_id: string };
export type View = {
  order_id: string;
  paid_paise: number;
  run_id: string;
  story_time: string;
  phase: string;
  deadline_local: string | null;
  deadline_confirmed: boolean;
  options: Option[];
  current_offer: Offer | null;
  last_offer: Offer | null;
  last_offer_reason: string | null;
  roles: Record<Role, Fact[]>;
  items: { label: string; id: string; paid_paise: number }[];
  receipt: Receipt | null;
  review: { reason: string; summary: string; open_question: string } | null;
};
export type Data = {
  case: View;
  engine_mode: string;
  revision: number;
  server_now_s: number;
  timeline: {
    sequence: number;
    role: string;
    source: string;
    story_time: string;
    summary: string;
    kind: string;
  }[];
};
export const roles: Role[] = ["customer", "restaurant", "rider"];
export const names = {
  customer: "Customer",
  restaurant: "Kitchen",
  rider: "Rider",
};
export const choices: Record<string, string> = {
  KEEP_FULL: "Full order",
  OMIT_STARTER: "Without starter",
  CANCEL_ALL: "Cancel order",
};
export const pretty = (s: string) => s.replaceAll("_", " ").toLowerCase();
export function time(t: string | null) {
  if (!t) return "—";
  const [h, m] = t.split(":");
  return (+h % 12 || 12) + ":" + m + (+h >= 12 ? " PM" : " AM");
}
export const money = (n: number) => "₹" + (n / 100).toLocaleString("en-IN");
export async function api(path: string, body?: object) {
  const res = await fetch("/api/" + path, {
    ...(body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {}),
    signal: AbortSignal.timeout(10000),
  });
  if (!res.ok) throw new Error(String(res.status));
  return res.json();
}

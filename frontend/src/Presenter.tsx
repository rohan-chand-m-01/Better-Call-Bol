import { useState, useRef, useEffect } from "react";
import type { BolnaWebCall } from "@bolna/web-call";
import { X, Mic } from "lucide-react";
import {
  api,
  roles,
  names,
  pretty,
  choices,
  type Data,
  type Offer,
  type Role,
} from "./types";
const fields = {
  customer:
    "deadline_in_minutes deadline_local deadline_confirmed must_have starter_optional no_substitutions",
  restaurant:
    "full_ready_in_minutes partial_ready_in_minutes starter_removable pickup reachable",
  rider:
    "safely_stopped at_restaurant arrival_in_minutes travel_minutes pickup",
};
const guided = ["15", "true", "biryani", "true", "true"];
type Payload = Record<string, string | number | boolean>;
type Props = {
  open: boolean;
  data: Data;
  offline: boolean;
  refresh: () => Promise<Data>;
  close: () => void;
  status: (s: string) => void;
  call: string;
};
type Post = {
  event_id: string;
  revision: number;
  run_id: string;
  payload: Payload;
};
const confirm = "manual/customer/confirm_choice";
export default function Presenter({
  open,
  data,
  offline,
  refresh,
  close,
  call,
  status,
}: Props) {
  const { run_id } = data.case;
  const [instructions, setInstructions] = useState<Record<string, string>>({});
  const [auth, login] = useState(false),
    [busy, lock] = useState(false),
    [msg, tell] = useState(""),
    [role, choose] = useState<Role>("customer"),
    [field, select] = useState("deadline_in_minutes"),
    [value, edit] = useState("15");
  const [offer, remember] = useState<Offer>(),
    [last, save] = useState<Post>();
  const dlg = useRef<HTMLDialogElement>(null),
    sdk = useRef<BolnaWebCall | null>(null);
  useEffect(() => {
    if (!open) return;
    const d = dlg.current!;
    void api("operator")
      .then(() => login(true))
      .catch(() => login(false));
    d.showModal();
    return () => {
      d.close();
      if (sdk.current) {
        void sdk.current.stop();
        sdk.current = null;
        void api("end", { run_id }).catch(() => {});
        status("");
      }
    };
  }, [open, run_id, status]);
  async function stop() {
    const c = sdk.current;
    sdk.current = null;
    status("");
    if (c) {
      await c.stop();
      await api("end", { run_id });
    }
  }
  async function voice() {
    try {
      await stop();
      status(role + " connecting");
      const { BolnaWebCall } = await import("@bolna/web-call");
      if (!dlg.current?.open) return;
      const c = (sdk.current = new BolnaWebCall({
        getSession: () => api("bolna/session/" + role, { run_id }),
      }));
      c.on("state-change", (s) => {
        if (sdk.current === c)
          status(role + " " + (s === "active" ? "Live voice" : s));
      });
      c.on("media-permission", () =>
        tell("Allow microphone access to continue."),
      );
      c.on("error", (e) =>
        tell(pretty(e.code) + " · Retry or use manual input."),
      );
      c.on("call-end", (e) => {
        if (sdk.current === c) {
          status(role + " " + e.reason);
          sdk.current = null;
          void api("end", { run_id }).catch(() =>
            tell("Disconnected · verify session"),
          );
        }
      });
      await c.start();
    } catch {
      status(role + " disconnected");
      tell(
        "Voice unavailable. Check credentials and microphone, then retry. Manual input remains available.",
      );
    }
  }
  async function run(fn: () => Promise<unknown>) {
    lock(true);
    tell("");
    try {
      await fn();
    } catch (e) {
      const code = (e as Error).message;
      if (code === "401") login(false);
      tell(
        code === "401"
          ? "Check operator token."
          : code === "409"
            ? "Case changed. Check the latest terms."
            : code === "422"
              ? "Check the field and value."
              : "Verification failed · handoff pending. Check receipt with operator.",
      );
      await refresh().catch(() => {});
    } finally {
      lock(false);
    }
  }
  async function send(
    path: string,
    payload: Payload = {},
    d = data,
    replay?: Post,
  ) {
    const body = replay ?? {
      event_id: crypto.randomUUID(),
      run_id,
      revision: d.revision,
      payload,
    };
    if (path === confirm) save(body);
    let reply;
    try {
      reply = await api(path, body);
    } catch (e) {
      if (/^[45]/.test((e as Error).message)) throw e;
      const current = await refresh();
      if (current.case.run_id !== run_id || current.case.receipt) {
        tell("Check the current case and receipt.");
        return current;
      }
      reply = await api(path, body);
    }
    if (
      !replay &&
      reply.offer &&
      ["OFFERED", "REQUOTE_REQUIRED"].includes(reply.status)
    )
      remember(reply.offer);
    tell(reply.spoken_text || "Reset complete");
    if (reply.receipt && path === confirm && !replay) {
      for (const partner of ["restaurant", "rider"]) {
        const d = await refresh();
        if (d.case.run_id !== run_id) break;
        const context = await api("manual/" + partner + "/save_fact", {
          run_id,
          revision: d.revision,
          event_id: crypto.randomUUID(),
          payload: { field: "context", value: "read" },
        });
        setInstructions((prev) => ({
          ...prev,
          [partner]: context.spoken_text,
        }));
      }
    }
    return refresh();
  }
  function btn(
    label: string,
    path: string,
    payload: Payload = {},
    replay?: Post,
  ) {
    return (
      <button
        key={label}
        onClick={() => run(() => send(path, payload, data, replay))}
      >
        {label}
      </button>
    );
  }
  function fact(label: string, r: Role, field: string, value: string) {
    return btn(label, "manual/" + r + "/save_fact", { field, value });
  }
  function options(label: string, mode: string, choice = "NONE") {
    return btn(label, "manual/customer/get_options", { mode, choice });
  }
  const input =
    field === "pickup"
      ? ["NOT_COLLECTED", "COLLECTED", "UNKNOWN"]
      : field.endsWith("minutes") ||
          ["deadline_local", "must_have"].includes(field)
        ? null
        : ["true", "false"];
  return (
    <dialog ref={dlg} onCancel={close}>
      <div className="line">
        <h2>Presenter · {data.case.order_id}</h2>
        <button aria-label="Close" onClick={close}>
          <X size={17} />
        </button>
      </div>
      {data.engine_mode === "fixture" && (
        <small>Development fixture · rules not connected</small>
      )}
      <p role="status">
        {offline
          ? "Disconnected · handoff pending"
          : msg || "Private operator controls"}
      </p>
      {!auth ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const token = new FormData(e.currentTarget).get("token");
            void run(async () => {
              await api("login", { token });
              login(true);
            });
          }}
        >
          <label>
            Operator token
            <input
              name="token"
              type="password"
              required
              autoComplete="current-password"
            />
          </label>
          <button disabled={busy}>Sign in</button>
        </form>
      ) : (
        <fieldset disabled={busy || offline}>
          <h3>Rehearsal · manual & synthetic</h3>
          <button
            className="accent"
            onClick={() =>
              run(async () => {
                let d = data;
                for (const [i, f] of [
                  "deadline_in_minutes",
                  "deadline_confirmed",
                  "must_have",
                  "starter_optional",
                  "no_substitutions",
                ].entries())
                  d = await send(
                    "manual/customer/save_fact",
                    { field: f, value: guided[i] },
                    d,
                  );
              })
            }
          >
            1 · Rehearse customer turns
          </button>
          {btn("2 · Load partner facts · 12:46", "demo/seed-partners")}
          {options("3 · Compare offers", "compare")}
          {btn("Add 10 min", "demo/delay")}
          {offer && !data.case.receipt && !data.case.review && (
            <section>
              <b>Presented offer {offer.number}</b>
              {offer.options.map((o) =>
                btn(
                  (offer.offer_id !== data.case.current_offer?.offer_id
                    ? "Submit previous choice · "
                    : "Confirm · ") + choices[o.choice],
                  confirm,
                  {
                    offer_id: offer.offer_id,
                    choice: o.choice,
                    intent: "explicit_choice",
                  },
                ),
              )}
              {btn("Bare yes", confirm, {
                offer_id: offer.offer_id,
                choice: "NONE",
                intent: "bare_yes",
              })}
            </section>
          )}
          {last && btn("Repeat confirmation", confirm, {}, last)}
          <h3>Speak as…</h3>
          {roles.map((r) => (
            <button
              key={r}
              aria-pressed={r === role}
              onClick={() =>
                run(async () => {
                  await stop();
                  choose(r);
                  select(fields[r].split(" ")[0]);
                  edit(
                    r === "customer"
                      ? "15"
                      : r === "restaurant"
                        ? "20"
                        : "true",
                  );
                })
              }
            >
              {names[r]}
            </button>
          ))}
          <div>
            {data.engine_mode === "real" ? (
              <>
                <button onClick={voice}>
                  <Mic size={16} />
                  Start / retry voice
                </button>
                <button onClick={() => run(stop)}>End call</button>
                {call}
              </>
            ) : (
              "Voice disabled in fixture"
            )}
          </div>
          <h3>Manual · {names[role]}</h3>
          {instructions[role] && <section>{instructions[role]}</section>}
          <label>
            Field
            <select
              value={field}
              onChange={(e) => {
                const f = e.target.value;
                select(f);
                edit(
                  f === "pickup"
                    ? "NOT_COLLECTED"
                    : f === "must_have"
                      ? "biryani"
                      : f === "deadline_local"
                        ? "13:00"
                        : f.endsWith("minutes")
                          ? "15"
                          : "true",
                );
              }}
            >
              {fields[role].split(" ").map((f) => (
                <option key={f} value={f}>
                  {pretty(f)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Value
            {input ? (
              <select value={value} onChange={(e) => edit(e.target.value)}>
                {input.map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            ) : (
              <input value={value} onChange={(e) => edit(e.target.value)} />
            )}
          </label>
          {fact("Save fact", role, field, value)}
          {fact("Resume", role, "context", "read")}
          {btn("Ask for a person", "manual/" + role + "/request_human", {
            reason: "USER_REQUEST",
          })}
          <details>
            <summary>Corrections &amp; checks</summary>
            {fact("Kitchen collected", "restaurant", "pickup", "COLLECTED")}
            {fact("Rider waiting", "rider", "pickup", "NOT_COLLECTED")}
            {fact("Kitchen unavailable", "restaurant", "reachable", "false")}
            {fact("Starter essential", "customer", "must_have", "starter")}
            {fact("Stay until 1:30", "customer", "deadline_local", "13:30")}
            {options("Information", "info")}
            {options("Cancel only", "cancel_only")}
            {options("Receipt", "receipt")}
            {Object.keys(choices).map((k) =>
              options("Read back " + choices[k], "readback", k),
            )}
            {btn("Allergy review", "manual/customer/request_human", {
              reason: "ALLERGY",
            })}
            {btn("Delayed", "demo/inject", { delayed: true })}
            {btn("On time", "demo/inject", { delayed: false })}
          </details>
          <h3>Demo time · {data.case.story_time}</h3>
          {btn("+1 minute", "demo/advance", { minutes: 1 })}
          {btn("+5 minutes", "demo/advance", { minutes: 5 })}
          <button
            onClick={() =>
              run(async () => {
                await stop();
                await send("demo/reset");
              })
            }
          >
            Reset case
          </button>
        </fieldset>
      )}
    </dialog>
  );
}

import { useState, useEffect, useRef, useCallback } from "react";
import { createRoot } from "react-dom/client";
import {
  ChefHat,
  Bike,
  UserRound,
  SlidersHorizontal,
  Clock3,
  Radio,
  ReceiptText,
  CheckCircle2,
  History,
} from "lucide-react";
import {
  api,
  roles,
  names,
  choices,
  money,
  pretty,
  time,
  type Data,
  type View,
} from "./types";
import Presenter from "./Presenter";
import "./style.css";

const icons = { customer: UserRound, restaurant: ChefHat, rider: Bike };
const minutes = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));
function Scale({ v }: { v: View }) {
  const deadline = v.deadline_local ? minutes(v.deadline_local) : null;
  const now = minutes(v.story_time);
  const markers = v.options
    .filter((o) => o.eta_local)
    .map((o) => ({
      t: minutes(o.eta_local!),
      label: choices[o.choice] + " · " + time(o.eta_local),
      good: o.eligible,
    }));
  const low =
    Math.min(
      now,
      ...markers.map((x) => x.t),
      deadline === null ? now : deadline - 2,
    ) - 3;
  const high =
    Math.max(now + 20, deadline ?? now, ...markers.map((x) => x.t)) + 4;
  const pos = (t: number) => (100 * (t - low)) / (high - low) + "%";
  return (
    <div className="scale">
      <div className="track">
        <span style={{ left: pos(now) }}>Now · {time(v.story_time)}</span>
        {deadline !== null && (
          <div
            className="margin"
            style={{ left: pos(deadline - 2), width: 200 / (high - low) + "%" }}
          >
            <strong>Due {time(v.deadline_local)}</strong>
          </div>
        )}
        {markers.map((m, i) => (
          <div
            key={m.label}
            className={"pin " + (m.good ? "ok" : "")}
            style={{ left: pos(m.t), top: i ? 32 : 8 }}
          >
            {m.label}
          </div>
        ))}
      </div>
      <small>
        {deadline === null
          ? "Waiting for a delivery deadline"
          : "Shaded zone · 2-minute safety margin"}
      </small>
    </div>
  );
}

function Ticket({ v }: { v: View }) {
  const r = v.receipt!;
  const kept = v.items.filter(
    (i) =>
      r.choice === "KEEP_FULL" ||
      (r.choice === "OMIT_STARTER" && i.id !== "starter"),
  );
  const list = (items: View["items"]) =>
    items.map((i) => i.label).join(", ") || "None";
  return (
    <section className="receipt">
      <b>Simulated · {choices[r.choice]}</b>
      <h1>{money(r.refund_paise)} refunded</h1>
      <p>
        Paid {money(v.paid_paise)} · Retained {money(r.retained_paise)} ·{" "}
        {r.eta_local ? time(r.eta_local) : "No delivery"}
      </p>
      <p>
        Kept · {list(kept)}
        <br />
        Removed · {list(v.items.filter((i) => !kept.includes(i)))}
      </p>
      <small>
        Receipt {r.receipt_id}
        <br />
        Offer {r.offer_id}
      </small>
    </section>
  );
}
function Board({ data, call }: { data: Data; call: string }) {
  const v = data.case,
    q = v.current_offer,
    old = v.last_offer;
  const partial = v.options.find((o) => o.choice === "OMIT_STARTER");
  const previous = old?.options.find((o) => o.choice === "OMIT_STARTER");
  const delivery = v.options.find((o) => o.eligible && o.eta_local);
  const answer = v.review
    ? "Waiting for review"
    : !v.deadline_local
      ? "When does it need to arrive?"
      : !v.deadline_confirmed
        ? "Confirm the deadline"
        : !v.options.length ||
            (!v.options.some((o) => o.eta_local || o.eligible) &&
              v.phase === "GATHERING")
          ? "Checking delivery times"
          : delivery
            ? choices[delivery.choice] + " by " + time(delivery.eta_local)
            : "No delivery option available";
  return (
    <main>
      <div className="layout">
        <div className="paper">
          {v.review && (
            <section className="warning">
              <b>Human review · {pretty(v.review.reason)}</b>
              <p>
                {v.review.summary} · {v.review.open_question}
              </p>
            </section>
          )}
          {v.receipt ? (
            <Ticket v={v} />
          ) : (
            <>
              <div className="line">
                <b className="eyebrow">
                  {v.deadline_local
                    ? "Can it arrive by " + time(v.deadline_local) + "?"
                    : "Delivery check"}
                </b>
                {q && (
                  <b className="badge">
                    Offer {q.number} ·{" "}
                    {Math.max(0, q.expires_at_s - data.server_now_s)}s left
                    (real time)
                  </b>
                )}
              </div>
              <h1 aria-live="polite">{answer}</h1>
              {old && (
                <div className="warning">
                  <s>Offer {old.number}</s> ·{" "}
                  {pretty(v.last_offer_reason ?? "superseded")}{" "}
                  {previous && partial && (
                    <>
                      {time(previous.eta_local)} → {time(partial.eta_local)}
                    </>
                  )}
                  <br />
                  <b>
                    {data.timeline.some(
                      (e) =>
                        e.kind === "REQUOTE_REQUIRED" &&
                        e.story_time === v.story_time,
                    )
                      ? "Old approval rejected · "
                      : ""}
                    Waiting for a new decision
                  </b>
                </div>
              )}
              <Scale v={v} />
              <div className="row head">
                <span>Option</span>
                <span>Arrival</span>
                <span>Refund</span>
                <span>Retained</span>
              </div>
              {Object.entries(choices).map(([key, label]) => {
                const o = v.options.find((x) => x.choice === key);
                return (
                  <div
                    key={key}
                    className={"row " + (o?.eligible ? "eligible" : "muted")}
                  >
                    <span>
                      {o?.eligible ? (
                        <CheckCircle2 size={17} />
                      ) : (
                        <span>—</span>
                      )}{" "}
                      {label}
                    </span>
                    <span>
                      {key === "CANCEL_ALL"
                        ? "No delivery"
                        : time(o?.eta_local ?? null)}
                    </span>
                    <span>{o ? money(o.refund_paise) : "—"}</span>
                    <span>{o ? money(o.retained_paise) : "—"}</span>
                    {!!o?.reason_codes.length && (
                      <small>{o.reason_codes.map(pretty).join(" · ")}</small>
                    )}
                  </div>
                );
              })}
              {!v.options.length && (
                <p className="hint">
                  Waiting for confirmed requirements, packing and pickup
                  details.
                </p>
              )}
            </>
          )}
          <footer>
            <ReceiptText size={18} />
            {v.items
              .map((i) => i.label + " " + money(i.paid_paise))
              .join("  /  ")}{" "}
            <b>Prepaid {money(v.paid_paise)}</b>
          </footer>
        </div>
        <aside>
          <h2>
            Three sides <Radio size={19} />
          </h2>
          {roles.map((role) => {
            const Icon = icons[role],
              facts = v.roles[role];
            return (
              <section key={role} className={role}>
                <div className="line">
                  <b>
                    <Icon size={20} />
                    {names[role]}
                  </b>
                  <small>
                    {call.startsWith(role + " ")
                      ? call.slice(role.length)
                      : "Off call"}
                  </small>
                </div>
                {!facts.length && (
                  <p>
                    Awaiting{" "}
                    {
                      ["requirements", "packing update", "pickup update"][
                        roles.indexOf(role)
                      ]
                    }
                  </p>
                )}
                {facts.map((f) => (
                  <div className="fact" key={f.field}>
                    <span>
                      {pretty(f.field)} · <b>{pretty(String(f.value))}</b>
                      {f.stale ? " · stale" : ""}
                    </span>
                    <small>
                      {f.source} {f.story_time}
                    </small>
                  </div>
                ))}
              </section>
            );
          })}
        </aside>
      </div>
      <article>
        <h2>
          <History size={20} />
          Case history
        </h2>
        {!data.timeline.length && (
          <p>No reports yet. Open Presenter to start a rehearsal.</p>
        )}
        {[...data.timeline].reverse().map((e) => (
          <div key={e.sequence} className="event">
            <b>{time(e.story_time)}</b>
            <small>
              {e.role} · {e.source}
            </small>
            <span>{e.summary}</span>
          </div>
        ))}
      </article>
    </main>
  );
}

function App() {
  const [data, set] = useState<Data>(),
    [offline, fail] = useState(false),
    [open, show] = useState(false),
    [call, status] = useState("");
  const latest = useRef(0);
  const refresh = useCallback(async () => {
    const n = ++latest.current;
    try {
      const d: Data = await api("case");
      if (n === latest.current) {
        set((prev) => (!prev || d.revision >= prev.revision ? d : prev));
        fail(false);
      }
      return d;
    } catch (e) {
      if (n === latest.current) fail(true);
      throw e;
    }
  }, []);
  useEffect(() => {
    let stopped = false,
      timer = 0,
      delay = 1000;
    async function poll() {
      try {
        await refresh();
        delay = 1000;
      } catch {
        delay = Math.min(12000, delay * 2);
      }
      if (!stopped) timer = window.setTimeout(poll, delay);
    }
    void poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [refresh]);
  const v = data?.case;
  return (
    <>
      <header>
        <div className="brand">
          <svg viewBox="0 0 48 48" width="48" aria-hidden>
            <path fill="#be351e" d="M3 4H45V37H24L12 46V37H3Z" />
            <path
              fill="none"
              stroke="white"
              strokeWidth="3"
              d="M12 14H36M12 21H36M12 28H26"
            />
          </svg>
          <div>
            Better Call <em>BOL</em>
            <small>Three sides. One resolution.</small>
          </div>
        </div>
        <b className={offline ? "bad" : "connected"}>
          {offline ? "Disconnected" : data ? "● Data connected" : "Connecting…"}
        </b>
        <button onClick={() => show(true)} disabled={!data}>
          <SlidersHorizontal size={16} /> Presenter
        </button>
      </header>
      {offline && (
        <div role="alert" className="warning">
          Disconnected · Last known data only. Handoff pending. Contact the
          operator and verify the receipt before retrying.
        </div>
      )}
      {data && v ? (
        <>
          <div className="strip">
            <b>{v.order_id}</b>
            <span>{pretty(v.phase)}</span>
            <span>
              <Clock3 size={16} />
              Demo time <b>{time(v.story_time)} IST</b>
            </span>
            <span>
              Deadline <b>{time(v.deadline_local)}</b>
            </span>
            <span>
              {data.engine_mode === "fixture"
                ? "Development fixture · rules not connected"
                : "BOL/1.0 · " + (call || "Manual ready")}
            </span>
          </div>
          <Board data={data} call={call} />
          {
            <Presenter
              open={open}
              key={v.run_id}
              {...{ data, refresh, offline, status, call }}
              close={() => show(false)}
            />
          }
        </>
      ) : (
        <main>Loading the case…</main>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);

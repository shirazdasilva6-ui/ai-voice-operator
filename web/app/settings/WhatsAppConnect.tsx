"use client";

import { useEffect, useState } from "react";

// Meta's Embedded Signup: the house signs in to Facebook, chooses or creates its WhatsApp Business Account
// and verifies its number. Meta hands back the account id, which we then register with Twilio.
const APP_ID = process.env.NEXT_PUBLIC_META_APP_ID;
const CONFIG_ID = process.env.NEXT_PUBLIC_META_CONFIG_ID;
const GRAPH = process.env.NEXT_PUBLIC_META_GRAPH_VERSION ?? "v23.0";

type FB = { init: (o: object) => void; login: (cb: (r: unknown) => void, o: object) => void };
declare global {
  interface Window { FB?: FB; fbAsyncInit?: () => void }
}

export default function WhatsAppConnect({ action, houseName }: { action: (f: FormData) => Promise<void>; houseName: string }) {
  const [waba, setWaba] = useState("");
  const [ready, setReady] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    if (!APP_ID || !CONFIG_ID) return;
    window.fbAsyncInit = () => {
      window.FB?.init({ appId: APP_ID, autoLogAppEvents: true, xfbml: false, version: GRAPH });
      setReady(true);
    };
    if (!document.getElementById("facebook-jssdk")) {
      const s = document.createElement("script");
      s.id = "facebook-jssdk";
      s.src = "https://connect.facebook.net/en_US/sdk.js";
      s.async = true;
      s.crossOrigin = "anonymous";
      document.body.appendChild(s);
    } else if (window.FB) {
      setReady(true);
    }

    const onMessage = (event: MessageEvent) => {
      if (!event.origin.endsWith("facebook.com")) return;
      try {
        const data = JSON.parse(event.data);
        if (data.type !== "WA_EMBEDDED_SIGNUP") return;
        if (String(data.event).startsWith("FINISH") && data.data?.waba_id) {
          setWaba(String(data.data.waba_id));
          setNote("Meta has confirmed your WhatsApp account. Add the number below to finish.");
        } else if (data.event === "CANCEL") {
          setNote("Sign-up was closed before it finished. You can begin again whenever you wish.");
        } else if (data.event === "ERROR") {
          setNote("Meta reported a problem during sign-up. Kindly try again.");
        }
      } catch {
        /* not a sign-up message */
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);

  function begin() {
    window.FB?.login(() => {}, {
      config_id: CONFIG_ID,
      response_type: "code",
      override_default_response_type: true,
      extras: { setup: {}, sessionInfoVersion: "3" },
    });
  }

  return (
    <div className="hg-form">
      {APP_ID && CONFIG_ID ? (
        <button type="button" onClick={begin} disabled={!ready}>Connect with Meta</button>
      ) : (
        <p className="hg-muted">Meta sign-up is not configured yet. Enter your WhatsApp Business Account id by hand below.</p>
      )}
      {note && <p className="hg-muted">{note}</p>}
      <form action={action} className="hg-form">
        <label>WhatsApp Business Account id
          <input name="waba_id" value={waba} onChange={(e) => setWaba(e.target.value.trim())} inputMode="numeric" required />
        </label>
        <label>Business telephone number, international format
          <input name="phone_number" placeholder="+377 93 00 12 34" required />
        </label>
        <label>Name guests will see
          <input name="display_name" defaultValue={houseName} maxLength={60} required />
        </label>
        <button type="submit">Register number</button>
      </form>
    </div>
  );
}

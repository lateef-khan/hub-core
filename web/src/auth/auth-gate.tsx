/**
 * The lock on the front door.
 *
 * Asks the host who is signed in (`GET /v1/me`) before drawing the app. With no session the page
 * goes through the ERP's sign-in and comes back; the ERP is the only sign-in page there is. A
 * Person the ERP has turned off gets a plain message, not a loop through a sign-in that would only
 * bring them back here. Everything under the gate is handed the session through
 * {@link HubAuthProvider}: the host's session cookie signs every request, so no token source is
 * given and Hub parts send their requests as they are.
 */
import type { ReactNode } from "react";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import type { Me } from "@/api/types.gen";

import { goSignIn, setAuthFetchLoginUrl, signInUrl } from "./api/auth-fetch";
import { ME_PATH, SIGN_IN_PATH, SIGN_OUT_PATH } from "./auth.constant";
import { HubAuthProvider } from "./hub-auth-provider";
import type { AuthGateProps } from "./types/auth-gate-props.type";
import type { GateState } from "./types/gate-state.type";
import type { HubCaller } from "./types/hub-caller.type";

const MeContext = createContext<Me | null>(null);

/** Who is signed in, for the parts under {@link AuthGate}. */
export function useSignedIn(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useSignedIn needs an AuthGate above it.");
  return me;
}

async function signOut(): Promise<void> {
  window.location.assign(SIGN_OUT_PATH);
}

export function AuthGate({ title, loginUrl = SIGN_IN_PATH, children }: AuthGateProps) {
  const [gate, setGate] = useState<GateState>({ state: "checking" });

  useEffect(() => {
    let live = true;
    const restoreLoginUrl = setAuthFetchLoginUrl(loginUrl);

    async function check() {
      try {
        const response = await fetch(ME_PATH, { headers: { Accept: "application/json" } });
        if (!live) return;

        if (response.status === 401) {
          setGate({ state: "out" });
          goSignIn(loginUrl);
          return;
        }

        if (!response.ok) throw new Error(`GET ${ME_PATH} answered ${response.status}.`);

        const me = (await response.json()) as Me;
        if (live) setGate(me.banned ? { state: "off" } : { state: "in", me });
      } catch (error) {
        console.error("[auth] could not ask who is signed in", error);
        if (live) setGate({ state: "failed" });
      }
    }

    void check();

    return () => {
      live = false;
      restoreLoginUrl();
    };
  }, [loginUrl]);

  if (gate.state === "off") {
    return (
      <Notice>Your ERP user is turned off, so {title} is closed to you. Ask an ERP admin.</Notice>
    );
  }

  if (gate.state === "failed") {
    return <Notice>{title} could not check your sign-in. Reload the page to try again.</Notice>;
  }

  if (gate.state !== "in") return <AuthSplash />;

  return (
    <SignedIn me={gate.me} loginUrl={loginUrl}>
      {children}
    </SignedIn>
  );
}

/** The session, handed to {@link useSignedIn} and to every Hub part under it. */
function SignedIn({ me, loginUrl, children }: { me: Me; loginUrl: string; children: ReactNode }) {
  const caller = useMemo<HubCaller>(
    () => ({ id: me.id, name: me.name || null, email: me.email || null }),
    [me.id, me.name, me.email],
  );
  const signInFor = useCallback((returnTo: string) => signInUrl(returnTo, loginUrl), [loginUrl]);

  return (
    <MeContext value={me}>
      <HubAuthProvider caller={caller} signOut={signOut} loginUrl={signInFor}>
        {children}
      </HubAuthProvider>
    </MeContext>
  );
}

function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="bg-background flex h-dvh w-full items-center justify-center p-6 text-center">
      <p>{children}</p>
    </div>
  );
}

function AuthSplash() {
  return (
    <div className="bg-background flex h-dvh w-full items-center justify-center" aria-busy>
      <span className="sr-only">Checking your session…</span>
    </div>
  );
}

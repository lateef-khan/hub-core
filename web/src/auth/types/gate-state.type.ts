import type { Me } from "@/api/types.gen";

/** Where the gate is in asking the host who is signed in. */
export type GateState =
  | { state: "checking" }
  | { state: "in"; me: Me }
  | { state: "off" }
  | { state: "out" }
  | { state: "failed" };

import type { Action } from "@/lib/types";

/** A to-do item as the app receives it: a soon waiver move, unjudged and unmarked, with whatever a test sets. */
export function actionOf(extra: Partial<Action> & Pick<Action, "key">): Action {
  return {
    kind: "waiver",
    urgency: "soon",
    title: `Pick up ${extra.key}`,
    reason: "Projects 7.56, best DEF available.",
    when: "",
    deadline: null,
    player_id: "",
    replaces: "",
    drop: "",
    pickup: null,
    claim: null,
    win_change: null,
    swings: [],
    costs: [],
    day: null,
    evidence: [],
    players: [],
    verdict: null,
    stale: false,
    mark: { hidden: null, snoozed_until: null, resurfaced: false },
    gain: null,
    chance: null,
    ranges: null,
    fingerprint: extra.key,
    ...extra,
  };
}

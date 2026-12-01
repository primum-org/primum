// A change asked of a project from a form, and what came of it: made, or not made and why.
// Whoever shows the project makes the change; the form says its end where the person is
// looking, next to the button they pressed.

import { ref, type Ref } from "vue";

import type { IssueBody } from "@/api/types";
import type { Operation } from "@/generated/formats";
import type { Problem } from "@/problem";

/** What came of a change: nothing to say when it was made; otherwise the problem and, when
 * the project itself refused it, the issues that say why. */
export interface Outcome {
  readonly problem: Problem | null;
  readonly issues: readonly IssueBody[];
}
export type Change = (operation: Operation) => Promise<Outcome>;

export interface Saving {
  readonly working: Ref<boolean>;
  // The last change asked was made. A form says so only while it still holds what the
  // project has: once the person types again, it is old.
  readonly saved: Ref<boolean>;
  readonly outcome: Ref<Outcome | null>;
  save(operation: Operation): Promise<void>;
}

export function useSaving(change: Change): Saving {
  const working = ref(false);
  const saved = ref(false);
  const outcome = ref<Outcome | null>(null);

  async function save(operation: Operation): Promise<void> {
    working.value = true;
    saved.value = false;
    try {
      const result = await change(operation);
      const made = result.problem === null;
      saved.value = made;
      outcome.value = made ? null : result;
    } finally {
      working.value = false;
    }
  }

  return { working, saved, outcome, save };
}

export interface Series {
  readonly working: Ref<boolean>;
  // How many of the changes last asked for were made, and how many there were.
  readonly made: Ref<number>;
  readonly total: Ref<number>;
  // Why the one after the last made was not: the rest were not asked for.
  readonly outcome: Ref<Outcome | null>;
  run(operations: readonly Operation[]): Promise<void>;
}

/** Several changes asked one after another, each on the project the one before left: what
 * has no operation of its own, such as a whole folder. They are not one change: the first
 * that is not made stops the rest, and the ones before it stay made. */
export function useSeries(change: Change): Series {
  const working = ref(false);
  const made = ref(0);
  const total = ref(0);
  const outcome = ref<Outcome | null>(null);

  async function run(operations: readonly Operation[]): Promise<void> {
    working.value = true;
    made.value = 0;
    total.value = operations.length;
    outcome.value = null;
    try {
      for (const operation of operations) {
        const result = await change(operation);
        if (result.problem !== null) {
          outcome.value = result;
          return;
        }
        made.value += 1;
      }
    } finally {
      working.value = false;
    }
  }

  return { working, made, total, outcome, run };
}

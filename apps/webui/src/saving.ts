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
